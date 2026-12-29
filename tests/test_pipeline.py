"""The commands from end to end: one pull of made-up data, sealed, measured and checked."""

import csv
import json
import tomllib
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest

import bubble
from bubble import pipeline
from bubble.pipeline import main, seal_snapshot, snapshot_dirs

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo("America/New_York")
# 19:05 in New York on Wednesday 23 December 2026.
NOW = datetime(2026, 12, 24, 0, 5, tzinfo=UTC)
FIRST, LAST = date(2026, 9, 1), date(2026, 12, 23)
SESSIONS = [
    day
    for day in (FIRST + timedelta(days=n) for n in range((LAST - FIRST).days + 1))
    if day.weekday() < 5
]

PULL = pipeline.pull_snapshot

STUDY = """
[window]
history_start = "2026-09-01"
index_start = "2026-09-01"

[index]
name = "Test Index"
title = "Test Ledger"
weighting = "equal"
rebalance = "month_end"
base_level = 100.0

[vendors]
yahoo = "https://prices.test/{symbol}?period1={period1}&period2={period2}"
yahoo_intraday = "https://bars.test/{symbol}?period1={period1}&period2={period2}&interval={interval}"
treasury = "https://yields.test/{year}"
fear_greed = "https://fear.test/{start}"

[explosive]
window_sessions = 20
min_episode_sessions = 3
reps = 50
wild_reps = 50
benchmarks = ["SPY"]
stretch_sessions = 20

[report]
# The made-up yield file has no 3-month column, so that series has nothing to report.
highlight_yields = ["DGS3MO", "DGS10"]
equity_benchmarks = ["SPY"]
sector_benchmarks = []
bond_etfs = []
trailing_sessions = [1, 5]
fear_forward_sessions = 5
"""

UNIVERSE = """
[[constituent]]
ticker = "AAA"
name = "Aaa"
sleeve = "circle"
reason = "It grows by 1% a session."

[[constituent]]
ticker = "BBB"
name = "Bbb"
sleeve = "capacity"
reason = "It alternates between two prices."

[[benchmark]]
ticker = "SPY"
name = "SPDR S&P 500"
group = "us_equity"
reason = "The market."
"""


def _close(symbol: str, n: int) -> float:
    return {"AAA": 100 * 1.01**n, "BBB": 50.0 + 2 * (n % 2), "SPY": 400.0 + n}[symbol]


def _chart(symbol: str, stamps: list[int], closes: list[float]) -> bytes:
    quote = {key: closes for key in ("open", "high", "low", "close")}
    indicators = {
        "quote": [{**quote, "volume": [10] * len(closes)}],
        "adjclose": [{"adjclose": closes}],
    }
    result = {"meta": {"symbol": symbol}, "timestamp": stamps, "indicators": indicators}
    return json.dumps({"chart": {"result": [result], "error": None}}).encode()


def _stamp(day: date, hour: int, minute: int) -> int:
    return int(datetime(day.year, day.month, day.day, hour, minute, tzinfo=NY).timestamp())


def _fetch(url: str, *, headers: dict) -> bytes:
    """Answer as each vendor does."""
    parts = urlsplit(url)
    symbol = parts.path.strip("/")
    if parts.netloc == "prices.test":
        start = int(parse_qs(parts.query)["period1"][0])
        rows = [(_stamp(day, 9, 30), _close(symbol, n)) for n, day in enumerate(SESSIONS)]
        rows = [row for row in rows if row[0] >= start]
        return _chart(symbol, [row[0] for row in rows], [row[1] for row in rows])
    if parts.netloc == "bars.test":
        rows = [
            (_stamp(day, 9, minute), _close(symbol, n))
            for n, day in list(enumerate(SESSIONS))[-2:]
            for minute in (30, 45)
        ]
        return _chart(symbol, [row[0] for row in rows], [row[1] for row in rows])
    if parts.netloc == "yields.test":
        lines = [f"{day:%m/%d/%Y},{4 + n / 100:.2f}" for n, day in enumerate(SESSIONS)]
        return "\n".join(['Date,"10 Yr"', *reversed(lines)]).encode()
    midnights = [datetime(day.year, day.month, day.day, tzinfo=UTC).timestamp() * 1000 for day in SESSIONS]
    data = [{"x": stamp, "y": 40.0, "rating": "fear"} for stamp in midnights]
    return json.dumps({"fear_and_greed_historical": {"data": data}}).encode()


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    """An empty copy of the repository, with vendors that answer from memory at a fixed time."""
    (tmp_path / "configs").mkdir()
    (tmp_path / "configs" / "study.toml").write_text(STUDY)
    (tmp_path / "configs" / "universe.toml").write_text(UNIVERSE)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "index.html").write_text((ROOT / "docs" / "index.html").read_text())
    monkeypatch.setattr(pipeline, "fetch_bytes", _fetch)
    _pull_at(monkeypatch, NOW)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _pull_at(monkeypatch, now: datetime) -> None:
    def pull(root: Path) -> Path:
        return PULL(root, now=now, pause=lambda _seconds: None)

    monkeypatch.setattr(pipeline, "pull_snapshot", pull)


def _expected_level() -> float:
    """The index by hand: buy equal dollars at the base and again at each month's last close."""
    value = 100.0
    units = {symbol: value / 2 / _close(symbol, 0) for symbol in ("AAA", "BBB")}
    for n, day in enumerate(SESSIONS):
        value = sum(held * _close(symbol, n) for symbol, held in units.items())
        if n + 1 < len(SESSIONS) and SESSIONS[n + 1].month != day.month:
            units = {symbol: value / 2 / _close(symbol, n) for symbol in units}
    return value


def test_one_command_pulls_seals_measures_and_writes_every_output(repo, capsys):
    main(["all"])
    assert "ledger hashes match" in capsys.readouterr().out

    level = _expected_level()
    with (repo / "results" / "index_daily.csv").open(newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert [row["session"] for row in rows] == [day.isoformat() for day in SESSIONS]
    assert float(rows[-1]["level"]) == pytest.approx(level, abs=1e-4)

    site = json.loads((repo / "docs" / "data" / "site.json").read_text())
    assert site["meta"]["last"] == LAST.isoformat()
    assert site["meta"]["snapshots"] == ["20261224T000500Z"]
    assert site["meta"]["counts"]["bars"] == 3 * len(SESSIONS)
    assert site["meta"]["counts"]["returns"] == 3 * (len(SESSIONS) - 1)
    # The page and the reports round the same number, so they show the same return.
    assert site["index"][-1] == pytest.approx(level, abs=1e-4)
    # A yield with nothing sealed is left out of the page's table.
    assert [row["series"] for row in site["rates"]["changes"]] == ["DGS10"]

    page = (repo / "docs" / "index.html").read_text()
    assert f"${level:,.2f}</span> at the close on 23 Dec 2026." in page
    assert "<title>Test Ledger:" in page
    for name in ("summary", "recent", "explosive", "sql", "exploration"):
        assert (repo / "results" / f"{name}.md").stat().st_size > 0

    main(["verify", "--replay"])
    assert "1 snapshots replay to the same ledger" in capsys.readouterr().out


def test_analyzing_the_same_ledger_again_writes_the_same_files(repo):
    main(["all"])

    def outputs() -> dict[str, bytes]:
        paths = [path for name in ("results", "docs") for path in (repo / name).rglob("*") if path.is_file()]
        return {str(path): path.read_bytes() for path in paths}

    first = outputs()
    main(["analyze"])
    assert outputs() == first


def test_an_edited_ledger_fails_verify_with_the_file_named(repo):
    main(["snapshot"])
    main(["seal"])
    bars = repo / "data" / "ledger" / "bars.csv"
    bars.write_text(bars.read_text().replace("AAA,2026-09-01,100.0", "AAA,2026-09-01,101.0", 1))
    with pytest.raises(SystemExit, match=r"verify failed: .*bars\.csv"):
        main(["verify"])


def test_a_raw_file_that_no_longer_matches_its_hash_is_not_sealed(repo):
    main(["snapshot"])
    [snapshot] = snapshot_dirs(repo)
    raw = snapshot / "raw" / "yahoo" / "AAA.json"
    raw.write_bytes(raw.read_bytes().replace(b"100.0", b"101.0", 1))
    with pytest.raises(ValueError, match="hash mismatch"):
        seal_snapshot(snapshot, repo / "data" / "ledger")
    assert not (repo / "data" / "ledger" / "bars.csv").exists()


def test_a_pull_that_was_cut_off_is_not_a_snapshot(repo):
    main(["snapshot"])
    [whole] = snapshot_dirs(repo)
    whole.rename(whole.with_name(whole.name + ".part"))
    assert snapshot_dirs(repo) == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        # The vendor has not split-adjusted the earlier closes.
        (lambda closes: [*closes[:-1], closes[-1] / 10], "looks like a split"),
        # The vendor has no price yet for the newest session.
        (lambda closes: [*closes[:-1], None], "2026-12-23"),
    ],
)
def test_a_pull_that_would_seal_a_wrong_price_is_refused(repo, monkeypatch, change, message):
    _pull_at(monkeypatch, NOW - timedelta(days=1))
    main(["snapshot"])
    main(["seal"])
    sealed = snapshot_dirs(repo)

    def fetch(url: str, *, headers: dict) -> bytes:
        payload = _fetch(url, headers=headers)
        if "prices.test/BBB" not in url:
            return payload
        block = json.loads(payload)["chart"]["result"][0]
        return _chart("BBB", block["timestamp"], change(block["indicators"]["quote"][0]["close"]))

    monkeypatch.setattr(pipeline, "fetch_bytes", fetch)
    _pull_at(monkeypatch, NOW)
    with pytest.raises(ValueError, match=message):
        main(["snapshot"])
    assert snapshot_dirs(repo) == sealed


def test_a_list_that_would_rewrite_published_levels_stops_the_analysis(repo):
    main(["all"])
    universe = repo / "configs" / "universe.toml"
    entry = UNIVERSE.split("[[constituent]]")[2].split("[[benchmark]]")[0]
    universe.write_text(UNIVERSE.replace("[[constituent]]" + entry, ""))
    before = (repo / "results" / "index_daily.csv").read_bytes()
    with pytest.raises(ValueError, match="BBB"):
        main(["analyze"])
    assert (repo / "results" / "index_daily.csv").read_bytes() == before


@pytest.mark.parametrize("argv", [[], ["verfiy"], ["verify", "--repaly"], ["snapshot", "--all"]])
def test_a_command_that_is_not_understood_does_nothing(repo, argv, capsys):
    with pytest.raises(SystemExit) as stop:
        main(argv)
    assert stop.value.code == 2
    assert "usage: bubble" in capsys.readouterr().err
    assert not (repo / "data").exists()


def test_the_command_says_when_it_is_run_in_the_wrong_place(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit):
        main(["verify"])
    assert "root of the repository" in capsys.readouterr().err


def test_the_version_is_the_same_everywhere():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert bubble.__version__ == project["version"]
