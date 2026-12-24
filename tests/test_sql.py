from pathlib import Path

import duckdb
import pytest

from bubble.sql import build_database, render_examples

ROOT = Path(__file__).resolve().parents[1]


def _ledger(root: Path) -> None:
    configs = root / "configs"
    configs.mkdir()
    (configs / "universe.toml").write_text(
        """
[[constituent]]
ticker = "AAA"
name = "Aaa"
sleeve = "circle"
reason = "A test name."

[[constituent]]
ticker = "SPCX"
name = "SpaceX"
sleeve = "named"
reason = "Included by brief."

[[benchmark]]
ticker = "SPY"
name = "SPDR S&P 500"
group = "us_equity"
reason = "The usual US large-cap benchmark."
""".strip()
        + "\n"
    )
    (configs / "study.toml").write_text(
        """
[window]
history_start = "2026-01-01"
index_start = "2026-01-29"

[index]
name = "Test Index"
weighting = "equal"
rebalance = "month_end"
base_level = 100.0

[session]
timezone = "America/New_York"
close = "16:00"

[vendors]
yahoo = "https://example.test/{symbol}"
treasury = "https://example.test/{year}"
fear_greed = "https://example.test/{start}"

[report]
highlight_yields = ["DGS10"]
equity_benchmarks = ["SPY"]
sector_benchmarks = []
bond_etfs = []
trailing_sessions = [1]
fear_forward_sessions = 5
""".strip()
        + "\n"
    )
    ledger = root / "data" / "ledger"
    ledger.mkdir(parents=True)
    (ledger / "bars.csv").write_text(
        "symbol,session,open,high,low,close,adj_close,volume,snapshot_id,sealed_at\n"
        "AAA,2026-01-29,100,100,100,100,100,1,s,t\n"
        "AAA,2026-01-30,110,110,110,110,110,1,s,t\n"
        "SPY,2026-01-29,100,100,100,100,100,1,s,t\n"
        "SPY,2026-01-30,101,101,101,101,101,1,s,t\n"
    )
    (ledger / "returns.csv").write_text(
        "symbol,session,prev_session,ret,snapshot_id,sealed_at\n"
        "AAA,2026-01-30,2026-01-29,0.10,s,t\n"
        "SPY,2026-01-30,2026-01-29,0.01,s,t\n"
    )
    (ledger / "intraday.csv").write_text(
        "symbol,session,bar_time,stamp,open,high,low,close,volume,snapshot_id,sealed_at\n"
        "AAA,2026-01-30,09:30,2026-01-30T14:30:00Z,100,101,99,100,10,s,t\n"
        "AAA,2026-01-30,09:45,2026-01-30T14:45:00Z,100,102,100,102,10,s,t\n"
    )
    (ledger / "yields.csv").write_text(
        "series,session,value,snapshot_id,sealed_at\n"
        "DGS10,2026-01-29,4.0,s,t\n"
        "DGS10,2026-01-30,4.1,s,t\n"
    )
    (ledger / "fear.csv").write_text(
        "session,score,rating,snapshot_id,sealed_at\n"
        "2026-01-29,40,fear,s,t\n"
    )
    (ledger / "fear_components.csv").write_text(
        "component,session,value,rating,snapshot_id,sealed_at\n"
        "market_volatility_vix,2026-01-29,20,fear,s,t\n"
    )
    (ledger / "revisions.csv").write_text(
        "kind,key,session,field,sealed_value,vendor_value,snapshot_id,observed_at\n"
    )


def test_sql_recovers_the_return_the_sleeve_and_the_yield(tmp_path: Path):
    _ledger(tmp_path)
    connection = build_database(tmp_path)
    sleeve = connection.execute("SELECT group_name FROM names WHERE ticker = 'SPCX'").fetchone()
    assert sleeve == ("named",)
    total = connection.execute(
        "SELECT total_return FROM name_return WHERE ticker = 'AAA'"
    ).fetchone()[0]
    assert float(total) == pytest.approx(0.10)
    index_return = connection.execute(
        """
        SELECT max(level) FILTER (WHERE session = DATE '2026-01-30')
             / max(level) FILTER (WHERE session = DATE '2026-01-29') - 1
        FROM index_daily
        """
    ).fetchone()[0]
    assert float(index_return) == pytest.approx(0.10)
    day = connection.execute(
        """
        SELECT ret FROM daily_return
        WHERE ticker = 'AAA' AND session = DATE '2026-01-30'
        """
    ).fetchone()[0]
    assert float(day) == pytest.approx(0.10)
    change = connection.execute(
        """
        SELECT arg_max(value, session) - arg_min(value, session)
        FROM yields WHERE series = 'DGS10'
        """
    ).fetchone()[0]
    assert float(change) == pytest.approx(0.10)
    connection.close()


def test_sql_reads_the_sealed_return_not_a_ratio_of_rescaled_prints(tmp_path: Path):
    # SPY went ex-dividend on the 30th. Its sealed adjusted closes come from two
    # pulls on different bases, so their ratio is 0.5%. The sealed return,
    # taken inside one pull, is 1%.
    _ledger(tmp_path)
    bars = tmp_path / "data" / "ledger" / "bars.csv"
    bars.write_text(
        bars.read_text().replace(
            "SPY,2026-01-30,101,101,101,101,101,1,s,t", "SPY,2026-01-30,100.5,100.5,100.5,100.5,100.5,1,s2,t2"
        )
    )
    connection = build_database(tmp_path)
    day, total = connection.execute(
        """
        SELECT d.ret, n.total_return
        FROM daily_return AS d
        INNER JOIN name_return AS n USING (ticker)
        WHERE d.ticker = 'SPY' AND d.session = DATE '2026-01-30'
        """
    ).fetchone()
    connection.close()
    assert float(day) == pytest.approx(0.01)
    assert float(total) == pytest.approx(0.01)


def test_a_duplicate_seal_key_is_rejected(tmp_path: Path):
    _ledger(tmp_path)
    bars = tmp_path / "data" / "ledger" / "bars.csv"
    bars.write_text(
        bars.read_text() + "AAA,2026-01-30,999,999,999,999,999,1,s2,t2\n"
    )
    with pytest.raises(duckdb.ConstraintException):
        build_database(tmp_path)


def test_examples_render_the_fixture(tmp_path: Path):
    _ledger(tmp_path)
    connection = build_database(tmp_path)
    text = render_examples(connection, ROOT / "sql" / "examples")
    connection.close()
    assert "SpaceX" in text
    assert "AAA" in text
    assert "```sql" in text


def test_exploration_reads_the_fixture_year(tmp_path: Path):
    from bubble.explore import render_exploration

    _ledger(tmp_path)
    connection = build_database(tmp_path)
    text = render_exploration(connection)
    connection.close()
    assert "2026" in text
    assert "+10.0%" in text
    assert "Peak and drawdown" in text
    # The index's name comes from the fixture's configs/study.toml.
    assert "| Year | Last session | Test Index | SPY | SMH |" in text


def test_intraday_and_the_recent_window_load(tmp_path: Path):
    _ledger(tmp_path)
    connection = build_database(tmp_path)
    session = connection.execute(
        "SELECT bars, first_open, last_close, high, low FROM intraday_session WHERE ticker = 'AAA'"
    ).fetchone()
    assert session == (2, 100.0, 102.0, 102.0, 99.0)
    query = (ROOT / "sql" / "examples" / "15_recent_window.sql").read_text()
    window = {row[0]: row[4] for row in connection.execute(query).fetchall()}
    connection.close()
    assert float(window["Test Index"]) == pytest.approx(10.0)
    assert float(window["SPY"]) == pytest.approx(1.0)


def test_a_ledger_without_intraday_still_builds(tmp_path: Path):
    _ledger(tmp_path)
    (tmp_path / "data" / "ledger" / "intraday.csv").unlink()
    connection = build_database(tmp_path)
    assert connection.execute("SELECT count(*) FROM intraday").fetchone() == (0,)
    connection.close()


def test_a_sealed_return_over_two_sessions_is_not_read_as_a_daily_one(tmp_path: Path):
    _ledger(tmp_path)
    ledger = tmp_path / "data" / "ledger"
    with (ledger / "bars.csv").open("a") as handle:
        handle.write("SPY,2026-02-02,102,102,102,102,102,1,s,t\n")
    with (ledger / "returns.csv").open("a") as handle:
        # 2% from the 29th, the vendor having left the 30th empty. The 30th was sealed at 1%.
        handle.write("SPY,2026-02-02,2026-01-29,0.02,s,t\n")
    connection = build_database(tmp_path)
    [(day,)] = connection.execute(
        "SELECT ret FROM daily_return WHERE ticker = 'SPY' AND session = DATE '2026-02-02'"
    ).fetchall()
    connection.close()
    assert float(day) == pytest.approx(1.02 / 1.01 - 1)
