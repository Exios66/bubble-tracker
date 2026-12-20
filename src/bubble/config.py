"""Study and universe files. The toml is the list; the code does not keep a second one."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path


@dataclass(frozen=True)
class Name:
    ticker: str
    name: str
    group: str
    reason: str


@dataclass(frozen=True)
class Study:
    history_start: date
    index_start: date
    index_name: str
    weighting: str
    rebalance: str
    base_level: float
    timezone: str
    close: str
    yahoo: str
    treasury: str
    fear_greed: str
    highlight_yields: tuple[str, ...]
    equity_benchmarks: tuple[str, ...]
    sector_benchmarks: tuple[str, ...]
    bond_etfs: tuple[str, ...]
    trailing_sessions: tuple[int, ...]
    fear_forward_sessions: int


def load_universe(path: Path) -> tuple[list[Name], list[Name]]:
    body = tomllib.loads(path.read_text())
    constituents = [_name(row, "sleeve") for row in body.get("constituent", [])]
    benchmarks = [_name(row, "group") for row in body.get("benchmark", [])]
    _reject_duplicates(constituents, benchmarks)
    return constituents, benchmarks


def load_study(path: Path) -> Study:
    body = tomllib.loads(path.read_text())
    window = body["window"]
    index = body["index"]
    session = body["session"]
    vendors = body["vendors"]
    report = body["report"]
    study = Study(
        history_start=date.fromisoformat(window["history_start"]),
        index_start=date.fromisoformat(window["index_start"]),
        index_name=index["name"],
        weighting=index["weighting"],
        rebalance=index["rebalance"],
        base_level=float(index["base_level"]),
        timezone=session["timezone"],
        close=session["close"],
        yahoo=vendors["yahoo"],
        treasury=vendors["treasury"],
        fear_greed=vendors["fear_greed"],
        highlight_yields=tuple(report["highlight_yields"]),
        equity_benchmarks=tuple(report["equity_benchmarks"]),
        sector_benchmarks=tuple(report["sector_benchmarks"]),
        bond_etfs=tuple(report["bond_etfs"]),
        trailing_sessions=tuple(int(value) for value in report["trailing_sessions"]),
        fear_forward_sessions=int(report["fear_forward_sessions"]),
    )
    if study.weighting != "equal":
        raise ValueError("this ledger builds an equal-weight index; other weights are not implemented")
    if study.rebalance != "month_end":
        raise ValueError("this ledger rebalances at month end")
    return study


def _name(row: dict, group_key: str) -> Name:
    return Name(
        ticker=row["ticker"],
        name=row["name"],
        group=row[group_key],
        reason=row["reason"],
    )


def _reject_duplicates(constituents: list[Name], benchmarks: list[Name]) -> None:
    seen: set[str] = set()
    for row in constituents + benchmarks:
        if row.ticker in seen:
            raise ValueError(f"duplicate ticker {row.ticker}")
        seen.add(row.ticker)
    overlap = {row.ticker for row in constituents} & {row.ticker for row in benchmarks}
    if overlap:
        raise ValueError("benchmark is also a constituent: " + ", ".join(sorted(overlap)))
