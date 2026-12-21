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
class IntradayBar:
    """One regular-session intraday bar. Prices are the vendor's raw prints, not
    dividend-adjusted. `stamp` is the bar's start in UTC, `bar_time` the same
    instant as HH:MM in New York, and `session` the New York date."""

    symbol: str
    session: date
    bar_time: str
    stamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass(frozen=True)
class SealedIntradayBar(IntradayBar):
    snapshot_id: str
    sealed_at: str


@dataclass(frozen=True)
class ReturnPoint:
    """Adjusted-close return of one session, from adjusted closes in one payload.

    `prev_session` is the bar the return is measured from. Both adjusted closes
    come from the same vendor response, so they share one adjustment basis.
    """

    symbol: str
    session: date
    prev_session: date
    ret: float


@dataclass(frozen=True)
class SealedReturn(ReturnPoint):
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


@dataclass(frozen=True)
class Fact:
    """One value as one SEC filing reported it. `start` is None for a point-in-time
    value such as shares outstanding. `filed` is the day the filing reached EDGAR."""

    ticker: str
    taxonomy: str
    tag: str
    unit: str
    start: date | None
    end: date
    accn: str
    value: float
    form: str
    filed: date
    fy: str
    fp: str


@dataclass(frozen=True)
class SealedFact(Fact):
    snapshot_id: str
    sealed_at: str


@dataclass(frozen=True)
class Split:
    """A stock split. `numerator` new shares for every `denominator` old ones,
    effective from `session`."""

    symbol: str
    session: date
    numerator: float
    denominator: float


@dataclass(frozen=True)
class SealedSplit(Split):
    snapshot_id: str
    sealed_at: str
