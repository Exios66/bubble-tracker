"""Session returns sealed from one payload, and the level chained from them.

Yahoo's adjusted close is a level on the basis of the day it was pulled. At every
dividend or split the vendor rescales all earlier adjusted closes. A ledger that
keeps the first print of each level therefore holds levels on different bases, and
the ratio across two pulls drops the dividend (or reads a split as a crash).

The ratio of two adjusted closes inside one payload is on one basis. That return is
what is sealed, and the level used for measurement is chained from it.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from bubble.types import Bar, ReturnPoint, SealedBar, SealedReturn


def payload_returns(bars: list[Bar]) -> list[ReturnPoint]:
    """Returns between consecutive bars of one symbol from one payload."""
    ordered = sorted(bars, key=lambda bar: (bar.symbol, bar.session))
    out: list[ReturnPoint] = []
    for before, after in zip(ordered, ordered[1:], strict=False):
        if before.symbol != after.symbol or before.adj_close <= 0:
            continue
        out.append(
            ReturnPoint(after.symbol, after.session, before.session, after.adj_close / before.adj_close - 1.0)
        )
    return out


def chain_levels(bars: list[SealedBar], returns: list[SealedReturn]) -> list[SealedBar]:
    """The sealed bars with `adj_close` replaced by the level chained from sealed returns.

    The first sealed bar of a symbol keeps its own adjusted close as the anchor. Every
    later bar is the level of its return's `prev_session` times one plus the return.
    On a ledger sealed from one snapshot this reproduces the vendor's adjusted close.
    """
    by_key = {(row.symbol, row.session): row for row in returns}
    levels: dict[tuple[str, date], float] = {}
    out: list[SealedBar] = []
    first_seen: set[str] = set()
    for bar in sorted(bars, key=lambda row: (row.symbol, row.session)):
        key = (bar.symbol, bar.session)
        if bar.symbol not in first_seen:
            first_seen.add(bar.symbol)
            level = bar.adj_close
        else:
            sealed = by_key.get(key)
            if sealed is None:
                raise ValueError(
                    f"no sealed return for {bar.symbol} on {bar.session}; "
                    "run `bubble seal --all` to fold every snapshot into returns.csv"
                )
            base = levels.get((bar.symbol, sealed.prev_session))
            if base is None:
                raise ValueError(
                    f"return for {bar.symbol} on {bar.session} starts from "
                    f"{sealed.prev_session}, which has no sealed bar"
                )
            level = base * (1.0 + sealed.ret)
        levels[key] = level
        out.append(replace(bar, adj_close=level))
    return out
