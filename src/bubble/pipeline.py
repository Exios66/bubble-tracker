"""Snapshot, seal, measure, and check the hashes. Analysis reads the ledger only."""

from __future__ import annotations

import csv
import json
import shutil
import sys
import tempfile
import time
import urllib.error
import urllib.parse
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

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
    write_revisions,
    write_table,
)
from bubble.measure import measure
from bubble.parse import (
    empty_sessions,
    parse_fear_greed,
    parse_treasury_csv,
    parse_yahoo_chart,
    parse_yahoo_dividends,
    parse_yahoo_intraday,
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


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if args else "all"
    root = Path.cwd()
    if command == "snapshot":
        pull_snapshot(root)
    elif command == "seal":
        if "--all" in args[1:]:
            seal_all(root)
        else:
            seal_latest(root)
    elif command == "analyze":
        analyze(root)
    elif command == "verify":
        verify_ledger(root / "data" / "ledger")
        print("ledger hashes match")
        if "--replay" in args[1:]:
            print(f"{verify_replay(root)} snapshots replay to the same ledger")
    elif command == "sql":
        publish(root)
    elif command == "all":
        directory = pull_snapshot(root)
        seal_snapshot(directory, root / "data" / "ledger")
        analyze(root)
        verify_ledger(root / "data" / "ledger")
        print("ledger hashes match")
    else:
        raise SystemExit(f"unknown command {command}")


@dataclass(frozen=True)
class PullPlan:
    """What one pull asks the vendors for. Dates are the first day requested."""

    mode: str
    daily: dict[str, date]
    intraday: dict[str, date]
    fear: date
    treasury_years: list[int]


def pull_plan(study, ledger_dir: Path, symbols: list[str], pulled_at: datetime) -> PullPlan:
    """A series with nothing sealed is pulled from history_start (intraday: the whole
    vendor window). Otherwise the pull starts a fixed overlap before its last sealed
    session, so a snapshot holds weeks of data instead of the whole history again."""
    daily_last = _last_sessions(ledger_dir / "bars.csv", "symbol")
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
    plan = pull_plan(study, root / "data" / "ledger", symbols, pulled_at)
    period2 = int(pulled_at.timestamp()) + 86400
    files: list[tuple[str, str, bytes]] = []
    for index, symbol in enumerate(symbols):
        url = study.yahoo.format(
            symbol=urllib.parse.quote(symbol, safe=""),
            period1=_epoch(plan.daily[symbol]),
            period2=period2,
        )
        print(f"yahoo {symbol} ({index + 1}/{len(symbols)}) from {plan.daily[symbol]}")
        files.append((f"raw/yahoo/{symbol}.json", url, fetch_bytes(url, headers=YAHOO_HEADERS)))
        pause(0.5)
    for notice in check_daily([payload for _, _, payload in files], pulled_at):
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


def check_daily(payloads: list[bytes], as_of: datetime) -> list[str]:
    """Refuse a pull in which a symbol lacks the newest session. Name any older empty session.

    The index would drop such a symbol for the day and spread its weight over the others,
    and nothing downstream would say so. Raising here leaves no snapshot behind.
    """
    newest: dict[str, date] = {}
    empty: dict[date, list[str]] = {}
    for payload in payloads:
        symbol = str(json.loads(payload)["chart"]["result"][0]["meta"]["symbol"])
        bars = parse_yahoo_chart(payload, as_of=as_of)
        newest[symbol] = max((bar.session for bar in bars), default=date.min)
        for day in empty_sessions(payload, as_of=as_of):
            empty.setdefault(day, []).append(symbol)
    last = max([*newest.values(), *empty])
    behind = sorted(symbol for symbol, day in newest.items() if day < last)
    if behind:
        raise ValueError(f"no {last} bar yet for {', '.join(behind)}; nothing was kept, pull again later")
    return [
        f"yahoo left {day} empty for {len(names)} of {len(newest)} symbols; it is not compared in this pull"
        for day, names in sorted(empty.items())
    ]


def seal_latest(root: Path) -> None:
    snapshots = sorted((root / "data" / "snapshots").glob("*/manifest.json"))
    if not snapshots:
        raise FileNotFoundError("no snapshot to seal")
    seal_snapshot(snapshots[-1].parent, root / "data" / "ledger")


def seal_all(root: Path) -> None:
    """Fold every snapshot into the ledger, oldest first.

    The first print of each key is the one from the oldest snapshot that holds it,
    the same as sealing each snapshot when it was pulled. Sealing again is a no-op.
    """
    snapshots = sorted((root / "data" / "snapshots").glob("*/manifest.json"))
    if not snapshots:
        raise FileNotFoundError("no snapshot to seal")
    for manifest in snapshots:
        seal_snapshot(manifest.parent, root / "data" / "ledger")


def verify_replay(root: Path) -> int:
    """Seal every snapshot into an empty ledger and compare it with the kept one.

    The manifest beside the ledger only shows that the files agree with each other. This shows
    that every row and revision follows from the raw payloads.
    """
    ledger = root / "data" / "ledger"
    snapshots = sorted((root / "data" / "snapshots").glob("*/manifest.json"))
    with tempfile.TemporaryDirectory() as scratch:
        for manifest in snapshots:
            seal_snapshot(manifest.parent, Path(scratch), quiet=True)
        names = json.loads((ledger / "manifest.json").read_text())["files"]
        rebuilt = json.loads((Path(scratch) / "manifest.json").read_text())["files"]
    differ = sorted(name for name in names.keys() | rebuilt.keys() if names.get(name) != rebuilt.get(name))
    if differ:
        raise ValueError("the snapshots do not replay to the ledger: " + ", ".join(differ))
    return len(snapshots)


def seal_snapshot(
    snapshot_dir: Path, ledger_dir: Path, *, as_of: datetime | None = None, quiet: bool = False
) -> None:
    manifest = json.loads((snapshot_dir / "manifest.json").read_text())
    sid = manifest["snapshot_id"]
    sealed_at = manifest["pulled_at"]
    # The open-session drop is judged at the pull, not at a later reseal.
    moment = as_of or _pulled_at(sealed_at)
    bars_in = []
    intraday_in = []
    returns_in = []
    dividends_in = []
    yields_in = []
    fear_in = []
    components_in = []
    unknown_headers: list[str] = []
    for entry in manifest["files"]:
        payload = (snapshot_dir / entry["path"]).read_bytes()
        digest = sha256_bytes(payload)
        if digest != entry["sha256"]:
            raise ValueError(f"snapshot file hash mismatch: {entry['path']}")
        path = entry["path"]
        if path.startswith("raw/yahoo/"):
            rows = parse_yahoo_chart(payload, as_of=moment)
            if not rows:
                raise ValueError(f"no completed bars in {path}")
            bars_in.extend(rows)
            # Both adjusted closes of a return come from this one payload.
            returns_in.extend(payload_returns(rows))
            dividends_in.extend(parse_yahoo_dividends(payload, as_of=moment))
        elif path.startswith("raw/yahoo_"):
            rows = parse_yahoo_intraday(payload, as_of=moment)
            if not rows:
                raise ValueError(f"no completed intraday bars in {path}")
            intraday_in.extend(rows)
        elif path.startswith("raw/treasury/"):
            # A new year's file can be blank or a bare header until its first business day ends.
            points, skipped = parse_treasury_csv(payload) if payload.strip() else ([], [])
            unknown_headers.extend(skipped)
            yields_in.extend(points)
        elif path.startswith("raw/cnn/"):
            fear, components = parse_fear_greed(payload, as_of=moment)
            if not fear:
                raise ValueError(f"no fear-and-greed rows in {path}")
            if moment >= FEAR_SETTLED_FROM:
                fear, components = settled(fear), settled(components)
            fear_in.extend(fear)
            components_in.extend(components)
    if not yields_in and any(entry["path"].startswith("raw/treasury/") for entry in manifest["files"]):
        raise ValueError("no yields in the treasury files")
    if unknown_headers:
        names = ", ".join(sorted(set(unknown_headers)))
        raise ValueError(f"treasury column is not in the yield map: {names}")

    ledger_dir.mkdir(parents=True, exist_ok=True)
    bars, bar_revs = seal_bars(read_table(ledger_dir / "bars.csv", SealedBar), bars_in, sid, sealed_at)
    intraday, intraday_revs = seal_intraday(
        read_table(ledger_dir / "intraday.csv", SealedIntradayBar), intraday_in, sid, sealed_at
    )
    sealed_returns = read_table(ledger_dir / "returns.csv", SealedReturn)
    rets, ret_revs = seal_returns(sealed_returns, match_spans(returns_in, sealed_returns), sid, sealed_at)
    dividends, dividend_revs = seal_dividends(
        read_table(ledger_dir / "dividends.csv", SealedDividend), dividends_in, sid, sealed_at
    )
    yld, yld_revs = seal_yields(read_table(ledger_dir / "yields.csv", SealedYield), yields_in, sid, sealed_at)
    fear_rows, fear_revs = seal_fear(read_table(ledger_dir / "fear.csv", SealedFear), fear_in, sid, sealed_at)
    components, component_revs = seal_components(
        read_table(ledger_dir / "fear_components.csv", SealedComponent),
        components_in,
        sid,
        sealed_at,
    )
    revisions = read_revisions(ledger_dir / "revisions.csv")
    # A revision records a vendor value the first time a pull shows it. A later
    # pull (or a replay of the same one) that shows the same value again adds
    # nothing. A new vendor value for the same key is a new revision.
    logged = {_revision_value(row) for row in revisions}
    for revision in (
        bar_revs + ret_revs + dividend_revs + intraday_revs + yld_revs + fear_revs + component_revs
    ):
        if _revision_value(revision) not in logged:
            logged.add(_revision_value(revision))
            revisions.append(revision)
    hashes = {
        "bars.csv": write_table(ledger_dir / "bars.csv", bars, SealedBar),
        "returns.csv": write_table(ledger_dir / "returns.csv", rets, SealedReturn),
        "dividends.csv": write_table(ledger_dir / "dividends.csv", dividends, SealedDividend),
        "intraday.csv": write_table(ledger_dir / "intraday.csv", intraday, SealedIntradayBar),
        "yields.csv": write_table(ledger_dir / "yields.csv", yld, SealedYield),
        "fear.csv": write_table(ledger_dir / "fear.csv", fear_rows, SealedFear),
        "fear_components.csv": write_table(ledger_dir / "fear_components.csv", components, SealedComponent),
        "revisions.csv": write_revisions(ledger_dir / "revisions.csv", revisions),
    }
    write_manifest(ledger_dir / "manifest.json", hashes, snapshot_id=sid, sealed_at=sealed_at)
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
    yields = read_table(ledger / "yields.csv", SealedYield)
    fear = read_table(ledger / "fear.csv", SealedFear)
    revisions = read_revisions(ledger / "revisions.csv")
    manifest = json.loads((ledger / "manifest.json").read_text())
    result = measure(bars, yields, fear, constituents, benchmarks, study)
    results = root / "results"
    results.mkdir(parents=True, exist_ok=True)
    _write_index(results / "index_daily.csv", result.headline)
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
        snapshots=sorted(path.name for path in (root / "data" / "snapshots").iterdir() if path.is_dir()),
        n_revisions=len(revisions),
        revisions_by_field=by_field,
        counts={
            "bars": len(sealed_bars),
            "returns": sum(1 for _ in open(ledger / "returns.csv")) - 1,
            "dividends": sum(1 for _ in open(ledger / "dividends.csv")) - 1,
            "intraday": len(intraday),
            "yields": len(yields),
            "fear": len(fear),
            "components": sum(1 for _ in open(ledger / "fear_components.csv")) - 1,
        },
    )
    write_site(root / "docs" / "data" / "site.json", site)
    if (root / "docs" / "index.html").exists():
        stamp_title(root / "docs" / "index.html", study.title)
        stamp_headline(root / "docs" / "index.html", site)
    publish(root)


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
