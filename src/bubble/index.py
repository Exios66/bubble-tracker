"""Equal-weight index. A name enters at the close of a month, and the new weight
applies to the next session's return. Today's return always uses yesterday's weights.
A name with no bar on a session is held at its last level until its next bar.
A name with a last day leaves at that close, and the rest keep their proportions.
"""

from __future__ import annotations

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
    spans: dict[str, tuple[date | None, date | None]] | None = None,
) -> list[IndexPoint]:
    """`spans` gives the first and last day a name may be held, for names that joined or left.

    A session on which nothing is held has no point.
    """
    spans = spans or {}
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

    def member(symbol: str, session: date) -> bool:
        joined, left = spans.get(symbol, (None, None))
        return (joined is None or joined <= session) and (left is None or session <= left)

    def held(session: date) -> list[str]:
        return [symbol for symbol in present(session) if member(symbol, session)]

    anchor = next((session for session in sessions if held(session)), None)
    if anchor is None:
        return []

    # The last level of every name seen so far. A name with no bar on a session keeps it.
    last: dict[str, float] = {}
    for symbol in present(anchor):
        last[symbol] = prices[(symbol, anchor)]
    weights = _equal(held(anchor))
    points = [IndexPoint(anchor, base_level, None, len(weights), _hhi(weights), _freeze(weights))]
    level = base_level
    for session in sessions:
        if session <= anchor:
            continue
        staying = {symbol: weight for symbol, weight in weights.items() if member(symbol, session)}
        if len(staying) < len(weights):
            total = sum(staying.values())
            weights = {symbol: weight / total for symbol, weight in staying.items()}
        if weights:
            ret, drifted = _session_return(weights, last, prices, session)
            level *= 1.0 + ret
            points.append(IndexPoint(session, level, ret, len(weights), _hhi(weights), _freeze(weights)))
            weights = drifted
        for symbol in present(session):
            last[symbol] = prices[(symbol, session)]
        if _is_month_end(session, sessions):
            weights = _equal([symbol for symbol in wanted if symbol in last and member(symbol, session)])
    return points


def _session_return(
    weights: dict[str, float],
    last: dict[str, float],
    prices: dict[tuple[str, date], float],
    session: date,
) -> tuple[float, dict[str, float]]:
    """The session's return on the weights it opened with, and the weights it leaves.

    A held name with no bar keeps its weight at its last level. Its whole move then counts on
    the session its next bar arrives, as it does for someone holding it through a halt.
    """
    grown = {
        symbol: weight * prices.get((symbol, session), last[symbol]) / last[symbol]
        for symbol, weight in weights.items()
    }
    total = sum(grown.values())
    if total <= 0:
        return 0.0, weights
    ret = sum(
        weight * (prices.get((symbol, session), last[symbol]) / last[symbol] - 1.0)
        for symbol, weight in weights.items()
    )
    return ret, {symbol: value / total for symbol, value in grown.items()}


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
