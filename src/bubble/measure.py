"""Build the index, the benchmark comparisons, and the tables the report prints."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from bubble.config import Name, Study
from bubble.index import IndexPoint, equal_weight_index, first_weighted_session
from bubble.members import spans
from bubble.stats import (
    annualized_vol,
    correlation,
    fear_buckets,
    max_drawdown,
    ols_beta,
    period_returns,
    trailing_return,
)
from bubble.types import SealedBar, SealedFear, SealedYield


@dataclass
class Measurement:
    index_name: str
    anchor: date
    last_session: date
    headline: list[IndexPoint]
    sleeves: dict[str, list[IndexPoint]]
    benchmark_levels: dict[str, list[tuple[date, float]]]
    constituents: list[dict]
    trailing: list[dict]
    monthly: list[tuple[date, float]]
    weekly: list[tuple[date, float]]
    quarterly: list[tuple[date, float]]
    fear_buckets: list[dict]
    yield_changes: list[dict]
    corr_10y: float | None
    corr_10y_n: int
    beta_spy: float | None
    beta_spy_n: int
    total_returns: dict[str, float | None]


def measure(
    bars: list[SealedBar],
    yields: list[SealedYield],
    fear: list[SealedFear],
    constituents: list[Name],
    benchmarks: list[Name],
    study: Study,
) -> Measurement:
    members = [row.ticker for row in constituents]
    headline = equal_weight_index(
        bars, members, start=study.index_start, base_level=study.base_level, spans=spans(constituents)
    )
    if len(headline) < 2:
        raise ValueError("index has fewer than two sessions; nothing to measure")
    anchor = headline[0].session
    last = headline[-1].session
    corr, corr_n = _yield_corr(headline, yields)
    beta, beta_n = _beta(headline, bars, "SPY")
    sleeves: dict[str, list[IndexPoint]] = {}
    for sleeve in _sleeve_order(constituents):
        tickers = [row.ticker for row in constituents if row.group == sleeve]
        sleeves[sleeve] = equal_weight_index(
            bars, tickers, start=study.index_start, base_level=study.base_level, spans=spans(constituents)
        )
    levels = {
        row.ticker: rebase(bars, row.ticker, anchor) for row in benchmarks
    }
    return Measurement(
        index_name=study.index_name,
        anchor=anchor,
        last_session=last,
        headline=headline,
        sleeves=sleeves,
        benchmark_levels=levels,
        constituents=_constituents(bars, constituents, headline, anchor),
        trailing=_trailing(headline, levels, study),
        monthly=period_returns(headline, "month"),
        weekly=period_returns(headline, "week"),
        quarterly=period_returns(headline, "quarter"),
        fear_buckets=fear_buckets(
            headline,
            [(row.session, row.rating.casefold()) for row in fear],
            study.fear_forward_sessions,
        ),
        yield_changes=_yield_changes(yields, study, anchor, last),
        corr_10y=corr,
        corr_10y_n=corr_n,
        beta_spy=beta,
        beta_spy_n=beta_n,
        total_returns=_totals(headline, levels, study.index_name),
    )


def rebase(bars: list[SealedBar], symbol: str, anchor: date) -> list[tuple[date, float]]:
    series = sorted(
        (bar.session, bar.adj_close)
        for bar in bars
        if bar.symbol == symbol and bar.session >= anchor and bar.adj_close > 0
    )
    if not series:
        return []
    base = series[0][1]
    return [(session, 100.0 * price / base) for session, price in series]


def _sleeve_order(constituents: list[Name]) -> list[str]:
    order: list[str] = []
    for row in constituents:
        if row.group not in order:
            order.append(row.group)
    return order


def _constituents(bars, constituents: list[Name], headline: list[IndexPoint], anchor: date) -> list[dict]:
    rows = []
    for name in constituents:
        series = sorted(
            (bar.session, bar.adj_close)
            for bar in bars
            if bar.symbol == name.ticker and bar.adj_close > 0
        )
        if not series:
            rows.append(
                {
                    "symbol": name.ticker,
                    "name": name.name,
                    "sleeve": name.group,
                    "first_close": None,
                    "last_close": None,
                    "in_index_from": None,
                    "in_index_until": None,
                    "return_sealed": None,
                    "return_since_anchor": None,
                }
            )
            continue
        first_session, first_px = series[0]
        last_session, last_px = series[-1]
        after = [(session, price) for session, price in series if session >= anchor]
        since = (last_px / after[0][1] - 1.0) if after else None
        rows.append(
            {
                "symbol": name.ticker,
                "name": name.name,
                "sleeve": name.group,
                "first_close": first_session,
                "last_close": last_session,
                "in_index_from": first_weighted_session(headline, name.ticker),
                # Set once the name has left, not when a last day is only announced.
                "in_index_until": name.left if name.left and name.left < headline[-1].session else None,
                "return_sealed": last_px / first_px - 1.0,
                "return_since_anchor": since,
            }
        )
    return rows


def _trailing(
    headline: list[IndexPoint],
    levels: dict[str, list[tuple[date, float]]],
    study: Study,
) -> list[dict]:
    series = {study.index_name: [point.level for point in headline]}
    for symbol, points in levels.items():
        series[symbol] = [level for _, level in points]
    wanted = [study.index_name, *study.equity_benchmarks, *study.sector_benchmarks, *study.bond_etfs]
    rows = []
    for symbol in wanted:
        values = series.get(symbol) or []
        row: dict = {"symbol": symbol}
        row["since_anchor"] = trailing_return(values, len(values) - 1) if len(values) > 1 else None
        for horizon in study.trailing_sessions:
            row[f"s{horizon}"] = trailing_return(values, horizon)
        rows.append(row)
    return rows


def _yield_changes(yields: list[SealedYield], study: Study, anchor: date, last: date) -> list[dict]:
    rows = []
    for series in study.highlight_yields:
        points = sorted(
            (row.session, row.value)
            for row in yields
            if row.series == series and anchor <= row.session <= last
        )
        if not points:
            empty = ["start_session", "end_session", "start", "end", "change_bp"]
            rows.append({"series": series, **dict.fromkeys(empty)})
            continue
        start_session, start_value = points[0]
        end_session, end_value = points[-1]
        rows.append(
            {
                "series": series,
                "start_session": start_session,
                "end_session": end_session,
                "start": start_value,
                "end": end_value,
                "change_bp": (end_value - start_value) * 100.0,
            }
        )
    return rows


def _yield_corr(headline: list[IndexPoint], yields: list[SealedYield]) -> tuple[float | None, int]:
    by_day = {(row.series, row.session): row.value for row in yields}
    left: list[float] = []
    right: list[float] = []
    for index, point in enumerate(headline):
        if point.ret is None or index == 0:
            continue
        previous = headline[index - 1].session
        y0 = by_day.get(("DGS10", previous))
        y1 = by_day.get(("DGS10", point.session))
        if y0 is None or y1 is None:
            continue
        left.append(point.ret)
        right.append(y1 - y0)
    return correlation(left, right), len(left)


def _beta(headline: list[IndexPoint], bars: list[SealedBar], symbol: str) -> tuple[float | None, int]:
    price = {
        (bar.symbol, bar.session): bar.adj_close
        for bar in bars
        if bar.symbol == symbol and bar.adj_close > 0
    }
    y: list[float] = []
    x: list[float] = []
    for index, point in enumerate(headline):
        if point.ret is None or index == 0:
            continue
        previous = headline[index - 1].session
        before = price.get((symbol, previous))
        after = price.get((symbol, point.session))
        if before is None or after is None:
            continue
        y.append(point.ret)
        x.append(after / before - 1.0)
    return ols_beta(y, x), len(y)


def _totals(
    headline: list[IndexPoint],
    levels: dict[str, list[tuple[date, float]]],
    index_name: str,
) -> dict[str, float | None]:
    out: dict[str, float | None] = {
        index_name: headline[-1].level / headline[0].level - 1.0,
    }
    for symbol, series in levels.items():
        if len(series) < 2 or series[0][1] <= 0:
            out[symbol] = None
            continue
        out[symbol] = series[-1][1] / series[0][1] - 1.0
    return out


def sleeve_total(points: list[IndexPoint]) -> float | None:
    if len(points) < 2 or points[0].level <= 0:
        return None
    return points[-1].level / points[0].level - 1.0


def series_drawdown(points: list[IndexPoint]) -> float | None:
    return max_drawdown([point.level for point in points])


def series_vol(points: list[IndexPoint]) -> float | None:
    return annualized_vol([point.ret for point in points if point.ret is not None])
