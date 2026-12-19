import json
from datetime import date
from pathlib import Path

import pytest

from bubble.ledger import (
    read_table,
    seal_bars,
    verify_ledger,
    write_manifest,
    write_table,
)
from bubble.snapshot import write_snapshot
from bubble.types import Bar, SealedBar


def _bar(close: float, session: date = date(2026, 12, 17)) -> Bar:
    return Bar("AAA", session, close, close, close, close, close, 100)


def test_first_print_wins_and_a_later_vendor_value_is_a_revision():
    sealed, revisions = seal_bars([], [_bar(10.0)], "snap-1", "t1")
    assert sealed[0].close == 10.0
    assert sealed[0].snapshot_id == "snap-1"
    assert revisions == []

    again, revisions = seal_bars(sealed, [_bar(11.0)], "snap-2", "t2")
    assert again[0].close == 10.0
    assert again[0].snapshot_id == "snap-1"
    # The adjusted close is not compared: the vendor rescales it at every
    # dividend. The sealed return carries that check (tests/test_returns.py).
    assert len(revisions) == 4  # open, high, low, close
    assert {row.field for row in revisions} == {"open", "high", "low", "close"}
    assert revisions[0].sealed_value == "10.000000"
    assert revisions[0].vendor_value == "11.000000"
    assert revisions[0].snapshot_id == "snap-2"


def test_resealing_the_same_print_changes_nothing():
    sealed, _ = seal_bars([], [_bar(10.0)], "snap-1", "t1")
    again, revisions = seal_bars(sealed, [_bar(10.0)], "snap-2", "t2")
    assert again == sealed
    assert revisions == []


def test_a_rescaled_adjusted_close_alone_is_not_a_revision():
    sealed, _ = seal_bars([], [_bar(10.0)], "snap-1", "t1")
    rescaled = Bar("AAA", date(2026, 12, 17), 10.0, 10.0, 10.0, 10.0, 9.8, 100)
    again, revisions = seal_bars(sealed, [rescaled], "snap-2", "t2")
    assert again == sealed
    assert revisions == []


def test_a_new_session_is_appended():
    sealed, _ = seal_bars([], [_bar(10.0)], "snap-1", "t1")
    again, revisions = seal_bars(sealed, [_bar(12.0, date(2026, 12, 18))], "snap-2", "t2")
    assert [row.session for row in again] == [date(2026, 12, 17), date(2026, 12, 18)]
    assert revisions == []
    assert again[1].snapshot_id == "snap-2"


def test_csv_roundtrip_and_verify(tmp_path: Path):
    sealed, _ = seal_bars([], [_bar(10.5)], "snap-1", "t1")
    digest = write_table(tmp_path / "bars.csv", sealed, SealedBar)
    write_manifest(tmp_path / "manifest.json", {"bars.csv": digest}, snapshot_id="snap-1", sealed_at="t1")
    loaded = read_table(tmp_path / "bars.csv", SealedBar)
    assert loaded == sealed
    verify_ledger(tmp_path)
    original = (tmp_path / "bars.csv").read_bytes()
    (tmp_path / "bars.csv").write_bytes(original.replace(b"10.500000", b"10.500001"))
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_ledger(tmp_path)


def test_snapshot_manifest_hashes_the_raw_file(tmp_path: Path):
    payload = b'{"chart": true}'
    write_snapshot(
        tmp_path,
        [("raw/yahoo/AAA.json", "http://example.test/AAA", payload)],
        {"snapshot_id": "s", "pulled_at": "t"},
    )
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["files"][0]["sha256"]
    assert (tmp_path / "raw/yahoo/AAA.json").read_bytes() == payload
