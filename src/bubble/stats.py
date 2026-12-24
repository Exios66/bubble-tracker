"""Horizon returns, drawdown, beta, and the fear-and-greed buckets."""

from __future__ import annotations

import math
from datetime import date

from bubble.index import IndexPoint


def trailing_return(levels: list[float], horizon: int) -> float | None:
    """Compound return over the last `horizon` steps. levels[i] / levels[i-horizon] - 1."""
    if horizon <= 0 or len(levels) <= horizon:
        return None
    base = levels[-1 - horizon]
    if base <= 0:
        return None
    return levels[-1] / base - 1.0


def max_drawdown(levels: list[float]) -> float | None:
    if not levels:
        return None
    peak = levels[0]
    worst = 0.0
    for level in levels:
        peak = max(peak, level)
        if peak > 0:
            worst = min(worst, level / peak - 1.0)
    return worst


def drawdown_series(points: list[tuple[date, float]]) -> list[tuple[date, float]]:
    peak = -math.inf
    out: list[tuple[date, float]] = []
    for session, level in points:
        peak = max(peak, level)
        out.append((session, level / peak - 1.0 if peak > 0 else 0.0))
    return out


def annualized_vol(returns: list[float]) -> float | None:
    clean = [value for value in returns if value is not None]
    if len(clean) < 3:
        return None
    mean = sum(clean) / len(clean)
    var = sum((value - mean) ** 2 for value in clean) / (len(clean) - 1)
    return math.sqrt(var) * math.sqrt(252)


def correlation(left: list[float], right: list[float]) -> float | None:
    if len(left) != len(right) or len(left) < 3:
        return None
    mean_l = sum(left) / len(left)
    mean_r = sum(right) / len(right)
    cov = sum((a - mean_l) * (b - mean_r) for a, b in zip(left, right, strict=True))
    var_l = sum((a - mean_l) ** 2 for a in left)
    var_r = sum((b - mean_r) ** 2 for b in right)
    if var_l <= 0 or var_r <= 0:
        return None
    return cov / math.sqrt(var_l * var_r)


def ols_beta(y: list[float], x: list[float]) -> float | None:
    """Slope of y on x. The n vs n-1 divisor cancels."""
    if len(y) != len(x) or len(y) < 3:
        return None
    mean_x = sum(x) / len(x)
    mean_y = sum(y) / len(y)
    var_x = sum((value - mean_x) ** 2 for value in x)
    if var_x <= 0:
        return None
    cov = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y, strict=True))
    return cov / var_x


def period_returns(points: list[IndexPoint], kind: str) -> list[tuple[date, float]]:
    """Return from the previous period's last level to this period's last level."""
    groups: dict[tuple, IndexPoint] = {}
    order: list[tuple] = []
    for point in points:
        key = _period_key(point.session, kind)
        if key not in groups:
            order.append(key)
        groups[key] = point
    out: list[tuple[date, float]] = []
    previous: IndexPoint | None = None
    for key in order:
        current = groups[key]
        if previous is not None and previous.level > 0:
            out.append((current.session, current.level / previous.level - 1.0))
        previous = current
    return out


def _period_key(session: date, kind: str) -> tuple:
    if kind == "week":
        iso = session.isocalendar()
        return (iso[0], iso[1])
    if kind == "month":
        return (session.year, session.month)
    if kind == "quarter":
        return (session.year, (session.month - 1) // 3)
    raise ValueError(f"unknown period {kind}")


def forward_compound(points: list[IndexPoint], session: date, horizon: int) -> float | None:
    """Compound of the next `horizon` session returns after `session`."""
    if horizon <= 0:
        return None
    sessions = [point.session for point in points]
    if session not in sessions:
        return None
    start = sessions.index(session)
    window = points[start + 1 : start + 1 + horizon]
    if len(window) < horizon:
        return None
    acc = 1.0
    for point in window:
        if point.ret is None:
            return None
        acc *= 1.0 + point.ret
    return acc - 1.0


ANY_DAY = "any day"
# Five ratings are each compared with the rest, so one needs |t| above this to stand out at 5%.
STANDS_OUT = 2.58


def fear_buckets(
    points: list[IndexPoint],
    fear: list[tuple[date, str]],
    horizon: int,
) -> list[dict]:
    """Mean forward index return by the rating of that session, and over every rated session.

    `t_vs_other_days` compares a rating's mean with that of the other rated days. The windows
    overlap, so the days are far from independent, and its error allows for that.
    """
    rated: list[tuple[str, float]] = []
    for session, rating in sorted(fear):
        value = forward_compound(points, session, horizon)
        if value is not None:
            rated.append((rating, value))
    if not rated:
        return []
    values = [value for _, value in rated]
    rows = []
    for rating in sorted({rating for rating, _ in rated}):
        flags = [name == rating for name, _ in rated]
        chosen = [value for value, flag in zip(values, flags, strict=True) if flag]
        rows.append(
            {
                "rating": rating,
                "sessions": len(chosen),
                "mean_forward_return": sum(chosen) / len(chosen),
                "t_vs_other_days": overlap_t(values, flags, 2 * horizon),
            }
        )
    rows.append(
        {
            "rating": ANY_DAY,
            "sessions": len(values),
            "mean_forward_return": sum(values) / len(values),
            "t_vs_other_days": None,
        }
    )
    return rows


def overlap_t(values: list[float], flags: list[bool], lags: int) -> float | None:
    """t of the flagged mean minus the unflagged mean, with Newey-West errors over `lags`."""
    flagged = sum(flags)
    n = len(values)
    if flagged < 2 or n - flagged < 2:
        return None
    mean_in = sum(v for v, flag in zip(values, flags, strict=True) if flag) / flagged
    mean_out = sum(v for v, flag in zip(values, flags, strict=True) if not flag) / (n - flagged)
    # Each day's part in the difference of the two means, so their sum's variance is the one wanted.
    parts = [
        (v - mean_in) / flagged if flag else -(v - mean_out) / (n - flagged)
        for v, flag in zip(values, flags, strict=True)
    ]
    variance = sum(part * part for part in parts)
    for lag in range(1, lags + 1):
        cross = sum(a * b for a, b in zip(parts, parts[lag:], strict=False))
        variance += 2.0 * (1.0 - lag / (lags + 1)) * cross
    return (mean_in - mean_out) / math.sqrt(variance) if variance > 0 else None
