"""SEC EDGAR company facts, and stock splits from the vendor's chart payloads.

SEC asks every automated client to name a contact in its User-Agent. The contact is
read from the BUBBLE_SEC_CONTACT environment variable at pull time. It is not written
to a snapshot, a manifest, the ledger, or a log, so it never reaches the repository.
"""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from bubble.types import Fact, Split

CONTACT_VARIABLE = "BUBBLE_SEC_CONTACT"
PROJECT = "bubble-tracker (+https://github.com/Exios66/bubble-tracker)"
NY = ZoneInfo("America/New_York")


def sec_contact(environ=os.environ) -> str | None:
    """The contact SEC asks for, or None when it is not set."""
    value = environ.get(CONTACT_VARIABLE, "").strip()
    return value or None


def sec_headers(contact: str) -> dict[str, str]:
    return {"User-Agent": f"{PROJECT} {contact}", "Accept": "application/json"}


def parse_tickers(payload: bytes) -> dict[str, int]:
    """Ticker to CIK, from SEC's company_tickers.json. The first listing of a ticker wins."""
    body = json.loads(payload)
    out: dict[str, int] = {}
    for row in body.values():
        out.setdefault(str(row["ticker"]).upper(), int(row["cik_str"]))
    return out


def concept_path(ticker: str, taxonomy: str, tag: str) -> str:
    return f"raw/sec/{ticker}/{taxonomy}.{tag}.json"


def split_concept_path(path: str) -> tuple[str, str, str]:
    """raw/sec/NVDA/us-gaap.Revenues.json -> (NVDA, us-gaap, Revenues)."""
    _, _, ticker, name = path.split("/", 3)
    stem = name.removesuffix(".json")
    taxonomy, tag = stem.split(".", 1)
    return ticker, taxonomy, tag


def parse_concept(payload: bytes, *, ticker: str, facts_from: date) -> list[Fact]:
    """Every fact in one company-concept payload whose period ends on or after
    `facts_from`. One row per filing that reported the value: a 10-Q reports this
    quarter and the same quarter a year earlier, and both are kept, each with the
    accession number and date of the filing that carried it."""
    body = json.loads(payload)
    taxonomy = body["taxonomy"]
    tag = body["tag"]
    out: list[Fact] = []
    seen: set[tuple] = set()
    for unit, rows in sorted(body.get("units", {}).items()):
        for row in rows:
            end = date.fromisoformat(row["end"])
            if end < facts_from:
                continue
            start = date.fromisoformat(row["start"]) if row.get("start") else None
            fact = Fact(
                ticker=ticker,
                taxonomy=taxonomy,
                tag=tag,
                unit=unit,
                start=start,
                end=end,
                accn=row["accn"],
                value=float(row["val"]),
                form=row.get("form", ""),
                filed=date.fromisoformat(row["filed"]),
                fy=str(row.get("fy") or ""),
                fp=str(row.get("fp") or ""),
            )
            key = (fact.unit, fact.start, fact.end, fact.accn)
            # SEC lists a value twice when one filing tags it under two frames.
            if key in seen:
                continue
            seen.add(key)
            out.append(fact)
    return out


def parse_splits(payload: bytes, *, symbol: str) -> list[Split]:
    """Stock splits in a chart payload. The date is the New York session the split
    took effect, when the vendor began to show prices on the new basis."""
    body = json.loads(payload)
    result = (body.get("chart") or {}).get("result") or []
    if not result:
        return []
    events = (result[0].get("events") or {}).get("splits") or {}
    out = []
    for event in events.values():
        when = datetime.fromtimestamp(int(event["date"]), UTC).astimezone(NY).date()
        numerator = float(event["numerator"])
        denominator = float(event["denominator"])
        if numerator <= 0 or denominator <= 0:
            continue
        out.append(Split(symbol=symbol, session=when, numerator=numerator, denominator=denominator))
    return sorted(out, key=lambda row: row.session)
