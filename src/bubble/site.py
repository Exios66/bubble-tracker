"""docs/data/site.json: what the GitHub Pages site reads.

Everything here comes from numbers `analyze` has already measured from the sealed
ledger. The site does no measurement of its own beyond dividing two levels it is given.

Daily series are aligned to the index's sessions, so one list of dates serves all of
them. A name that lists after the base is null until its first close. Each series is
rebased to 100 at its first value: the site only ever divides two points of one
series, so the base cancels, and the file stays short.

The last session is also kept bar by bar. Each name's move is measured from its
previous session's close, put on the last session's basis by the sealed return so a
split or a dividend that day is not read as a move. The index's move is those moves
weighted by the index's weights for that session.
"""

from __future__ import annotations

import html
import json
import math
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from bubble.config import Name
from bubble.gauge import INDEX, Gauge
from bubble.measure import Measurement
from bubble.recent import Recent
from bubble.stats import STANDS_OUT
from bubble.types import IntradayBar, SealedBar, SealedFear, SealedYield

# Rebased levels keep five significant figures, which is finer than any chart can show. The
# last level keeps eight, because every return on the page ends there: at five, an index at
# 876.948 reads +777.0% where the reports say +776.9%.
FIGURES = 5
LAST_FIGURES = 8


def build_site(
    *,
    study,
    result: Measurement,
    recent: Recent,
    gauge: Gauge | None = None,
    bars: list[SealedBar],
    raw_bars: list[SealedBar],
    intraday: list[IntradayBar],
    yields: list[SealedYield],
    fear: list[SealedFear],
    constituents: list[Name],
    benchmarks: list[Name],
    manifest: dict,
    snapshots: list[str],
    n_revisions: int,
    revisions_by_field: dict[str, int],
    counts: dict[str, int],
) -> dict:
    sessions = [point.session for point in result.headline]
    by_symbol: dict[str, dict[date, float]] = defaultdict(dict)
    for bar in bars:
        by_symbol[bar.symbol][bar.session] = bar.adj_close
    since_anchor = {row["symbol"]: row["return_since_anchor"] for row in result.constituents}
    listed = {row["symbol"]: row["first_close"] for row in result.constituents}
    in_index = {row["symbol"]: row["in_index_from"] for row in result.constituents}
    until = {row["symbol"]: row["in_index_until"] for row in result.constituents}

    names = [
        {
            "ticker": row.ticker,
            "name": row.name,
            "sleeve": row.group,
            "reason": row.reason,
            "listed": _iso(listed.get(row.ticker)),
            "in_index_from": _iso(in_index.get(row.ticker)),
            "in_index_until": _iso(until.get(row.ticker)),
            "since_anchor": _round(since_anchor.get(row.ticker), 6),
            "levels": _aligned(sessions, by_symbol.get(row.ticker, {})),
        }
        for row in constituents
    ]
    bench = [
        {
            "ticker": row.ticker,
            "name": row.name,
            "group": row.group,
            "levels": _aligned(sessions, dict(result.benchmark_levels.get(row.ticker, []))),
        }
        for row in benchmarks
    ]
    ten_year = {row.session: row.value for row in yields if row.series == "DGS10"}
    two_year = {row.session: row.value for row in yields if row.series == "DGS2"}
    scores = {row.session: row.score for row in fear}
    last_fear = max(fear, key=lambda row: row.session) if fear else None

    return {
        "meta": {
            "index_name": study.index_name,
            "title": study.title,
            "base_level": study.base_level,
            "anchor": result.anchor.isoformat(),
            "last": result.last_session.isoformat(),
            "snapshot_id": manifest["snapshot_id"],
            "sealed_at": manifest["sealed_at"],
            "snapshots": snapshots,
            "files": manifest["files"],
            "counts": counts,
            "revisions": n_revisions,
            "revisions_by_field": revisions_by_field,
            "beta_spy": _round(result.beta_spy, 4),
            "beta_spy_n": result.beta_spy_n,
            "corr_10y": _round(result.corr_10y, 4),
            "corr_10y_n": result.corr_10y_n,
        },
        "sessions": [session.isoformat() for session in sessions],
        "index": _aligned(sessions, {point.session: point.level for point in result.headline}),
        "n_names": [point.n_names for point in result.headline],
        "sleeves": {
            sleeve: _aligned(sessions, {point.session: point.level for point in points})
            for sleeve, points in result.sleeves.items()
        },
        "names": names,
        "benchmarks": bench,
        "recent": _recent(recent),
        "explosive": None if gauge is None else _explosive(gauge, sessions),
        "day": _day(result, bars, raw_bars, intraday, [row.ticker for row in constituents]),
        "rates": {
            "dgs10": _aligned(sessions, ten_year, rebase=False, digits=2),
            "dgs2": _aligned(sessions, two_year, rebase=False, digits=2),
            "changes": [
                {
                    "series": row["series"],
                    "start": _iso(row["start_session"]),
                    "end": _iso(row["end_session"]),
                    "from": row["start"],
                    "to": row["end"],
                    "change_bp": _round(row["change_bp"], 1),
                }
                for row in result.yield_changes
                if row["change_bp"] is not None
            ],
        },
        "fear": {
            "score": _aligned(sessions, scores, rebase=False, digits=1),
            "last": None
            if last_fear is None
            else {
                "session": last_fear.session.isoformat(),
                "score": round(last_fear.score, 1),
                "rating": last_fear.rating,
            },
            "buckets": [
                {
                    "rating": row["rating"],
                    "sessions": row["sessions"],
                    "mean_forward_return": _round(row["mean_forward_return"], 6),
                    "t": _round(row["t_vs_other_days"], 2),
                }
                for row in result.fear_buckets
            ],
            "horizon": study.fear_forward_sessions,
            "stands_out": STANDS_OUT,
        },
    }


def write_site(path: Path, site: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(site, separators=(",", ":"), allow_nan=False) + "\n")
    print(f"wrote {path}")


# The parts of docs/index.html that carry the title. Link previews do not run the
# page's script, so the title is written into the HTML itself.
_TITLED = (
    re.compile(r"(<title>)[^<:]*(:)"),
    re.compile(r'(<meta property="og:title" content=")[^"]*(")'),
    re.compile(r'(<p class="mark"><a href="\./">)[^<]*(</a>)'),
)


def stamp_title(path: Path, title: str) -> None:
    """Write the configured title into the page's <title>, link-preview title and masthead."""
    text = path.read_text()
    escaped = html.escape(title, quote=True)
    for pattern in _TITLED:
        text, count = pattern.subn(lambda match: match.group(1) + escaped + match.group(2), text)
        if count != 1:
            raise ValueError(f"{path}: expected one match for {pattern.pattern}, found {count}")
    path.write_text(text)


def _on(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.day} {day:%b %Y}"


def stamp_headline(path: Path, site: dict) -> None:
    """Write the opening figures into the page, worded as assets/site.js words them.

    The script redraws both sentences from site.json. Writing them here too means the page
    never opens on an older figure, and a reader without JavaScript sees the current one.
    """
    meta = site["meta"]
    spy = next(row["levels"] for row in site["benchmarks"] if row["ticker"] == "SPY")
    spy = [level for level in spy if level is not None]
    name = html.escape(meta["index_name"])
    sentences = {
        r'(<h1 id="headline">).*?(</h1>)': (
            f"$100 put into the {name} on {_on(meta['anchor'])} was worth "
            f'<span class="figure">${site["index"][-1]:,.2f}</span> at the close on {_on(meta["last"])}.'
        ),
        r'(<p class="deck" id="deck">).*?(</p>)': (
            "The same $100 in the S&amp;P 500 was worth "
            f'<span class="figure">${100 * spy[-1] / spy[0]:,.2f}</span>.'
        ),
    }
    text = path.read_text()
    for pattern, sentence in sentences.items():
        text, count = re.subn(
            pattern,
            lambda match, body=sentence: match.group(1) + body + match.group(2),
            text,
            flags=re.DOTALL,
        )
        if count != 1:
            raise ValueError(f"{path}: expected one match for {pattern}, found {count}")
    path.write_text(text)


def _explosive(gauge: Gauge, sessions: list[date]) -> dict:
    index = gauge.test(INDEX)
    stat = {} if index is None else dict(zip(index.sessions, index.stat, strict=True))
    cv = {} if index is None else dict(zip(index.sessions, index.cv, strict=True))
    rows = []
    for ticker, name, kind in gauge.names:
        test = gauge.test(ticker)
        rows.append(
            {
                "ticker": ticker,
                "name": name,
                "kind": kind,
                "tested": test is not None,
                "first": None if test is None else test.first.isoformat(),
                "gsadf": None if test is None else _round(test.gsadf, 3),
                "gsadf_cv": None if test is None else _round(test.gsadf_cv, 3),
                "passes": None if test is None else test.passes,
                "peak_direction": None if test is None else test.peak_direction,
                "chance": None if test is None else _round(test.chance, 4),
                "flagged": None if test is None else test.flagged_sessions,
                "now": None if test is None else test.now,
                "stretch": _round(gauge.stretch_now.get(ticker), 4),
            }
        )
    return {
        "window": gauge.window,
        "min_sessions": gauge.min_sessions,
        "reps": gauge.reps,
        "one_episode": _round(gauge.one_episode, 4),
        "index_p": _round(gauge.index_p, 4),
        "stretch_sessions": gauge.stretch_sessions,
        "index_stat": [_round(stat.get(s), 3) for s in sessions],
        "index_cv": [_round(cv.get(s), 3) for s in sessions],
        "breadth": [_round(b, 3) for b in gauge.breadth],
        "index_stretch": [_round(v, 4) for v in gauge.index_stretch],
        "rows": rows,
        "episodes": [
            {
                "ticker": e.ticker,
                "start": e.start.isoformat(),
                "end": e.end.isoformat(),
                "sessions": e.sessions,
                "ongoing": e.ongoing,
                "direction": e.direction,
                "ret": _round(e.ret, 6),
                "peak": e.peak_session.isoformat(),
            }
            for e in gauge.episodes
        ],
    }


def _recent(recent: Recent) -> dict:
    intraday = {row["ticker"]: row for row in recent.intraday}
    rows = []
    for row in recent.series:
        day = intraday.get(row.ticker, {})
        rows.append(
            {
                "ticker": row.ticker,
                "name": row.name,
                "kind": row.kind,
                "group": row.group,
                "start": row.start.isoformat(),
                "ret": _round(row.ret, 6),
                "vol": _round(row.vol, 6),
                "max_drawdown": _round(row.max_drawdown, 6),
                "best": None if row.best is None else [row.best[0].isoformat(), _round(row.best[1], 6)],
                "worst": None if row.worst is None else [row.worst[0].isoformat(), _round(row.worst[1], 6)],
                "intraday_vol": _round(day.get("realized_vol"), 6),
                "intraday_range": _round(day.get("mean_range"), 6),
            }
        )
    return {
        "months": recent.months,
        "base": recent.base.isoformat(),
        "last": recent.last.isoformat(),
        "sessions": recent.sessions,
        "rows": rows,
    }


def _day(result: Measurement, bars, raw_bars, intraday, tickers: list[str]) -> dict | None:
    """The last session that has 15-minute bars, as moves from the previous close."""
    if not intraday:
        return None
    last = max(bar.session for bar in intraday)
    prior: dict[str, float] = {}
    before: dict[str, float] = {}
    for bar in sorted(raw_bars, key=lambda bar: bar.session):
        if bar.session < last and bar.close > 0:
            prior[bar.symbol] = bar.close
    closes = {bar.symbol: bar.close for bar in raw_bars if bar.session == last}
    for bar in sorted(bars, key=lambda bar: bar.session):
        if bar.session < last:
            before[bar.symbol] = bar.adj_close
        elif bar.session == last and bar.symbol in before:
            prior[bar.symbol] = closes[bar.symbol] * before[bar.symbol] / bar.adj_close
    paths: dict[str, dict[str, float]] = defaultdict(dict)
    for bar in intraday:
        if bar.session == last and bar.symbol in prior:
            paths[bar.symbol][bar.bar_time] = bar.close / prior[bar.symbol] - 1.0
    stamps = sorted({stamp for path in paths.values() for stamp in path})
    weights = next((dict(point.weights) for point in result.headline if point.session == last), None)
    out = {
        "session": last.isoformat(),
        "stamps": stamps,
        "series": {},
        "index": None,
    }
    for ticker, path in paths.items():
        out["series"][ticker] = _carry(stamps, path)
    if weights:
        held = [ticker for ticker in tickers if weights.get(ticker, 0) > 0 and ticker in paths]
        total = sum(weights[ticker] for ticker in held)
        if held and total > 0:
            out["index"] = [
                round(sum(weights[t] * out["series"][t][i] for t in held) / total, 6)
                for i in range(len(stamps))
            ]
    return out


def _carry(stamps: list[str], path: dict[str, float]) -> list[float]:
    """A missing bar holds the last move, and a series that opens late starts flat."""
    out = []
    current = 0.0
    for stamp in stamps:
        if stamp in path:
            current = path[stamp]
        out.append(round(current, 6))
    return out


def _aligned(sessions, values: dict, *, rebase: bool = True, digits: int | None = None) -> list:
    out: list[float | None] = []
    base = None
    last = None
    for session in sessions:
        value = values.get(session)
        if value is None or (rebase and value <= 0):
            out.append(None)
            continue
        if rebase:
            if base is None:
                base = value
            value = value / base * 100.0
            last = (len(out), value)
        out.append(round(value, digits if digits is not None else _figures(value)))
    if last is not None and digits is None:
        out[last[0]] = round(last[1], _figures(last[1], LAST_FIGURES))
    return out


def _figures(value: float, figures: int = FIGURES) -> int:
    return max(0, figures - 1 - math.floor(math.log10(abs(value)))) if value else 0


def _round(value, digits: int):
    return None if value is None else round(float(value), digits)


def _iso(value) -> str | None:
    if value is None or value == "":
        return None
    return value.isoformat() if isinstance(value, date) else str(value)
