"""Snapshot, seal, measure, and check the hashes. Analysis reads the ledger only."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import shutil
import tempfile
import time
import urllib.error
import urllib.parse
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from bubble import __version__
from bubble.config import load_study, load_universe
from bubble.figures import (
    write_explosive_figure,
    write_fear_figure,
    write_figures,
    write_recent_figures,
    write_yield_figure,
)
from bubble.gauge import build_gauge, daily_rows, episode_rows, render_gauge
from bubble.ledger import (
    RETURN_TOLERANCE,
    CheckFailed,
    read_revisions,
    read_table,
    seal_bars,
    seal_components,
    seal_dividends,
    seal_fear,
    seal_intraday,
    seal_returns,
    seal_yields,
    sha256_bytes,
    verify_ledger,
    write_manifest,
    write_table,
)
from bubble.measure import measure
from bubble.members import check_members, check_published, follow_renames, leaves
from bubble.parse import (
    empty_sessions,
    parse_fear_greed,
    parse_treasury_csv,
    parse_yahoo_chart,
    parse_yahoo_dividends,
    parse_yahoo_intraday,
    parse_yahoo_splits,
    settled,
)
from bubble.recent import build_recent, render_recent
from bubble.report import render_summary
from bubble.returns import chain_levels, match_spans, payload_returns
from bubble.site import build_site, stamp_headline, stamp_title, write_site
from bubble.snapshot import (
    CNN_HEADERS,
    TREASURY_HEADERS,
    YAHOO_HEADERS,
    fetch_bytes,
    snapshot_id,
    write_snapshot,
)
from bubble.sql import publish
from bubble.types import (
    Revision,
    SealedBar,
    SealedComponent,
    SealedDividend,
    SealedFear,
    SealedIntradayBar,
    SealedReturn,
    SealedYield,
)

NY = ZoneInfo("America/New_York")

# Pulls from this moment on seal a CNN day only once a later day has data (see `settled`).
# Earlier pulls sealed the newest day too, and a replay must give the ledger they wrote.
FEAR_SETTLED_FROM = datetime(2026, 12, 24, 12, tzinfo=UTC)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="bubble",
        description="Keep the sealed ledger and rebuild everything measured from it. "
        "Run it from the root of the repository.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")
    commands.add_parser("all", help="snapshot, seal, analyze and verify (uses the network)")
    commands.add_parser("snapshot", help="download one snapshot of the vendors' data (uses the network)")
    seal = commands.add_parser("seal", help="add the snapshots not sealed yet to the ledger")
    seal.add_argument("--all", action="store_true", help="go through every snapshot again, oldest first")
    commands.add_parser("analyze", help="rebuild results/, the database and the site's data from the ledger")
    verify = commands.add_parser("verify", help="check the ledger files against their SHA-256 hashes")
    verify.add_argument(
        "--replay", action="store_true", help="also rebuild the ledger from the raw vendor files and compare"
    )
    commands.add_parser("sql", help="rebuild the DuckDB database, results/sql.md and results/exploration.md")
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = _parser()
    args = parser.parse_args(argv)
    root = Path.cwd()
    if not (root / "configs" / "study.toml").exists():
        parser.error("no configs/study.toml here; run this from the root of the repository")
    if args.command == "snapshot":
        pull_snapshot(root)
    elif args.command == "seal":
        if args.all:
            seal_all(root)
        else:
            seal_pending(root)
    elif args.command == "analyze":
        analyze(root)
    elif args.command == "verify":
        _verify(root, replay=args.replay)
    elif args.command == "sql":
        publish(root)
    elif args.command == "all":
        pull_snapshot(root)
        seal_pending(root)
        analyze(root)
        _verify(root)


def _verify(root: Path, *, replay: bool = False) -> None:
    """Report the checks. A ledger that fails one ends the run with the reason and no trace."""
    try:
        verify_ledger(root / "data" / "ledger")
        print("ledger hashes match")
        if replay:
            print(f"{verify_replay(root)} snapshots replay to the same ledger")
    except (CheckFailed, FileNotFoundError) as exc:
        raise SystemExit(f"verify failed: {exc}") from exc


@dataclass(frozen=True)
class PullPlan:
    """What one pull asks the vendors for. Dates are the first day requested."""

    mode: str
    daily: dict[str, date]
    intraday: dict[str, date]
    fear: date
    treasury_years: list[int]


def pull_plan(
    study, ledger_dir: Path, symbols: list[str], pulled_at: datetime, last_days: dict[str, date] | None = None
) -> PullPlan:
    """A series with nothing sealed is pulled from history_start (intraday: the whole
    vendor window). Otherwise the pull starts a fixed overlap before its last sealed
    session, so a snapshot holds weeks of data instead of the whole history again.
    A name in `last_days` is left out once the ledger has reached its last day."""
    daily_last = _last_sessions(ledger_dir / "bars.csv", "symbol")
    reached = max(daily_last.values(), default=date.min)
    symbols = [symbol for symbol in symbols if (last_days or {}).get(symbol, date.max) > reached]
    intraday_last = _last_sessions(ledger_dir / "intraday.csv", "symbol")
    fear_last = max(_last_sessions(ledger_dir / "fear.csv", None).values(), default=None)
    yield_last = max(_last_sessions(ledger_dir / "yields.csv", None).values(), default=None)
    overlap = timedelta(days=study.refresh_overlap_days)

    def since(last: date | None) -> date:
        return study.history_start if last is None else max(study.history_start, last - overlap)

    today = pulled_at.astimezone(NY).date()
    window = today - timedelta(days=study.intraday_window_days)
    intraday = {}
    for symbol in symbols:
        last = intraday_last.get(symbol)
        start = window if last is None else last - timedelta(days=study.intraday_overlap_days)
        intraday[symbol] = max(window, start)
    first_year = since(yield_last).year
    return PullPlan(
        mode="incremental" if daily_last else "full",
        daily={symbol: since(daily_last.get(symbol)) for symbol in symbols},
        intraday=intraday,
        fear=since(fear_last),
        treasury_years=list(range(first_year, today.year + 1)),
    )


def _last_sessions(path: Path, key: str | None) -> dict[str, date]:
    """Last session per key in a ledger CSV, read without building rows."""
    out: dict[str, date] = {}
    if not path.exists() or path.stat().st_size == 0:
        return out
    with path.open(newline="") as handle:
        for row in csv.DictReader(handle):
            name = row[key] if key else ""
            session = date.fromisoformat(row["session"])
            if name not in out or session > out[name]:
                out[name] = session
    return out


def pull_snapshot(root: Path, *, now: datetime | None = None, pause=time.sleep) -> Path:
    study = load_study(root / "configs" / "study.toml")
    constituents, benchmarks = load_universe(root / "configs" / "universe.toml")
    pulled_at = now or datetime.now(UTC)
    sid = snapshot_id(pulled_at)
    dest = root / "data" / "snapshots" / sid
    staging = root / "data" / "snapshots" / f"{sid}.part"
    if dest.exists():
        raise FileExistsError(f"snapshot already exists: {dest}")
    if staging.exists():
        shutil.rmtree(staging)
    symbols = [row.ticker for row in constituents + benchmarks]
    today = pulled_at.astimezone(NY).date()
    bars = root / "data" / "ledger" / "bars.csv"
    check_members(constituents, benchmarks, read_table(bars, SealedBar) if bars.exists() else [], today)
    last_days = leaves(constituents)
    plan = pull_plan(study, root / "data" / "ledger", symbols, pulled_at, last_days)
    symbols = list(plan.daily)
    period2 = int(pulled_at.timestamp()) + 86400
    files: list[tuple[str, str, bytes]] = []
    for index, symbol in enumerate(symbols):
        last_day = last_days.get(symbol, date.max)
        url = study.yahoo.format(
            symbol=urllib.parse.quote(symbol, safe=""),
            period1=_epoch(plan.daily[symbol]),
            # Nothing after a name's last day is asked for, so nothing after it is sealed.
            period2=period2 if last_day >= today else _epoch(last_day + timedelta(days=1)),
        )
        print(f"yahoo {symbol} ({index + 1}/{len(symbols)}) from {plan.daily[symbol]}")
        try:
            payload = fetch_bytes(url, headers=YAHOO_HEADERS)
        except urllib.error.HTTPError as exc:
            if exc.code != 404 or last_day >= today:
                raise
            print(f"yahoo no longer has {symbol}, whose last day was {last_day}; its sealed prices stand")
            continue
        files.append((f"raw/yahoo/{symbol}.json", url, payload))
        pause(0.5)
    # A company past its last day has no 15-minute bars left to ask for.
    symbols = [symbol for symbol in symbols if last_days.get(symbol, date.max) >= today]
    sealed_through = _last_sessions(root / "data" / "ledger" / "bars.csv", "symbol")
    check_splits([payload for _, _, payload in files], pulled_at, sealed_through, study.confirmed_moves)
    for notice in check_daily([payload for _, _, payload in files], pulled_at, last_days):
        print(notice)
    if study.yahoo_intraday:
        for index, symbol in enumerate(symbols):
            url = study.yahoo_intraday.format(
                symbol=urllib.parse.quote(symbol, safe=""),
                period1=_ny_midnight(plan.intraday[symbol]),
                period2=int(pulled_at.timestamp()),
                interval=study.intraday_interval,
            )
            print(
                f"yahoo {study.intraday_interval} {symbol} ({index + 1}/{len(symbols)}) "
                f"from {plan.intraday[symbol]}"
            )
            files.append(
                (
                    f"raw/yahoo_{study.intraday_interval}/{symbol}.json",
                    url,
                    fetch_bytes(url, headers=YAHOO_HEADERS),
                )
            )
            if index != len(symbols) - 1:
                pause(0.5)
    for year in plan.treasury_years:
        url = study.treasury.format(year=year)
        print(f"treasury {year}")
        try:
            payload = fetch_bytes(url, headers=TREASURY_HEADERS)
        except urllib.error.HTTPError as exc:
            # In the first days of January the new year's file may not exist yet.
            if exc.code != 404 or year == plan.treasury_years[0]:
                raise
            print(f"treasury {year} is not published yet")
            continue
        files.append((f"raw/treasury/{year}.csv", url, payload))
    fear_url = study.fear_greed.format(start=plan.fear.isoformat())
    print(f"fear and greed from {plan.fear}")
    files.append(
        (
            "raw/cnn/fear_greed.json",
            fear_url,
            fetch_bytes(fear_url, headers=CNN_HEADERS),
        )
    )
    # Read everything the way the seal will. A payload it cannot read raises here, so a kept
    # snapshot can always be sealed.
    parse_files([(path, payload) for path, _, payload in files], pulled_at)
    write_snapshot(
        staging,
        files,
        {
            "snapshot_id": sid,
            "pulled_at": pulled_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mode": plan.mode,
            "history_start": study.history_start.isoformat(),
            "index_start": study.index_start.isoformat(),
        },
    )
    staging.rename(dest)
    print(f"wrote {dest}")
    return dest


def check_daily(
    payloads: list[bytes], as_of: datetime, last_days: dict[str, date] | None = None
) -> list[str]:
    """Refuse a pull in which a symbol lacks the newest session. Name any older empty session.

    The index would drop such a symbol for the day and spread its weight over the others,
    and nothing downstream would say so. Raising here leaves no snapshot behind. A name whose
    last day in `last_days` is before that session needs only the last session up to that day.
    """
    newest: dict[str, date] = {}
    traded: set[date] = set()
    empty: dict[date, list[str]] = {}
    for payload in payloads:
        symbol = str(json.loads(payload)["chart"]["result"][0]["meta"]["symbol"])
        bars = parse_yahoo_chart(payload, as_of=as_of)
        newest[symbol] = max((bar.session for bar in bars), default=date.min)
        traded.update(bar.session for bar in bars)
        for day in empty_sessions(payload, as_of=as_of):
            empty.setdefault(day, []).append(symbol)
    last = max([*newest.values(), *empty])

    def due(symbol: str) -> date:
        left = (last_days or {}).get(symbol, last)
        return last if left >= last else max((day for day in traded if day <= left), default=date.min)

    behind = sorted(symbol for symbol, day in newest.items() if day < due(symbol))
    if behind:
        raise ValueError(f"no {last} bar yet for {', '.join(behind)}; nothing was kept, pull again later")
    return [
        f"yahoo left {day} empty for {len(names)} of {len(newest)} symbols; it is not compared in this pull"
        for day, names in sorted(empty.items())
    ]


# A close outside these multiples of the previous close is a split until someone says otherwise.
MOVE_LIMITS = (0.55, 1.8)


def check_splits(
    payloads: list[bytes], as_of: datetime, sealed_through: dict[str, date], confirmed: tuple[str, ...] = ()
) -> None:
    """Refuse a pull in which a new session looks like a split the vendor has not applied to earlier prices.

    The return sealed from it would read the split as a crash for good. Only sessions that would
    be sealed now are judged, and only for a symbol that already has a sealed bar.
    """
    for payload in payloads:
        bars = parse_yahoo_chart(payload, as_of=as_of)
        splits = parse_yahoo_splits(payload, as_of=as_of)
        for before, after in zip(bars, bars[1:], strict=False):
            through = sealed_through.get(after.symbol)
            if through is None or after.session <= through or min(before.close, after.close) <= 0:
                continue
            move = math.log(after.close / before.close)
            shares = math.prod(ratio for day, ratio in splits if before.session < day <= after.session)
            unapplied = shares != 1.0 and abs(move + math.log(shares)) < abs(move)
            large = not MOVE_LIMITS[0] < after.close / before.close < MOVE_LIMITS[1]
            name = f"{after.symbol} {after.session}"
            if unapplied or (large and name not in confirmed):
                raise ValueError(
                    f"{name} closed at {after.close:g} after {before.close:g}, which looks like a split the "
                    "vendor has not applied to earlier prices; nothing was kept. Pull again later, or add "
                    f'"{name}" to confirmed_moves in configs/study.toml if the move was real'
                )


def snapshot_dirs(root: Path) -> list[Path]:
    """Every finished snapshot, oldest first. A pull that was cut off leaves only a `.part` folder."""
    found = (root / "data" / "snapshots").glob("*/manifest.json")
    return sorted(path.parent for path in found if path.parent.suffix != ".part")


def seal_pending(root: Path) -> None:
    """Seal every snapshot newer than the last sealed one, oldest first.

    Sealing only the newest would skip one whose seal was interrupted, and its first prints
    would be credited to a later pull.
    """
    snapshots = snapshot_dirs(root)
    if not snapshots:
        raise FileNotFoundError("no snapshot to seal")
    ledger = root / "data" / "ledger"
    manifest = ledger / "manifest.json"
    done = json.loads(manifest.read_text())["snapshot_id"] if manifest.exists() else ""
    pending = [path for path in snapshots if path.name > done]
    if not pending:
        print(f"every snapshot is sealed, through {done}")
    for directory in pending:
        seal_snapshot(directory, ledger)


def seal_all(root: Path) -> None:
    """Fold every snapshot into the ledger, oldest first.

    The first print of each key is the one from the oldest snapshot that holds it,
    the same as sealing each snapshot when it was pulled. Sealing again is a no-op.
    """
    snapshots = snapshot_dirs(root)
    if not snapshots:
        raise FileNotFoundError("no snapshot to seal")
    for directory in snapshots:
        seal_snapshot(directory, root / "data" / "ledger")


def verify_replay(root: Path) -> int:
    """Seal every snapshot into an empty ledger and compare it with the kept one.

    The manifest beside the ledger only shows that the files agree with each other. This shows
    that every row and revision follows from the raw payloads.
    """
    ledger = root / "data" / "ledger"
    snapshots = snapshot_dirs(root)
    with tempfile.TemporaryDirectory() as scratch:
        for directory in snapshots:
            seal_snapshot(directory, Path(scratch), quiet=True)
        names = json.loads((ledger / "manifest.json").read_text())["files"]
        rebuilt = json.loads((Path(scratch) / "manifest.json").read_text())["files"]
    differ = sorted(name for name in names.keys() | rebuilt.keys() if names.get(name) != rebuilt.get(name))
    if differ:
        raise CheckFailed("the snapshots do not replay to the ledger: " + ", ".join(differ))
    return len(snapshots)


@dataclass
class Parsed:
    """Every row one snapshot's files hold."""

    bars: list = field(default_factory=list)
    returns: list = field(default_factory=list)
    dividends: list = field(default_factory=list)
    intraday: list = field(default_factory=list)
    yields: list = field(default_factory=list)
    fear: list = field(default_factory=list)
    components: list = field(default_factory=list)


def parse_files(files: list[tuple[str, bytes]], moment: datetime) -> Parsed:
    """Parse a snapshot's (path, bytes) pairs. Raises on anything the ledger would not take."""
    out = Parsed()
    unknown_headers: list[str] = []
    for path, payload in files:
        if path.startswith("raw/yahoo/"):
            rows = parse_yahoo_chart(payload, as_of=moment)
            if not rows:
                raise ValueError(f"no completed bars in {path}")
            out.bars.extend(rows)
            # Both adjusted closes of a return come from this one payload.
            out.returns.extend(payload_returns(rows))
            out.dividends.extend(parse_yahoo_dividends(payload, as_of=moment))
        elif path.startswith("raw/yahoo_"):
            rows = parse_yahoo_intraday(payload, as_of=moment)
            if not rows:
                raise ValueError(f"no completed intraday bars in {path}")
            out.intraday.extend(rows)
        elif path.startswith("raw/treasury/"):
            # A new year's file can be blank or a bare header until its first business day ends.
            points, skipped = parse_treasury_csv(payload) if payload.strip() else ([], [])
            unknown_headers.extend(skipped)
            out.yields.extend(points)
        elif path.startswith("raw/cnn/"):
            fear, components = parse_fear_greed(payload, as_of=moment)
            if not fear:
                raise ValueError(f"no fear-and-greed rows in {path}")
            out.fear.extend(fear)
            out.components.extend(components)
    if moment >= FEAR_SETTLED_FROM:
        last_session = max((bar.session for bar in out.bars), default=None)
        out.fear = settled(out.fear, last_session)
        out.components = settled(out.components, last_session)
    if not out.yields and any(path.startswith("raw/treasury/") for path, _ in files):
        raise ValueError("no yields in the treasury files")
    if unknown_headers:
        names = ", ".join(sorted(set(unknown_headers)))
        raise ValueError(f"treasury column is not in the yield map: {names}")
    return out


def on_sealed_basis(dividends: list, incoming: list, sealed: list[SealedBar]) -> list:
    """Dividends in the share count of the sealed closes, if a split lies between them and this pull.

    After a split the vendor restates earlier closes and dividends per new share. The ledger keeps
    the old closes, so the amount is scaled by the ratio of the two closes before the ex-date.
    """
    vendor: dict[str, list] = {}
    for bar in sorted(incoming, key=lambda bar: bar.session):
        vendor.setdefault(bar.symbol, []).append(bar)
    kept = {(bar.symbol, bar.session): bar.close for bar in sealed}
    out = []
    for paid in dividends:
        before = [bar for bar in vendor.get(paid.symbol, []) if bar.session < paid.session]
        close = kept.get((paid.symbol, before[-1].session)) if before else None
        ratio = 1.0 if close is None else close / before[-1].close
        # A small difference is a price revision, not a split.
        out.append(paid if 0.9 < ratio < 1.1 else replace(paid, amount=paid.amount * ratio))
    return out


def seal_snapshot(snapshot_dir: Path, ledger_dir: Path, *, quiet: bool = False) -> None:
    manifest = json.loads((snapshot_dir / "manifest.json").read_text())
    sid = manifest["snapshot_id"]
    sealed_at = manifest["pulled_at"]
    if (ledger_dir / "manifest.json").exists():
        # New hashes are written below, so a row edited since the last seal must be caught first.
        verify_ledger(ledger_dir)
    files = []
    for entry in manifest["files"]:
        payload = (snapshot_dir / entry["path"]).read_bytes()
        if sha256_bytes(payload) != entry["sha256"]:
            raise CheckFailed(f"snapshot file hash mismatch: {entry['path']}")
        files.append((entry["path"], payload))
    # The open-session drop is judged at the pull, not at a later reseal.
    new = parse_files(files, _pulled_at(sealed_at))

    ledger_dir.mkdir(parents=True, exist_ok=True)
    sealed_bars = read_table(ledger_dir / "bars.csv", SealedBar)
    paid = on_sealed_basis(new.dividends, new.bars, sealed_bars)
    bars, bar_revs = seal_bars(sealed_bars, new.bars, sid, sealed_at)
    intraday, intraday_revs = seal_intraday(
        read_table(ledger_dir / "intraday.csv", SealedIntradayBar), new.intraday, sid, sealed_at
    )
    sealed_returns = read_table(ledger_dir / "returns.csv", SealedReturn)
    rets, ret_revs = seal_returns(sealed_returns, match_spans(new.returns, sealed_returns), sid, sealed_at)
    dividends, dividend_revs = seal_dividends(
        read_table(ledger_dir / "dividends.csv", SealedDividend), paid, sid, sealed_at
    )
    yld, yld_revs = seal_yields(
        read_table(ledger_dir / "yields.csv", SealedYield), new.yields, sid, sealed_at
    )
    fear_rows, fear_revs = seal_fear(
        read_table(ledger_dir / "fear.csv", SealedFear), new.fear, sid, sealed_at
    )
    components, component_revs = seal_components(
        read_table(ledger_dir / "fear_components.csv", SealedComponent),
        new.components,
        sid,
        sealed_at,
    )
    revisions = read_revisions(ledger_dir / "revisions.csv")
    # A revision records a vendor value the first time a pull shows it. A later
    # pull (or a replay of the same one) that shows the same value again adds
    # nothing. A new vendor value for the same key is a new revision.
    logged = {_revision_value(row) for row in revisions}
    returns_logged: dict[tuple, list[float]] = {}
    for row in revisions:
        if row.kind == "return" and row.field == "ret":
            returns_logged.setdefault((row.key, row.session), []).append(float(row.vendor_value))
    for revision in (
        bar_revs + ret_revs + dividend_revs + intraday_revs + yld_revs + fear_revs + component_revs
    ):
        if revision.kind == "return" and revision.field == "ret":
            # The vendor's own rounding moves a return by about 1e-6 from pull to pull.
            seen = returns_logged.setdefault((revision.key, revision.session), [])
            value = float(revision.vendor_value)
            if any(abs(value - old) <= RETURN_TOLERANCE for old in seen):
                continue
            seen.append(value)
        if _revision_value(revision) not in logged:
            logged.add(_revision_value(revision))
            revisions.append(revision)
    tables = {
        "bars.csv": (bars, SealedBar),
        "returns.csv": (rets, SealedReturn),
        "dividends.csv": (dividends, SealedDividend),
        "intraday.csv": (intraday, SealedIntradayBar),
        "yields.csv": (yld, SealedYield),
        "fear.csv": (fear_rows, SealedFear),
        "fear_components.csv": (components, SealedComponent),
        "revisions.csv": (revisions, Revision),
    }
    # Everything is written beside the ledger first, then moved into place, the manifest last.
    with tempfile.TemporaryDirectory(dir=ledger_dir) as part:
        written = Path(part)
        hashes = {name: write_table(written / name, rows, cls) for name, (rows, cls) in tables.items()}
        write_manifest(written / "manifest.json", hashes, snapshot_id=sid, sealed_at=sealed_at)
        for name in [*tables, "manifest.json"]:
            os.replace(written / name, ledger_dir / name)
    if quiet:
        return
    print(
        f"sealed {sid}: {len(bars)} bars, {len(rets)} returns, {len(dividends)} dividends, "
        f"{len(intraday)} intraday bars, "
        f"{len(yld)} yields, "
        f"{len(fear_rows)} fear days, {len(revisions)} revisions"
    )


def analyze(root: Path) -> None:
    study = load_study(root / "configs" / "study.toml")
    constituents, benchmarks = load_universe(root / "configs" / "universe.toml")
    ledger = root / "data" / "ledger"
    verify_ledger(ledger)
    sealed_bars = read_table(ledger / "bars.csv", SealedBar)
    # Measurement reads the level chained from sealed returns, not the raw
    # adjusted-close prints, which may sit on different adjustment bases.
    bars = chain_levels(
        sealed_bars,
        read_table(ledger / "returns.csv", SealedReturn),
        read_table(ledger / "dividends.csv", SealedDividend),
    )
    check_members(constituents, benchmarks, sealed_bars, max(bar.session for bar in sealed_bars))
    bars = follow_renames(bars, constituents)
    yields = read_table(ledger / "yields.csv", SealedYield)
    fear = read_table(ledger / "fear.csv", SealedFear)
    revisions = read_revisions(ledger / "revisions.csv")
    manifest = json.loads((ledger / "manifest.json").read_text())
    result = measure(bars, yields, fear, constituents, benchmarks, study)
    results = root / "results"
    results.mkdir(parents=True, exist_ok=True)
    published = results / "index_daily.csv"
    if published.exists():
        with published.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        counts = {date.fromisoformat(row["session"]): int(row["n_names"]) for row in rows}
        check_published(counts, result.headline)
    _write_index(published, result.headline)
    _write_sleeves(results / "sleeves_daily.csv", result.sleeves)
    _write_benchmarks(results / "benchmarks_daily.csv", result.benchmark_levels)
    _write_dicts(results / "constituents.csv", result.constituents)
    _write_dicts(results / "trailing.csv", result.trailing)
    _write_periods(results / "monthly_returns.csv", result.monthly)
    _write_periods(results / "weekly_returns.csv", result.weekly)
    _write_periods(results / "quarterly_returns.csv", result.quarterly)
    _write_dicts(results / "fear_buckets.csv", result.fear_buckets)
    _write_dicts(results / "yield_changes.csv", result.yield_changes)
    _write_weights(results / "weights.csv", result.headline)
    figures = results / "figures"
    write_figures(result, figures)
    ten_year = sorted((row.session, row.value) for row in yields if row.series == "DGS10")
    write_yield_figure(result, ten_year, figures / "ten_year_yield.png")
    write_fear_figure(
        result,
        [(row.session, row.score) for row in fear],
        figures / "fear_greed.png",
    )
    text = render_summary(
        result,
        snapshot_id=manifest["snapshot_id"],
        n_bars=len(bars),
        n_yields=len(yields),
        n_fear=len(fear),
        n_revisions=len(revisions),
        fear_horizon=study.fear_forward_sessions,
        title=study.title,
    )
    (results / "summary.md").write_text(text)
    print(f"wrote {results / 'summary.md'}")
    recent = write_recent(root, study, result, bars, constituents, benchmarks)
    gauge = write_gauge(root, study, result, bars, constituents, benchmarks)
    intraday = read_table(ledger / "intraday.csv", SealedIntradayBar)
    by_field: dict[str, int] = {}
    for row in revisions:
        key = f"{row.kind} {row.field}"
        by_field[key] = by_field.get(key, 0) + 1
    site = build_site(
        study=study,
        result=result,
        recent=recent,
        gauge=gauge,
        bars=bars,
        raw_bars=sealed_bars,
        intraday=intraday,
        yields=yields,
        fear=fear,
        constituents=constituents,
        benchmarks=benchmarks,
        manifest=manifest,
        snapshots=[path.name for path in snapshot_dirs(root)],
        n_revisions=len(revisions),
        revisions_by_field=by_field,
        counts={
            "bars": len(sealed_bars),
            "returns": _count_rows(ledger / "returns.csv"),
            "dividends": _count_rows(ledger / "dividends.csv"),
            "intraday": len(intraday),
            "yields": len(yields),
            "fear": len(fear),
            "components": _count_rows(ledger / "fear_components.csv"),
        },
    )
    write_site(root / "docs" / "data" / "site.json", site)
    if (root / "docs" / "index.html").exists():
        stamp_title(root / "docs" / "index.html", study.title)
        stamp_headline(root / "docs" / "index.html", site)
    publish(root)


def _count_rows(path: Path) -> int:
    with path.open() as handle:
        return sum(1 for _ in handle) - 1


def _revision_value(row) -> tuple:
    return (row.kind, row.key, row.session, row.field, row.sealed_value, row.vendor_value)


def write_recent(root: Path, study, result, bars, constituents, benchmarks):
    """results/recent.md, recent_daily.csv, and their two figures."""
    series: dict[str, list[tuple[date, float]]] = {}
    for bar in bars:
        series.setdefault(bar.symbol, []).append((bar.session, bar.adj_close))
    names = [(row.ticker, row.name, "constituent", row.group) for row in constituents]
    names += [(row.ticker, row.name, "benchmark", row.group) for row in benchmarks]
    recent = build_recent(
        [(point.session, point.level) for point in result.headline],
        series,
        names,
        read_table(root / "data" / "ledger" / "intraday.csv", SealedIntradayBar),
        read_table(root / "data" / "ledger" / "bars.csv", SealedBar),
        months=study.recent_months,
        index_name=study.index_name,
    )
    results = root / "results"
    write_recent_figures(recent, results / "figures")
    _write_rows(
        results / "recent_daily.csv",
        ["series", "session", "level", "return"],
        [
            [row.ticker, session.isoformat(), f"{level:.6f}", "" if ret is None else f"{ret:.8f}"]
            for row in recent.series
            for (session, level), ret in zip(
                row.levels, [None] + [value for _, value in row.returns], strict=True
            )
        ],
    )
    (results / "recent.md").write_text(render_recent(recent))
    print(f"wrote {results / 'recent.md'}")
    return recent


def write_gauge(root: Path, study, result, bars, constituents, benchmarks):
    """results/explosive.md, its two CSVs and figure, and the cached critical values."""
    levels: dict[str, list[tuple[date, float]]] = {}
    for bar in sorted(bars, key=lambda bar: (bar.symbol, bar.session)):
        levels.setdefault(bar.symbol, []).append((bar.session, bar.adj_close))
    results = root / "results"
    gauge = build_gauge(
        study, result, levels, constituents, benchmarks, results / "explosive_critical_values.json"
    )
    _write_rows(results / "explosive_daily.csv", ["series", "session", "bsadf", "cv95"], daily_rows(gauge))
    _write_rows(
        results / "explosive_episodes.csv",
        [
            "series",
            "start",
            "end",
            "sessions",
            "ongoing",
            "direction",
            "peak_session",
            "peak_bsadf",
            "return",
        ],
        episode_rows(gauge),
    )
    write_explosive_figure(gauge, results / "figures" / "explosive_index.png")
    (results / "explosive.md").write_text(render_gauge(gauge))
    print(f"wrote {results / 'explosive.md'}")
    return gauge


def _pulled_at(value: str) -> datetime:
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("pulled_at must include a timezone")
    return moment


def _epoch(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())


def _ny_midnight(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=NY).timestamp())


def _write_index(path: Path, points) -> None:
    _write_rows(
        path,
        ["session", "level", "return", "n_names", "hhi"],
        [
            [
                point.session.isoformat(),
                f"{point.level:.6f}",
                "" if point.ret is None else f"{point.ret:.8f}",
                str(point.n_names),
                f"{point.hhi:.8f}",
            ]
            for point in points
        ],
    )


def _write_sleeves(path: Path, sleeves: dict) -> None:
    rows = []
    for sleeve, points in sleeves.items():
        for point in points:
            rows.append(
                [
                    sleeve,
                    point.session.isoformat(),
                    f"{point.level:.6f}",
                    "" if point.ret is None else f"{point.ret:.8f}",
                    str(point.n_names),
                ]
            )
    _write_rows(path, ["sleeve", "session", "level", "return", "n_names"], rows)


def _write_benchmarks(path: Path, levels: dict) -> None:
    rows = []
    for symbol, series in levels.items():
        for session, level in series:
            rows.append([symbol, session.isoformat(), f"{level:.6f}"])
    _write_rows(path, ["symbol", "session", "level"], rows)


def _write_weights(path: Path, points) -> None:
    rows = []
    for point in points:
        for symbol, weight in point.weights:
            rows.append([point.session.isoformat(), symbol, f"{weight:.8f}"])
    _write_rows(path, ["session", "symbol", "weight"], rows)


def _write_periods(path: Path, periods) -> None:
    _write_rows(
        path,
        ["session", "return"],
        [[session.isoformat(), f"{value:.8f}"] for session, value in periods],
    )


def _write_dicts(path: Path, rows: list[dict]) -> None:
    if not rows:
        path.write_text("")
        return
    fieldnames = list(rows[0].keys())
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _cell(value) for key, value in row.items()})


def _write_rows(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def _cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return f"{value:.8f}"
    return str(value)


if __name__ == "__main__":
    main()
