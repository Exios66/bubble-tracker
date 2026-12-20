from datetime import date

import pytest

from bubble.index import equal_weight_index
from bubble.types import Bar


def bar(symbol: str, session: date, adj: float, close: float | None = None) -> Bar:
    px = adj if close is None else close
    return Bar(symbol, session, px, px, px, px, adj, 1)


def test_new_listing_does_not_enter_before_the_next_month():
    # C doubles on Feb 3 and must not move the index. Feb 3 is the sample's
    # month end, so the rebalance applies only to a later session.
    bars = [
        bar("A", date(2026, 1, 29), 100),
        bar("B", date(2026, 1, 29), 100),
        bar("A", date(2026, 1, 30), 100),
        bar("B", date(2026, 1, 30), 100),
        bar("A", date(2026, 2, 2), 100),
        bar("B", date(2026, 2, 2), 100),
        bar("C", date(2026, 2, 2), 40),
        bar("A", date(2026, 2, 3), 100),
        bar("B", date(2026, 2, 3), 100),
        bar("C", date(2026, 2, 3), 80),
    ]
    points = equal_weight_index(bars, ["A", "B", "C"])
    assert [point.level for point in points] == [100, 100, 100, 100]
    feb3 = points[-1]
    assert feb3.n_names == 2
    assert dict(feb3.weights).keys() == {"A", "B"}


def test_name_present_at_month_end_enters_on_the_next_session():
    bars = [
        bar("A", date(2026, 1, 29), 100),
        bar("B", date(2026, 1, 29), 100),
        bar("A", date(2026, 1, 30), 100),
        bar("B", date(2026, 1, 30), 100),
        bar("C", date(2026, 1, 30), 50),
        bar("A", date(2026, 2, 2), 110),
        bar("B", date(2026, 2, 2), 100),
        bar("C", date(2026, 2, 2), 55),
    ]
    points = equal_weight_index(bars, ["A", "B", "C"])
    assert points[0].ret is None
    assert points[1].level == 100
    assert points[2].level == pytest.approx(100 * (1 + 0.2 / 3))
    assert points[2].ret == pytest.approx(0.2 / 3)
    assert dict(points[2].weights) == {"A": 1 / 3, "B": 1 / 3, "C": 1 / 3}


def test_missing_bar_is_dropped_and_the_rest_are_renormalized():
    bars = [
        bar("A", date(2026, 1, 29), 100),
        bar("B", date(2026, 1, 29), 100),
        bar("A", date(2026, 1, 30), 110),
    ]
    points = equal_weight_index(bars, ["A", "B"])
    assert points[1].ret == pytest.approx(0.10)
    assert points[1].level == pytest.approx(110)
    assert points[1].n_names == 1
    assert points[1].hhi == 1


def test_index_uses_adjusted_close():
    bars = [
        bar("A", date(2026, 1, 29), adj=10, close=50),
        bar("A", date(2026, 1, 30), adj=12, close=50),
    ]
    points = equal_weight_index(bars, ["A"])
    assert points[1].ret == pytest.approx(0.20)
    assert points[1].level == pytest.approx(120)


def test_offsetting_moves_leave_the_level_unchanged_until_a_later_day():
    bars = [
        bar("A", date(2026, 1, 29), 100),
        bar("B", date(2026, 1, 29), 100),
        bar("A", date(2026, 1, 30), 110),
        bar("B", date(2026, 1, 30), 90),
        bar("A", date(2026, 2, 2), 110),
        bar("B", date(2026, 2, 2), 90),
        bar("A", date(2026, 2, 27), 121),
        bar("B", date(2026, 2, 27), 90),
    ]
    points = equal_weight_index(bars, ["A", "B"])
    assert [point.level for point in points] == pytest.approx([100, 100, 100, 105])
    assert points[1].ret == pytest.approx(0)
    assert points[3].ret == pytest.approx(0.05)
