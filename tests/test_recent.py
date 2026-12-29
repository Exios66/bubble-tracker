import math
from dataclasses import replace
from datetime import date, timedelta

import pytest

from bubble.recent import build_recent, render_recent, window_base
from bubble.types import Bar, IntradayBar


def test_window_base_is_the_last_session_on_or_before_the_same_day_two_months_back():
    sessions = [date(2026, 10, 15), date(2026, 10, 16), date(2026, 10, 19), date(2026, 12, 18)]
    assert window_base(sessions, 2) == date(2026, 10, 16)
    # A day the earlier month does not have is clamped to that month's last day.
    assert window_base([date(2026, 2, 27), date(2026, 4, 30)], 2) == date(2026, 2, 27)
    # A ledger shorter than the window starts at its first session.
    assert window_base([date(2026, 12, 1), date(2026, 12, 18)], 2) == date(2026, 12, 1)


def _days(start: date, levels: list[float]) -> list[tuple[date, float]]:
    return [(start + timedelta(days=i), level) for i, level in enumerate(levels)]


def test_recent_measures_each_series_from_the_window_base_or_its_first_close():
    start = date(2026, 10, 1)
    index = _days(start, [100, 110, 99, 121])
    series = {
        "SPY": _days(start, [50, 51, 52, 53]),
        # Lists inside the window: measured from its own first close.
        "NEW": _days(start + timedelta(days=2), [20, 30]),
        # Before the window only: left out.
        "OLD": [(date(2026, 1, 2), 5.0)],
    }
    names = [
        ("SPY", "SPDR S&P 500", "benchmark", "us_equity"),
        ("NEW", "New listing", "constituent", "circle"),
        ("OLD", "Old", "constituent", "circle"),
    ]
    recent = build_recent(index, series, names, [], [], months=2, index_name="Test Index")
    by = {row.ticker: row for row in recent.series}
    assert recent.base == start
    assert recent.last == date(2026, 10, 4)
    assert recent.sessions == 3
    assert by["INDEX"].ret == pytest.approx(0.21)
    assert by["INDEX"].max_drawdown == pytest.approx(99 / 110 - 1)
    assert by["INDEX"].best == (date(2026, 10, 4), pytest.approx(121 / 99 - 1))
    assert by["INDEX"].worst == (date(2026, 10, 3), pytest.approx(99 / 110 - 1))
    assert by["SPY"].ret == pytest.approx(0.06)
    assert by["NEW"].start == date(2026, 10, 3)
    assert by["NEW"].ret == pytest.approx(0.5)
    assert "OLD" not in by


def test_the_first_week_runs_from_the_week_before_it_when_the_window_opens_midweek():
    # The base is Wed 28 Oct. The week to Fri 30 Oct is measured from Fri 23 Oct.
    points = [
        (date(2026, 10, 23), 100.0),
        (date(2026, 10, 28), 120.0),
        (date(2026, 10, 30), 110.0),
        (date(2026, 11, 6), 121.0),
        (date(2026, 12, 28), 121.0),
    ]
    recent = build_recent(points, {"SPY": points}, [], [], [], months=2, index_name="Test Index")
    assert recent.base == date(2026, 10, 28)
    assert [week_end for week_end, _ in recent.weekly] == [
        date(2026, 10, 30),
        date(2026, 11, 6),
        date(2026, 12, 28),
    ]
    assert recent.weekly[0][1] == {"INDEX": pytest.approx(0.10), "SPY": pytest.approx(0.10)}
    assert recent.weekly[1][1]["INDEX"] == pytest.approx(0.10)


def _bar(session: date, minute: int, close: float) -> IntradayBar:
    hh, mm = divmod(9 * 60 + 30 + minute, 60)
    return IntradayBar(
        "SPY", session, f"{hh:02d}:{mm:02d}", f"{session}T00:00:{minute:02d}Z", close, close, close, close, 1
    )


def test_intraday_realized_volatility_uses_bars_inside_each_session_only():
    day1, day2 = date(2026, 10, 2), date(2026, 10, 3)
    bars = [_bar(day1, 0, 100.0), _bar(day1, 15, 101.0), _bar(day2, 0, 200.0), _bar(day2, 15, 202.0)]
    # The base session is where the window starts from, not a session in it.
    bars += [_bar(date(2026, 10, 1), 0, 100.0), _bar(date(2026, 10, 1), 15, 150.0)]
    recent = build_recent(
        _days(date(2026, 10, 1), [100, 101, 102]),
        {"SPY": _days(date(2026, 10, 1), [1, 1, 1])},
        [("SPY", "SPDR S&P 500", "benchmark", "us_equity")],
        bars,
        [],
        months=2,
        index_name="Test Index",
    )
    row = recent.intraday[0]
    assert row["ticker"] == "SPY"
    assert row["sessions"] == 2
    assert row["bars"] == 4
    # Each session moves about 1%. The jump from 101 to 200 overnight is not intraday.
    # The first bars open where they close, so they add nothing here.
    per_session = (math.log(1.01) ** 2 + math.log(1.01) ** 2) / 2
    assert row["realized_vol"] == pytest.approx(math.sqrt(per_session * 252))
    text = render_recent(recent)
    assert "SPY" in text and "Intraday" in text


def test_the_first_bar_counts_from_its_open():
    day = date(2026, 10, 2)
    bars = [replace(_bar(day, 0, 102.0), open=100.0), _bar(day, 15, 102.0)]
    recent = build_recent(
        _days(date(2026, 10, 1), [100, 101]),
        {"SPY": _days(date(2026, 10, 1), [1, 1])},
        [("SPY", "SPDR S&P 500", "benchmark", "us_equity")],
        bars,
        [],
        months=2,
        index_name="Test Index",
    )
    assert recent.intraday[0]["realized_vol"] == pytest.approx(abs(math.log(1.02)) * math.sqrt(252))


def test_the_range_comes_from_the_daily_bar_and_not_from_a_stray_print():
    day = date(2026, 10, 2)
    bars = [_bar(day, 0, 100.0), replace(_bar(day, 15, 100.0), low=60.0)]
    recent = build_recent(
        _days(date(2026, 10, 1), [100, 101]),
        {"SPY": _days(date(2026, 10, 1), [1, 1])},
        [("SPY", "SPDR S&P 500", "benchmark", "us_equity")],
        bars,
        [Bar("SPY", day, 100.0, 101.0, 99.0, 100.0, 100.0, 1)],
        months=2,
        index_name="Test Index",
    )
    assert recent.intraday[0]["mean_range"] == pytest.approx(0.02)
