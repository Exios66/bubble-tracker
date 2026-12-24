"""Explosive-growth tests (Phillips, Shi and Yu 2015) on the sealed levels.

A series in a bubble, in the sense this test can see, grows faster than a random walk:
its log level behaves like an AR(1) with a root above one. For each session the
backward sup ADF statistic (BSADF) is the largest right-tailed ADF t-statistic over
every window that ends on that session and is at least `window` sessions long. The
generalized sup ADF statistic (GSADF) is the largest BSADF over the whole sample.

Critical values come from simulating random walks. Under that null the BSADF on the
e-th session of a series depends only on e and the minimum window, so one table serves
every series, whatever its length or first close. It is cached in a JSON file and
redrawn only when its settings change or a series outgrows it.

Each ADF regression is Δy_t = a + b·y_{t-1} + e_t with no lagged differences (the
lag order PSY's own monitoring code uses by default). With one regressor besides the
constant, every window's t-statistic follows from five running sums, so a whole
series costs O(T²) arithmetic and no matrix solves.

An episode is a run of at least `min_sessions` consecutive sessions on which the
BSADF is above its 95% critical value. The statistic is large for any root above one,
so an accelerating fall is flagged as well as an accelerating rise. Each episode is
labelled rising or falling by the sign of the series' move over it.

The 95% line is a separate 5% test on every session, so a series gets hundreds of chances to
cross it. Most random walks a few years long show an episode, and the table keeps how many do.
The test of a whole series is its GSADF against the GSADF's own 95% value. That value assumes
steady volatility. `wild_bootstrap_p` repeats the test against walks that keep the series'
own calm and stormy spells (Harvey, Leybourne, Sollis and Taylor 2016).
"""

from __future__ import annotations

import json
import math
import os
import warnings
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path

import numpy as np

QUANTILES = (0.90, 0.95, 0.99)
# The table keeps the share of walks with at least 1, 2, ... this many episodes.
MAX_EPISODES = 10


def _sums(y: np.ndarray) -> tuple[np.ndarray, ...]:
    """Running sums over t = 1..i of x = y[t-1], z = Δy[t] and their products, with a leading 0."""
    x = y[..., :-1]
    z = np.diff(y, axis=-1)
    pad = [(0, 0)] * (y.ndim - 1) + [(1, 0)]

    def running(values: np.ndarray) -> np.ndarray:
        return np.pad(np.cumsum(values, axis=-1), pad)

    return running(x), running(x * x), running(z), running(z * z), running(x * z)


def _tstats(n, sx, sxx, sz, szz, sxz) -> np.ndarray:
    """ADF t-statistic on b for windows with these sums; nan where a window has no variation."""
    with np.errstate(divide="ignore", invalid="ignore"):
        sxx_c = sxx - sx * sx / n
        sxz_c = sxz - sx * sz / n
        szz_c = szz - sz * sz / n
        b = sxz_c / sxx_c
        ssr = szz_c - b * sxz_c
        s2 = ssr / (n - 2)
        t = b / np.sqrt(s2 / sxx_c)
    return np.where((sxx_c > 0) & (ssr > 0), t, np.nan)


def adf_stat(y: np.ndarray) -> float:
    """The ADF t-statistic of one window, all of `y`."""
    sx, sxx, sz, szz, sxz = (s[-1] for s in _sums(np.asarray(y, dtype=float)))
    return float(_tstats(len(y) - 1, sx, sxx, sz, szz, sxz))


def bsadf(y: np.ndarray, window: int) -> np.ndarray:
    """BSADF for each session of a log-level series `y` (nan before `window` differences exist).

    `y` may be 2-D (one series per row) to run many simulated series at once.
    """
    y = np.asarray(y, dtype=float)
    # The statistic does not move when the series is shifted, so start it at zero to keep the sums small.
    y = y - y[..., :1]
    sx, sxx, sz, szz, sxz = _sums(y)
    length = y.shape[-1]
    out = np.full(y.shape, np.nan)
    for end in range(window, length):
        starts = np.arange(0, end - window + 1)
        n = (end - starts).astype(float)
        stats = _tstats(
            n,
            sx[..., end : end + 1] - sx[..., starts],
            sxx[..., end : end + 1] - sxx[..., starts],
            sz[..., end : end + 1] - sz[..., starts],
            szz[..., end : end + 1] - szz[..., starts],
            sxz[..., end : end + 1] - sxz[..., starts],
        )
        best = np.max(np.where(np.isnan(stats), -np.inf, stats), axis=-1)
        out[..., end] = np.where(np.isfinite(best), best, np.nan)
    return out


@dataclass
class CriticalValues:
    window: int
    reps: int
    seed: int
    min_sessions: int
    length: int
    quantiles: tuple[float, ...]
    # [session index][quantile]: of the BSADF on that session, and of the GSADF of a series that long.
    bsadf: list[list[float | None]]
    gsadf: list[list[float | None]]
    # [session index][k - 1]: share of the walks with at least k episodes by that session.
    episodes: list[list[float]]

    def at(self, index: int, quantile: float = 0.95) -> tuple[float | None, float | None]:
        q = self.quantiles.index(quantile)
        return self.bsadf[index][q], self.gsadf[index][q]

    def chance_of(self, episodes: int, index: int) -> float | None:
        """Share of random walks with at least this many episodes by this session. None past the table."""
        if episodes < 1:
            return 1.0
        return self.episodes[index][episodes - 1] if episodes <= MAX_EPISODES else None


def _in_batches(make, reps: int, window: int, *, batch: int = 100) -> np.ndarray:
    """BSADF of `reps` simulated walks. `make(k)` returns walk k, so the split does not matter."""

    def run(first: int) -> np.ndarray:
        walks = np.stack([make(k) for k in range(first, min(first + batch, reps))])
        return bsadf(walks, window).astype(np.float32)

    with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
        return np.concatenate(list(pool.map(run, range(0, reps, batch))))


def simulate(length: int, window: int, reps: int, seed: int, *, min_sessions: int = 7) -> CriticalValues:
    """Quantiles of BSADF and running GSADF over `reps` Gaussian random walks.

    Each walk has its own generator, so a longer table starts with the same walks and the
    values for sessions already published do not move when it is redrawn.
    """
    stats = _in_batches(
        lambda k: np.cumsum(np.random.default_rng([seed, k]).standard_normal(length)), reps, window
    )
    running = np.fmax.accumulate(np.nan_to_num(stats, nan=-np.inf), axis=1)
    running[:, :window] = np.nan

    def quantiles(values: np.ndarray) -> np.ndarray:
        # Sessions before the window are all nan, which nanquantile warns about and returns as nan.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            return np.round(np.nanquantile(values, QUANTILES, axis=0).T, 4)

    def table(values: np.ndarray) -> list[list[float | None]]:
        return [[None if math.isnan(v) else float(v) for v in row] for row in values]

    line = quantiles(stats)
    above = stats > line[:, QUANTILES.index(0.95)]
    counts = episode_counts(above, min_sessions)
    shares = np.stack([(counts >= k).mean(axis=0) for k in range(1, MAX_EPISODES + 1)], axis=1)
    return CriticalValues(
        window,
        reps,
        seed,
        min_sessions,
        length,
        QUANTILES,
        table(line),
        table(quantiles(running)),
        [[round(float(v), 4) for v in row] for row in shares],
    )


def episode_counts(above: np.ndarray, min_sessions: int) -> np.ndarray:
    """Episodes so far on each session of each row: runs of True that have reached `min_sessions`."""
    run = np.zeros(above.shape[0], dtype=int)
    reached = np.zeros(above.shape, dtype=int)
    for i in range(above.shape[1]):
        run = np.where(above[:, i], run + 1, 0)
        reached[:, i] = run == min_sessions
    return np.cumsum(reached, axis=1)


def wild_bootstrap_p(levels: list[float], window: int, reps: int, seed: int) -> float:
    """Chance that a walk with this series' own volatility pattern has a GSADF at least as large.

    Each simulated walk takes the series' daily log moves in order and multiplies each by an
    independent standard normal draw. That keeps when the series was calm or stormy and removes
    any drift or explosive growth.
    """
    y = np.log(np.asarray(levels, dtype=float))
    moves = np.diff(y)
    observed = np.nanmax(bsadf(y, window))

    def walk(k: int) -> np.ndarray:
        draws = np.random.default_rng([seed, k]).standard_normal(len(moves))
        return np.concatenate([[0.0], np.cumsum(moves * draws)])

    largest = np.nanmax(_in_batches(walk, reps, window), axis=1)
    return float((1 + np.sum(largest >= observed)) / (reps + 1))


def critical_values(
    path: Path, *, needed: int, window: int, reps: int, seed: int, min_sessions: int
) -> CriticalValues:
    """The cached table if it was drawn with these settings and is long enough; else draw and cache one."""
    wanted = {
        "window": window,
        "reps": reps,
        "seed": seed,
        "min_sessions": min_sessions,
        "quantiles": list(QUANTILES),
    }
    if path.exists():
        body = json.loads(path.read_text())
        if all(body.get(key) == value for key, value in wanted.items()) and body["length"] >= needed:
            return CriticalValues(
                window,
                reps,
                seed,
                min_sessions,
                body["length"],
                QUANTILES,
                body["bsadf"],
                body["gsadf"],
                body["episodes"],
            )
    # Round up with a year of headroom so the table is redrawn about once a year, not nightly.
    length = (needed // 252 + 2) * 252
    print(f"simulating {reps} random walks of {length} sessions for critical values")
    table = simulate(length, window, reps, seed, min_sessions=min_sessions)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {
        "about": "Over Gaussian random walks: quantiles of the BSADF on each session index and of the "
        "GSADF of a series that long, and the share of walks with at least 1, 2, ... episodes by then. "
        "Written by bubble analyze.",
        **wanted,
        "length": length,
        "bsadf": table.bsadf,
        "gsadf": table.gsadf,
        "episodes": table.episodes,
    }
    path.write_text(json.dumps(body, separators=(",", ":")) + "\n")
    return table


@dataclass
class Episode:
    ticker: str
    start: date
    end: date
    sessions: int
    ongoing: bool
    peak_session: date
    peak_stat: float
    # From the close before the first flagged session to the close of the last one.
    ret: float | None

    @property
    def direction(self) -> str:
        return "falling" if self.ret is not None and self.ret < 0 else "rising"


@dataclass
class Test:
    ticker: str
    first: date
    sessions: list[date]
    levels: list[float]
    stat: list[float | None]
    cv: list[float | None]
    gsadf: float | None
    gsadf_cv: float | None
    episodes: list[Episode]
    # Share of random walks this long with at least as many episodes. None when it has none.
    chance: float | None = None

    @property
    def passes(self) -> bool:
        """Whether the series as a whole beats a random walk at 95%, whatever its episodes."""
        return _above(self.gsadf, self.gsadf_cv)

    @property
    def peak_direction(self) -> str | None:
        """'rising' or 'falling' for the episode that holds the series' largest reading, if one does."""
        if not self.episodes:
            return None
        top = max(self.episodes, key=lambda e: e.peak_stat)
        return top.direction if self.gsadf is not None and top.peak_stat >= self.gsadf else None

    @property
    def now(self) -> str | None:
        """'rising' or 'falling' if an episode is under way on the last session."""
        if self.episodes and self.episodes[-1].ongoing:
            return self.episodes[-1].direction
        return None

    @property
    def flagged_sessions(self) -> int:
        return sum(1 for s, c in zip(self.stat, self.cv, strict=True) if _above(s, c))


def run_test(
    ticker: str,
    series: list[tuple[date, float]],
    table: CriticalValues,
    *,
    min_sessions: int,
    quantile: float = 0.95,
    through: date | None = None,
) -> Test | None:
    """The test on one series of (session, level). None if it is shorter than the window allows.

    An episode is ongoing only if the series runs to `through`, the last session of the study.
    """
    series = [(session, level) for session, level in series if level > 0]
    if len(series) <= table.window:
        return None
    sessions = [session for session, _ in series]
    levels = [level for _, level in series]
    stats = bsadf(np.log(np.array(levels)), table.window)
    stat = [None if math.isnan(v) else float(v) for v in stats]
    cv = [table.at(i, quantile)[0] for i in range(len(series))]
    present = [v for v in stat if v is not None]
    gsadf = max(present) if present else None
    episodes = find_episodes(ticker, sessions, levels, stat, cv, min_sessions=min_sessions)
    if through is not None and sessions[-1] < through:
        episodes = [replace(episode, ongoing=False) for episode in episodes]
    return Test(
        ticker=ticker,
        first=sessions[0],
        sessions=sessions,
        levels=levels,
        stat=stat,
        cv=cv,
        gsadf=gsadf,
        gsadf_cv=table.at(len(series) - 1, quantile)[1],
        episodes=episodes,
        chance=table.chance_of(len(episodes), len(series) - 1) if episodes else None,
    )


def find_episodes(
    ticker: str,
    sessions: list[date],
    levels: list[float],
    stat: list[float | None],
    cv: list[float | None],
    *,
    min_sessions: int,
) -> list[Episode]:
    out: list[Episode] = []
    run: list[int] = []
    last = len(sessions) - 1
    for i in range(len(sessions) + 1):
        if i <= last and _above(stat[i], cv[i]):
            run.append(i)
            continue
        if len(run) >= min_sessions:
            first, final = run[0], run[-1]
            peak = max(run, key=lambda j: stat[j])
            out.append(
                Episode(
                    ticker=ticker,
                    start=sessions[first],
                    end=sessions[final],
                    sessions=len(run),
                    ongoing=final == last,
                    peak_session=sessions[peak],
                    peak_stat=float(stat[peak]),
                    ret=levels[final] / levels[first - 1] - 1.0 if first > 0 else None,
                )
            )
        run = []
    return out


def _above(stat: float | None, cv: float | None) -> bool:
    return stat is not None and cv is not None and stat > cv


def stretch(levels: list[float | None], sessions: int) -> list[float | None]:
    """Each level over the mean of the last `sessions` levels, minus one. None until there are that many."""
    out: list[float | None] = []
    window: list[float] = []
    total = 0.0
    for level in levels:
        if level is None:
            window, total = [], 0.0
            out.append(None)
            continue
        window.append(level)
        total += level
        if len(window) > sessions:
            total -= window.pop(0)
        out.append(level / (total / sessions) - 1.0 if len(window) == sessions else None)
    return out
