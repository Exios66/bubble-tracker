"""Companies that join, leave or change ticker after the ledger began.

The list in configs/universe.toml is applied to the whole history at every analyze, so an
undated change to it would rewrite every published level. A date limits a change to the days
after it, and `check_members` refuses a list that would reach further back.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

from bubble.config import Name
from bubble.types import SealedBar

NY = ZoneInfo("America/New_York")
LIST = "configs/universe.toml"


def spans(names: list[Name]) -> dict:
    """The days each dated name may be held: (first, last), either of them None."""
    return {row.ticker: (row.joined, row.left) for row in names if row.joined or row.left}


def leaves(names: list[Name]) -> dict:
    return {row.ticker: row.left for row in names if row.left}


def check_members(constituents: list[Name], benchmarks: list[Name], bars: list[SealedBar], today) -> None:
    """Refuse a list that would change the index on days already published.

    `today` is the day a name with no sealed bar would first be pulled.
    """
    if not bars:
        return
    first_pull: dict[str, str] = {}
    last_bar: dict = {}
    for bar in bars:
        first_pull[bar.symbol] = min(first_pull.get(bar.symbol, bar.snapshot_id), bar.snapshot_id)
        last_bar[bar.symbol] = max(last_bar.get(bar.symbol, bar.session), bar.session)
    began = min(first_pull.values())
    sessions = sorted({bar.session for bar in bars})
    listed = {row.ticker for row in constituents + benchmarks}
    listed |= {old for row in constituents for old in row.formerly}
    for symbol in sorted(set(first_pull) - listed):
        raise ValueError(
            f"{symbol} has sealed prices but is not in {LIST}. Removing it would rewrite the index's whole "
            f'history. Keep it and give it an "until" date, or list it under "formerly" of its new ticker'
        )
    for row in constituents:
        for old in row.formerly:
            if old not in first_pull:
                raise ValueError(f"{row.ticker} was formerly {old}, but {old} has no sealed prices")
        sealed = last_bar.get(row.ticker)
        if row.left and sealed and row.left < sealed:
            raise ValueError(
                f'{row.ticker} has a sealed close on {sealed}, so its "until" cannot be {row.left}: '
                "the index has already been published with it"
            )
        after = next((day for day in sessions if sealed and day > sealed), None)
        if after and (row.left is None or row.left >= after):
            raise ValueError(
                f"{row.ticker}'s last sealed close is {sealed}, and the index went on without it from "
                f'{after}. Its "until" must stay before that day'
            )
        if row.formerly:
            if row.joined:
                raise ValueError(f'{row.ticker} takes over from {row.formerly[-1]}, so it takes no "from"')
            continue
        if first_pull.get(row.ticker) == began:
            if row.joined:
                raise ValueError(f'{row.ticker} has been in the ledger from the start, so it takes no "from"')
            continue
        pulled = _new_york_day(first_pull[row.ticker]) if row.ticker in first_pull else today
        if row.joined is None:
            raise ValueError(f'{row.ticker} needs a "from" date in {LIST}: it came after the ledger began')
        # It enters at a month's last close, so any day in the month of its first pull is safe.
        if (row.joined.year, row.joined.month) < (pulled.year, pulled.month):
            raise ValueError(
                f'{row.ticker} was first pulled on {pulled}, so its "from" cannot be {row.joined}: '
                "it would enter the index in a month already published"
            )


def check_published(published: dict, headline: list) -> None:
    """Refuse an index that holds a different number of names on a day already published.

    `published` is the count per session in the last results/index_daily.csv.
    """
    for point in headline:
        count = published.get(point.session, point.n_names)
        if count != point.n_names:
            raise ValueError(
                f"the index was published with {count} companies on {point.session} and would now have "
                f"{point.n_names}. A date in {LIST} was changed after it took effect"
            )


def follow_renames(bars: list[SealedBar], names: list[Name]) -> list[SealedBar]:
    """The chained bars with each renamed company as one series under its present ticker.

    The old ticker's sealed levels stand to its last session. From there the level grows by the
    new ticker's own chained returns, so nothing published before the change moves.
    """
    renamed = {old: row.ticker for row in names for old in row.formerly}
    if not renamed:
        return bars
    series: dict[str, dict] = {}
    for bar in bars:
        series.setdefault(bar.symbol, {})[bar.session] = bar
    out = [bar for bar in bars if bar.symbol not in renamed and bar.symbol not in renamed.values()]
    for row in names:
        if not row.formerly:
            continue
        joined: dict = {}
        for symbol in (*row.formerly, row.ticker):
            after = series.get(symbol, {})
            if not joined or not after:
                joined = joined or dict(after)
                continue
            switch = max(joined)
            if switch not in after:
                raise ValueError(f"{symbol} has no bar on {switch}, the last day under the ticker before it")
            scale = joined[switch].adj_close / after[switch].adj_close
            later = [bar for day, bar in after.items() if day > switch]
            joined |= {bar.session: replace(bar, adj_close=bar.adj_close * scale) for bar in later}
        out.extend(replace(bar, symbol=row.ticker) for _, bar in sorted(joined.items()))
    return sorted(out, key=lambda bar: (bar.symbol, bar.session))


def _new_york_day(snapshot_id: str):
    return datetime.strptime(snapshot_id, "%Y%m%dT%H%M%S%z").astimezone(NY).date()
