import json
import urllib.error
from datetime import UTC, date, datetime
from pathlib import Path

from bubble.edgar import parse_concept, parse_splits, parse_tickers, sec_contact, split_concept_path
from bubble.ledger import read_revisions, read_table, seal_facts
from bubble.pipeline import pull_snapshot, seal_snapshot
from bubble.snapshot import write_snapshot
from bubble.types import SealedFact, SealedSplit

CONTACT = "someone@example.test"


def _concept(tag: str, rows: list[dict], *, taxonomy: str = "us-gaap", unit: str = "USD") -> bytes:
    return json.dumps(
        {"cik": 1, "taxonomy": taxonomy, "tag": tag, "entityName": "AAA Corp", "units": {unit: rows}}
    ).encode()


def _row(start, end, val, accn, filed, form="10-Q", fy=2024, fp="Q1"):
    row = {"end": end, "val": val, "accn": accn, "fy": fy, "fp": fp, "form": form, "filed": filed}
    if start:
        row["start"] = start
    return row


def test_a_concept_keeps_every_filing_that_reported_a_period():
    payload = _concept(
        "Revenues",
        [
            _row("2024-01-01", "2024-03-31", 100, "A-1", "2024-04-30"),
            # The next year's 10-Q reports the same quarter as a comparative.
            _row("2024-01-01", "2024-03-31", 101, "A-2", "2025-04-30", fy=2025),
            # Before facts_from: not kept.
            _row("2018-01-01", "2018-03-31", 50, "A-0", "2018-04-30", fy=2018),
        ],
    )
    facts = parse_concept(payload, ticker="AAA", facts_from=date(2020, 1, 1))
    assert [(f.accn, f.value, f.filed) for f in facts] == [
        ("A-1", 100.0, date(2024, 4, 30)),
        ("A-2", 101.0, date(2025, 4, 30)),
    ]
    assert facts[0].start == date(2024, 1, 1) and facts[0].unit == "USD"


def test_a_point_in_time_fact_has_no_start():
    payload = _concept(
        "EntityCommonStockSharesOutstanding",
        [_row(None, "2024-04-20", 2_500_000, "A-1", "2024-04-30")],
        taxonomy="dei",
        unit="shares",
    )
    (fact,) = parse_concept(payload, ticker="AAA", facts_from=date(2020, 1, 1))
    assert fact.start is None and fact.unit == "shares" and fact.taxonomy == "dei"


def test_tickers_and_paths():
    payload = json.dumps(
        {"0": {"cik_str": 1045810, "ticker": "NVDA", "title": "NVIDIA CORP"}}
    ).encode()
    assert parse_tickers(payload) == {"NVDA": 1045810}
    assert split_concept_path("raw/sec/NVDA/us-gaap.Revenues.json") == ("NVDA", "us-gaap", "Revenues")
    assert sec_contact({}) is None
    assert sec_contact({"BUBBLE_SEC_CONTACT": "  "}) is None
    assert sec_contact({"BUBBLE_SEC_CONTACT": CONTACT}) == CONTACT


def test_splits_are_read_from_the_chart_events():
    payload = json.dumps(
        {
            "chart": {
                "result": [
                    {
                        "events": {
                            # 2024-06-10 09:30 ET.
                            "splits": {
                                "1718026200": {"date": 1718026200, "numerator": 10.0, "denominator": 1.0}
                            }
                        }
                    }
                ]
            }
        }
    ).encode()
    (split,) = parse_splits(payload, symbol="NVDA")
    assert split.session == date(2024, 6, 10)
    assert split.numerator / split.denominator == 10.0


def test_a_fact_is_sealed_once_and_a_changed_value_is_a_revision():
    facts = parse_concept(
        _concept("Revenues", [_row("2024-01-01", "2024-03-31", 100, "A-1", "2024-04-30")]),
        ticker="AAA",
        facts_from=date(2020, 1, 1),
    )
    sealed, revisions = seal_facts([], facts, "s1", "2024-05-01T00:00:00Z")
    assert len(sealed) == 1 and not revisions
    changed = parse_concept(
        _concept("Revenues", [_row("2024-01-01", "2024-03-31", 99, "A-1", "2024-04-30")]),
        ticker="AAA",
        facts_from=date(2020, 1, 1),
    )
    again, revisions = seal_facts(sealed, changed, "s2", "2024-06-01T00:00:00Z")
    assert again[0].value == 100.0 and again[0].snapshot_id == "s1"
    assert [(r.kind, r.field, r.sealed_value, r.vendor_value) for r in revisions] == [
        ("fact", "value", "100.000000", "99.000000")
    ]
    assert revisions[0].session == date(2024, 3, 31)


def _root(tmp_path: Path) -> Path:
    (tmp_path / "configs").mkdir()
    repo = Path(__file__).resolve().parents[1]
    study = (repo / "configs" / "study.toml").read_text()
    (tmp_path / "configs" / "study.toml").write_text(study)
    (tmp_path / "configs" / "universe.toml").write_text(
        '[[constituent]]\nticker = "AAA"\nname = "AAA Corp"\nsleeve = "circle"\nreason = "test"\n\n'
        '[[constituent]]\nticker = "PRIV"\nname = "Private Co"\nsleeve = "circle"\nreason = "test"\n\n'
        '[[benchmark]]\nticker = "SPY"\nname = "SPY"\ngroup = "equity"\nreason = "test"\n'
    )
    return tmp_path


def test_an_sec_pull_stores_payloads_notes_absent_concepts_and_never_the_contact(tmp_path: Path):
    root = _root(tmp_path)
    seen_agents = []

    def opener(url, headers, timeout):
        seen_agents.append(headers["User-Agent"])
        if url.endswith("company_tickers.json"):
            return json.dumps({"0": {"cik_str": 7, "ticker": "AAA", "title": "AAA"}}).encode()
        if url.endswith("/us-gaap/Revenues.json"):
            return _concept("Revenues", [_row("2024-01-01", "2024-03-31", 100, "A-1", "2024-04-30")])
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    directory = pull_snapshot(
        root,
        now=datetime(2024, 6, 1, 12, tzinfo=UTC),
        pause=lambda seconds: None,
        prices=False,
        sec="always",
        environ={"BUBBLE_SEC_CONTACT": CONTACT},
        opener=opener,
    )
    assert all(CONTACT in agent for agent in seen_agents)
    for path in directory.rglob("*"):
        if path.is_file():
            assert CONTACT not in path.read_text(errors="ignore")
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest["sec"]["ciks"] == {"AAA": 7}
    assert manifest["sec"]["not_at_sec"] == ["PRIV"]
    assert "AAA us-gaap:NetIncomeLoss" in manifest["sec"]["absent"]
    assert "CIK0000000007" in manifest["files"][0]["url"]

    ledger = root / "data" / "ledger"
    seal_snapshot(directory, ledger)
    facts = read_table(ledger / "facts.csv", SealedFact)
    assert [(f.ticker, f.tag, f.value) for f in facts] == [("AAA", "Revenues", 100.0)]
    # Sealing the same snapshot again adds nothing.
    seal_snapshot(directory, ledger)
    assert len(read_table(ledger / "facts.csv", SealedFact)) == 1
    assert read_revisions(ledger / "revisions.csv") == []


def test_without_a_contact_sec_is_skipped(tmp_path: Path, capsys):
    root = _root(tmp_path)
    try:
        pull_snapshot(
            root,
            now=datetime(2024, 6, 1, 12, tzinfo=UTC),
            pause=lambda seconds: None,
            prices=False,
            sec="always",
            environ={},
            opener=lambda *args: (_ for _ in ()).throw(AssertionError("no request without a contact")),
        )
    except SystemExit as exc:
        assert "nothing to pull" in str(exc)
    assert "set BUBBLE_SEC_CONTACT" in capsys.readouterr().out


def test_splits_in_a_daily_payload_are_sealed(tmp_path: Path):
    payload = json.dumps(
        {
            "chart": {
                "result": [
                    {
                        "meta": {"symbol": "AAA"},
                        # 2024-06-07 and 2024-06-10, 09:30 ET.
                        "timestamp": [1717767000, 1718026200],
                        "events": {
                            "splits": {"1718026200": {"date": 1718026200, "numerator": 4, "denominator": 1}}
                        },
                        "indicators": {
                            "quote": [
                                {
                                    "open": [40.0, 10.0],
                                    "high": [40.0, 10.0],
                                    "low": [40.0, 10.0],
                                    "close": [40.0, 10.0],
                                    "volume": [1, 1],
                                }
                            ],
                            "adjclose": [{"adjclose": [10.0, 10.0]}],
                        },
                    }
                ],
                "error": None,
            }
        }
    ).encode()
    snapshot = tmp_path / "snap"
    write_snapshot(
        snapshot,
        [("raw/yahoo/AAA.json", "http://example.test/AAA", payload)],
        {"snapshot_id": "snap", "pulled_at": "2024-06-11T00:00:00Z"},
    )
    seal_snapshot(snapshot, tmp_path / "ledger")
    (split,) = read_table(tmp_path / "ledger" / "splits.csv", SealedSplit)
    assert (split.symbol, split.session, split.numerator) == ("AAA", date(2024, 6, 10), 4.0)
