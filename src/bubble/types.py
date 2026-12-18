"""Rows that move between the vendor parsers, the ledger, and the index."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Bar:
    symbol: str
    session: date
    open: float
    high: float
    low: float
    close: float
    adj_close: float
    volume: int


@dataclass(frozen=True)
class SealedBar(Bar):
    snapshot_id: str
    sealed_at: str


@dataclass(frozen=True)
class YieldPoint:
    series: str
    session: date
    value: float


@dataclass(frozen=True)
class SealedYield(YieldPoint):
    snapshot_id: str
    sealed_at: str


@dataclass(frozen=True)
class FearPoint:
    session: date
    score: float
    rating: str


@dataclass(frozen=True)
class SealedFear(FearPoint):
    snapshot_id: str
    sealed_at: str


@dataclass(frozen=True)
class ComponentPoint:
    component: str
    session: date
    value: float
    rating: str


@dataclass(frozen=True)
class SealedComponent(ComponentPoint):
    snapshot_id: str
    sealed_at: str


@dataclass(frozen=True)
class Revision:
    kind: str
    key: str
    session: date
    field: str
    sealed_value: str
    vendor_value: str
    snapshot_id: str
    observed_at: str
