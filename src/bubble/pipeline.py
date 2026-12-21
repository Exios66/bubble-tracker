"""Snapshot, seal, measure, and check the hashes. Analysis reads the ledger only."""

from __future__ import annotations

import csv
import json
import os
import shutil
import sys
import time
import urllib.error
import urllib.parse
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from bubble.config import load_study, load_universe
from bubble.edgar import (
    concept_path,
    parse_concept,
    parse_splits,
    parse_tickers,
    sec_contact,
    sec_headers,
    split_concept_path,
)
from bubble.figures import (
    write_explosive_figure,
    write_fear_figure,
    write_figures,
    write_recent_figures,
    write_valuation_figure,
    write_yield_figure,
)
from bubble.gauge import build_gauge, daily_rows, episode_rows, render_gauge
from bubble.ledger import (
    read_revisions,
    read_table,
    seal_bars,
    seal_components,
    seal_facts,
    seal_fear,
    seal_intraday,
    seal_returns,
    seal_splits,
    seal_yields,
    sha256_bytes,
    verify_ledger,
    write_manifest,
    write_revisions,
    write_table,
)
from bubble.measure import measure
from bubble.parse import parse_fear_greed, parse_treasury_csv, parse_yahoo_chart, parse_yahoo_intraday
from bubble.recent import build_recent, render_recent
from bubble.report import render_summary
from bubble.returns import chain_levels, payload_returns
from bubble.site import build_site, stamp_title, write_site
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
    SealedFact,
    SealedFear,
    SealedIntradayBar,
    SealedReturn,
    SealedSplit,
    SealedYield,
)
from bubble.valuation import build_valuation, group_rows, name_rows, reading_rows, render_valuation

NY = ZoneInfo("America/New_York")


def main(argv: list[str] | None = None) -> None:
    args = list(sys.argv[1:] if argv is None else argv)
    command = args[0] if args else "all"
    root = Path.cwd()
    if command == "snapshot":
        pull_snapshot(root)
    elif command == "sec":
        # SEC only, now, whatever the refresh interval. Then seal it.
        directory = pull_snapshot(root, prices=False, sec="always")
        seal_snapshot(directory, root / "data" / "ledger")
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


def pull_snapshot(
    root: Path,
    *,
    now: datetime | None = None,
    pause=time.sleep,
    prices: bool = True,
    sec: str = "due",
    environ=os.environ,
    opener=None,
) -> Path:
    """Pull one snapshot. `sec` is "due" (when the last SEC pull is older than
    refresh_days), "always", or "never". Without a contact SEC is skipped."""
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
    files: list[tuple[str, str, bytes]] = []
    meta: dict = {
        "snapshot_id": sid,
        "pulled_at": pulled_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "history_start": study.history_start.isoformat(),
        "index_start": study.index_start.isoformat(),
    }
    if prices:
        plan = pull_plan(study, root / "data" / "ledger", symbols, pulled_at)
        meta["mode"] = plan.mode
        files.extend(_pull_prices(study, symbols, plan, pulled_at, pause))
    else:
        meta["mode"] = "sec"
    contact = sec_contact(environ)
    due = sec == "always" or (
        sec == "due" and _sec_due(root / "data" / "snapshots", pulled_at, study.sec_refresh_days)
    )
    if due and not study.sec_concept:
        print("SEC skipped: no [fundamentals] in configs/study.toml")
    elif due and contact is None:
        print("SEC skipped: set BUBBLE_SEC_CONTACT to the contact SEC should see")
    elif due:
        sec_files, sec_meta = _pull_sec(study, constituents, contact, pause, opener)
        files.extend(sec_files)
        meta["sec"] = sec_meta
    if not files:
        raise SystemExit("nothing to pull")
    write_snapshot(staging, files, meta)
    staging.rename(dest)
    print(f"wrote {dest}")
    return dest


def _sec_due(snapshots: Path, pulled_at: datetime, refresh_days: int) -> bool:
    last = None
    for manifest in snapshots.glob("*/manifest.json"):
        body = json.loads(manifest.read_text())
        if "sec" in body:
            when = _pulled_at(body["pulled_at"])
            last = when if last is None else max(last, when)
    return last is None or pulled_at - last >= timedelta(days=refresh_days)


def _pull_sec(study, constituents, contact: str, pause, opener) -> tuple[list, dict]:
    """Every configured concept for every constituent SEC lists. A concept a company
    does not report answers 404 and is noted in the manifest, not stored."""
    headers = sec_headers(contact)
    print("sec tickers")
    ciks = parse_tickers(fetch_bytes(study.sec_tickers, headers=headers, opener=opener))
    files: list[tuple[str, str, bytes]] = []
    found: dict[str, int] = {}
    unlisted: list[str] = []
    absent: list[str] = []
    for row in constituents:
        cik = ciks.get(row.ticker)
        if cik is None:
            unlisted.append(row.ticker)
            continue
        found[row.ticker] = cik
        kept = 0
        for _, concepts in study.metrics:
            for concept in concepts:
                taxonomy, tag = concept.split(":")
                url = study.sec_concept.format(cik=cik, taxonomy=taxonomy, tag=tag)
                pause(study.sec_pause)
                try:
                    payload = fetch_bytes(url, headers=headers, opener=opener, pause=pause)
                except urllib.error.HTTPError as exc:
                    if exc.code != 404:
                        raise
                    absent.append(f"{row.ticker} {concept}")
                    continue
                files.append((concept_path(row.ticker, taxonomy, tag), url, payload))
                kept += 1
        print(f"sec {row.ticker} CIK {cik}: {kept} concepts")
    meta = {
        "ciks": found,
        "not_at_sec": unlisted,
        "absent": absent,
        "facts_from": study.facts_from.isoformat(),
    }
    return files, meta


def _pull_prices(study, symbols, plan, pulled_at, pause) -> list[tuple[str, str, bytes]]:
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
        files.append((f"raw/treasury/{year}.csv", url, fetch_bytes(url, headers=TREASURY_HEADERS)))
    fear_url = study.fear_greed.format(start=plan.fear.isoformat())
    print(f"fear and greed from {plan.fear}")
    files.append(
        (
            "raw/cnn/fear_greed.json",
            fear_url,
            fetch_bytes(fear_url, headers=CNN_HEADERS),
        )
    )
    return files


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


def seal_snapshot(snapshot_dir: Path, ledger_dir: Path, *, as_of: datetime | None = None) -> None:
    manifest = json.loads((snapshot_dir / "manifest.json").read_text())
    sid = manifest["snapshot_id"]
    sealed_at = manifest["pulled_at"]
    # The open-session drop is judged at the pull, not at a later reseal.
    moment = as_of or _pulled_at(sealed_at)
    bars_in = []
    intraday_in = []
    returns_in = []
    yields_in = []
    fear_in = []
    components_in = []
    facts_in = []
    splits_in = []
    facts_from = date.fromisoformat(manifest.get("sec", {}).get("facts_from", "2020-01-01"))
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
            splits_in.extend(parse_splits(payload, symbol=Path(path).stem))
        elif path.startswith("raw/yahoo_"):
            rows = parse_yahoo_intraday(payload, as_of=moment)
            if not rows:
                raise ValueError(f"no completed intraday bars in {path}")
            intraday_in.extend(rows)
        elif path.startswith("raw/treasury/"):
            points, skipped = parse_treasury_csv(payload)
            if not points:
                raise ValueError(f"no yields in {path}")
            unknown_headers.extend(skipped)
            yields_in.extend(points)
        elif path.startswith("raw/sec/"):
            ticker, _, _ = split_concept_path(path)
            facts_in.extend(parse_concept(payload, ticker=ticker, facts_from=facts_from))
        elif path.startswith("raw/cnn/"):
            fear, components = parse_fear_greed(payload, as_of=moment)
            if not fear:
                raise ValueError(f"no fear-and-greed rows in {path}")
            fear_in.extend(fear)
            components_in.extend(components)
    if unknown_headers:
        names = ", ".join(sorted(set(unknown_headers)))
        raise ValueError(f"treasury column is not in the yield map: {names}")

    ledger_dir.mkdir(parents=True, exist_ok=True)
    bars, bar_revs = seal_bars(read_table(ledger_dir / "bars.csv", SealedBar), bars_in, sid, sealed_at)
    intraday, intraday_revs = seal_intraday(
        read_table(ledger_dir / "intraday.csv", SealedIntradayBar), intraday_in, sid, sealed_at
    )
    rets, ret_revs = seal_returns(
        read_table(ledger_dir / "returns.csv", SealedReturn), returns_in, sid, sealed_at
    )
    yld, yld_revs = seal_yields(read_table(ledger_dir / "yields.csv", SealedYield), yields_in, sid, sealed_at)
    fear_rows, fear_revs = seal_fear(read_table(ledger_dir / "fear.csv", SealedFear), fear_in, sid, sealed_at)
    components, component_revs = seal_components(
        read_table(ledger_dir / "fear_components.csv", SealedComponent),
        components_in,
        sid,
        sealed_at,
    )
    facts, fact_revs = seal_facts(read_table(ledger_dir / "facts.csv", SealedFact), facts_in, sid, sealed_at)
    splits, split_revs = seal_splits(
        read_table(ledger_dir / "splits.csv", SealedSplit), splits_in, sid, sealed_at
    )
    revisions = read_revisions(ledger_dir / "revisions.csv")
    # A revision records a vendor value the first time a pull shows it. A later
    # pull (or a replay of the same one) that shows the same value again adds
    # nothing. A new vendor value for the same key is a new revision.
    logged = {_revision_value(row) for row in revisions}
    found = (
        bar_revs + ret_revs + intraday_revs + yld_revs + fear_revs + component_revs + fact_revs + split_revs
    )
    for revision in found:
        if _revision_value(revision) not in logged:
            logged.add(_revision_value(revision))
            revisions.append(revision)
    hashes = {
        "bars.csv": write_table(ledger_dir / "bars.csv", bars, SealedBar),
        "returns.csv": write_table(ledger_dir / "returns.csv", rets, SealedReturn),
        "intraday.csv": write_table(ledger_dir / "intraday.csv", intraday, SealedIntradayBar),
        "yields.csv": write_table(ledger_dir / "yields.csv", yld, SealedYield),
        "fear.csv": write_table(ledger_dir / "fear.csv", fear_rows, SealedFear),
        "fear_components.csv": write_table(ledger_dir / "fear_components.csv", components, SealedComponent),
        "facts.csv": write_table(ledger_dir / "facts.csv", facts, SealedFact),
        "splits.csv": write_table(ledger_dir / "splits.csv", splits, SealedSplit),
        "revisions.csv": write_revisions(ledger_dir / "revisions.csv", revisions),
    }
    write_manifest(ledger_dir / "manifest.json", hashes, snapshot_id=sid, sealed_at=sealed_at)
    print(
        f"sealed {sid}: {len(bars)} bars, {len(rets)} returns, {len(intraday)} intraday bars, "
        f"{len(yld)} yields, "
        f"{len(fear_rows)} fear days, {len(facts)} SEC facts, {len(splits)} splits, "
        f"{len(revisions)} revisions"
    )


def analyze(root: Path) -> None:
    study = load_study(root / "configs" / "study.toml")
    constituents, benchmarks = load_universe(root / "configs" / "universe.toml")
    ledger = root / "data" / "ledger"
    verify_ledger(ledger)
    sealed_bars = read_table(ledger / "bars.csv", SealedBar)
    # Measurement reads the level chained from sealed returns, not the raw
    # adjusted-close prints, which may sit on different adjustment bases.
    bars = chain_levels(sealed_bars, read_table(ledger / "returns.csv", SealedReturn))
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
    write_valuation(root, study, result, sealed_bars, bars, constituents)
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
            "intraday": len(intraday),
            "yields": len(yields),
            "fear": len(fear),
        },
    )
    write_site(root / "docs" / "data" / "site.json", site)
    if (root / "docs" / "index.html").exists():
        stamp_title(root / "docs" / "index.html", study.title)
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


def write_valuation(root: Path, study, result, sealed_bars, bars, constituents):
    """results/valuation.md, its three CSVs and figure. Nothing until SEC facts are sealed."""
    ledger = root / "data" / "ledger"
    value = build_valuation(
        study,
        result.headline,
        sealed_bars,
        bars,
        read_table(ledger / "facts.csv", SealedFact),
        read_table(ledger / "splits.csv", SealedSplit),
        constituents,
    )
    if value is None:
        print("valuation skipped: no SEC facts are sealed yet")
        return None
    results = root / "results"
    _write_rows(
        results / "valuation_daily.csv",
        ["ticker", "session", "market_cap", "price_to_sales", "price_to_earnings"],
        name_rows(value),
    )
    _write_rows(
        results / "valuation_readings.csv",
        ["ticker", "metric", "filed", "period_end", "value", "concept"],
        reading_rows(value),
    )
    _write_rows(
        results / "valuation_group.csv",
        ["session", "names", "market_cap", "revenue", "net_income", "buyer_capex", "cap_weighted_level"],
        group_rows(value),
    )
    write_valuation_figure(value, results / "figures" / "valuation.png")
    (results / "valuation.md").write_text(render_valuation(value))
    print(f"wrote {results / 'valuation.md'}")
    return value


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
