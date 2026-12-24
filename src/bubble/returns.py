"""Session returns sealed from one payload, and the level chained from them.

Yahoo's adjusted close is a level on the basis of the day it was pulled. At every
dividend or split the vendor rescales all earlier adjusted closes. A ledger that
keeps the first print of each level therefore holds levels on different bases, and
the ratio across two pulls drops the dividend (or reads a split as a crash).

The ratio of two adjusted closes inside one payload is on one basis. That return is
what is sealed, and the level used for measurement is chained from it.

The vendor can post a dividend a day or more after its ex-date. The return sealed on
the ex-date then lacks it. The sealed return is not changed. The dividend is sealed when
it appears, and the chain adds it back on its ex-date.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from bubble.types import Bar, ReturnPoint, SealedBar, SealedDividend, SealedReturn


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


def match_spans(incoming: list[ReturnPoint], sealed: list[SealedReturn]) -> list[ReturnPoint]:
    """Put each incoming return on the span of the sealed return it will be compared with.

    When the vendor leaves a past session empty, the next return in that payload runs over two
    sessions. A pull that has the session again gives a one-session return for the same day. The
    two agree once the sealed returns between their start dates are compounded, so only a real
    difference is logged as a revision.
    """
    by_key = {(row.symbol, row.session): row for row in sealed}
    out: list[ReturnPoint] = []
    for new in incoming:
        old = by_key.get((new.symbol, new.session))
        if old is not None and old.prev_session != new.prev_session:
            early, day = sorted((old.prev_session, new.prev_session))
            growth = 1.0
            while day > early and (step := by_key.get((new.symbol, day))) is not None:
                growth *= 1.0 + step.ret
                day = step.prev_session
            if day == early:
                grown = growth if old.prev_session < new.prev_session else 1.0 / growth
                new = replace(new, prev_session=old.prev_session, ret=(1.0 + new.ret) * grown - 1.0)
        out.append(new)
    return out


def late_dividends(
    bars: list[SealedBar], returns: list[SealedReturn], dividends: list[SealedDividend]
) -> dict[tuple[str, date], float]:
    """Growth to add to a sealed return for each dividend first seen after that return was sealed.

    A holder's return over the ex-date is close / (previous close - dividend) - 1, so the factor
    is previous close / (previous close - dividend), the vendor's own adjustment.
    """
    closes: dict[str, list[tuple[date, float]]] = {}
    for bar in sorted(bars, key=lambda row: (row.symbol, row.session)):
        closes.setdefault(bar.symbol, []).append((bar.session, bar.close))
    by_symbol: dict[str, list[SealedReturn]] = {}
    for row in returns:
        by_symbol.setdefault(row.symbol, []).append(row)
    out: dict[tuple[str, date], float] = {}
    for paid in dividends:
        # Two sealed returns can cross one ex-date when the vendor left a session empty.
        # Each is judged by whether its own pull already listed the dividend.
        for row in by_symbol.get(paid.symbol, []):
            if not row.prev_session < paid.session <= row.session or paid.snapshot_id <= row.snapshot_id:
                continue
            before = [close for session, close in closes[paid.symbol] if session < paid.session][-1]
            if not 0 < paid.amount < before:
                raise ValueError(f"dividend out of range: {paid.symbol} {paid.session} {paid.amount}")
            key = (row.symbol, row.session)
            out[key] = out.get(key, 1.0) * before / (before - paid.amount)
    return out


def chain_levels(
    bars: list[SealedBar], returns: list[SealedReturn], dividends: list[SealedDividend] | tuple = ()
) -> list[SealedBar]:
    """The sealed bars with `adj_close` replaced by the level chained from sealed returns.

    The first sealed bar of a symbol keeps its own adjusted close as the anchor. Every
    later bar is the level of its return's `prev_session` times one plus the return, and times
    the growth of any dividend posted after that return was sealed.
    On a ledger sealed from one snapshot this reproduces the vendor's adjusted close.
    """
    by_key = {(row.symbol, row.session): row for row in returns}
    late = late_dividends(bars, returns, list(dividends))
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
            level = base * (1.0 + sealed.ret) * late.get(key, 1.0)
        levels[key] = level
        out.append(replace(bar, adj_close=level))
    return out
