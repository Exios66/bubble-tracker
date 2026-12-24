from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from bubble.config import Name, load_study
from bubble.gauge import build_gauge, render_gauge

ROOT = Path(__file__).resolve().parents[1]


def _points(days, values):
    return list(zip(days, values, strict=True))


def test_the_gauge_tests_each_series_and_measures_breadth(tmp_path):
    study = replace(
        load_study(ROOT / "configs" / "study.toml"),
        explosive_window=20,
        explosive_min_sessions=3,
        explosive_reps=100,
        explosive_wild_reps=60,
        explosive_benchmarks=("SPY",),
        stretch_sessions=10,
    )
    days = [date(2025, 1, 1) + timedelta(days=i) for i in range(120)]
    rng = np.random.default_rng(5)
    up = np.exp(np.cumsum(0.002 + rng.standard_normal(120) * 0.01))
    down = np.exp(np.cumsum(-0.002 + rng.standard_normal(120) * 0.01))
    # One close from before the index base. The test starts at the base.
    levels = {
        "UP": [(days[0] - timedelta(days=1), 5.0), *_points(days, up * 10)],
        "DOWN": _points(days, down * 10),
        "NEW": _points(days[-5:], [1.0, 1.1, 1.2, 1.3, 1.4]),
        "SPY": _points(days, np.exp(np.cumsum(rng.standard_normal(120) * 0.005))),
    }
    headline = [
        SimpleNamespace(session=d, level=100 * (u + v) / 2, weights=(("UP", 0.5), ("DOWN", 0.5)))
        for d, u, v in zip(days, up, down, strict=True)
    ]
    result = SimpleNamespace(
        anchor=days[0], last_session=days[-1], index_name="Test Index", headline=headline
    )
    constituents = [
        Name("UP", "Up Co", "circle", ""),
        Name("DOWN", "Down Co", "circle", ""),
        Name("NEW", "New Co", "named", ""),
    ]
    benchmarks = [Name("SPY", "SPDR S&P 500", "us_equity", "")]

    gauge = build_gauge(study, result, levels, constituents, benchmarks, tmp_path / "cv.json")

    assert [t for t, _, _ in gauge.names] == ["INDEX", "UP", "DOWN", "NEW", "SPY"]
    assert gauge.test("NEW") is None
    assert gauge.test("UP").first == days[0]
    # Breadth counts the names the index held that have ten closes. UP has one from before the base.
    assert gauge.breadth[7] is None
    up_above = up[-1] > up[-10:].mean()
    down_above = down[-1] > down[-10:].mean()
    assert gauge.breadth[-1] == pytest.approx((up_above + down_above) / 2)
    assert gauge.stretch_now["UP"] == pytest.approx(up[-1] / up[-10:].mean() - 1)

    text = render_gauge(gauge)
    assert text.startswith("# Explosive growth")
    assert "| Test Index | 2025-01-01 | 120 |" in text
    assert "random walks as long as the index" in text
    assert 0 < gauge.index_p <= 1
    assert 0 < gauge.one_episode < 1
    assert "| NEW | too short to test |" in text
