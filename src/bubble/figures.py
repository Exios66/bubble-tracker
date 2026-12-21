"""Charts for the sealed record. One question per figure."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from bubble.measure import Measurement
from bubble.stats import drawdown_series

SLEEVE_COLOR = {
    "circle": "#1f4e79",
    "capacity": "#0f6e56",
    "fabrication": "#a15c07",
    "named": "#6d28d9",
}


def write_figures(measurement: Measurement, directory: Path) -> list[Path]:
    directory.mkdir(parents=True, exist_ok=True)
    paths = [
        _index_vs_market(measurement, directory / "index_vs_market.png"),
        _index_vs_bonds(measurement, directory / "index_vs_bonds.png"),
        _drawdown(measurement, directory / "drawdown.png"),
        _sleeves(measurement, directory / "sleeves.png"),
        _constituents(measurement, directory / "constituent_returns.png"),
        _calendar_years(measurement, directory / "calendar_years.png"),
    ]
    return paths


def _dates_levels(points):
    return [point.session for point in points], [point.level for point in points]


def _save(fig, path: Path) -> Path:
    fig.tight_layout()
    fig.savefig(path, dpi=120)
    plt.close(fig)
    return path


def _index_vs_market(measurement: Measurement, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    sessions, levels = _dates_levels(measurement.headline)
    ax.plot(sessions, levels, color="#111111", linewidth=1.8, label=measurement.index_name)
    colors = {"SPY": "#4c78a8", "QQQ": "#f58518", "IWM": "#54a24b"}
    for symbol, color in colors.items():
        series = measurement.benchmark_levels.get(symbol) or []
        if not series:
            continue
        ax.plot(
            [session for session, _ in series],
            [level for _, level in series],
            color=color,
            linewidth=1.2,
            label=symbol,
        )
    ax.set_title(f"{measurement.index_name} against SPY, QQQ, and IWM, rebased to 100")
    ax.set_ylabel("Level")
    ax.legend(frameon=False)
    ax.axhline(100, color="#bbbbbb", linewidth=0.8)
    return _save(fig, path)


def _index_vs_bonds(measurement: Measurement, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    sessions, levels = _dates_levels(measurement.headline)
    ax.plot(sessions, levels, color="#111111", linewidth=1.6, label=measurement.index_name)
    for symbol, color in (("AGG", "#4c78a8"), ("TLT", "#e45756")):
        series = measurement.benchmark_levels.get(symbol) or []
        if series:
            ax.plot(
                [session for session, _ in series],
                [level for _, level in series],
                color=color,
                linewidth=1.2,
                label=symbol,
            )
    ax.set_title(f"{measurement.index_name} against the aggregate bond ETF and long Treasuries")
    ax.set_ylabel("Level, rebased to 100")
    ax.legend(frameon=False)
    ax.axhline(100, color="#bbbbbb", linewidth=0.8)
    return _save(fig, path)


def write_yield_figure(measurement: Measurement, yields: list[tuple], path: Path) -> Path:
    """10-year yield over the index window. `yields` is (session, percent)."""
    fig, ax = plt.subplots(figsize=(10, 4.5))
    window = [
        (session, value)
        for session, value in yields
        if measurement.anchor <= session <= measurement.last_session
    ]
    if window:
        ax.plot(
            [session for session, _ in window],
            [value for _, value in window],
            color="#4c78a8",
            linewidth=1.3,
        )
    ax.set_title("10-year Treasury par yield, percent")
    ax.set_ylabel("Percent")
    return _save(fig, path)


def write_fear_figure(measurement: Measurement, fear: list[tuple], path: Path) -> Path:
    """`fear` is (session, score)."""
    fig, ax = plt.subplots(figsize=(10, 5))
    sessions, levels = _dates_levels(measurement.headline)
    ax.plot(sessions, levels, color="#111111", linewidth=1.4, label=measurement.index_name)
    ax.set_ylabel("Index level")
    twin = ax.twinx()
    window = [
        (session, score)
        for session, score in fear
        if measurement.anchor <= session <= measurement.last_session
    ]
    if window:
        twin.plot(
            [session for session, _ in window],
            [score for _, score in window],
            color="#e45756",
            linewidth=1.0,
            alpha=0.85,
            label="Fear & Greed",
        )
    twin.set_ylabel("Fear & Greed score")
    twin.set_ylim(0, 100)
    ax.set_title(f"{measurement.index_name} and the CNN Fear & Greed score")
    handles, labels = ax.get_legend_handles_labels()
    handles2, labels2 = twin.get_legend_handles_labels()
    ax.legend(handles + handles2, labels + labels2, frameon=False, loc="upper left")
    return _save(fig, path)


def _drawdown(measurement: Measurement, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 4.5))
    series = drawdown_series([(point.session, point.level) for point in measurement.headline])
    ax.fill_between(
        [session for session, _ in series],
        [value for _, value in series],
        0,
        color="#1f4e79",
        alpha=0.35,
    )
    ax.set_title(f"Drawdown of the {measurement.index_name} from its running peak")
    ax.set_ylabel("Drawdown")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda value, _pos: f"{value:.0%}"))
    return _save(fig, path)


def _sleeves(measurement: Measurement, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for sleeve, points in measurement.sleeves.items():
        if len(points) < 2:
            continue
        ax.plot(
            [point.session for point in points],
            [point.level for point in points],
            color=SLEEVE_COLOR.get(sleeve, "#333333"),
            linewidth=1.4,
            label=sleeve,
        )
    ax.set_title("Equal-weight sleeves, each rebased to 100")
    ax.set_ylabel("Level")
    ax.legend(frameon=False)
    ax.axhline(100, color="#bbbbbb", linewidth=0.8)
    return _save(fig, path)


def _calendar_years(measurement: Measurement, path: Path) -> Path:
    """Calendar-year returns. The first year starts on the index base, not on 1 January."""
    series = {
        measurement.index_name: [(point.session, point.level) for point in measurement.headline],
        "SPY": measurement.benchmark_levels.get("SPY") or [],
        "SMH": measurement.benchmark_levels.get("SMH") or [],
    }
    years = sorted({session.year for session, _level in series[measurement.index_name]})
    fig, ax = plt.subplots(figsize=(10, 5))
    width = 0.25
    colors = {measurement.index_name: "#111111", "SPY": "#4c78a8", "SMH": "#f58518"}
    offsets = {measurement.index_name: -width, "SPY": 0.0, "SMH": width}
    for label, points in series.items():
        returns = _year_returns(points)
        ax.bar(
            [years.index(year) + offsets[label] for year in years if year in returns],
            [returns[year] for year in years if year in returns],
            width=width,
            color=colors[label],
            label=label,
        )
    ax.axhline(0, color="#333333", linewidth=0.8)
    ax.set_xticks(range(len(years)), [str(year) for year in years])
    ax.set_ylabel("Return")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda value, _pos: f"{value:.0%}"))
    start = measurement.anchor.isoformat()
    ax.set_title(f"Calendar-year returns. {start} starts the first year, not 1 January")
    ax.legend(frameon=False)
    return _save(fig, path)


def _year_returns(points: list[tuple]) -> dict[int, float]:
    if not points:
        return {}
    ends: dict[int, float] = {}
    for session, level in points:
        ends[session.year] = level
    first_year = points[0][0].year
    out = {first_year: ends[first_year] / points[0][1] - 1.0}
    for year in sorted(ends):
        if year == first_year or year - 1 not in ends or ends[year - 1] <= 0:
            continue
        out[year] = ends[year] / ends[year - 1] - 1.0
    return out


def _constituents(measurement: Measurement, path: Path) -> Path:
    rows = [
        row
        for row in measurement.constituents
        if row["return_since_anchor"] is not None
    ]
    rows.sort(key=lambda row: row["return_since_anchor"])
    fig, ax = plt.subplots(figsize=(10, 7))
    if rows:
        ax.barh(
            [row["symbol"] for row in rows],
            [row["return_since_anchor"] for row in rows],
            color=[SLEEVE_COLOR.get(row["sleeve"], "#333333") for row in rows],
        )
    ax.axvline(0, color="#333333", linewidth=0.8)
    ax.set_title("Adjusted-close return from each name's first print on or after the index anchor")
    ax.set_xlabel("Return")
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda value, _pos: f"{value:.0%}"))
    return _save(fig, path)


def write_recent_figures(recent, directory: Path) -> list[Path]:
    """The two charts in results/recent.md. `recent` is a bubble.recent.Recent."""
    directory.mkdir(parents=True, exist_ok=True)
    return [
        _recent_index(recent, directory / "recent_index_vs_market.png"),
        _recent_constituents(recent, directory / "recent_constituents.png"),
    ]


def _recent_index(recent, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    by = {row.ticker: row for row in recent.series}
    styles = {
        "INDEX": ("#111111", 1.8, recent.index_name),
        "SPY": ("#4c78a8", 1.2, "SPY"),
        "QQQ": ("#f58518", 1.2, "QQQ"),
        "SMH": ("#b279a2", 1.2, "SMH"),
        "AGG": ("#72b7b2", 1.0, "AGG"),
    }
    for ticker, (color, width, label) in styles.items():
        row = by.get(ticker)
        if row is None:
            continue
        ax.plot(
            [session for session, _ in row.levels],
            [level for _, level in row.levels],
            color=color,
            linewidth=width,
            label=label,
        )
    ax.axhline(100, color="#bbbbbb", linewidth=0.8)
    ax.set_title(f"The last {recent.months} months: {recent.base} to {recent.last}, rebased to 100")
    ax.set_ylabel("Level")
    ax.legend(frameon=False)
    fig.autofmt_xdate()
    return _save(fig, path)


def _recent_constituents(recent, path: Path) -> Path:
    rows = sorted((row for row in recent.series if row.kind == "constituent"), key=lambda row: row.ret)
    fig, ax = plt.subplots(figsize=(10, 7))
    if rows:
        ax.barh(
            [row.ticker for row in rows],
            [row.ret for row in rows],
            color=[SLEEVE_COLOR.get(row.group, "#333333") for row in rows],
        )
    for row in recent.series:
        if row.ticker in ("INDEX", "SPY"):
            label = recent.index_name if row.ticker == "INDEX" else "SPY"
            style = "-" if row.ticker == "INDEX" else "--"
            ax.axvline(
                row.ret, color="#111111", linewidth=1.0, linestyle=style, label=f"{label} {row.ret:+.1%}"
            )
    ax.axvline(0, color="#333333", linewidth=0.8)
    handles = [plt.Rectangle((0, 0), 1, 1, color=color) for color in SLEEVE_COLOR.values()]
    lines, labels = ax.get_legend_handles_labels()
    ax.legend(lines + handles, labels + list(SLEEVE_COLOR), frameon=False, loc="lower right")
    ax.set_title(f"Return of each name from {recent.base} (or its first close) to {recent.last}")
    ax.set_xlabel("Return")
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda value, _pos: f"{value:.0%}"))
    return _save(fig, path)


def write_explosive_figure(gauge, path: Path) -> Path:
    """The index on a log scale with its explosive episodes shaded, over its BSADF and critical value."""
    test = gauge.test("INDEX")
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 7), sharex=True, height_ratios=[3, 2])
    if test is not None:
        top.plot(test.sessions, test.levels, color="#111111", linewidth=1.4, label=gauge.index_name)
        top.set_yscale("log")
        for episode in test.episodes:
            for ax in (top, bottom):
                ax.axvspan(episode.start, episode.end, color="#d62728", alpha=0.15, linewidth=0)
        bottom.plot(test.sessions, test.stat, color="#1f4e79", linewidth=1.0, label="BSADF")
        bottom.plot(test.sessions, test.cv, color="#d62728", linewidth=1.0, label="95% critical value")
    top.set_title(f"{gauge.index_name}: explosive episodes shaded")
    top.set_ylabel("Level (log scale)")
    bottom.set_ylabel("Statistic")
    bottom.legend(frameon=False, loc="upper left")
    fig.autofmt_xdate()
    return _save(fig, path)


def write_valuation_figure(value, path: Path) -> Path:
    """Price to sales of the group, over the buyers' trailing capital spending."""
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    top.plot([p.session for p in value.group], [p.ps for p in value.group], color="#1f4e79", linewidth=1.4)
    top.set_title(f"{value.index_name}: price to trailing sales")
    top.set_ylabel("Times sales")
    bottom.step(
        [session for session, _ in value.buyer_capex],
        [total / 1e9 for _, total in value.buyer_capex],
        where="post",
        color="#111111",
        linewidth=1.4,
    )
    bottom.set_title(f"Capital spending of {', '.join(value.buyers)}, trailing twelve months")
    bottom.set_ylabel("$ billion")
    fig.autofmt_xdate()
    return _save(fig, path)
