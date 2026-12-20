"""A return is sealed from one payload, so a later rescale of adjusted history
cannot drop a dividend or turn a split into a crash."""

import json
from datetime import date
from pathlib import Path

import pytest

from bubble.index import equal_weight_index
from bubble.ledger import read_revisions, read_table
from bubble.pipeline import seal_all, seal_snapshot
from bubble.returns import chain_levels
from bubble.snapshot import write_snapshot
from bubble.types import SealedBar, SealedReturn

# 09:30 ET on 16, 17, and 18 Dec 2026.
DEC16, DEC17, DEC18 = 1797431400, 1797517800, 1797604200


def _yahoo(rows: list[tuple[int, float, float]], symbol: str = "AAA") -> bytes:
    """rows are (timestamp, close, adjusted close)."""
    closes = [row[1] for row in rows]
    body = {
        "chart": {
            "result": [
                {
                    "meta": {"symbol": symbol},
                    "timestamp": [row[0] for row in rows],
                    "indicators": {
                        "quote": [
                            {
                                "open": closes,
                                "high": closes,
                                "low": closes,
                                "close": closes,
                                "volume": [10] * len(rows),
                            }
                        ],
                        "adjclose": [{"adjclose": [row[2] for row in rows]}],
                    },
                }
            ],
            "error": None,
        }
    }
    return json.dumps(body).encode()


def _snapshot(directory: Path, sid: str, pulled_at: str, payload: bytes) -> Path:
    write_snapshot(
        directory,
        [("raw/yahoo/AAA.json", "http://example.test/AAA", payload)],
        {"snapshot_id": sid, "pulled_at": pulled_at},
    )
    return directory


def _first_pull(root: Path) -> Path:
    # Pulled at 10:00 ET on the 18th: the 18th is open and is dropped.
    return _snapshot(
        root / "data" / "snapshots" / "20261218T150000Z",
        "20261218T150000Z",
        "2026-12-18T15:00:00Z",
        _yahoo([(DEC16, 100.0, 100.0), (DEC17, 102.0, 102.0), (DEC18, 101.0, 101.0)]),
    )


def _second_pull(root: Path, *, dec17_close: float = 102.0) -> Path:
    # A 2.04 dividend goes ex on the 18th. The vendor scales every earlier
    # adjusted close by 1 - 2.04 / 102 = 0.98. The raw close falls to 100.
    factor = 0.98
    return _snapshot(
        root / "data" / "snapshots" / "20261219T200000Z",
        "20261219T200000Z",
        "2026-12-19T20:00:00Z",
        _yahoo(
            [
                (DEC16, 100.0, 100.0 * factor),
                (DEC17, dec17_close, dec17_close * factor),
                (DEC18, 100.0, 100.0),
            ]
        ),
    )


def _levels(ledger: Path) -> dict[date, float]:
    bars = read_table(ledger / "bars.csv", SealedBar)
    returns = read_table(ledger / "returns.csv", SealedReturn)
    return {bar.session: bar.adj_close for bar in chain_levels(bars, returns)}


def test_a_dividend_between_pulls_stays_in_the_return(tmp_path: Path):
    ledger = tmp_path / "data" / "ledger"
    seal_snapshot(_first_pull(tmp_path), ledger)
    seal_snapshot(_second_pull(tmp_path), ledger)

    returns = {row.session: row for row in read_table(ledger / "returns.csv", SealedReturn)}
    assert returns[date(2026, 12, 17)].ret == pytest.approx(0.02)
    assert returns[date(2026, 12, 17)].snapshot_id == "20261218T150000Z"
    # 100 / (102 * 0.98) - 1: the price fell by about the dividend, the holder did not.
    assert returns[date(2026, 12, 18)].ret == pytest.approx(100.0 / 99.96 - 1.0)
    assert returns[date(2026, 12, 18)].prev_session == date(2026, 12, 17)
    assert returns[date(2026, 12, 18)].snapshot_id == "20261219T200000Z"

    # The rescaled adjusted history is the same path. It is not a revision.
    assert read_revisions(ledger / "revisions.csv") == []

    levels = _levels(ledger)
    assert levels[date(2026, 12, 16)] == pytest.approx(100.0)
    assert levels[date(2026, 12, 17)] == pytest.approx(102.0)
    assert levels[date(2026, 12, 18)] == pytest.approx(102.0 * 100.0 / 99.96)

    # The sealed bar keeps the vendor's first print. The mixed-basis ratio
    # 100 / 102 - 1 would have read the dividend as a 1.96% loss.
    bars = {row.session: row for row in read_table(ledger / "bars.csv", SealedBar)}
    assert bars[date(2026, 12, 17)].adj_close == 102.0


def test_the_index_reads_the_sealed_return_across_the_dividend(tmp_path: Path):
    ledger = tmp_path / "data" / "ledger"
    seal_snapshot(_first_pull(tmp_path), ledger)
    seal_snapshot(_second_pull(tmp_path), ledger)
    bars = chain_levels(
        read_table(ledger / "bars.csv", SealedBar),
        read_table(ledger / "returns.csv", SealedReturn),
    )
    points = equal_weight_index(bars, ["AAA"], start=date(2026, 12, 16))
    assert points[-1].session == date(2026, 12, 18)
    assert points[-1].ret == pytest.approx(100.0 / 99.96 - 1.0)


def test_a_restated_return_is_a_revision_and_the_seal_stands(tmp_path: Path):
    ledger = tmp_path / "data" / "ledger"
    seal_snapshot(_first_pull(tmp_path), ledger)
    seal_snapshot(_second_pull(tmp_path, dec17_close=103.0), ledger)

    revisions = read_revisions(ledger / "revisions.csv")
    restated = [row for row in revisions if row.kind == "return"]
    assert [(row.key, row.session, row.field) for row in restated] == [
        ("AAA", date(2026, 12, 17), "ret")
    ]
    returns = {row.session: row for row in read_table(ledger / "returns.csv", SealedReturn)}
    assert returns[date(2026, 12, 17)].ret == pytest.approx(0.02)
    # The raw close changed too, and that is logged against the bar.
    assert any(row.kind == "bar" and row.field == "close" for row in revisions)


def test_resealing_every_snapshot_in_order_is_idempotent(tmp_path: Path):
    _first_pull(tmp_path)
    _second_pull(tmp_path)
    seal_all(tmp_path)
    ledger = tmp_path / "data" / "ledger"
    first = {name: (ledger / name).read_bytes() for name in ("bars.csv", "returns.csv")}
    seal_all(tmp_path)
    assert {name: (ledger / name).read_bytes() for name in first} == first
    assert read_revisions(ledger / "revisions.csv") == []
    assert len(read_table(ledger / "returns.csv", SealedReturn)) == 2


def test_a_later_bar_without_a_sealed_return_stops_the_chain():
    bars = [
        SealedBar("AAA", date(2026, 12, 16), 1, 1, 1, 1, 100.0, 1, "s", "t"),
        SealedBar("AAA", date(2026, 12, 17), 1, 1, 1, 1, 102.0, 1, "s", "t"),
    ]
    with pytest.raises(ValueError, match="seal --all"):
        chain_levels(bars, [])


def test_replaying_a_restatement_does_not_log_it_twice(tmp_path: Path):
    _first_pull(tmp_path)
    _second_pull(tmp_path, dec17_close=103.0)
    seal_all(tmp_path)
    ledger = tmp_path / "data" / "ledger"
    once = (ledger / "revisions.csv").read_bytes()
    assert len(read_revisions(ledger / "revisions.csv")) > 0
    seal_all(tmp_path)
    assert (ledger / "revisions.csv").read_bytes() == once


def test_a_restated_value_seen_again_by_a_later_pull_is_logged_once(tmp_path: Path):
    _first_pull(tmp_path)
    _second_pull(tmp_path, dec17_close=103.0)
    third = _second_pull(tmp_path, dec17_close=103.0)
    third.rename(tmp_path / "data" / "snapshots" / "20261220T200000Z")
    manifest = tmp_path / "data" / "snapshots" / "20261220T200000Z" / "manifest.json"
    body = json.loads(manifest.read_text())
    body.update(snapshot_id="20261220T200000Z", pulled_at="2026-12-20T20:00:00Z")
    manifest.write_text(json.dumps(body))
    _second_pull(tmp_path, dec17_close=103.0)
    seal_all(tmp_path)
    ledger = tmp_path / "data" / "ledger"
    close = [row for row in read_revisions(ledger / "revisions.csv") if row.field == "close"]
    assert [row.snapshot_id for row in close] == ["20261219T200000Z"]
