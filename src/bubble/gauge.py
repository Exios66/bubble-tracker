"""The bubble gauge: explosive-growth tests and stretch, for the index, each name and a few benchmarks.

Every series is tested from the index base (or its own first close, if later), on the
same chained levels the rest of the report uses. See `bubble.explosive` for the test.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

from bubble.config import Name, Study
from bubble.explosive import CriticalValues, Episode, Test, critical_values, run_test, stretch
from bubble.measure import Measurement

INDEX = "INDEX"


@dataclass
class Gauge:
    index_name: str
    window: int
    min_sessions: int
    reps: int
    seed: int
    stretch_sessions: int
    last: date
    tests: list[Test]
    # (ticker, name, kind) in report order, including series too short to test.
    names: list[tuple[str, str, str]]
    # Aligned to the index's sessions.
    sessions: list[date]
    index_stretch: list[float | None]
    breadth: list[float | None]
    stretch_now: dict[str, float | None]

    def test(self, ticker: str) -> Test | None:
        return next((test for test in self.tests if test.ticker == ticker), None)

    @property
    def episodes(self) -> list[Episode]:
        return sorted((e for t in self.tests for e in t.episodes), key=lambda e: (e.start, e.ticker))


def build_gauge(
    study: Study,
    result: Measurement,
    levels: dict[str, list[tuple[date, float]]],
    constituents: list[Name],
    benchmarks: list[Name],
    cache: Path,
) -> Gauge:
    """`levels` are the chained levels of every sealed symbol."""
    start = result.anchor
    series: dict[str, list[tuple[date, float]]] = {
        INDEX: [(point.session, point.level) for point in result.headline]
    }
    names: list[tuple[str, str, str]] = [(INDEX, result.index_name, "index")]
    for row in constituents:
        series[row.ticker] = [(s, v) for s, v in levels.get(row.ticker, []) if s >= start]
        names.append((row.ticker, row.name, "constituent"))
    by_ticker = {row.ticker: row for row in benchmarks}
    for ticker in study.explosive_benchmarks:
        if ticker in by_ticker:
            series[ticker] = [(s, v) for s, v in levels.get(ticker, []) if s >= start]
            names.append((ticker, by_ticker[ticker].name, "benchmark"))

    table: CriticalValues = critical_values(
        cache,
        needed=max(len(points) for points in series.values()),
        window=study.explosive_window,
        reps=study.explosive_reps,
        seed=study.explosive_seed,
    )
    tests = [
        test
        for ticker, _, _ in names
        if (test := run_test(ticker, series[ticker], table, min_sessions=study.explosive_min_sessions))
    ]

    sessions = [point.session for point in result.headline]
    n = study.stretch_sessions
    index_stretch = stretch([point.level for point in result.headline], n)
    # Breadth: of the names the index held on a session, the share above their own trailing mean.
    # A name's trailing mean uses its whole sealed history, so it is defined from its n-th close.
    above: dict[str, dict[date, bool]] = {}
    stretch_now: dict[str, float | None] = {INDEX: index_stretch[-1] if index_stretch else None}
    for ticker, _, _ in names[1:]:
        points = levels.get(ticker, [])
        values = stretch([level for _, level in points], n)
        above[ticker] = {s: v > 0 for (s, _), v in zip(points, values, strict=True) if v is not None}
        stretch_now[ticker] = values[-1] if values else None
    breadth: list[float | None] = []
    held = {row.ticker for row in constituents}
    for point in result.headline:
        weights = dict(point.weights)
        known = [
            above[t][point.session]
            for t, w in weights.items()
            if w > 0 and t in held and point.session in above.get(t, {})
        ]
        breadth.append(sum(known) / len(known) if known else None)

    return Gauge(
        index_name=result.index_name,
        window=table.window,
        min_sessions=study.explosive_min_sessions,
        reps=table.reps,
        seed=table.seed,
        stretch_sessions=n,
        last=result.last_session,
        tests=tests,
        names=names,
        sessions=sessions,
        index_stretch=index_stretch,
        breadth=breadth,
        stretch_now=stretch_now,
    )


def render_gauge(gauge: Gauge) -> str:
    label = {ticker: (gauge.index_name if ticker == INDEX else ticker) for ticker, _, _ in gauge.names}
    lines = [
        "# Explosive growth",
        "",
        (
            f"Through {gauge.last.isoformat()}. Each series is tested for explosive growth with the "
            "backward sup ADF test of Phillips, Shi and Yu (2015) on its log level, from the index base "
            f"or its own first close. The shortest window is {gauge.window} sessions. Critical values "
            f"come from {gauge.reps:,} simulated random walks (seed {gauge.seed}). An episode is at least "
            f"{gauge.min_sessions} consecutive sessions above the 95% critical value."
        ),
        "",
        (
            "A flagged session means the series was moving away from where it started faster than a "
            "random walk would, at that confidence, over some window ending that day. The test flags an "
            "accelerating fall as well as an accelerating rise, so each episode is labelled by the "
            "direction of the move over it: a rising episode is the bubble-like one. It does not say "
            "why, or what comes next. With this many series tested at 95%, some episodes are expected "
            "by chance."
        ),
        "",
        "## Every series",
        "",
        (
            "| Series | Tested from | Sessions | GSADF | 95% critical value | Sessions flagged "
            "| Rising episodes | Falling episodes | Now |"
        ),
        "|---|---|---:|---:|---:|---:|---:|---:|---|",
    ]
    for ticker, _, _ in gauge.names:
        test = gauge.test(ticker)
        if test is None:
            lines.append(f"| {label[ticker]} | too short to test | | | | | | | |")
            continue
        lines.append(
            f"| {label[ticker]} | {test.first.isoformat()} | {len(test.sessions)} | {_num(test.gsadf)} | "
            f"{_num(test.gsadf_cv)} | {test.flagged_sessions} | {_count(test, 'rising')} | "
            f"{_count(test, 'falling')} | {test.now or ''} |"
        )
    lines.extend(["", "## Episodes", ""])
    episodes = gauge.episodes
    if not episodes:
        lines.append("No series has an episode.")
    else:
        lines.extend(
            [
                "Return is from the close before the first flagged session to the close of the last one.",
                "",
                "| Series | Direction | First session | Last session | Sessions | Return | Peak statistic |",
                "|---|---|---|---|---:|---:|---|",
            ]
        )
        for e in episodes:
            last = "ongoing" if e.ongoing else e.end.isoformat()
            lines.append(
                f"| {label[e.ticker]} | {e.direction} | {e.start.isoformat()} | {last} | "
                f"{e.sessions} | {_pct(e.ret)} | "
                f"{e.peak_stat:.2f} on {e.peak_session.isoformat()} |"
            )
    lines.extend(
        [
            "",
            "## Stretch",
            "",
            (
                f"Stretch is the last level over the mean of the last {gauge.stretch_sessions} levels, "
                "minus one. Breadth is the share of the names the index held that were above their own "
                "trailing mean."
            ),
            "",
            "| Series | Stretch |",
            "|---|---:|",
        ]
    )
    for ticker, _, _ in gauge.names:
        lines.append(f"| {label[ticker]} | {_pct(gauge.stretch_now.get(ticker))} |")
    present = [(s, b) for s, b in zip(gauge.sessions, gauge.breadth, strict=True) if b is not None]
    if present:
        now = present[-1]
        low = min(present, key=lambda item: item[1])
        high = max(present, key=lambda item: item[1])
        lines.extend(
            [
                "",
                (
                    f"Breadth on {now[0].isoformat()} was {_pct(now[1], signed=False)}. Its low was "
                    f"{_pct(low[1], signed=False)} on {low[0].isoformat()} and its high "
                    f"{_pct(high[1], signed=False)} on {high[0].isoformat()}."
                ),
            ]
        )
    lines.append("")
    return "\n".join(lines)


def daily_rows(gauge: Gauge) -> list[list[str]]:
    return [
        [
            test.ticker,
            session.isoformat(),
            "" if stat is None else f"{stat:.6f}",
            "" if cv is None else f"{cv:.4f}",
        ]
        for test in gauge.tests
        for session, stat, cv in zip(test.sessions, test.stat, test.cv, strict=True)
    ]


def episode_rows(gauge: Gauge) -> list[list[str]]:
    return [
        [
            e.ticker,
            e.start.isoformat(),
            e.end.isoformat(),
            str(e.sessions),
            "true" if e.ongoing else "false",
            e.direction,
            e.peak_session.isoformat(),
            f"{e.peak_stat:.6f}",
            "" if e.ret is None else f"{e.ret:.8f}",
        ]
        for e in gauge.episodes
    ]


def _count(test: Test, direction: str) -> int:
    return sum(1 for e in test.episodes if e.direction == direction)


def _num(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}"


def _pct(value: float | None, *, signed: bool = True) -> str:
    if value is None:
        return "—"
    return f"{value * 100:+.1f}%" if signed else f"{value * 100:.0f}%"
