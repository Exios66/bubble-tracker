"""The last N months of the sealed record: the index, every benchmark, every name.

The window is calendar months back from the last index session. Its base is the last
index session on or before the same day N months earlier. A series is measured from
that base close, or from its own first close if it lists inside the window. Levels
are the chained levels the rest of the report uses, so a dividend stays in.

Intraday figures come from the sealed 15-minute bars. Those are raw prints, so they
are only compared inside one session: the overnight gap is not an intraday move.
"""

from __future__ import annotations

import calendar
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from bubble.stats import annualized_vol
from bubble.types import Bar, IntradayBar

WEEKLY = ("INDEX", "SPY", "QQQ", "SMH")


@dataclass
class RecentSeries:
    ticker: str
    name: str
    kind: str
    group: str
    start: date
    last: date
    ret: float
    vol: float | None
    max_drawdown: float
    best: tuple[date, float] | None
    worst: tuple[date, float] | None
    levels: list[tuple[date, float]] = field(default_factory=list)
    returns: list[tuple[date, float]] = field(default_factory=list)


@dataclass
class Recent:
    months: int
    index_name: str
    base: date
    last: date
    sessions: int
    series: list[RecentSeries]
    weekly: list[tuple[date, dict[str, float]]]
    intraday: list[dict]


def months_back(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def window_base(sessions: list[date], months: int) -> date:
    ordered = sorted(sessions)
    target = months_back(ordered[-1], months)
    earlier = [session for session in ordered if session <= target]
    return earlier[-1] if earlier else ordered[0]


def build_recent(
    index: list[tuple[date, float]],
    series: dict[str, list[tuple[date, float]]],
    names: list[tuple[str, str, str, str]],
    intraday: list[IntradayBar],
    daily: list[Bar],
    *,
    months: int,
    index_name: str,
) -> Recent:
    """`names` are (ticker, name, kind, group) in report order."""
    base = window_base([session for session, _ in index], months)
    last = max(session for session, _ in index)
    rows: list[RecentSeries] = []
    head = _series("INDEX", index_name, "index", "index", index, base, last)
    if head is not None:
        rows.append(head)
    for ticker, name, kind, group in names:
        row = _series(ticker, name, kind, group, series.get(ticker, []), base, last)
        if row is not None:
            rows.append(row)
    in_window = [point for point in index if base <= point[0] <= last]
    tracked = {ticker: index if ticker == "INDEX" else series.get(ticker, []) for ticker in WEEKLY}
    return Recent(
        months=months,
        index_name=index_name,
        base=base,
        last=last,
        sessions=max(len(in_window) - 1, 0),
        series=rows,
        weekly=_weekly(tracked, base, last),
        intraday=_intraday(intraday, daily, base, last, [ticker for ticker, *_ in names]),
    )


def _series(ticker, name, kind, group, levels, base, last) -> RecentSeries | None:
    window = sorted((session, level) for session, level in levels if base <= session <= last and level > 0)
    if not window:
        return None
    first = window[0][1]
    rebased = [(session, 100.0 * level / first) for session, level in window]
    returns = [
        (after[0], after[1] / before[1] - 1.0) for before, after in zip(window, window[1:], strict=False)
    ]
    peak = 0.0
    worst_dd = 0.0
    for _, level in rebased:
        peak = max(peak, level)
        worst_dd = min(worst_dd, level / peak - 1.0)
    return RecentSeries(
        ticker=ticker,
        name=name,
        kind=kind,
        group=group,
        start=window[0][0],
        last=window[-1][0],
        ret=window[-1][1] / first - 1.0,
        vol=annualized_vol([value for _, value in returns]),
        max_drawdown=worst_dd,
        best=max(returns, key=lambda item: item[1]) if returns else None,
        worst=min(returns, key=lambda item: item[1]) if returns else None,
        levels=rebased,
        returns=returns,
    )


def _weekly(
    levels: dict[str, list[tuple[date, float]]], base: date, last: date
) -> list[tuple[date, dict[str, float]]]:
    """Whole ISO weeks that end after the base close.

    The window can open midweek, so the first week is measured from the close of the week before
    it, as the table says, and not from the base. A series with no earlier week starts at its
    own first close.
    """
    weeks: dict[tuple[int, int], dict[str, tuple[date, float]]] = defaultdict(dict)
    previous: dict[tuple[tuple[int, int], str], float] = {}
    for ticker, points in levels.items():
        close = None
        for session, level in sorted(points):
            if session > last or level <= 0:
                continue
            week = session.isocalendar()[:2]
            if ticker not in weeks[week]:
                previous[week, ticker] = level if close is None else close
            weeks[week][ticker] = (session, level)
            close = level
    out = []
    for week in sorted(weeks):
        week_end = max(session for session, _ in weeks[week].values())
        if week_end > base:
            out.append(
                (week_end, {t: level / previous[week, t] - 1.0 for t, (_, level) in weeks[week].items()})
            )
    return out


def _intraday(
    bars: list[IntradayBar], daily: list[Bar], base: date, last: date, order: list[str]
) -> list[dict]:
    # A 15-minute high or low can be a stray print the vendor left out of the day's own: HYG's
    # last bar of 4 Nov 2026 has a low of 72.50 on a day that never traded below 77.17. The
    # range therefore comes from the daily bar.
    spans = {(bar.symbol, bar.session): (bar.high - bar.low) / bar.open for bar in daily if bar.open > 0}
    sessions: dict[str, dict[date, list[IntradayBar]]] = defaultdict(lambda: defaultdict(list))
    for bar in bars:
        # The base close is the start of the window, so the base session itself is out.
        if base < bar.session <= last:
            sessions[bar.symbol][bar.session].append(bar)
    rows = []
    for ticker in order:
        days = sessions.get(ticker)
        if not days:
            continue
        variances = []
        ranges = []
        count = 0
        for day_bars in days.values():
            day_bars.sort(key=lambda bar: bar.stamp)
            count += len(day_bars)
            closes = [bar.close for bar in day_bars if bar.close > 0]
            opening = day_bars[0].open
            # The first bar's own move, open to close, is part of the session.
            path = [opening, *closes] if opening > 0 else closes
            variances.append(
                sum(math.log(after / before) ** 2 for before, after in zip(path, path[1:], strict=False))
            )
            span = spans.get((ticker, day_bars[0].session))
            if span is not None:
                ranges.append(span)
        rows.append(
            {
                "ticker": ticker,
                "first_session": min(days),
                "sessions": len(days),
                "bars": count,
                "realized_vol": math.sqrt(sum(variances) / len(variances) * 252),
                "mean_range": sum(ranges) / len(ranges) if ranges else None,
            }
        )
    return rows


def render_recent(recent: Recent) -> str:
    head = [row for row in recent.series if row.kind in ("index", "benchmark")]
    names = sorted((row for row in recent.series if row.kind == "constituent"), key=lambda row: -row.ret)
    lines = [
        f"# The last {_months(recent.months)}",
        "",
        (
            f"From the close on {recent.base} to the close on {recent.last}: {recent.sessions} index "
            f"sessions. The base is the last session on or before the same day {_months(recent.months)} "
            "earlier. Each series is measured from that close, or from its own first close if it "
            "listed inside the window. Levels are chained from sealed returns, so dividends are in."
        ),
        "",
        "This describes the sealed sample. It is not a forecast.",
        "",
        "![Index and benchmarks over the window](figures/recent_index_vs_market.png)",
        "",
        "## Index and benchmarks",
        "",
        _table(head, with_names=False),
        "",
        "## Constituents",
        "",
        "Sorted by return over the window.",
        "",
        _table(names, with_names=True),
        "",
        "![Constituent returns over the window](figures/recent_constituents.png)",
        "",
    ]
    if recent.weekly:
        tickers = [ticker for ticker in WEEKLY if any(ticker in values for _, values in recent.weekly)]
        labels = [recent.index_name if ticker == "INDEX" else ticker for ticker in tickers]
        lines.extend(
            [
                "## Weeks",
                "",
                "ISO weeks. A week's return is its last close over the previous week's last close.",
                "",
                "| Week ending | " + " | ".join(labels) + " |",
                "|---|" + "---:|" * len(tickers),
            ]
        )
        for week_end, values in recent.weekly:
            cells = [_pct(values.get(ticker)) for ticker in tickers]
            lines.append(f"| {week_end} | " + " | ".join(cells) + " |")
        lines.append("")
    lines.extend(["## Intraday", ""])
    if recent.intraday:
        first = min(row["first_session"] for row in recent.intraday)
        lines.extend(
            [
                (
                    f"From the sealed 15-minute bars, regular session only, from {first}. The vendor "
                    "keeps these bars for about 60 days, so this ledger seals them as they come and keeps "
                    "them after the vendor drops them. Realized volatility is the root mean of each "
                    "session's sum of squared 15-minute log returns, from the open, times the square root "
                    "of 252. It leaves out the overnight gap. Range is the daily bar's high "
                    "minus its low, over its open."
                ),
                "",
                "| Symbol | Sessions | Bars | Realized volatility | Mean session range |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for row in recent.intraday:
            lines.append(
                f"| {row['ticker']} | {row['sessions']} | {row['bars']} | "
                f"{_level(row['realized_vol'])} | {_level(row['mean_range'], 2)} |"
            )
    else:
        lines.append("No intraday bars are sealed inside this window.")
    lines.append("")
    return "\n".join(lines)


def _table(rows: list[RecentSeries], *, with_names: bool) -> str:
    header = "| Symbol | Name | Sleeve | From |" if with_names else "| Series | From |"
    lines = [
        header + " Return | Max drawdown | Volatility | Best day | Worst day |",
        "|---|" + ("---|---|---|" if with_names else "---|") + "---:|---:|---:|---|---|",
    ]
    for row in rows:
        lead = (
            f"| {row.ticker} | {row.name} | {row.group} | {row.start} |"
            if with_names
            else (f"| {row.name if row.kind == 'index' else row.ticker} | {row.start} |")
        )
        lines.append(
            lead
            + f" {_pct(row.ret)} | {_pct(row.max_drawdown)} | {_level(row.vol)} |"
            + f" {_day(row.best)} | {_day(row.worst)} |"
        )
    return "\n".join(lines)


def _day(value: tuple[date, float] | None) -> str:
    if value is None:
        return "—"
    return f"{_pct(value[1])} ({value[0].strftime('%d %b')})"


def _pct(value, digits: int = 1) -> str:
    if value is None:
        return "—"
    return f"{value * 100:+.{digits}f}%"


def _level(value, digits: int = 1) -> str:
    """A magnitude (volatility, range): no sign."""
    if value is None:
        return "—"
    return f"{value * 100:.{digits}f}%"


def _months(count: int) -> str:
    words = {1: "month", 2: "two months", 3: "three months", 6: "six months"}
    return words.get(count, f"{count} months")
