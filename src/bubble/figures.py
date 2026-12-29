"""Charts for the sealed record. One question per figure."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, LogLocator, NullLocator  # noqa: E402

from bubble.measure import Measurement
from bubble.stats import drawdown_series

# The colours of the site's ledger paper (docs/assets/site.css).
PAPER, RULING, INK, GRAPHITE = "#f6f8f3", "#c5d3c0", "#1c2433", "#5b6470"
BLUE, RED, GREEN, OCHRE, VIOLET = "#23439a", "#b42318", "#0f6e56", "#a15c07", "#6d28d9"

SLEEVE_COLOR = {"circle": BLUE, "capacity": GREEN, "fabrication": OCHRE, "named": VIOLET}
# One colour per benchmark, the same in every chart.
BENCHMARK_COLOR = {"SPY": INK, "QQQ": GREEN, "SMH": OCHRE, "IWM": GRAPHITE, "AGG": VIOLET, "TLT": RED}

plt.rcParams.update(
    {
        "figure.facecolor": PAPER,
        "axes.facecolor": PAPER,
        "axes.edgecolor": RULING,
        "axes.labelcolor": GRAPHITE,
        "axes.titlecolor": INK,
        "axes.titlelocation": "left",
        "axes.titlepad": 12,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.axisbelow": True,
        "grid.color": RULING,
        "grid.linewidth": 0.6,
        "xtick.color": GRAPHITE,
        "ytick.color": GRAPHITE,
        "text.color": INK,
        "legend.frameon": False,
    }
)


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


def _log_levels(ax) -> None:
    """Equal heights are equal percentage moves. The ticks read 100, 200, 500 and not powers of ten."""
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5)))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:,.0f}"))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.grid(axis="y")


def _index_vs_market(measurement: Measurement, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    sessions, levels = _dates_levels(measurement.headline)
    ax.plot(sessions, levels, color=BLUE, linewidth=2.0, label=measurement.index_name)
    for symbol in ("SMH", "QQQ", "SPY", "IWM"):
        series = measurement.benchmark_levels.get(symbol) or []
        if not series:
            continue
        ax.plot(
            [session for session, _ in series],
            [level for _, level in series],
            color=BENCHMARK_COLOR[symbol],
            linewidth=1.2,
            label=symbol,
        )
    _log_levels(ax)
    ax.set_title(f"{measurement.index_name} against SMH, QQQ, SPY and IWM, rebased to 100")
    ax.set_ylabel("Level (log scale)")
    ax.legend()
    ax.axhline(100, color=GRAPHITE, linewidth=0.8)
    return _save(fig, path)


def _index_vs_bonds(measurement: Measurement, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    sessions, levels = _dates_levels(measurement.headline)
    ax.plot(sessions, levels, color=BLUE, linewidth=1.6, label=measurement.index_name)
    for symbol in ("AGG", "TLT"):
        series = measurement.benchmark_levels.get(symbol) or []
        if series:
            ax.plot(
                [session for session, _ in series],
                [level for _, level in series],
                color=BENCHMARK_COLOR[symbol],
                linewidth=1.2,
                label=symbol,
            )
    ax.set_title(f"{measurement.index_name} against the aggregate bond ETF and long Treasuries")
    ax.set_ylabel("Level, rebased to 100")
    ax.legend()
    ax.axhline(100, color=GRAPHITE, linewidth=0.8)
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
            color=INK,
            linewidth=1.3,
        )
    ax.set_title("10-year Treasury par yield, percent")
    ax.set_ylabel("Percent")
    return _save(fig, path)


def write_fear_figure(measurement: Measurement, fear: list[tuple], path: Path) -> Path:
    """`fear` is (session, score)."""
    fig, ax = plt.subplots(figsize=(10, 5))
    sessions, levels = _dates_levels(measurement.headline)
    ax.plot(sessions, levels, color=BLUE, linewidth=1.4, label=measurement.index_name)
    ax.set_ylabel("Index level")
    twin = ax.twinx()
    twin.spines["right"].set_visible(True)
    window = [
        (session, score)
        for session, score in fear
        if measurement.anchor <= session <= measurement.last_session
    ]
    if window:
        twin.plot(
            [session for session, _ in window],
            [score for _, score in window],
            color=RED,
            linewidth=1.0,
            alpha=0.85,
            label="Fear & Greed",
        )
    twin.set_ylabel("Fear & Greed score")
    twin.set_ylim(0, 100)
    ax.set_title(f"{measurement.index_name} and the CNN Fear & Greed score")
    handles, labels = ax.get_legend_handles_labels()
    handles2, labels2 = twin.get_legend_handles_labels()
    ax.legend(handles + handles2, labels + labels2, loc="upper left")
    return _save(fig, path)


def _drawdown(measurement: Measurement, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 4.5))
    series = drawdown_series([(point.session, point.level) for point in measurement.headline])
    ax.fill_between(
        [session for session, _ in series],
        [value for _, value in series],
        0,
        color=BLUE,
        alpha=0.3,
    )
    ax.set_title(f"Drawdown of the {measurement.index_name} from its running peak")
    ax.set_ylabel("Drawdown")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:.0%}"))
    return _save(fig, path)


def _sleeves(measurement: Measurement, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for sleeve, points in measurement.sleeves.items():
        if len(points) < 2:
            continue
        ax.plot(
            [point.session for point in points],
            [point.level for point in points],
            color=SLEEVE_COLOR.get(sleeve, GRAPHITE),
            linewidth=1.4,
            label=sleeve,
        )
    ax.set_title("Equal-weight sleeves, each rebased to 100")
    ax.set_ylabel("Level")
    ax.legend()
    ax.axhline(100, color=GRAPHITE, linewidth=0.8)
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
    colors = {measurement.index_name: BLUE, **BENCHMARK_COLOR}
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
    ax.axhline(0, color=GRAPHITE, linewidth=0.8)
    ax.set_xticks(range(len(years)), [str(year) for year in years])
    ax.set_ylabel("Return")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:.0%}"))
    start = measurement.anchor.isoformat()
    ax.set_title(f"Calendar-year returns. {start} starts the first year, not 1 January")
    ax.legend()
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
            color=[SLEEVE_COLOR.get(row["sleeve"], GRAPHITE) for row in rows],
        )
    ax.axvline(0, color=GRAPHITE, linewidth=0.8)
    ax.legend(_sleeve_handles(), list(SLEEVE_COLOR), loc="lower right")
    ax.set_title("Return of each company from the index's first day, or from its own first close if later")
    ax.set_xlabel("Return")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:.0%}"))
    return _save(fig, path)


def _sleeve_handles() -> list:
    return [plt.Rectangle((0, 0), 1, 1, color=color) for color in SLEEVE_COLOR.values()]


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
    styles = {"INDEX": (BLUE, 2.0, recent.index_name)}
    styles |= {ticker: (BENCHMARK_COLOR[ticker], 1.2, ticker) for ticker in ("SMH", "QQQ", "SPY", "AGG")}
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
    ax.axhline(100, color=GRAPHITE, linewidth=0.8)
    ax.set_title(f"The last {recent.months} months: {recent.base} to {recent.last}, rebased to 100")
    ax.set_ylabel("Level")
    ax.legend()
    fig.autofmt_xdate()
    return _save(fig, path)


def _recent_constituents(recent, path: Path) -> Path:
    rows = sorted((row for row in recent.series if row.kind == "constituent"), key=lambda row: row.ret)
    fig, ax = plt.subplots(figsize=(10, 7))
    if rows:
        ax.barh(
            [row.ticker for row in rows],
            [row.ret for row in rows],
            color=[SLEEVE_COLOR.get(row.group, GRAPHITE) for row in rows],
        )
    for row in recent.series:
        if row.ticker in ("INDEX", "SPY"):
            label = recent.index_name if row.ticker == "INDEX" else "SPY"
            style = "-" if row.ticker == "INDEX" else "--"
            ax.axvline(
                row.ret, color=INK, linewidth=1.0, linestyle=style, label=f"{label} {row.ret:+.1%}"
            )
    ax.axvline(0, color=GRAPHITE, linewidth=0.8)
    handles = _sleeve_handles()
    lines, labels = ax.get_legend_handles_labels()
    ax.legend(lines + handles, labels + list(SLEEVE_COLOR), loc="lower right")
    ax.set_title(f"Return of each name from {recent.base} (or its first close) to {recent.last}")
    ax.set_xlabel("Return")
    ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _pos: f"{value:.0%}"))
    return _save(fig, path)


def write_explosive_figure(gauge, path: Path) -> Path:
    """The index on a log scale with its explosive episodes shaded, over its BSADF and critical value."""
    test = gauge.test("INDEX")
    fig, (top, bottom) = plt.subplots(2, 1, figsize=(10, 7), sharex=True, height_ratios=[3, 2])
    if test is not None:
        top.plot(test.sessions, test.levels, color=BLUE, linewidth=1.4, label=gauge.index_name)
        _log_levels(top)
        for episode in test.episodes:
            for ax in (top, bottom):
                ax.axvspan(episode.start, episode.end, color=BLUE, alpha=0.12, linewidth=0)
        bottom.plot(test.sessions, test.stat, color=INK, linewidth=1.0, label="BSADF")
        bottom.plot(test.sessions, test.cv, color=RED, linewidth=1.0, label="95% critical value")
    top.set_title(f"{gauge.index_name}: explosive episodes shaded")
    top.set_ylabel("Level (log scale)")
    bottom.set_ylabel("Statistic")
    bottom.legend(loc="upper right")
    fig.autofmt_xdate()
    return _save(fig, path)
