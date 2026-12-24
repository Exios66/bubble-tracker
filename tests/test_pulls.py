"""What one pull can get wrong: an empty session, a symbol that lags, a dividend posted late,
a fear reading that is not final, and a yield file that is not there yet."""

import http.client
import json
import urllib.error
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from bubble import pipeline
from bubble.ledger import read_revisions, read_table
from bubble.pipeline import (
    check_daily,
    check_splits,
    pull_snapshot,
    seal_all,
    seal_pending,
    seal_snapshot,
    verify_replay,
)
from bubble.returns import chain_levels
from bubble.snapshot import fetch_bytes, write_snapshot
from bubble.types import SealedBar, SealedDividend, SealedFear, SealedReturn

# 09:30 ET on Mon 21, Tue 22, Wed 23 Dec 2026.
DAY21, DAY22, DAY23 = 1797863400, 1797949800, 1798036200
D21, D22, D23 = date(2026, 12, 21), date(2026, 12, 22), date(2026, 12, 23)


def _yahoo(rows, *, symbol="AAA", dividends=(), splits=()) -> bytes:
    """rows are (timestamp, close, adjusted close). A None close is a session the vendor left empty."""
    closes = [row[1] for row in rows]
    result = {
        "meta": {"symbol": symbol},
        "timestamp": [row[0] for row in rows],
        "events": {
            "dividends": {str(ts): {"amount": amount, "date": ts} for ts, amount in dividends},
            "splits": {str(ts): {"date": ts, "numerator": new, "denominator": 1} for ts, new in splits},
        },
        "indicators": {
            "quote": [{**{k: closes for k in ("open", "high", "low", "close")}, "volume": [10] * len(rows)}],
            "adjclose": [{"adjclose": [row[2] for row in rows]}],
        },
    }
    return json.dumps({"chart": {"result": [result], "error": None}}).encode()


def _seal(root: Path, day: int, files: list[tuple[str, bytes]]) -> Path:
    """Seal a pull made at 19:05 ET on the given December day."""
    sid = f"202612{day + 1}T000500Z"
    directory = root / "data" / "snapshots" / sid
    write_snapshot(
        directory,
        [(path, "http://example.test", payload) for path, payload in files],
        {"snapshot_id": sid, "pulled_at": f"2026-12-{day + 1}T00:05:00Z"},
    )
    seal_snapshot(directory, root / "data" / "ledger")
    return root / "data" / "ledger"


def _prices(root: Path, day: int, rows, dividends=()) -> Path:
    return _seal(root, day, [("raw/yahoo/AAA.json", _yahoo(rows, dividends=dividends))])


def _levels(ledger: Path) -> dict[date, float]:
    bars = read_table(ledger / "bars.csv", SealedBar)
    returns = read_table(ledger / "returns.csv", SealedReturn)
    paid = read_table(ledger / "dividends.csv", SealedDividend)
    return {bar.session: bar.adj_close for bar in chain_levels(bars, returns, paid)}


def test_a_session_left_empty_does_not_change_the_level_or_log_a_false_revision(tmp_path):
    _prices(tmp_path, 22, [(DAY21, 100.0, 100.0), (DAY22, 110.0, 110.0)])
    ledger = _prices(tmp_path, 23, [(DAY21, 100.0, 100.0), (DAY22, None, None), (DAY23, 99.0, 99.0)])
    sealed = {row.session: row for row in read_table(ledger / "returns.csv", SealedReturn)}
    assert sealed[D23].prev_session == D21
    assert sealed[D23].ret == pytest.approx(-0.01)
    assert _levels(ledger)[D23] / _levels(ledger)[D22] - 1 == pytest.approx(-0.10)

    # The session is back in the next pull, which gives a one-session return. It agrees.
    full = [(DAY21, 100.0, 100.0), (DAY22, 110.0, 110.0), (DAY23, 99.0, 99.0)]
    ledger = _prices(tmp_path, 24, full)
    assert read_revisions(ledger / "revisions.csv") == []


def test_a_real_restatement_across_an_empty_session_is_still_logged(tmp_path):
    _prices(tmp_path, 22, [(DAY21, 100.0, 100.0), (DAY22, 110.0, 110.0)])
    _prices(tmp_path, 23, [(DAY21, 100.0, 100.0), (DAY22, None, None), (DAY23, 99.0, 99.0)])
    ledger = _prices(tmp_path, 24, [(DAY21, 100.0, 100.0), (DAY22, 110.0, 110.0), (DAY23, 99.0, 98.0)])
    [revision] = read_revisions(ledger / "revisions.csv")
    assert (revision.kind, revision.field, revision.session) == ("return", "ret", D23)
    assert float(revision.vendor_value) == pytest.approx(-0.02)


def test_a_dividend_posted_after_the_seal_is_added_to_the_level_and_not_to_the_row(tmp_path):
    ledger = _prices(tmp_path, 22, [(DAY21, 100.0, 100.0), (DAY22, 98.0, 98.0)])
    assert _levels(ledger)[D22] == pytest.approx(98.0)
    late = [(DAY21, 100.0, 98.0), (DAY22, 98.0, 98.0), (DAY23, 98.0, 98.0)]
    ledger = _prices(tmp_path, 23, late, dividends=[(DAY22, 2.0)])
    sealed = {row.session: row.ret for row in read_table(ledger / "returns.csv", SealedReturn)}
    assert sealed[D22] == pytest.approx(-0.02)
    assert _levels(ledger)[D22] == pytest.approx(100.0)
    assert _levels(ledger)[D23] == pytest.approx(100.0)
    [revision] = read_revisions(ledger / "revisions.csv")
    assert (revision.kind, revision.session) == ("return", D22)


def test_a_dividend_already_in_the_return_is_not_added_twice(tmp_path):
    rows = [(DAY21, 100.0, 98.0), (DAY22, 98.0, 98.0)]
    ledger = _prices(tmp_path, 22, rows, dividends=[(DAY22, 2.0)])
    ledger = _prices(tmp_path, 23, [*rows, (DAY23, 98.0, 98.0)], dividends=[(DAY22, 2.0)])
    assert _levels(ledger)[D22] / _levels(ledger)[D21] == pytest.approx(1.0)


def test_a_late_dividend_on_an_empty_session_counts_once_in_each_level(tmp_path):
    _prices(tmp_path, 22, [(DAY21, 100.0, 100.0), (DAY22, 98.0, 98.0)])
    skipped = [(DAY21, 100.0, 98.0), (DAY22, None, None), (DAY23, 98.0, 98.0)]
    ledger = _prices(tmp_path, 23, skipped, dividends=[(DAY22, 2.0)])
    assert _levels(ledger)[D22] == pytest.approx(100.0)
    assert _levels(ledger)[D23] == pytest.approx(100.0)


AFTER_CLOSE = datetime(2026, 12, 24, 0, 5, tzinfo=UTC)


def test_a_pull_is_refused_when_one_symbol_lacks_the_newest_session():
    whole = _yahoo([(DAY22, 1.0, 1.0), (DAY23, 1.0, 1.0)])
    with pytest.raises(ValueError, match="2026-12-23 bar yet for BBB"):
        check_daily([whole, _yahoo([(DAY22, 1.0, 1.0)], symbol="BBB")], AFTER_CLOSE)
    # Every symbol is listed for the 23rd and none has a price.
    with pytest.raises(ValueError, match="AAA"):
        check_daily([_yahoo([(DAY22, 1.0, 1.0), (DAY23, None, None)])], AFTER_CLOSE)
    assert check_daily([whole], AFTER_CLOSE) == []


def test_an_older_empty_session_is_named_and_the_pull_goes_on():
    payload = _yahoo([(DAY21, 1.0, 1.0), (DAY22, None, None), (DAY23, 1.0, 1.0)])
    [notice] = check_daily([payload], AFTER_CLOSE)
    assert "2026-12-22 empty for 1 of 1" in notice


def _fear(points: list[tuple[date, float]]) -> bytes:
    data = [
        {"x": datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp() * 1000, "y": y, "rating": "fear"}
        for d, y in points
    ]
    return json.dumps({"fear_and_greed_historical": {"data": data}}).encode()


def test_a_fear_reading_is_sealed_once_a_later_day_has_one(tmp_path):
    # Before the rule: the newest day was sealed the same evening.
    ledger = _seal(tmp_path, 22, [("raw/cnn/fear_greed.json", _fear([(D21, 40.0), (D22, 44.0)]))])
    assert [row.session for row in read_table(ledger / "fear.csv", SealedFear)] == [D21, D22]
    d24, d28 = date(2026, 12, 24), date(2026, 12, 28)
    pull = _fear([(D21, 40.0), (D22, 44.0), (D23, 48.0), (d24, 50.0)])
    ledger = _seal(tmp_path, 24, [("raw/cnn/fear_greed.json", pull)])
    assert [row.session for row in read_table(ledger / "fear.csv", SealedFear)] == [D21, D22, D23]
    pull = _fear([(D23, 48.0), (d24, 53.0), (d28, 55.0)])
    ledger = _seal(tmp_path, 28, [("raw/cnn/fear_greed.json", pull)])
    assert read_table(ledger / "fear.csv", SealedFear)[-1].score == 53.0
    assert read_revisions(ledger / "revisions.csv") == []


YIELDS = b'Date,"10 Yr"\n12/31/2026,5.03\n'


@pytest.mark.parametrize("new_year", [b"", b'Date,"10 Yr"\n'])
def test_an_empty_new_year_yield_file_does_not_stop_the_seal(tmp_path, new_year):
    ledger = _seal(tmp_path, 24, [("raw/treasury/2026.csv", YIELDS), ("raw/treasury/2027.csv", new_year)])
    assert (ledger / "yields.csv").read_text().count("DGS10") == 1
    with pytest.raises(ValueError, match="no yields"):
        _seal(tmp_path, 25, [("raw/treasury/2027.csv", new_year)])


def test_a_new_year_yield_file_that_is_not_published_is_skipped(tmp_path, monkeypatch):
    configs = tmp_path / "configs"
    configs.mkdir()
    source = Path(__file__).parent.parent / "configs"
    for name in ("study.toml", "universe.toml"):
        (configs / name).write_text((source / name).read_text())
    ledger = tmp_path / "data" / "ledger"
    ledger.mkdir(parents=True)
    (ledger / "yields.csv").write_text(
        "series,session,value,snapshot_id,sealed_at\nDGS10,2026-12-31,5.03,x,2027-01-01T00:05:00Z\n"
    )
    bar = _yahoo([(DAY22, 1.0, 1.0), (DAY23, 1.0, 1.0)])
    missing = {"2027"}

    def fetch(url, *, headers):
        if "cnn" in url:
            return _fear([(D21, 40.0), (D22, 44.0), (D23, 48.0)])
        if "treasury" not in url:
            return bar
        year = next(y for y in ("2026", "2027") if f"/{y}/" in url)
        if year in missing:
            raise urllib.error.HTTPError(url, 404, "missing", hdrs=None, fp=None)
        return YIELDS

    monkeypatch.setattr(pipeline, "fetch_bytes", fetch)
    now = datetime(2027, 1, 5, 0, 5, tzinfo=UTC)
    snapshot = pull_snapshot(tmp_path, now=now, pause=lambda _seconds: None)
    assert [path.name for path in (snapshot / "raw" / "treasury").iterdir()] == ["2026.csv"]
    missing.add("2026")
    with pytest.raises(urllib.error.HTTPError):
        pull_snapshot(tmp_path, now=now.replace(minute=6), pause=lambda _seconds: None)


def test_the_ledger_replays_from_its_snapshots_and_a_changed_row_is_found(tmp_path):
    _prices(tmp_path, 22, [(DAY21, 100.0, 100.0), (DAY22, 110.0, 110.0)])
    ledger = _prices(tmp_path, 23, [(DAY22, 110.0, 110.0), (DAY23, 99.0, 99.0)])
    assert verify_replay(tmp_path) == 2
    # Someone edits a row and rewrites the manifest beside it. The hashes agree; the replay does not.
    (ledger / "bars.csv").write_text((ledger / "bars.csv").read_text().replace("110.0", "120.0"))
    manifest = json.loads((ledger / "manifest.json").read_text())
    manifest["files"]["bars.csv"] = pipeline.sha256_bytes((ledger / "bars.csv").read_bytes())
    (ledger / "manifest.json").write_text(json.dumps(manifest))
    pipeline.verify_ledger(ledger)
    with pytest.raises(ValueError, match="bars.csv"):
        verify_replay(tmp_path)


def test_sealing_every_snapshot_again_changes_nothing(tmp_path):
    _prices(tmp_path, 22, [(DAY21, 100.0, 100.0), (DAY22, 98.0, 98.0)])
    late = [(DAY21, 100.0, 98.0), (DAY22, 98.0, 98.0), (DAY23, 98.0, 98.0)]
    ledger = _prices(tmp_path, 23, late, dividends=[(DAY22, 2.0)])
    before = {path.name: path.read_bytes() for path in ledger.iterdir()}
    seal_all(tmp_path)
    assert {path.name: path.read_bytes() for path in ledger.iterdir()} == before


@pytest.mark.parametrize(
    "error", [TimeoutError("read"), ConnectionResetError("reset"), http.client.IncompleteRead(b"")]
)
def test_a_dropped_connection_is_retried(error):
    calls = []

    def opener(url, headers, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise error
        return b"ok"

    assert fetch_bytes("http://example.test", headers={}, opener=opener, pause=lambda _s: None) == b"ok"


def test_a_split_the_vendor_has_not_applied_yet_is_refused():
    sealed = {"AAA": D22}
    before = (DAY22, 100.0, 100.0)
    # Ten new shares for one, and the older close is still per old share.
    with pytest.raises(ValueError, match="AAA 2026-12-23 closed at 10 after 100"):
        check_splits([_yahoo([before, (DAY23, 10.0, 10.0)])], AFTER_CLOSE, sealed)
    # A listed 3-for-2 split is caught although the fall alone is not extreme.
    with pytest.raises(ValueError, match="split"):
        check_splits([_yahoo([before, (DAY23, 67.0, 67.0)], splits=[(DAY23, 1.5)])], AFTER_CLOSE, sealed)
    # The same splits once the vendor has rescaled the older close.
    applied = _yahoo([(DAY22, 10.0, 10.0), (DAY23, 10.2, 10.2)], splits=[(DAY23, 10)])
    check_splits([applied], AFTER_CLOSE, sealed)
    # A large fall with no split, a real one confirmed by hand, and one that was sealed long ago.
    check_splits([_yahoo([before, (DAY23, 60.0, 60.0)])], AFTER_CLOSE, sealed)
    halved = _yahoo([before, (DAY23, 45.0, 45.0)])
    check_splits([halved], AFTER_CLOSE, sealed, ("AAA 2026-12-23",))
    check_splits([halved], AFTER_CLOSE, {"AAA": D23})


def test_a_dividend_posted_late_and_after_a_split_is_put_on_the_sealed_share_count(tmp_path):
    # 20 a share went ex on the 22nd at 1,000 and was not listed. Ten-for-one on the 23rd.
    _prices(tmp_path, 22, [(DAY21, 1000.0, 1000.0), (DAY22, 980.0, 980.0)])
    split = [(DAY21, 100.0, 98.0), (DAY22, 98.0, 98.0), (DAY23, 98.0, 98.0)]
    ledger = _prices(tmp_path, 23, split, dividends=[(DAY22, 2.0)])
    assert _levels(ledger)[D22] == pytest.approx(1000.0)
    assert _levels(ledger)[D23] == pytest.approx(1000.0)


def _write(root: Path, day: int, files: list[tuple[str, bytes]]) -> Path:
    sid = f"202612{day + 1}T000500Z"
    directory = root / "data" / "snapshots" / sid
    write_snapshot(
        directory,
        [(path, "http://example.test", payload) for path, payload in files],
        {"snapshot_id": sid, "pulled_at": f"2026-12-{day + 1}T00:05:00Z"},
    )
    return directory


def test_a_snapshot_whose_seal_was_interrupted_is_sealed_before_the_next(tmp_path):
    _prices(tmp_path, 21, [(DAY21, 100.0, 100.0)])
    _write(tmp_path, 22, [("raw/yahoo/AAA.json", _yahoo([(DAY21, 100.0, 100.0), (DAY22, 110.0, 110.0)]))])
    later = _yahoo([(DAY21, 100.0, 100.0), (DAY22, 111.0, 111.0), (DAY23, 99.0, 99.0)])
    _write(tmp_path, 23, [("raw/yahoo/AAA.json", later)])
    seal_pending(tmp_path)
    bars = {row.session: row for row in read_table(tmp_path / "data" / "ledger" / "bars.csv", SealedBar)}
    assert (bars[D22].close, bars[D22].snapshot_id) == (110.0, "20261223T000500Z")
    assert verify_replay(tmp_path) == 3


def test_an_edited_ledger_stops_the_next_seal(tmp_path):
    ledger = _prices(tmp_path, 22, [(DAY21, 100.0, 100.0), (DAY22, 110.0, 110.0)])
    (ledger / "bars.csv").write_text((ledger / "bars.csv").read_text().replace("110.0", "120.0"))
    with pytest.raises(ValueError, match="hash mismatch: bars.csv"):
        _prices(tmp_path, 23, [(DAY22, 110.0, 110.0), (DAY23, 99.0, 99.0)])


def test_a_seal_that_fails_while_writing_leaves_the_ledger_as_it_was(tmp_path, monkeypatch):
    ledger = _prices(tmp_path, 22, [(DAY21, 100.0, 100.0), (DAY22, 110.0, 110.0)])
    before = {path.name: path.read_bytes() for path in ledger.iterdir()}

    def full(*_args, **_kwargs):
        raise OSError("no space left on device")

    monkeypatch.setattr(pipeline, "write_manifest", full)
    with pytest.raises(OSError):
        _prices(tmp_path, 23, [(DAY22, 110.0, 110.0), (DAY23, 99.0, 99.0)])
    assert {path.name: path.read_bytes() for path in ledger.iterdir()} == before


def test_a_pull_the_seal_could_not_read_leaves_no_snapshot(tmp_path, monkeypatch):
    configs = tmp_path / "configs"
    configs.mkdir()
    for name in ("study.toml", "universe.toml"):
        (configs / name).write_text((Path(__file__).parent.parent / "configs" / name).read_text())

    def fetch(url, *, headers):
        if "cnn" in url:
            return _fear([(D22, 44.0), (D23, 48.0)])
        if "treasury" in url:
            return b'Date,"10 Yr","40 Yr"\n12/23/2026,5.03,5.5\n'
        return _yahoo([(DAY22, 1.0, 1.0), (DAY23, 1.0, 1.0)])

    monkeypatch.setattr(pipeline, "fetch_bytes", fetch)
    with pytest.raises(ValueError, match="40 Yr"):
        pull_snapshot(tmp_path, now=AFTER_CLOSE, pause=lambda _seconds: None)
    assert not list((tmp_path / "data" / "snapshots").glob("*"))


def test_a_holiday_row_does_not_make_the_day_before_it_final(tmp_path):
    d24, d25 = date(2026, 12, 24), date(2026, 12, 25)
    day24 = DAY23 + 86400
    pull = [
        ("raw/yahoo/AAA.json", _yahoo([(DAY23, 1.0, 1.0), (day24, 1.0, 1.0)])),
        ("raw/cnn/fear_greed.json", _fear([(D23, 48.0), (d24, 50.0), (d25, 50.0)])),
    ]
    ledger = _seal(tmp_path, 25, pull)
    assert [row.session for row in read_table(ledger / "fear.csv", SealedFear)] == [D23]


def test_the_vendors_rounding_does_not_log_a_restated_return_again(tmp_path):
    for day, close in ((22, 100.0), (23, 98.0), (24, 98.0001), (25, 98.0002)):
        ledger = _prices(tmp_path, day, [(DAY21, 100.0, close), (DAY22, 100.0, 100.0)])
    assert len(read_revisions(ledger / "revisions.csv")) == 1
