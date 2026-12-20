"""Snapshot, seal, measure, and check the hashes. Analysis reads the ledger only."""

from __future__ import annotations

import csv
import json
import shutil
import sys
import time
import urllib.parse
from datetime import UTC, date, datetime
from pathlib import Path

from bubble.config import load_study, load_universe
from bubble.figures import write_fear_figure, write_figures, write_yield_figure
from bubble.ledger import (
    read_revisions,
    read_table,
    seal_bars,
    seal_components,
    seal_fear,
    seal_returns,
    seal_yields,
    sha256_bytes,
    verify_ledger,
    write_manifest,
    write_revisions,
    write_table,
)
from bubble.measure import measure
from bubble.parse import parse_fear_greed, parse_treasury_csv, parse_yahoo_chart
from bubble.report import render_summary
from bubble.returns import chain_levels, payload_returns
from bubble.snapshot import (
    CNN_HEADERS,
    TREASURY_HEADERS,
    YAHOO_HEADERS,
    fetch_bytes,
    snapshot_id,
    write_snapshot,
)
from bubble.sql import publish
from bubble.types import SealedBar, SealedComponent, SealedFear, SealedReturn, SealedYield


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
    period1 = _epoch(study.history_start)
    period2 = int(pulled_at.timestamp()) + 86400
    files: list[tuple[str, str, bytes]] = []
    symbols = [row.ticker for row in constituents + benchmarks]
    for index, symbol in enumerate(symbols):
        url = study.yahoo.format(
            symbol=urllib.parse.quote(symbol, safe=""),
            period1=period1,
            period2=period2,
        )
        print(f"yahoo {symbol} ({index + 1}/{len(symbols)})")
        payload = fetch_bytes(url, headers=YAHOO_HEADERS)
        files.append((f"raw/yahoo/{symbol}.json", url, payload))
        if index != len(symbols) - 1:
            pause(0.5)
    year = study.history_start.year
    while year <= pulled_at.year:
        url = study.treasury.format(year=year)
        print(f"treasury {year}")
        payload = fetch_bytes(url, headers=TREASURY_HEADERS)
        files.append((f"raw/treasury/{year}.csv", url, payload))
        year += 1
    fear_url = study.fear_greed.format(start=study.history_start.isoformat())
    print("fear and greed")
    files.append((
        "raw/cnn/fear_greed.json",
        fear_url,
        fetch_bytes(fear_url, headers=CNN_HEADERS),
    ))
    write_snapshot(
        staging,
        files,
        {
            "snapshot_id": sid,
            "pulled_at": pulled_at.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "history_start": study.history_start.isoformat(),
            "index_start": study.index_start.isoformat(),
        },
    )
    staging.rename(dest)
    print(f"wrote {dest}")
    return dest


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
    returns_in = []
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
        elif path.startswith("raw/treasury/"):
            points, skipped = parse_treasury_csv(payload)
            if not points:
                raise ValueError(f"no yields in {path}")
            unknown_headers.extend(skipped)
            yields_in.extend(points)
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
    rets, ret_revs = seal_returns(
        read_table(ledger_dir / "returns.csv", SealedReturn), returns_in, sid, sealed_at
    )
    yld, yld_revs = seal_yields(
        read_table(ledger_dir / "yields.csv", SealedYield), yields_in, sid, sealed_at
    )
    fear_rows, fear_revs = seal_fear(
        read_table(ledger_dir / "fear.csv", SealedFear), fear_in, sid, sealed_at
    )
    components, component_revs = seal_components(
        read_table(ledger_dir / "fear_components.csv", SealedComponent),
        components_in,
        sid,
        sealed_at,
    )
    revisions = read_revisions(ledger_dir / "revisions.csv")
    # A replayed snapshot reproduces its revisions exactly (observed_at is the
    # pull time), so one already logged is not appended again.
    logged = set(revisions)
    for revision in bar_revs + ret_revs + yld_revs + fear_revs + component_revs:
        if revision not in logged:
            logged.add(revision)
            revisions.append(revision)
    hashes = {
        "bars.csv": write_table(ledger_dir / "bars.csv", bars, SealedBar),
        "returns.csv": write_table(ledger_dir / "returns.csv", rets, SealedReturn),
        "yields.csv": write_table(ledger_dir / "yields.csv", yld, SealedYield),
        "fear.csv": write_table(ledger_dir / "fear.csv", fear_rows, SealedFear),
        "fear_components.csv": write_table(
            ledger_dir / "fear_components.csv", components, SealedComponent
        ),
        "revisions.csv": write_revisions(ledger_dir / "revisions.csv", revisions),
    }
    write_manifest(ledger_dir / "manifest.json", hashes, snapshot_id=sid, sealed_at=sealed_at)
    print(
        f"sealed {sid}: {len(bars)} bars, {len(rets)} returns, {len(yld)} yields, "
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
    ten_year = sorted(
        (row.session, row.value) for row in yields if row.series == "DGS10"
    )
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
    )
    (results / "summary.md").write_text(text)
    print(f"wrote {results / 'summary.md'}")
    publish(root)


def _pulled_at(value: str) -> datetime:
    moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError("pulled_at must include a timezone")
    return moment


def _epoch(day: date) -> int:
    return int(datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp())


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

