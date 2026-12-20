from pathlib import Path

from bubble.config import load_study, load_universe

ROOT = Path(__file__).resolve().parents[1]


def test_universe_contains_the_required_names_and_benchmarks():
    constituents, benchmarks = load_universe(ROOT / "configs" / "universe.toml")
    by_ticker = {row.ticker: row for row in constituents}
    assert by_ticker["SPCX"].group == "named"
    assert by_ticker["SPCX"].name == "SpaceX"
    assert by_ticker["ANT"].group == "circle"
    assert by_ticker["ANT"].name == "Anthropic"
    assert set(by_ticker) >= {
        "NVDA",
        "MSFT",
        "AMZN",
        "GOOGL",
        "META",
        "ORCL",
        "CRWV",
        "AMD",
        "AVGO",
        "ANT",
        "SMCI",
        "NBIS",
        "IREN",
        "APLD",
        "VRT",
        "ANET",
        "TSM",
        "ARM",
        "ASML",
        "SPCX",
    }
    groups = {row.ticker: row.group for row in benchmarks}
    assert groups["SPY"] == "us_equity"
    assert groups["QQQ"] == "us_equity"
    assert groups["IWM"] == "us_equity"
    assert groups["DIA"] == "us_equity"
    assert groups["VTI"] == "us_equity"
    assert groups["XLK"] == "sector"
    assert groups["SMH"] == "sector"
    assert groups["AGG"] == "bond_etf"
    assert {"TLT", "IEF", "SHY", "LQD", "HYG"} <= set(groups)
    assert set(by_ticker).isdisjoint(groups)


def test_study_benchmarks_are_in_the_universe_and_yields_are_named():
    study = load_study(ROOT / "configs" / "study.toml")
    _, benchmarks = load_universe(ROOT / "configs" / "universe.toml")
    tickers = {row.ticker for row in benchmarks}
    named = set(study.equity_benchmarks + study.sector_benchmarks + study.bond_etfs)
    assert named <= tickers
    assert {"DGS3MO", "DGS2", "DGS10", "DGS30"} <= set(study.highlight_yields)
    assert "fearandgreed" in study.fear_greed
    assert study.weighting == "equal"
    assert study.index_start.isoformat() == "2022-11-30"
