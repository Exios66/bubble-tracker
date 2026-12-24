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
    # Constituents only. The index may hold the name from the first month end on or after
    # `joined` (None: from the base) through the close of `left` (None: still held).
    joined: date | None = None
    left: date | None = None
    # Earlier tickers of the same company, oldest first.
    formerly: tuple[str, ...] = ()


@dataclass(frozen=True)
class Study:
    history_start: date
    index_start: date
    index_name: str
    weighting: str
    rebalance: str
    base_level: float
    yahoo: str
    treasury: str
    fear_greed: str
    highlight_yields: tuple[str, ...]
    equity_benchmarks: tuple[str, ...]
    sector_benchmarks: tuple[str, ...]
    bond_etfs: tuple[str, ...]
    trailing_sessions: tuple[int, ...]
    fear_forward_sessions: int
    refresh_overlap_days: int = 14
    yahoo_intraday: str = ""
    intraday_interval: str = "15m"
    intraday_window_days: int = 58
    intraday_overlap_days: int = 5
    recent_months: int = 2
    # "TICKER YYYY-MM-DD" for a very large daily move checked by hand and found real.
    confirmed_moves: tuple[str, ...] = ()
    # The report's and the site's title. Defaults to the index name.
    title: str = ""
    explosive_window: int = 63
    explosive_min_sessions: int = 7
    explosive_reps: int = 10000
    explosive_wild_reps: int = 2000
    explosive_seed: int = 20221130
    explosive_benchmarks: tuple[str, ...] = ("SPY", "QQQ", "SMH")
    stretch_sessions: int = 200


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
    vendors = body["vendors"]
    report = body["report"]
    intraday = body.get("intraday", {})
    explosive = body.get("explosive", {})
    study = Study(
        history_start=date.fromisoformat(window["history_start"]),
        index_start=date.fromisoformat(window["index_start"]),
        index_name=index["name"],
        title=index.get("title", index["name"]),
        weighting=index["weighting"],
        rebalance=index["rebalance"],
        base_level=float(index["base_level"]),
        yahoo=vendors["yahoo"],
        treasury=vendors["treasury"],
        fear_greed=vendors["fear_greed"],
        highlight_yields=tuple(report["highlight_yields"]),
        equity_benchmarks=tuple(report["equity_benchmarks"]),
        sector_benchmarks=tuple(report["sector_benchmarks"]),
        bond_etfs=tuple(report["bond_etfs"]),
        trailing_sessions=tuple(int(value) for value in report["trailing_sessions"]),
        fear_forward_sessions=int(report["fear_forward_sessions"]),
        refresh_overlap_days=int(window.get("refresh_overlap_days", 14)),
        yahoo_intraday=vendors.get("yahoo_intraday", ""),
        intraday_interval=intraday.get("interval", "15m"),
        intraday_window_days=int(intraday.get("window_days", 58)),
        intraday_overlap_days=int(intraday.get("overlap_days", 5)),
        recent_months=int(report.get("recent_months", 2)),
        confirmed_moves=tuple(body.get("pull", {}).get("confirmed_moves", ())),
        explosive_window=int(explosive.get("window_sessions", 63)),
        explosive_min_sessions=int(explosive.get("min_episode_sessions", 7)),
        explosive_reps=int(explosive.get("reps", 10000)),
        explosive_wild_reps=int(explosive.get("wild_reps", 2000)),
        explosive_seed=int(explosive.get("seed", 20221130)),
        explosive_benchmarks=tuple(explosive.get("benchmarks", ["SPY", "QQQ", "SMH"])),
        stretch_sessions=int(explosive.get("stretch_sessions", 200)),
    )
    if study.intraday_window_days >= 60:
        raise ValueError("the vendor serves intraday bars for under 60 days; window_days must be below 60")
    if study.weighting != "equal":
        raise ValueError("this ledger builds an equal-weight index; other weights are not implemented")
    if study.rebalance != "month_end":
        raise ValueError("this ledger rebalances at month end")
    return study


def _name(row: dict, group_key: str) -> Name:
    ticker = row["ticker"]
    dated = {"from", "until", "formerly"}
    if group_key == "group" and dated & set(row):
        raise ValueError(f"{ticker} is a benchmark, which has no from, until or formerly")
    unknown = sorted(set(row) - {"ticker", "name", group_key, "reason"} - dated)
    if unknown:
        raise ValueError(f"{ticker} has an unknown setting {', '.join(unknown)}")
    if not isinstance(row.get("formerly", []), list):
        raise ValueError(f'{ticker}: formerly is a list, such as formerly = ["OLD"]')
    joined, left = _day(row, "from"), _day(row, "until")
    if joined and left and left < joined:
        raise ValueError(f"{ticker} leaves before it joins")
    if left and left.weekday() > 4:
        raise ValueError(f"{ticker}: until {left} is a weekend; give the last day it traded")
    return Name(
        ticker=ticker,
        name=row["name"],
        group=row[group_key],
        reason=row["reason"],
        joined=joined,
        left=left,
        formerly=tuple(row.get("formerly", [])),
    )


def _day(row: dict, key: str) -> date | None:
    return date.fromisoformat(str(row[key])) if key in row else None


def _reject_duplicates(constituents: list[Name], benchmarks: list[Name]) -> None:
    seen: set[str] = set()
    for row in constituents + benchmarks:
        if row.ticker in seen:
            raise ValueError(f"duplicate ticker {row.ticker}")
        seen.add(row.ticker)
    for old in (old for row in constituents for old in row.formerly):
        if old in seen:
            raise ValueError(f"{old} is listed, or named twice under formerly; an old ticker goes there only")
        seen.add(old)
    overlap = {row.ticker for row in constituents} & {row.ticker for row in benchmarks}
    if overlap:
        raise ValueError("benchmark is also a constituent: " + ", ".join(sorted(overlap)))
