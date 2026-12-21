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
    # Ordinary shares behind one listed share or ADS. A share count from a filing is
    # divided by this before it is multiplied by the listed price.
    shares_per_listing: float = 1.0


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
    refresh_overlap_days: int = 14
    yahoo_intraday: str = ""
    intraday_interval: str = "15m"
    intraday_window_days: int = 58
    intraday_overlap_days: int = 5
    recent_months: int = 2
    # The report's and the site's title. Defaults to the index name.
    title: str = ""
    explosive_window: int = 63
    explosive_min_sessions: int = 7
    explosive_reps: int = 2000
    explosive_seed: int = 20221130
    explosive_benchmarks: tuple[str, ...] = ("SPY", "QQQ", "SMH")
    stretch_sessions: int = 200
    sec_tickers: str = ""
    sec_concept: str = ""
    sec_refresh_days: int = 7
    sec_pause: float = 0.15
    facts_from: date = date(2020, 1, 1)
    # Metric name to XBRL concepts ("taxonomy:tag"), in order of preference.
    metrics: tuple[tuple[str, tuple[str, ...]], ...] = ()
    # A trailing-twelve-month figure, or a share count, whose period ended longer ago
    # than this is dropped instead of being carried forward.
    flow_max_age_days: int = 200
    shares_max_age_days: int = 500
    capex_buyers: tuple[str, ...] = ()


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
    intraday = body.get("intraday", {})
    explosive = body.get("explosive", {})
    fundamentals = body.get("fundamentals", {})
    study = Study(
        history_start=date.fromisoformat(window["history_start"]),
        index_start=date.fromisoformat(window["index_start"]),
        index_name=index["name"],
        title=index.get("title", index["name"]),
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
        refresh_overlap_days=int(window.get("refresh_overlap_days", 14)),
        yahoo_intraday=vendors.get("yahoo_intraday", ""),
        intraday_interval=intraday.get("interval", "15m"),
        intraday_window_days=int(intraday.get("window_days", 58)),
        intraday_overlap_days=int(intraday.get("overlap_days", 5)),
        recent_months=int(report.get("recent_months", 2)),
        explosive_window=int(explosive.get("window_sessions", 63)),
        explosive_min_sessions=int(explosive.get("min_episode_sessions", 7)),
        explosive_reps=int(explosive.get("reps", 2000)),
        explosive_seed=int(explosive.get("seed", 20221130)),
        explosive_benchmarks=tuple(explosive.get("benchmarks", ["SPY", "QQQ", "SMH"])),
        stretch_sessions=int(explosive.get("stretch_sessions", 200)),
        sec_tickers=fundamentals.get("tickers", ""),
        sec_concept=fundamentals.get("concept", ""),
        sec_refresh_days=int(fundamentals.get("refresh_days", 7)),
        sec_pause=float(fundamentals.get("pause_seconds", 0.15)),
        facts_from=date.fromisoformat(fundamentals.get("facts_from", "2020-01-01")),
        metrics=tuple(
            (metric, tuple(tags)) for metric, tags in fundamentals.get("metrics", {}).items()
        ),
        flow_max_age_days=int(fundamentals.get("flow_max_age_days", 200)),
        shares_max_age_days=int(fundamentals.get("shares_max_age_days", 500)),
        capex_buyers=tuple(fundamentals.get("capex_buyers", [])),
    )
    for _, tags in study.metrics:
        for tag in tags:
            if tag.count(":") != 1:
                raise ValueError(f"a concept is taxonomy:tag, not {tag!r}")
    if study.intraday_window_days >= 60:
        raise ValueError("the vendor serves intraday bars for under 60 days; window_days must be below 60")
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
        shares_per_listing=float(row.get("shares_per_listing", 1.0)),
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
