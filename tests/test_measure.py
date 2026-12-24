"""The published figures on a short history worked out by hand."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from bubble.config import Name, load_study
from bubble.measure import measure
from bubble.types import SealedBar, SealedYield

ROOT = Path(__file__).resolve().parents[1]
BEFORE = date(2025, 12, 30)
DAYS = [date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7), date(2026, 1, 8), date(2026, 1, 9)]


def _bars(symbol: str, closes: dict[date, float]) -> list[SealedBar]:
    return [SealedBar(symbol, day, px, px, px, px, px, 1, "s", "t") for day, px in closes.items()]


def _measured():
    study = replace(
        load_study(ROOT / "configs" / "study.toml"),
        index_start=DAYS[0],
        equity_benchmarks=("SPY",),
        sector_benchmarks=(),
        bond_etfs=(),
        highlight_yields=("DGS10",),
        trailing_sessions=(1, 3),
    )
    # The index is one name. It moves +2%, -4%, +6%, 0% while SPY moves +1%, -2%, +3%, +2%.
    aaa = [100, 102, 102 * 0.96, 102 * 0.96 * 1.06, 102 * 0.96 * 1.06]
    spy = [200, 202, 202 * 0.98, 202 * 0.98 * 1.03, 202 * 0.98 * 1.03 * 1.02]
    bars = _bars("AAA", {BEFORE: 50, **dict(zip(DAYS, aaa, strict=True))})
    bars += _bars("SPY", {BEFORE: 100, **dict(zip(DAYS, spy, strict=True))})
    curve = [4.00, 4.10, 4.05, 4.25, 4.20]
    yields = [SealedYield("DGS10", d, v, "s", "t") for d, v in zip(DAYS, curve, strict=True)]
    yields.append(SealedYield("DGS10", BEFORE, 1.0, "s", "t"))
    names = [Name("AAA", "A Co", "circle", "")]
    return measure(bars, yields, [], names, [Name("SPY", "S&P", "us_equity", "")], study)


def test_a_benchmark_starts_at_100_on_the_index_base_not_on_its_first_print():
    result = _measured()
    assert result.anchor == DAYS[0]
    assert result.benchmark_levels["SPY"][0] == (DAYS[0], 100.0)
    assert result.total_returns["SPY"] == pytest.approx(1.01 * 0.98 * 1.03 * 1.02 - 1)


def test_a_constituent_is_measured_from_its_first_print_and_from_the_base():
    [row] = _measured().constituents
    assert row["return_since_anchor"] == pytest.approx(1.02 * 0.96 * 1.06 - 1)
    assert row["return_sealed"] == pytest.approx(2 * 1.02 * 0.96 * 1.06 - 1)


def test_beta_is_the_slope_of_the_index_on_spy():
    # Returns less their means: index (1, -5, 5, -1), SPY (0, -3, 2, 1), all in percent.
    result = _measured()
    assert result.beta_spy_n == 4
    assert result.beta_spy == pytest.approx((15 + 10 - 1) / (9 + 4 + 1))


def test_the_yield_figures_use_changes_inside_the_window():
    result = _measured()
    [row] = result.yield_changes
    assert row["change_bp"] == pytest.approx(20.0)
    # Changes 10, -5, 20, -5 bp less their mean of 5: (5, -10, 15, -10), against (1, -5, 5, -1).
    assert result.corr_10y_n == 4
    assert result.corr_10y == pytest.approx((5 + 50 + 75 + 10) / (450 * 52) ** 0.5)


def test_trailing_returns_count_back_from_the_last_close():
    row = next(row for row in _measured().trailing if row["symbol"] == "SPY")
    assert row["s1"] == pytest.approx(0.02)
    assert row["s3"] == pytest.approx(0.98 * 1.03 * 1.02 - 1)
