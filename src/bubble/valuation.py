"""What the names cost against what they earn, as it was known on each session.

Every figure uses only filings that reached EDGAR before the session, so a level on
an old date is not improved by a later restatement. See docs/methodology.md, section 5d.
"""

from __future__ import annotations

from bisect import bisect_left
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from bubble.config import Name, Study
from bubble.index import IndexPoint, month_end_index
from bubble.types import Fact, SealedBar, SealedFact, Split

FLOWS = ("revenue", "net_income", "capex")
# Slack, in days, when matching fiscal periods: 52- and 53-week years move a few days.
SLACK = 10


@dataclass(frozen=True)
class Reading:
    """A figure as of one filing: a trailing-twelve-month sum, or a share count."""

    value: float
    end: date
    filed: date
    concept: str


@dataclass
class NameValuation:
    ticker: str
    name: str
    # Per metric, what became known on each filing date, oldest first.
    history: dict[str, list[Reading]] = field(default_factory=dict)
    # Per session with a price: market cap, and the ratios it allows.
    market_cap: dict[date, float] = field(default_factory=dict)
    ps: dict[date, float] = field(default_factory=dict)
    pe: dict[date, float] = field(default_factory=dict)
    note: str = ""


@dataclass(frozen=True)
class GroupPoint:
    """The names the index held on a session that have both a market cap and revenue."""

    session: date
    names: int
    held: int
    market_cap: float
    revenue: float
    net_income: float

    @property
    def ps(self) -> float:
        return self.market_cap / self.revenue

    @property
    def pe(self) -> float | None:
        return self.market_cap / self.net_income if self.net_income > 0 else None


@dataclass
class Valuation:
    index_name: str
    last: date
    names: list[NameValuation]
    group: list[GroupPoint]
    cap_index: list[IndexPoint]
    buyers: tuple[str, ...]
    # Sessions on which every buyer has a figure, and their summed capital spending.
    buyer_capex: list[tuple[date, float]]
    flow_max_age: int
    shares_max_age: int

    def name(self, ticker: str) -> NameValuation | None:
        return next((row for row in self.names if row.ticker == ticker), None)

    def at(self, ticker: str, metric: str, session: date) -> Reading | None:
        row = self.name(ticker)
        limit = self.shares_max_age if metric == "shares" else self.flow_max_age
        return known(row.history.get(metric, []), session, limit) if row else None


def trailing_year(facts: list[Fact]) -> tuple[float, date] | None:
    """Twelve months to the latest period end in one concept's facts.

    At a fiscal year end it is the annual figure. Inside a year it is last year, plus
    this year to date, minus the same stretch of last year: each a number the company
    reported, so no quarter has to be backed out. None if one of the three is missing.
    """
    periods: dict[tuple[date, date], float] = {}
    for fact in sorted(facts, key=lambda row: (row.filed, row.accn)):
        if fact.start is not None:
            periods[(fact.start, fact.end)] = fact.value  # the latest filing's word
    annual = {key: value for key, value in periods.items() if 350 <= _days(key) <= 380}
    partial = {key: value for key, value in periods.items() if 75 <= _days(key) <= 300}
    if not annual:
        return None
    latest = max(end for _, end in [*annual, *partial])
    year = next((value for (_, end), value in annual.items() if end == latest), None)
    if year is not None:
        return year, latest
    current = max((key for key in partial if key[1] == latest), key=_days)
    prior_year = next(
        (key for key in annual if abs((current[0] - key[1]).days - 1) <= SLACK), None
    )
    if prior_year is None:
        return None
    prior_part = next(
        (
            key
            for key in partial
            if abs((key[0] - prior_year[0]).days) <= SLACK and abs(_days(key) - _days(current)) <= SLACK
        ),
        None,
    )
    if prior_part is None:
        return None
    return annual[prior_year] + partial[current] - partial[prior_part], latest


def share_count(facts: list[Fact]) -> tuple[float, date, date] | None:
    """The count for the latest date or period, with its end and its filing date. Of
    several periods with one end, the shortest is nearest to the count on that day."""
    if not facts:
        return None
    end = max(fact.end for fact in facts)
    last = [fact for fact in facts if fact.end == end and fact.value > 0]
    if not last:
        return None
    pick = min(last, key=lambda f: ((f.end - f.start).days if f.start else 0, -f.filed.toordinal(), f.accn))
    return pick.value, pick.end, pick.filed


def readings(facts: list[Fact], concepts: tuple[str, ...], metric: str) -> list[Reading]:
    """What each filing date made known about one metric of one company.

    Concepts are never mixed inside one figure. The one that reaches the latest period
    is used, and the configured order breaks a tie."""
    unit = "shares" if metric == "shares" else "USD"
    by_concept: dict[str, list[Fact]] = defaultdict(list)
    for fact in facts:
        concept = f"{fact.taxonomy}:{fact.tag}"
        if concept in concepts and fact.unit == unit:
            by_concept[concept].append(fact)
    out: list[Reading] = []
    for day in sorted({fact.filed for rows in by_concept.values() for fact in rows}):
        best: Reading | None = None
        for concept in concepts:
            seen = [fact for fact in by_concept.get(concept, []) if fact.filed <= day]
            if metric == "shares":
                count = share_count(seen)
                found = Reading(count[0], count[1], count[2], concept) if count else None
            else:
                total = trailing_year(seen)
                found = Reading(total[0], total[1], day, concept) if total else None
            if found is not None and (best is None or found.end > best.end):
                best = found
        if best is None:
            continue
        previous = out[-1] if out else None
        if previous and (previous.value, previous.end, previous.concept) == (
            best.value,
            best.end,
            best.concept,
        ):
            continue
        out.append(best)
    return out


def known(history: list[Reading], session: date, max_age: int) -> Reading | None:
    """The reading a buyer had on `session`: filed before it, and not gone stale."""
    # Many filings land after the close, so one counts from the next session.
    index = bisect_left([row.filed for row in history], session)
    if index == 0:
        return None
    row = history[index - 1]
    return row if session - row.end <= timedelta(days=max_age) else None


def split_factor(splits: list[Split], after: date, through: date) -> float:
    """New shares per old one from the splits in (after, through]."""
    factor = 1.0
    for split in splits:
        if after < split.session <= through:
            factor *= split.numerator / split.denominator
    return factor


def build_valuation(
    study: Study,
    headline: list[IndexPoint],
    raw_bars: list[SealedBar],
    level_bars: list[SealedBar],
    facts: list[SealedFact],
    splits: list[Split],
    constituents: list[Name],
) -> Valuation | None:
    """None until SEC facts are sealed. `raw_bars` carry the sealed close, and
    `level_bars` the total-return level the cap-weighted index is chained from."""
    if not facts:
        return None
    concepts = dict(study.metrics)
    facts_of: dict[str, list[Fact]] = defaultdict(list)
    for fact in facts:
        facts_of[fact.ticker].append(fact)
    splits_of: dict[str, list[Split]] = defaultdict(list)
    for split in splits:
        splits_of[split.symbol].append(split)
    start = headline[0].session
    closes: dict[str, list[SealedBar]] = defaultdict(list)
    for bar in raw_bars:
        if bar.session >= start:
            closes[bar.symbol].append(bar)

    names = []
    for row in constituents:
        value = NameValuation(row.ticker, row.name)
        for metric, tags in concepts.items():
            value.history[metric] = readings(facts_of[row.ticker], tags, metric)
        for bar in closes[row.ticker]:
            shares = known(value.history.get("shares", []), bar.session, study.shares_max_age_days)
            if shares is None:
                continue
            # The sealed close is on the share basis of the day it was pulled. The
            # count is on the basis of the day it was filed.
            pulled = datetime.strptime(bar.snapshot_id[:8], "%Y%m%d").date()
            factor = split_factor(splits_of[row.ticker], shares.filed, pulled)
            cap = bar.close * shares.value * factor / row.shares_per_listing
            value.market_cap[bar.session] = cap
            revenue = known(value.history.get("revenue", []), bar.session, study.flow_max_age_days)
            income = known(value.history.get("net_income", []), bar.session, study.flow_max_age_days)
            if revenue is not None and revenue.value > 0:
                value.ps[bar.session] = cap / revenue.value
            if income is not None and income.value > 0:
                value.pe[bar.session] = cap / income.value
        value.note = _note(facts_of[row.ticker], value)
        names.append(value)

    by_ticker = {row.ticker: row for row in names}
    group = []
    for point in headline:
        held = [ticker for ticker, weight in point.weights if weight > 0]
        cap = revenue = income = 0.0
        counted = 0
        for ticker in held:
            row = by_ticker.get(ticker)
            if row is None or point.session not in row.ps:
                continue
            earned = known(row.history["net_income"], point.session, study.flow_max_age_days)
            if earned is None:
                continue
            cap += row.market_cap[point.session]
            revenue += known(row.history["revenue"], point.session, study.flow_max_age_days).value
            income += earned.value
            counted += 1
        if counted:
            group.append(GroupPoint(point.session, counted, len(held), cap, revenue, income))

    def by_cap(present: list[str], session: date) -> dict[str, float]:
        caps = {t: by_ticker[t].market_cap[session] for t in present if session in by_ticker[t].market_cap}
        total = sum(caps.values())
        return {ticker: cap / total for ticker, cap in caps.items()} if total > 0 else {}

    cap_index = month_end_index(
        level_bars, [row.ticker for row in constituents], by_cap, start=start, base_level=study.base_level
    )
    buyer_capex = []
    for point in headline:
        spent = [
            known(by_ticker[t].history.get("capex", []), point.session, study.flow_max_age_days)
            for t in study.capex_buyers
            if t in by_ticker
        ]
        if spent and all(row is not None for row in spent):
            buyer_capex.append((point.session, sum(row.value for row in spent)))
    return Valuation(
        index_name=study.index_name,
        last=headline[-1].session,
        names=names,
        group=group,
        cap_index=cap_index,
        buyers=study.capex_buyers,
        buyer_capex=buyer_capex,
        flow_max_age=study.flow_max_age_days,
        shares_max_age=study.shares_max_age_days,
    )


def _note(facts: list[Fact], value: NameValuation) -> str:
    """Why a name has no price-to-sales on the last session, in a few words."""
    if not facts:
        return "no SEC facts"
    if not value.history.get("shares"):
        return "no share count"
    if not value.market_cap:
        return "no price beside a current share count"
    last = max(value.market_cap)
    if last in value.ps:
        return ""
    if value.history.get("revenue"):
        return "revenue out of date"
    foreign = sorted({f.unit for f in facts if f.start and len(f.unit) == 3 and f.unit != "USD"})
    return f"reports in {', '.join(foreign)}" if foreign else "under a year of filings"


def _days(period: tuple[date, date]) -> int:
    return (period[1] - period[0]).days + 1


def render_valuation(value: Valuation) -> str:
    last = value.last
    lines = [
        "# Valuation",
        "",
        (
            f"Through {last.isoformat()}. Revenue, net income and capital spending are trailing twelve "
            "months from SEC filings, using only filings that reached EDGAR before each session. Market "
            "cap is the sealed close times the latest share count filed, on one split basis. A ratio "
            "needs figures in US dollars; a company that reports in another currency has none."
        ),
        "",
        "This describes what the names cost against what they had reported. It is not a forecast.",
        "",
    ]
    if value.group:
        first, now = value.group[0], value.group[-1]
        lines += [
            "## The group",
            "",
            "Summed over the names the index held that have a market cap, revenue and net income.",
            "",
            "| | Names | Market cap | Revenue | Net income | Price to sales | Price to earnings |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
        high = max(value.group, key=lambda row: row.ps)
        for label, row in (("First", first), ("Highest price to sales", high), ("Last", now)):
            lines.append(
                f"| {label}, {row.session.isoformat()} | {row.names} of {row.held} | "
                f"{dollars(row.market_cap)} | {dollars(row.revenue)} | {dollars(row.net_income)} | "
                f"{row.ps:.1f} | {_ratio(row.pe)} |"
            )
        lines.append("")
    if value.buyer_capex:
        (first_day, first_sum), (last_day, last_sum) = value.buyer_capex[0], value.buyer_capex[-1]
        lines += [
            "## The bill",
            "",
            (
                f"Capital spending of {', '.join(value.buyers)}, trailing twelve months: "
                f"{dollars(first_sum)} as known on {first_day.isoformat()}, {dollars(last_sum)} on "
                f"{last_day.isoformat()}."
            ),
            "",
        ]
    if len(value.cap_index) > 1:
        base, end = value.cap_index[0], value.cap_index[-1]
        lines += [
            "## Weighted by size",
            "",
            (
                f"The same names on the same month-end calendar, weighted by market cap instead of "
                f"equally, returned {end.level / base.level - 1:+.1%} from {base.session.isoformat()} to "
                f"{end.session.isoformat()}. It holds only names with a share count: {end.n_names} on the "
                "last session."
            ),
            "",
        ]
    lines += [
        "## Every name",
        "",
        f"On {last.isoformat()}.",
        "",
        "| Name | Market cap | Revenue | Net income | Capital spending | P/S | P/E | Period to | Note |",
        "|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for row in value.names:
        flows = {metric: value.at(row.ticker, metric, last) for metric in FLOWS}
        revenue = flows["revenue"]
        cells = [dollars(item.value) if item else "" for item in flows.values()]
        lines.append(
            f"| {row.ticker} | {dollars(row.market_cap.get(last))} | {' | '.join(cells)} | "
            f"{_ratio(row.ps.get(last))} | {_ratio(row.pe.get(last))} | "
            f"{revenue.end.isoformat() if revenue else ''} | {row.note} |"
        )
    return "\n".join(lines) + "\n"


def dollars(value: float | None) -> str:
    if value is None:
        return ""
    sign = "-" if value < 0 else ""
    size = abs(value)
    for limit, suffix in ((1e12, "T"), (1e9, "B"), (1e6, "M")):
        if size >= limit:
            digits = 2 if suffix == "T" else 1
            return f"{sign}${size / limit:,.{digits}f}{suffix}"
    return f"{sign}${size:,.0f}"


def _ratio(value: float | None) -> str:
    return "" if value is None else f"{value:.1f}"


def name_rows(value: Valuation) -> list[list[str]]:
    return [
        [
            row.ticker,
            session.isoformat(),
            f"{cap:.0f}",
            _cell(row.ps.get(session)),
            _cell(row.pe.get(session)),
        ]
        for row in value.names
        for session, cap in sorted(row.market_cap.items())
    ]


def reading_rows(value: Valuation) -> list[list[str]]:
    return [
        [row.ticker, metric, item.filed.isoformat(), item.end.isoformat(), f"{item.value:.0f}", item.concept]
        for row in value.names
        for metric, history in row.history.items()
        for item in history
    ]


def group_rows(value: Valuation) -> list[list[str]]:
    group = {row.session: row for row in value.group}
    capex = dict(value.buyer_capex)
    levels = {point.session: point.level for point in value.cap_index}
    out = []
    for session in sorted(set(group) | set(capex) | set(levels)):
        row = group.get(session)
        out.append(
            [
                session.isoformat(),
                str(row.names) if row else "",
                f"{row.market_cap:.0f}" if row else "",
                f"{row.revenue:.0f}" if row else "",
                f"{row.net_income:.0f}" if row else "",
                f"{capex[session]:.0f}" if session in capex else "",
                f"{levels[session]:.6f}" if session in levels else "",
            ]
        )
    return out


def _cell(value: float | None) -> str:
    return "" if value is None else f"{value:.4f}"
