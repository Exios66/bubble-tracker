"""Intraday bars: regular session only, completed sessions only, first print wins.
And the pull window: a later pull asks only for what overlaps the ledger."""

import json
from datetime import UTC, date, datetime
from pathlib import Path

from bubble.ledger import read_revisions, read_table
from bubble.parse import parse_yahoo_intraday
from bubble.pipeline import pull_plan, seal_snapshot
from bubble.snapshot import write_snapshot
from bubble.types import SealedIntradayBar

DEC17_0930 = 1797517800
DEC18_0930 = 1797604200
QUARTER = 900


def _intraday(rows: list[tuple[int, float | None, int | None]], symbol: str = "AAA") -> bytes:
    """rows are (timestamp, close, volume). Open, high, and low equal the close."""
    closes = [row[1] for row in rows]
    body = {
        "chart": {
            "result": [
                {
                    "meta": {"symbol": symbol, "dataGranularity": "15m"},
                    "timestamp": [row[0] for row in rows],
                    "indicators": {
                        "quote": [
                            {
                                "open": closes,
                                "high": closes,
                                "low": closes,
                                "close": closes,
                                "volume": [row[2] for row in rows],
                            }
                        ]
                    },
                }
            ],
            "error": None,
        }
    }
    return json.dumps(body).encode()


def _day(start: int, closes: list[float]) -> list[tuple[int, float, int]]:
    return [(start + i * QUARTER, close, 100) for i, close in enumerate(closes)]


def test_intraday_keeps_completed_regular_session_bars_only():
    rows = [
        (DEC17_0930, 10.0, 100),
        (DEC17_0930 + QUARTER, None, 100),  # a null print is dropped
        (DEC17_0930 + 25 * QUARTER, 10.5, 300),  # 15:45, the last regular bar
        (DEC17_0930 + 26 * QUARTER, 10.6, 0),  # 16:00, the closing-print artifact
        (DEC18_0930, 11.0, 100),  # the 18th is still open at the pull
    ]
    bars = parse_yahoo_intraday(_intraday(rows), as_of=datetime(2026, 12, 18, 15, 0, tzinfo=UTC))
    assert [(bar.session, bar.bar_time) for bar in bars] == [
        (date(2026, 12, 17), "09:30"),
        (date(2026, 12, 17), "15:45"),
    ]
    assert bars[0].stamp == "2026-12-17T14:30:00Z"
    assert bars[1].close == 10.5
    assert bars[1].volume == 300


def _seal(root: Path, sid: str, pulled_at: str, payload: bytes) -> None:
    snapshot = root / "data" / "snapshots" / sid
    write_snapshot(
        snapshot,
        [("raw/yahoo_15m/AAA.json", "http://example.test/AAA", payload)],
        {"snapshot_id": sid, "pulled_at": pulled_at},
    )
    seal_snapshot(snapshot, root / "data" / "ledger")


def test_an_intraday_bar_keeps_its_first_print(tmp_path: Path):
    _seal(tmp_path, "a", "2026-12-18T15:00:00Z", _intraday(_day(DEC17_0930, [10.0, 10.2])))
    later = _day(DEC17_0930, [10.0, 10.3]) + _day(DEC18_0930, [11.0])
    _seal(tmp_path, "b", "2026-12-19T20:00:00Z", _intraday(later))

    ledger = tmp_path / "data" / "ledger"
    bars = read_table(ledger / "intraday.csv", SealedIntradayBar)
    assert [(bar.session, bar.bar_time, bar.close, bar.snapshot_id) for bar in bars] == [
        (date(2026, 12, 17), "09:30", 10.0, "a"),
        (date(2026, 12, 17), "09:45", 10.2, "a"),
        (date(2026, 12, 18), "09:30", 11.0, "b"),
    ]
    revisions = read_revisions(ledger / "revisions.csv")
    restated = {(row.kind, row.key, row.field) for row in revisions}
    assert ("intraday", "AAA 2026-12-17T14:45:00Z", "close") in restated
    assert all(row.session == date(2026, 12, 17) for row in revisions)


def _study_toml(root: Path) -> None:
    configs = root / "configs"
    configs.mkdir(parents=True, exist_ok=True)
    source = Path(__file__).resolve().parents[1] / "configs" / "study.toml"
    (configs / "study.toml").write_text(source.read_text())


def test_a_first_pull_takes_the_whole_history_and_the_whole_intraday_window(tmp_path: Path):
    from bubble.config import load_study

    _study_toml(tmp_path)
    study = load_study(tmp_path / "configs" / "study.toml")
    plan = pull_plan(study, tmp_path / "data" / "ledger", ["AAA"], datetime(2026, 12, 20, 18, 0, tzinfo=UTC))
    assert plan.daily["AAA"] == study.history_start
    # 58 days before 20 Dec, from that New York midnight.
    assert plan.intraday["AAA"] == date(2026, 10, 23)
    assert plan.fear == study.history_start
    assert plan.treasury_years[0] == study.history_start.year
    assert plan.mode == "full"


def test_a_later_pull_overlaps_the_ledger_and_a_new_name_gets_its_history(tmp_path: Path):
    from bubble.config import load_study

    _study_toml(tmp_path)
    study = load_study(tmp_path / "configs" / "study.toml")
    ledger = tmp_path / "data" / "ledger"
    ledger.mkdir(parents=True)
    (ledger / "bars.csv").write_text(
        "symbol,session,open,high,low,close,adj_close,volume,snapshot_id,sealed_at\n"
        "AAA,2026-12-18,1,1,1,1,1,1,s,t\n"
    )
    (ledger / "intraday.csv").write_text(
        "symbol,session,bar_time,stamp,open,high,low,close,volume,snapshot_id,sealed_at\n"
        "AAA,2026-12-18,15:45,2026-12-18T20:45:00Z,1,1,1,1,1,s,t\n"
    )
    (ledger / "fear.csv").write_text("session,score,rating,snapshot_id,sealed_at\n2026-12-18,40,fear,s,t\n")
    (ledger / "yields.csv").write_text(
        "series,session,value,snapshot_id,sealed_at\nDGS10,2026-12-18,4.9,s,t\n"
    )
    plan = pull_plan(study, ledger, ["AAA", "BBB"], datetime(2026, 12, 21, 23, 0, tzinfo=UTC))
    assert plan.daily == {"AAA": date(2026, 12, 4), "BBB": study.history_start}
    assert plan.intraday == {"AAA": date(2026, 12, 13), "BBB": date(2026, 10, 24)}
    assert plan.fear == date(2026, 12, 4)
    assert plan.treasury_years == [2026]
    assert plan.mode == "incremental"


def test_untraded_bars_at_either_end_of_a_session_are_dropped():
    # An early close stamps a zero-volume bar after the last trade (13:00 here),
    # and a delayed open stamps a zero-volume reference bar before the first trade.
    rows = [
        (DEC17_0930, 83.0, 0),
        (DEC17_0930 + 9 * QUARTER, 111.5, 500),
        (DEC17_0930 + 10 * QUARTER, 0.0 + 110.0, 0),  # untraded mid-session: kept
        (DEC17_0930 + 11 * QUARTER, 109.0, 300),
        (DEC17_0930 + 14 * QUARTER, 112.0, 0),
    ]
    bars = parse_yahoo_intraday(_intraday(rows), as_of=datetime(2026, 12, 18, 15, 0, tzinfo=UTC))
    assert [bar.bar_time for bar in bars] == ["11:45", "12:00", "12:15"]


def test_each_restated_intraday_bar_is_logged_against_its_own_stamp(tmp_path: Path):
    first = [(DEC17_0930, 10.0, 100), (DEC17_0930 + QUARTER, 10.0, 100)]
    later = [(DEC17_0930, 10.0, 200), (DEC17_0930 + QUARTER, 10.0, 200)]
    _seal(tmp_path, "a", "2026-12-18T15:00:00Z", _intraday(first))
    _seal(tmp_path, "b", "2026-12-19T20:00:00Z", _intraday(later))
    revisions = read_revisions(tmp_path / "data" / "ledger" / "revisions.csv")
    assert sorted(row.key for row in revisions) == [
        "AAA 2026-12-17T14:30:00Z",
        "AAA 2026-12-17T14:45:00Z",
    ]
