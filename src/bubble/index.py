"""Month-end index. A name enters at the close of a month, and the new weight applies
to the next session's return. Today's return always uses yesterday's weights. The
headline index is equal weight; `weigh` swaps in another rule on the same calendar.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from bubble.types import Bar


@dataclass(frozen=True)
class IndexPoint:
    session: date
    level: float
    ret: float | None
    n_names: int
    hhi: float
    # Weights that produced this session's return. On the base session, the
    # weights set at that close (there is no return yet).
    weights: tuple[tuple[str, float], ...]


def equal_weight_index(
    bars: list[Bar],
    symbols: list[str],
    *,
    start: date | None = None,
    base_level: float = 100.0,
) -> list[IndexPoint]:
    return month_end_index(
        bars, symbols, lambda present, session: _equal(present), start=start, base_level=base_level
    )


def month_end_index(
    bars: list[Bar],
    symbols: list[str],
    weigh: Callable[[list[str], date], dict[str, float]],
    *,
    start: date | None = None,
    base_level: float = 100.0,
) -> list[IndexPoint]:
    """`weigh(symbols with a price, session)` returns weights that sum to one, or an
    empty dict when nothing can be weighed. The base is the first session it can."""
    wanted = list(dict.fromkeys(symbols))
    prices: dict[tuple[str, date], float] = {}
    for bar in bars:
        if bar.symbol not in wanted:
            continue
        if start is not None and bar.session < start:
            continue
        prices[(bar.symbol, bar.session)] = bar.adj_close
    sessions = sorted({session for _, session in prices})
    if not sessions:
        return []

    def present(session: date) -> list[str]:
        return [symbol for symbol in wanted if (symbol, session) in prices]

    def target(session: date) -> dict[str, float]:
        names = present(session)
        return weigh(names, session) if names else {}

    anchor = next((session for session in sessions if target(session)), None)
    if anchor is None:
        return []

    weights = target(anchor)
    points = [
        IndexPoint(
            anchor,
            base_level,
            None,
            len(weights),
            _hhi(weights),
            _freeze(weights),
        )
    ]
    level = base_level
    if _is_month_end(anchor, sessions):
        weights = target(anchor)

    previous = anchor
    for session in sessions:
        if session <= anchor:
            continue
        used, ret = _session_return(weights, prices, previous, session)
        level *= 1.0 + ret
        points.append(
            IndexPoint(session, level, ret, len(used), _hhi(used), _freeze(used))
        )
        weights = _drift(used, prices, previous, session)
        if _is_month_end(session, sessions):
            weights = target(session) or weights
        previous = session
    return points


def _session_return(
    weights: dict[str, float],
    prices: dict[tuple[str, date], float],
    previous: date,
    session: date,
) -> tuple[dict[str, float], float]:
    raw: dict[str, float] = {}
    for symbol, weight in weights.items():
        before = prices.get((symbol, previous))
        after = prices.get((symbol, session))
        if before is None or after is None or before <= 0 or weight <= 0:
            continue
        raw[symbol] = weight
    mass = sum(raw.values())
    if mass <= 0:
        return {}, 0.0
    used = {symbol: weight / mass for symbol, weight in raw.items()}
    ret = 0.0
    for symbol, weight in used.items():
        before = prices[(symbol, previous)]
        after = prices[(symbol, session)]
        ret += weight * (after / before - 1.0)
    return used, ret


def _drift(
    used: dict[str, float],
    prices: dict[tuple[str, date], float],
    previous: date,
    session: date,
) -> dict[str, float]:
    grown: dict[str, float] = {}
    for symbol, weight in used.items():
        before = prices[(symbol, previous)]
        after = prices[(symbol, session)]
        grown[symbol] = weight * (after / before)
    total = sum(grown.values())
    if total <= 0:
        return {}
    return {symbol: value / total for symbol, value in grown.items()}


def _equal(symbols: list[str]) -> dict[str, float]:
    if not symbols:
        return {}
    share = 1.0 / len(symbols)
    return {symbol: share for symbol in symbols}


def _hhi(weights: dict[str, float]) -> float:
    return sum(weight * weight for weight in weights.values())


def _freeze(weights: dict[str, float]) -> tuple[tuple[str, float], ...]:
    return tuple(sorted(weights.items()))


def _is_month_end(session: date, sessions: list[date]) -> bool:
    return not any(
        other.year == session.year and other.month == session.month and other > session
        for other in sessions
    )


def first_weighted_session(points: list[IndexPoint], symbol: str) -> date | None:
    """First session whose return used a non-zero weight for `symbol`."""
    for point in points:
        if point.ret is None:
            continue
        weights = dict(point.weights)
        if weights.get(symbol, 0.0) > 0:
            return point.session
    return None
