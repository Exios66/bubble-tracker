from datetime import date, timedelta

import numpy as np
import pytest

from bubble.explosive import (
    CriticalValues,
    adf_stat,
    bsadf,
    critical_values,
    episode_counts,
    find_episodes,
    run_test,
    simulate,
    stretch,
    wild_bootstrap_p,
)


def _ols_tstat(y: np.ndarray) -> float:
    x = np.column_stack([np.ones(len(y) - 1), y[:-1]])
    z = np.diff(y)
    beta, *_ = np.linalg.lstsq(x, z, rcond=None)
    resid = z - x @ beta
    s2 = resid @ resid / (len(z) - 2)
    cov = s2 * np.linalg.inv(x.T @ x)
    return beta[1] / np.sqrt(cov[1, 1])


def test_the_running_sum_t_statistic_matches_ordinary_least_squares():
    rng = np.random.default_rng(1)
    y = np.cumsum(rng.standard_normal(80)) + 5.0
    assert adf_stat(y) == pytest.approx(_ols_tstat(y), rel=1e-9)


def test_bsadf_is_the_largest_statistic_over_windows_ending_on_each_session():
    rng = np.random.default_rng(2)
    y = np.cumsum(rng.standard_normal(40))
    stats = bsadf(y, 10)
    assert np.isnan(stats[:10]).all()
    for end in (10, 25, 39):
        expected = max(_ols_tstat(y[start : end + 1]) for start in range(0, end - 10 + 1))
        assert stats[end] == pytest.approx(expected, rel=1e-9)
    # One row per simulated series gives the same numbers.
    assert np.allclose(bsadf(np.vstack([y, y]), 10)[1], stats, equal_nan=True)


def test_a_random_walk_stays_mostly_under_the_critical_value_and_an_explosive_run_crosses_it():
    table = simulate(300, 30, 300, seed=7)
    assert table.at(299, 0.95)[0] < table.at(299, 0.99)[0]
    rng = np.random.default_rng(3)
    calm = np.exp(np.cumsum(rng.standard_normal(300) * 0.01))
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(300)]
    quiet = run_test("CALM", list(zip(days, calm, strict=True)), table, min_sessions=5)
    assert quiet.flagged_sessions < 30
    # From session 200, the log level grows 4% a session on top of the noise: a root above one.
    boom = calm.copy()
    boom[200:] = boom[199] * np.exp(np.cumsum(0.04 + rng.standard_normal(100) * 0.01))
    loud = run_test("BOOM", list(zip(days, boom, strict=True)), table, min_sessions=5)
    assert loud.gsadf > loud.gsadf_cv
    assert loud.now == "rising"
    assert loud.episodes[-1].start >= days[200]


def test_episodes_need_the_minimum_run_and_measure_from_the_close_before():
    days = [date(2026, 1, 1) + timedelta(days=i) for i in range(8)]
    levels = [100, 100, 110, 120, 130, 100, 140, 150]
    stat = [None, 0.0, 2.0, 2.0, 2.0, 0.0, 2.0, 2.0]
    cv = [None, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0]
    episodes = find_episodes("X", days, levels, stat, cv, min_sessions=3)
    assert len(episodes) == 1
    episode = episodes[0]
    assert (episode.start, episode.end, episode.sessions) == (days[2], days[4], 3)
    assert episode.ret == pytest.approx(130 / 100 - 1)
    assert not episode.ongoing
    assert episode.direction == "rising"
    # The last two sessions are a run of two: too short at 3, an ongoing episode at 2.
    assert find_episodes("X", days, levels, stat, cv, min_sessions=2)[-1].ongoing


def test_critical_values_are_cached_and_redrawn_when_too_short(tmp_path):
    path = tmp_path / "cv.json"
    first = critical_values(path, needed=60, window=20, reps=50, seed=1, min_sessions=5)
    assert first.length >= 60
    again = critical_values(path, needed=60, window=20, reps=50, seed=1, min_sessions=5)
    assert again.bsadf == first.bsadf
    longer = critical_values(path, needed=first.length + 1, window=20, reps=50, seed=1, min_sessions=5)
    assert longer.length > first.length
    assert isinstance(longer, CriticalValues)


def test_stretch_is_the_level_over_its_trailing_mean():
    out = stretch([1.0, 2.0, 3.0, None, 4.0], 2)
    assert out == [None, pytest.approx(2 / 1.5 - 1), pytest.approx(3 / 2.5 - 1), None, None]


def test_an_accelerating_fall_is_flagged_and_labelled_falling():
    table = simulate(300, 30, 300, seed=7)
    rng = np.random.default_rng(4)
    days = [date(2024, 1, 1) + timedelta(days=i) for i in range(300)]
    path = np.exp(np.cumsum(rng.standard_normal(300) * 0.01))
    path[200:] = path[199] * np.exp(np.cumsum(-0.04 + rng.standard_normal(100) * 0.01))
    crash = run_test("CRASH", list(zip(days, path, strict=True)), table, min_sessions=5)
    assert crash.now == "falling"


def test_a_longer_table_keeps_the_values_already_published():
    short = simulate(80, 20, 60, seed=5)
    long = simulate(120, 20, 60, seed=5)
    assert long.bsadf[:80] == short.bsadf
    assert long.gsadf[:80] == short.gsadf
    assert long.episodes[:80] == short.episodes


def test_the_critical_values_are_those_of_a_gaussian_random_walk():
    # Drawn here from different numbers, one regression at a time, on a short series.
    rng = np.random.default_rng(99)
    last, largest = [], []
    for _ in range(4000):
        stats = bsadf(np.cumsum(rng.standard_normal(40)), 20)
        last.append(stats[-1])
        largest.append(np.nanmax(stats))
    session, whole = simulate(40, 20, 4000, seed=11).at(39)
    assert session == pytest.approx(np.quantile(last, 0.95), abs=0.12)
    assert whole == pytest.approx(np.quantile(largest, 0.95), abs=0.12)
    assert whole > session + 0.3


def test_the_table_counts_how_many_walks_show_an_episode():
    above = np.array([[0, 1, 1, 0, 1, 1, 1], [0, 1, 0, 1, 0, 1, 0]], dtype=bool)
    assert episode_counts(above, 2).tolist() == [[0, 0, 1, 1, 1, 2, 2], [0] * 7]
    table = simulate(300, 30, 400, seed=7, min_sessions=5)
    # A 5% test repeated on 270 sessions flags far more than 5% of walks.
    assert 0.3 < table.chance_of(1, 299) < 0.9
    assert table.chance_of(1, 299) > table.chance_of(2, 299) > table.chance_of(3, 299)
    assert table.chance_of(1, 299) >= table.chance_of(1, 100)


def test_the_whole_series_test_allows_for_changing_volatility():
    # A walk with no growth in it that is calm for 120 sessions and then ten times as volatile.
    storm = np.random.default_rng(12).standard_normal(200) * np.where(np.arange(200) < 120, 0.005, 0.05)
    walk = np.exp(np.cumsum(storm))
    # Against walks of steady volatility it looks explosive. Against its own pattern it does not.
    observed = np.nanmax(bsadf(np.log(walk), 30))
    assert observed > simulate(200, 30, 200, seed=1).at(199)[1]
    assert wild_bootstrap_p(list(walk), 30, 200, seed=1) > 0.2
    calm = np.cumsum(np.random.default_rng(8).standard_normal(120) * 0.01)
    boom = np.concatenate([calm, calm[-1] + 0.02 * 1.05 ** np.arange(80)])
    assert wild_bootstrap_p(list(np.exp(boom)), 30, 200, seed=1) < 0.05
