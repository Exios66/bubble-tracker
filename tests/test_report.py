from datetime import date

from bubble.index import IndexPoint
from bubble.measure import Measurement
from bubble.report import render_summary


def test_summary_names_spacex_and_does_not_treat_the_symbol_column_as_a_window():
    anchor = date(2026, 6, 12)
    last = date(2026, 6, 15)
    points = [
        IndexPoint(anchor, 100.0, None, 1, 1.0, (("SPCX", 1.0),)),
        IndexPoint(last, 110.0, 0.10, 1, 1.0, (("SPCX", 1.0),)),
    ]
    measurement = Measurement(
        index_name="Test Index",
        anchor=anchor,
        last_session=last,
        headline=points,
        sleeves={"named": points},
        benchmark_levels={"SPY": [(anchor, 100.0), (last, 101.0)]},
        constituents=[
            {
                "symbol": "SPCX",
                "name": "SpaceX",
                "sleeve": "named",
                "first_close": anchor,
                "last_close": last,
                "in_index_from": last,
                "in_index_until": None,
                "return_sealed": 0.10,
                "return_since_anchor": 0.10,
            }
        ],
        trailing=[{"symbol": "Test Index", "since_anchor": 0.10, "s1": 0.10, "s5": None}],
        monthly=[],
        weekly=[],
        quarterly=[],
        fear_buckets=[],
        yield_changes=[{"series": "DGS10", "start": 4.0, "end": 4.1, "change_bp": 10.0}],
        corr_10y=None,
        corr_10y_n=0,
        beta_spy=None,
        beta_spy_n=0,
        total_returns={"Test Index": 0.10, "SPY": 0.01},
    )
    text = render_summary(
        measurement,
        snapshot_id="snap",
        n_bars=1,
        n_yields=1,
        n_fear=0,
        n_revisions=0,
        fear_horizon=5,
        title="Test Ledger",
    )
    assert text.startswith("# Test Ledger\n")
    assert "The Test Index is equal-weight" in text
    assert "| Test Index | 10.0% |" in text
    assert "| 1 session |" in text
    assert "SPCX" in text
    assert "SpaceX" in text
    assert "10.0%" in text
    assert "5 later index sessions" in text
