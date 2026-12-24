import statistics
from datetime import date, timedelta

import numpy as np
import pytest

from bubble.index import IndexPoint
from bubble.stats import (
    annualized_vol,
    correlation,
    fear_buckets,
    forward_compound,
    max_drawdown,
    ols_beta,
    overlap_t,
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
    # The slope is of the first list on the second. The other way round it would be 0.5.
    assert ols_beta([1, 0, 5], [1, 2, 3]) == pytest.approx(2.0)
    assert ols_beta([1, 2, 3], [1, 0, 5]) == pytest.approx(2 / 7)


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


def test_vol_is_the_sample_deviation_over_252_sessions():
    returns = [0.01, -0.02, 0.03, 0.00]
    assert annualized_vol(returns) == pytest.approx(statistics.stdev(returns) * 252**0.5)


def test_every_rated_day_is_the_row_the_ratings_are_compared_with():
    start = date(2026, 1, 1)
    points = [_point(start, 100, None)]
    for i, ret in enumerate([0.01, 0.02, 0.03, 0.04, 0.05, 0.06], start=1):
        points.append(_point(start + timedelta(days=i), 0, ret))
    fear = [(start + timedelta(days=i), "fear" if i < 2 else "greed") for i in range(6)]
    rows = {row["rating"]: row for row in fear_buckets(points, fear, 1)}
    # The return counted is the next session's, never the rated session's own.
    assert rows["fear"]["mean_forward_return"] == pytest.approx(0.015)
    assert rows["greed"]["mean_forward_return"] == pytest.approx(0.045)
    assert rows["any day"]["sessions"] == 6
    assert rows["any day"]["mean_forward_return"] == pytest.approx(0.035)


def test_the_overlap_t_matches_a_regression_with_newey_west_errors():
    rng = np.random.default_rng(4)
    noise = rng.standard_normal(204)
    values = np.convolve(noise, np.ones(5), "valid")
    flags = rng.random(200) < 0.3
    x = np.column_stack([np.ones(200), flags])
    beta = np.linalg.lstsq(x, values, rcond=None)[0]
    scores = x * (values - x @ beta)[:, None]
    middle = scores.T @ scores
    for lag in range(1, 5):
        cross = scores[lag:].T @ scores[:-lag]
        middle += (1 - lag / 5) * (cross + cross.T)
    bread = np.linalg.inv(x.T @ x)
    expected = beta[1] / np.sqrt((bread @ middle @ bread)[1, 1])
    assert overlap_t(list(values), list(flags), 4) == pytest.approx(expected)
