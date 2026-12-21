"""Append-only ledger. The first sealed print of a key wins."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from dataclasses import asdict, fields
from datetime import date
from pathlib import Path
from typing import Any

from bubble.types import (
    Revision,
    SealedBar,
    SealedComponent,
    SealedFact,
    SealedFear,
    SealedIntradayBar,
    SealedReturn,
    SealedSplit,
    SealedYield,
)

BAR_FIELDS = ["symbol", "session", "open", "high", "low", "close", "adj_close", "volume"]
YIELD_FIELDS = ["series", "session", "value"]
FEAR_FIELDS = ["session", "score", "rating"]
COMPONENT_FIELDS = ["component", "session", "value", "rating"]
RETURN_FIELDS = ["symbol", "session", "prev_session", "ret"]

# Two pulls of the same session return differ by about 1e-6 because the vendor
# recomputes its adjusted closes to a few significant digits. A restatement
# larger than a tenth of a basis point is logged.
RETURN_TOLERANCE = 1e-5

# Fields written with more decimals than a price. A return is chained over
# every session, so six decimals would compound into the level.
_PRECISE = {"ret"}


def same_value(left: Any, right: Any, tolerance: float | None = None) -> bool:
    if tolerance is not None:
        return abs(float(left) - float(right)) <= tolerance
    if isinstance(left, float) or isinstance(right, float):
        return round(float(left), 6) == round(float(right), 6)
    return left == right


def _format(value: Any, name: str = "") -> str:
    if value is None:
        return ""
    if isinstance(value, float) and name in _PRECISE:
        return f"{value:.12f}"
    if isinstance(value, float):
        return f"{value:.6f}"
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def seal_rows(
    existing: list[Any],
    incoming: list[Any],
    *,
    key_fields: list[str],
    compare_fields: list[str],
    stamp,
    kind: str,
    key_name: str,
    snapshot_id: str,
    sealed_at: str,
    key_text: str | None = None,
    tolerances: dict[str, float] | None = None,
    key_of=None,
    session_of=None,
) -> tuple[list[Any], list[Revision]]:
    """Keep `existing`. Append unknown keys. Differences become revisions."""
    by_key = {tuple(getattr(row, name) for name in key_fields): row for row in existing}
    revisions: list[Revision] = []
    for row in incoming:
        key = tuple(getattr(row, name) for name in key_fields)
        old = by_key.get(key)
        if old is None:
            by_key[key] = stamp(row, snapshot_id, sealed_at)
            continue
        for field in compare_fields:
            old_value = getattr(old, field)
            new_value = getattr(row, field)
            if same_value(old_value, new_value, (tolerances or {}).get(field)):
                continue
            revisions.append(
                Revision(
                    kind=kind,
                    key=(
                        key_of(row)
                        if key_of is not None
                        else key_text
                        if key_text is not None
                        else str(getattr(row, key_name))
                    ),
                    session=session_of(row) if session_of is not None else row.session,
                    field=field,
                    sealed_value=_format(old_value, field),
                    vendor_value=_format(new_value, field),
                    snapshot_id=snapshot_id,
                    observed_at=sealed_at,
                )
            )
    ordered = [by_key[key] for key in sorted(by_key, key=_sortable)]
    return ordered, revisions


def _sortable(key: tuple) -> tuple:
    # A point-in-time fact has no start date. It sorts before any dated start.
    return tuple(date.min if value is None else value for value in key)


def _stamp_bar(row, snapshot_id: str, sealed_at: str) -> SealedBar:
    return SealedBar(**asdict(row), snapshot_id=snapshot_id, sealed_at=sealed_at)


def _stamp_yield(row, snapshot_id: str, sealed_at: str) -> SealedYield:
    return SealedYield(**asdict(row), snapshot_id=snapshot_id, sealed_at=sealed_at)


def _stamp_fear(row, snapshot_id: str, sealed_at: str) -> SealedFear:
    return SealedFear(**asdict(row), snapshot_id=snapshot_id, sealed_at=sealed_at)


def _stamp_component(row, snapshot_id: str, sealed_at: str) -> SealedComponent:
    return SealedComponent(**asdict(row), snapshot_id=snapshot_id, sealed_at=sealed_at)


def _stamp_intraday(row, snapshot_id: str, sealed_at: str) -> SealedIntradayBar:
    return SealedIntradayBar(**asdict(row), snapshot_id=snapshot_id, sealed_at=sealed_at)


def seal_intraday(existing, incoming, snapshot_id: str, sealed_at: str):
    # Raw prints, not adjusted, so a different later value is a restatement.
    return seal_rows(
        existing,
        incoming,
        key_fields=["symbol", "stamp"],
        compare_fields=["open", "high", "low", "close", "volume"],
        stamp=_stamp_intraday,
        kind="intraday",
        key_name="symbol",
        # Many bars share a session, so the revision names the bar itself.
        key_of=lambda row: f"{row.symbol} {row.stamp}",
        snapshot_id=snapshot_id,
        sealed_at=sealed_at,
    )


def _stamp_return(row, snapshot_id: str, sealed_at: str) -> SealedReturn:
    return SealedReturn(**asdict(row), snapshot_id=snapshot_id, sealed_at=sealed_at)


def seal_bars(existing, incoming, snapshot_id: str, sealed_at: str):
    # The adjusted close is sealed but not compared. The vendor rescales the whole
    # adjusted history at each dividend or split, so a different level is expected.
    # The sealed return is compared instead (seal_returns).
    return seal_rows(
        existing,
        incoming,
        key_fields=["symbol", "session"],
        compare_fields=["open", "high", "low", "close", "volume"],
        stamp=_stamp_bar,
        kind="bar",
        key_name="symbol",
        snapshot_id=snapshot_id,
        sealed_at=sealed_at,
    )


def seal_returns(existing, incoming, snapshot_id: str, sealed_at: str):
    return seal_rows(
        existing,
        incoming,
        key_fields=["symbol", "session"],
        compare_fields=["prev_session", "ret"],
        stamp=_stamp_return,
        kind="return",
        key_name="symbol",
        snapshot_id=snapshot_id,
        sealed_at=sealed_at,
        tolerances={"ret": RETURN_TOLERANCE},
    )


def seal_yields(existing, incoming, snapshot_id: str, sealed_at: str):
    return seal_rows(
        existing,
        incoming,
        key_fields=["series", "session"],
        compare_fields=["value"],
        stamp=_stamp_yield,
        kind="yield",
        key_name="series",
        snapshot_id=snapshot_id,
        sealed_at=sealed_at,
    )


def seal_fear(existing, incoming, snapshot_id: str, sealed_at: str):
    return seal_rows(
        existing,
        incoming,
        key_fields=["session"],
        compare_fields=["score", "rating"],
        stamp=_stamp_fear,
        kind="fear",
        key_name="rating",
        snapshot_id=snapshot_id,
        sealed_at=sealed_at,
        key_text="CNN_FG",
    )


def seal_components(existing, incoming, snapshot_id: str, sealed_at: str):
    return seal_rows(
        existing,
        incoming,
        key_fields=["component", "session"],
        compare_fields=["value", "rating"],
        stamp=_stamp_component,
        kind="component",
        key_name="component",
        snapshot_id=snapshot_id,
        sealed_at=sealed_at,
    )


def _stamp_fact(row, snapshot_id: str, sealed_at: str) -> SealedFact:
    return SealedFact(**asdict(row), snapshot_id=snapshot_id, sealed_at=sealed_at)


def _stamp_split(row, snapshot_id: str, sealed_at: str) -> SealedSplit:
    return SealedSplit(**asdict(row), snapshot_id=snapshot_id, sealed_at=sealed_at)


def seal_facts(existing, incoming, snapshot_id: str, sealed_at: str):
    # The key includes the filing, so a later 10-Q that restates last year's quarter
    # is a new row, not a revision. A revision is SEC serving a different value, date
    # or form for the same filing's fact.
    return seal_rows(
        existing,
        incoming,
        key_fields=["ticker", "taxonomy", "tag", "unit", "start", "end", "accn"],
        compare_fields=["value", "form", "filed"],
        stamp=_stamp_fact,
        kind="fact",
        key_name="ticker",
        key_of=lambda row: f"{row.ticker} {row.taxonomy}:{row.tag} {row.unit} {row.accn}",
        session_of=lambda row: row.end,
        snapshot_id=snapshot_id,
        sealed_at=sealed_at,
    )


def seal_splits(existing, incoming, snapshot_id: str, sealed_at: str):
    return seal_rows(
        existing,
        incoming,
        key_fields=["symbol", "session"],
        compare_fields=["numerator", "denominator"],
        stamp=_stamp_split,
        kind="split",
        key_name="symbol",
        snapshot_id=snapshot_id,
        sealed_at=sealed_at,
    )


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def write_table(path: Path, rows: list[Any], cls) -> str:
    """Write a stable CSV. Returns the sha256 of the bytes on disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    names = [field.name for field in fields(cls)]
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=names, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({name: _format(getattr(row, name), name) for name in names})
    payload = buffer.getvalue().encode()
    path.write_bytes(payload)
    return sha256_bytes(payload)


def read_table(path: Path, cls) -> list[Any]:
    if not path.exists() or path.stat().st_size == 0:
        return []
    names = [field.name for field in fields(cls)]
    resolved = {field.name: field.type for field in fields(cls)}
    out = []
    with path.open(newline="") as handle:
        for raw in csv.DictReader(handle):
            values = {}
            for name in names:
                values[name] = _parse_cell(raw[name], resolved[name], name)
            out.append(cls(**values))
    return out


_FLOATS = {"open", "high", "low", "close", "adj_close", "value", "score", "ret", "numerator", "denominator"}
_DATES = {"session", "prev_session", "end", "filed"}


def _parse_cell(text: str, annotation, name: str):
    del annotation
    if name == "start":
        return date.fromisoformat(text) if text else None
    if name in _DATES:
        return date.fromisoformat(text)
    if name == "volume":
        return int(text)
    if name in _FLOATS:
        return float(text)
    return text


def write_revisions(path: Path, rows: list[Revision]) -> str:
    return write_table(path, rows, Revision)


def read_revisions(path: Path) -> list[Revision]:
    return read_table(path, Revision)


def write_manifest(path: Path, hashes: dict[str, str], *, snapshot_id: str, sealed_at: str) -> None:
    body = {
        "snapshot_id": snapshot_id,
        "sealed_at": sealed_at,
        "files": hashes,
    }
    path.write_text(json.dumps(body, indent=2, sort_keys=True) + "\n")


def verify_ledger(directory: Path) -> None:
    """Raise if a ledger file's bytes no longer match the manifest."""
    manifest = json.loads((directory / "manifest.json").read_text())
    mismatches = []
    for name, expected in manifest["files"].items():
        digest = sha256_bytes((directory / name).read_bytes())
        if digest != expected:
            mismatches.append(name)
    if mismatches:
        raise ValueError("ledger hash mismatch: " + ", ".join(mismatches))
