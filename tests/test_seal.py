import json
from datetime import UTC, date, datetime
from pathlib import Path

from bubble.ledger import read_table
from bubble.pipeline import seal_snapshot
from bubble.snapshot import write_snapshot
from bubble.types import SealedBar


def _yahoo(*stamps_and_closes: tuple[int, float]) -> bytes:
    stamps = [row[0] for row in stamps_and_closes]
    closes = [row[1] for row in stamps_and_closes]
    body = {
        "chart": {
            "result": [
                {
                    "meta": {"symbol": "AAA"},
                    "timestamp": stamps,
                    "indicators": {
                        "quote": [
                            {
                                "open": closes,
                                "high": closes,
                                "low": closes,
                                "close": closes,
                                "volume": [10] * len(stamps),
                            }
                        ],
                        "adjclose": [{"adjclose": closes}],
                    },
                }
            ],
            "error": None,
        }
    }
    return json.dumps(body).encode()


def test_a_later_reseal_still_drops_the_bar_that_was_open_at_the_pull(tmp_path: Path, monkeypatch):
    # 1797517800 is 2026-12-17 09:30 ET. 1797604200 is 2026-12-18 09:30 ET.
    # The pull is 10:00 ET on the 18th, while that session is still open.
    snapshot = tmp_path / "snapshot"
    write_snapshot(
        snapshot,
        [("raw/yahoo/AAA.json", "http://example.test/AAA", _yahoo((1797517800, 10.0), (1797604200, 11.0)))],
        {"snapshot_id": "snap", "pulled_at": "2026-12-18T15:00:00Z"},
    )

    class AfterTheClose(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 18, 22, 0, tzinfo=UTC)

    monkeypatch.setattr("bubble.pipeline.datetime", AfterTheClose)
    ledger = tmp_path / "ledger"
    seal_snapshot(snapshot, ledger)
    rows = read_table(ledger / "bars.csv", SealedBar)
    assert [row.session for row in rows] == [date(2026, 12, 17)]
    assert rows[0].close == 10.0
