"""Companies that join, leave or change ticker after the ledger began."""

import json
import urllib.error
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from bubble import pipeline
from bubble.config import Name, load_study, load_universe
from bubble.index import equal_weight_index
from bubble.measure import measure
from bubble.members import check_members, check_published, follow_renames, spans
from bubble.pipeline import check_daily, pull_plan, pull_snapshot
from bubble.report import render_summary
from bubble.sql import build_database
from bubble.types import SealedBar

ROOT = Path(__file__).resolve().parents[1]
FIRST, LATER = "20260102T000500Z", "20260211T000500Z"  # pulls of 1 Jan and 10 Feb, New York time
JAN29, JAN30, FEB2, FEB3 = (date(2026, 1, 29), date(2026, 1, 30), date(2026, 2, 2), date(2026, 2, 3))
FEB27, MAR2 = date(2026, 2, 27), date(2026, 3, 2)


def _bars(symbol: str, levels: dict[date, float], snapshot: str = FIRST) -> list[SealedBar]:
    return [SealedBar(symbol, day, px, px, px, px, px, 1, snapshot, "t") for day, px in levels.items()]


def _name(ticker: str, sleeve: str = "circle", **dates) -> Name:
    return Name(ticker, f"{ticker} Co", sleeve, "", **dates)


THREE = (
    _bars("AAA", {JAN29: 100, JAN30: 100, FEB2: 110, FEB3: 110, FEB27: 110, MAR2: 121})
    + _bars("BBB", {JAN29: 100, JAN30: 100, FEB2: 100, FEB3: 100, FEB27: 100, MAR2: 100})
    + _bars("CCC", {JAN29: 100, JAN30: 100, FEB2: 40})
)


def test_a_company_that_leaves_counts_through_its_last_day_and_its_weight_is_spread():
    names = [_name("AAA"), _name("BBB"), _name("CCC", left=FEB2)]
    points = equal_weight_index(THREE, ["AAA", "BBB", "CCC"], spans=spans(names))
    by_day = {point.session: point for point in points}
    # Its 60% fall on the last day counts in full.
    assert by_day[FEB2].ret == pytest.approx((0.10 + 0.0 - 0.60) / 3)
    # The rest keep the proportions they had: 110 to 100. Nothing before the exit changes.
    assert dict(by_day[FEB3].weights) == pytest.approx({"AAA": 110 / 210, "BBB": 100 / 210})
    assert by_day[FEB3].ret == pytest.approx(0)
    assert by_day[MAR2].ret == pytest.approx(0.05) and by_day[MAR2].n_names == 2
    before = equal_weight_index([b for b in THREE if b.session <= FEB2], ["AAA", "BBB", "CCC"])
    assert [p.level for p in points[:3]] == [p.level for p in before]


def test_a_company_added_later_enters_at_the_first_month_end_from_its_date():
    names = [_name("AAA"), _name("BBB"), _name("CCC", joined=FEB3)]
    bars = [b for b in THREE if b.symbol != "CCC"]
    bars += _bars("CCC", {JAN29: 10, JAN30: 20, FEB2: 30, FEB3: 40, FEB27: 50, MAR2: 100}, LATER)
    points = {p.session: p for p in equal_weight_index(bars, ["AAA", "BBB", "CCC"], spans=spans(names))}
    assert points[JAN29].n_names == points[FEB2].n_names == points[FEB27].n_names == 2
    assert points[MAR2].n_names == 3
    assert points[MAR2].ret == pytest.approx((0.10 + 0.0 + 1.0) / 3)


def test_a_group_whose_only_company_left_ends_instead_of_running_flat():
    points = equal_weight_index(THREE, ["CCC"], spans=spans([_name("CCC", left=FEB2)]))
    assert [point.session for point in points] == [JAN29, JAN30, FEB2]


BENCH = [Name("SPY", "S&P", "us_equity", "")]
LEDGER = THREE + _bars("SPY", {JAN29: 1, FEB2: 1})
ALL = [_name("AAA"), _name("BBB"), _name("CCC", left=FEB2)]


def test_the_list_as_it_stands_agrees_with_the_ledger():
    check_members(ALL, BENCH, LEDGER, date(2026, 2, 10))
    check_members(ALL, BENCH, [], date(2026, 2, 10))


@pytest.mark.parametrize(
    ("names", "message"),
    [
        (ALL[:2], "CCC has sealed prices but is not in configs/universe.toml"),
        ([*ALL[:2], _name("CCC", left=JAN30)], "CCC has a sealed close on 2026-02-02"),
        # Its record stops on 2 Feb and the index went on without it: the date can no longer go or move.
        ([_name("AAA"), _name("BBB"), _name("CCC")], "CCC's last sealed close is 2026-02-02"),
        ([_name("AAA"), _name("BBB"), _name("CCC", left=FEB27)], "went on without it from 2026-02-03"),
        ([_name("AAA", joined=JAN30), *ALL[1:]], "AAA has been in the ledger from the start"),
        ([*ALL, _name("DDD")], 'DDD needs a "from" date'),
        ([*ALL, _name("DDD", joined=JAN30)], "DDD was first pulled on 2026-02-10"),
        ([*ALL, _name("DDD", formerly=("ZZZ",))], "ZZZ has no sealed prices"),
    ],
)
def test_a_change_that_would_rewrite_the_past_is_refused(names, message):
    with pytest.raises(ValueError, match=message):
        check_members(names, BENCH, LEDGER, date(2026, 2, 10))


def test_a_later_company_cannot_be_backdated_once_its_first_pull_is_sealed():
    ledger = LEDGER + _bars("DDD", {JAN29: 5, MAR2: 5}, LATER)
    check_members([*ALL, _name("DDD", joined=FEB3)], BENCH, ledger, MAR2)
    with pytest.raises(ValueError, match="DDD was first pulled on 2026-02-10"):
        check_members([*ALL, _name("DDD", joined=JAN30)], BENCH, ledger, MAR2)


def test_a_start_date_cannot_move_once_the_company_has_entered():
    bars = [b for b in THREE if b.symbol != "CCC"] + _bars("CCC", {d: 5 for d in (FEB3, FEB27, MAR2)}, LATER)

    def index(joined):
        names = [_name("AAA"), _name("BBB"), _name("CCC", joined=joined)]
        return equal_weight_index(bars, ["AAA", "BBB", "CCC"], spans=spans(names))

    published = {point.session: point.n_names for point in index(FEB3)[:-1]}
    check_published(published, index(FEB3))
    check_published(published, index(MAR2))  # not entered yet, so it may still move
    published = {point.session: point.n_names for point in index(FEB3)}
    with pytest.raises(ValueError, match="published with 3 companies on 2026-03-02 and would now have 2"):
        check_published(published, index(MAR2))


def test_a_new_ticker_carries_on_from_the_old_ones_record():
    # The vendor shows the new ticker's whole history, on another scale and with a restated return.
    new = _bars("NEW", {JAN29: 50, JAN30: 49, FEB2: 20, FEB3: 22, FEB27: 24.2, MAR2: 24.2}, LATER)
    names = [_name("AAA"), _name("NEW", formerly=("CCC",))]
    check_members([*names, _name("BBB")], BENCH, LEDGER + new, MAR2)
    joined = {b.session: b for b in follow_renames(LEDGER + new, names) if b.symbol == "NEW"}
    assert [joined[d].adj_close for d in (JAN29, JAN30, FEB2)] == [100, 100, 40]
    assert joined[FEB3].adj_close == pytest.approx(44) and joined[FEB27].adj_close == pytest.approx(48.4)
    assert not [b for b in follow_renames(LEDGER + new, names) if b.symbol == "CCC"]
    # Before the first pull of the new ticker, the old record stands under its name.
    waiting = [b.adj_close for b in follow_renames(LEDGER, names) if b.symbol == "NEW"]
    assert waiting == [100, 100, 40]
    with pytest.raises(ValueError, match="NEW has no bar on 2026-02-02"):
        follow_renames(LEDGER + _bars("NEW", {FEB3: 22}, LATER), names)


def _universe(tmp_path: Path, extra: str) -> Path:
    path = tmp_path / "universe.toml"
    path.write_text('[[constituent]]\nticker = "AAA"\nname = "A"\nsleeve = "circle"\nreason = ""\n' + extra)
    return path


def test_the_dates_are_read_from_the_list(tmp_path):
    extra = 'from = 2026-02-03\nuntil = "2026-03-02"\nformerly = ["OLD"]\n'
    [row], _ = load_universe(_universe(tmp_path, extra))
    assert (row.joined, row.left, row.formerly) == (FEB3, MAR2, ("OLD",))


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ('from = "2026-03-02"\nuntil = "2026-02-03"\n', "leaves before it joins"),
        ('until = "2026-02-28"\n', "a weekend"),
        ('formerly = "OLD"\n', "a list"),
        ('formerly = ["AAA"]\n', "AAA is listed"),
        ('untill = "2026-03-02"\n', "unknown setting untill"),
        ('[[benchmark]]\nticker = "SPY"\nname = ""\ngroup = ""\nreason = ""\nformerly = []\n', "benchmark"),
    ],
)
def test_a_list_that_makes_no_sense_is_refused(tmp_path, extra, message):
    with pytest.raises(ValueError, match=message):
        load_universe(_universe(tmp_path, extra))


def test_the_measurement_keeps_a_company_that_left_and_says_until_when():
    study = replace(
        load_study(ROOT / "configs" / "study.toml"),
        index_start=JAN29,
        equity_benchmarks=("SPY",),
        sector_benchmarks=(),
        bond_etfs=(),
        highlight_yields=(),
    )
    names = [_name("AAA"), _name("BBB"), _name("CCC", "named", left=FEB2)]
    spy = _bars("SPY", {day: 1.0 for day in (JAN29, JAN30, FEB2, FEB3, FEB27, MAR2)})
    result = measure(THREE + spy, [], [], names, BENCH, study)
    rows = {row["symbol"]: row for row in result.constituents}
    assert rows["CCC"]["in_index_until"] == FEB2 and rows["AAA"]["in_index_until"] is None
    assert rows["CCC"]["return_since_anchor"] == pytest.approx(-0.6)
    assert [point.n_names for point in result.headline] == [3, 3, 3, 2, 2, 2]
    assert [point.session for point in result.sleeves["named"]] == [JAN29, JAN30, FEB2]
    text = render_summary(
        result, snapshot_id="s", n_bars=1, n_yields=0, n_fear=0, n_revisions=0, fear_horizon=5, title="T"
    )
    assert "| CCC | named | 2026-01-29 | 2026-01-30, until 2026-02-02 |" in text
    assert "| named | -60.0% | 0 |" in text


def test_an_episode_is_over_once_its_company_has_left(tmp_path):
    from bubble.explosive import critical_values, run_test

    table = critical_values(tmp_path / "cv.json", needed=40, window=12, reps=200, seed=1, min_sessions=3)
    days = [date.fromordinal(FEB2.toordinal() + i) for i in range(40)]
    series = [(day, 100 * 1.001 ** (i * i)) for i, day in enumerate(days)]
    held = run_test("CCC", series, table, min_sessions=3, through=days[-1])
    left = run_test("CCC", series, table, min_sessions=3, through=date.fromordinal(days[-1].toordinal() + 1))
    assert held.now == "rising" and left.now is None and left.episodes[-1].end == days[-1]


def _ledger_with(tmp_path: Path, last: dict[str, str]) -> Path:
    ledger = tmp_path / "data" / "ledger"
    ledger.mkdir(parents=True)
    rows = "".join(f"{s},{d},1,1,1,1,1,1,{FIRST},2026-01-02T00:05:00Z\n" for s, d in last.items())
    head = "symbol,session,open,high,low,close,adj_close,volume,snapshot_id,sealed_at\n"
    (ledger / "bars.csv").write_text(head + rows)
    return ledger


def test_a_company_is_not_asked_for_once_its_last_day_is_sealed(tmp_path):
    study = load_study(ROOT / "configs" / "study.toml")
    ledger = _ledger_with(tmp_path, {"AAA": "2026-02-02", "CCC": "2026-01-30"})
    now = datetime(2026, 2, 4, 0, 5, tzinfo=UTC)
    symbols = ["AAA", "CCC"]
    assert set(pull_plan(study, ledger, symbols, now, {"CCC": FEB2}).daily) == {"AAA"}
    still = pull_plan(study, ledger, symbols, now, {"CCC": FEB3})
    assert set(still.daily) == set(still.intraday) == {"AAA", "CCC"}


def _payload(symbol: str, stamps: list[int]) -> bytes:
    ones = [1.0] * len(stamps)
    quote = {**{key: ones for key in ("open", "high", "low", "close")}, "volume": [1] * len(stamps)}
    indicators = {"quote": [quote], "adjclose": [{"adjclose": ones}]}
    result = {"meta": {"symbol": symbol}, "timestamp": stamps, "indicators": indicators}
    return json.dumps({"chart": {"result": [result], "error": None}}).encode()


# 09:30 ET on Mon 2 and Tue 3 Feb 2026.
OPEN2, OPEN3 = 1770042600, 1770129000


def test_a_company_that_has_left_does_not_hold_up_the_pull_but_one_on_its_last_day_does():
    pull = [_payload("AAA", [OPEN2, OPEN3]), _payload("CCC", [OPEN2])]
    as_of = datetime(2026, 2, 4, 0, 5, tzinfo=UTC)
    assert check_daily(pull, as_of, {"CCC": FEB2}) == []
    for leaves in ({}, {"CCC": FEB3}):
        with pytest.raises(ValueError, match="CCC"):
            check_daily(pull, as_of, leaves)


def test_a_last_day_on_a_holiday_means_the_session_before_it():
    # 3 Feb stands in for a holiday: no symbol traded, and AAA is back on the 4th.
    pull = [_payload("AAA", [OPEN2, OPEN3 + 86400]), _payload("CCC", [OPEN2])]
    assert check_daily(pull, datetime(2026, 2, 5, 0, 5, tzinfo=UTC), {"CCC": FEB3}) == []


def test_a_ticker_the_vendor_dropped_after_its_last_day_is_skipped(tmp_path, monkeypatch):
    _ledger_with(tmp_path, {"AAA": "2026-01-30", "CCC": "2026-01-30"})
    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "study.toml").write_text((ROOT / "configs" / "study.toml").read_text())
    row = '[[constituent]]\nticker = "{}"\nname = "x"\nsleeve = "circle"\nreason = ""\n'

    asked = []

    def fetch(url, *, headers):
        asked.append(url)
        if "cnn" in url:
            points = [{"x": day * 1000, "y": 50.0, "rating": "neutral"} for day in (OPEN2, OPEN3)]
            return json.dumps({"fear_and_greed_historical": {"data": points}}).encode()
        if "treasury" in url:
            return b'Date,"10 Yr"\n02/03/2026,4.0\n'
        if "/CCC" in url:
            raise urllib.error.HTTPError(url, 404, "missing", hdrs=None, fp=None)
        return _payload("AAA", [OPEN2, OPEN3])

    monkeypatch.setattr(pipeline, "fetch_bytes", fetch)
    monkeypatch.setattr(pipeline, "parse_files", lambda *_args: None)
    now = datetime(2026, 2, 4, 0, 5, tzinfo=UTC)
    (configs / "universe.toml").write_text(row.format("AAA") + row.format("CCC") + 'until = "2026-02-02"\n')
    snapshot = pull_snapshot(tmp_path, now=now, pause=lambda _seconds: None)
    assert [path.name for path in (snapshot / "raw" / "yahoo").iterdir()] == ["AAA.json"]
    # The request stops at the end of its last day, so nothing after it can be sealed.
    end = int(datetime(2026, 2, 3, tzinfo=UTC).timestamp())
    assert any("/CCC" in url and f"period2={end}" in url for url in asked)
    # A company still in the index that the vendor does not know stops the pull.
    (configs / "universe.toml").write_text(row.format("AAA") + row.format("CCC"))
    with pytest.raises(urllib.error.HTTPError):
        pull_snapshot(tmp_path, now=now.replace(minute=6), pause=lambda _seconds: None)
    assert "/CCC" in asked[-1] and "interval=1d" in asked[-1]


def test_the_database_builds_the_same_index_after_an_exit_and_a_rename(tmp_path):
    from test_sql import _ledger

    _ledger(tmp_path)
    path = tmp_path / "configs" / "universe.toml"
    listed = path.read_text()
    whole = build_database(tmp_path)
    query = "SELECT session, level FROM index_daily ORDER BY session"
    before = whole.execute(query).fetchall()
    whole.close()
    days = [session for session, _ in before]
    changed = f'ticker = "BBB"\nformerly = ["AAA"]\nuntil = "{days[1]}"'
    path.write_text(listed.replace('ticker = "AAA"', changed, 1))
    after = build_database(tmp_path)
    [ticker] = after.execute("SELECT ticker FROM names WHERE index_until IS NOT NULL").fetchone()
    assert ticker == "BBB"
    assert after.execute(query).fetchall() == before[:2]
    held = "SELECT max(session) FROM index_weight WHERE ticker = 'BBB'"
    assert after.execute(held).fetchone()[0] == days[1]
