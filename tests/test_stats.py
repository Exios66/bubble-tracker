from datetime import date, timedelta

import pytest

from bubble.index import IndexPoint
from bubble.stats import (
    annualized_vol,
    correlation,
    fear_buckets,
    forward_compound,
    max_drawdown,
    ols_beta,
    period_returns,
    trailing_return,
)


def _point(session: date, level: float, ret: float | None) -> IndexPoint:
    return IndexPoint(session, level, ret, 1, 1.0, (("A", 1.0),))


def test_trailing_return_and_drawdown():
    assert trailing_return([100, 110, 121], 2) == pytest.approx(0.21)
    assert trailing_return([100], 1) is None
    assert max_drawdown([100, 80, 90]) == pytest.approx(-0.20)


def test_beta_and_correlation():
    assert ols_beta([2, 4, 6], [1, 2, 3]) == 2
    assert correlation([1, 2, 3], [1, 2, 3]) == 1


def test_forward_compound_and_buckets():
    start = date(2026, 1, 1)
    points = [_point(start, 100, None)]
    level = 100.0
    for i in range(1, 7):
        level *= 1.10
        points.append(_point(start + timedelta(days=i), level, 0.10))
    assert forward_compound(points, start, 5) == pytest.approx((1.10**5) - 1)
    buckets = fear_buckets(points, [(start, "fear"), (start + timedelta(days=1), "fear")], 5)
    assert buckets[0]["rating"] == "fear"
    assert buckets[0]["sessions"] == 2
    assert buckets[0]["mean_forward_return"] == pytest.approx((1.10**5) - 1)


def test_month_period_return_uses_the_last_level_of_each_month():
    points = [
        _point(date(2026, 1, 29), 100, None),
        _point(date(2026, 1, 30), 110, 0.10),
        _point(date(2026, 2, 27), 121, 0.10),
    ]
    got = period_returns(points, "month")
    assert got[0][0] == date(2026, 2, 27)
    assert got[0][1] == pytest.approx(0.10)


def test_vol_needs_three_returns():
    assert annualized_vol([0.01, -0.01]) is None
    assert annualized_vol([0.0, 0.0, 0.0]) == 0
