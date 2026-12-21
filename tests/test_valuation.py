from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from bubble.config import Name, load_study
from bubble.index import equal_weight_index
from bubble.types import SealedBar, SealedFact, Split
from bubble.valuation import (
    build_valuation,
    dollars,
    group_rows,
    known,
    readings,
    render_valuation,
    share_count,
    split_factor,
    trailing_year,
)

REVENUE = ("us-gaap:Revenues", "us-gaap:Other")


def _fact(start, end, value, filed, *, tag="Revenues", unit="USD", ticker="AAA", taxonomy="us-gaap"):
    return SealedFact(
        ticker=ticker,
        taxonomy=taxonomy,
        tag=tag,
        unit=unit,
        start=date.fromisoformat(start) if start else None,
        end=date.fromisoformat(end),
        accn=f"{ticker}-{filed}",
        value=value,
        form="10-Q",
        filed=date.fromisoformat(filed),
        fy="",
        fp="",
        snapshot_id="20240701T000000Z",
        sealed_at="",
    )


def _two_years(**kw):
    """2023 made 400. The first half of 2024 made 300, against 180 a year before."""
    return [
        _fact("2023-01-01", "2023-12-31", 400, "2024-02-15", **kw),
        _fact("2024-01-01", "2024-03-31", 140, "2024-05-01", **kw),
        _fact("2023-01-01", "2023-03-31", 80, "2024-05-01", **kw),
        # The second 10-Q has the quarter alone as well as the year to date.
        _fact("2024-04-01", "2024-06-30", 160, "2024-08-01", **kw),
        _fact("2024-01-01", "2024-06-30", 300, "2024-08-01", **kw),
        _fact("2023-01-01", "2023-06-30", 180, "2024-08-01", **kw),
    ]


def test_trailing_year_is_last_year_plus_this_year_less_the_same_stretch():
    facts = _two_years()
    assert trailing_year(facts[:1]) == (400, date(2023, 12, 31))
    assert trailing_year(facts[:3]) == (460, date(2024, 3, 31))
    assert trailing_year(facts) == (520, date(2024, 6, 30))


def test_trailing_year_needs_all_three_parts():
    facts = _two_years()
    assert trailing_year(facts[1:]) is None  # no annual figure
    assert trailing_year(facts[:2]) is None  # no comparative
    assert trailing_year([]) is None


def test_a_53_week_year_still_matches():
    facts = [
        _fact("2023-01-30", "2024-01-28", 60, "2024-02-21"),
        _fact("2024-01-29", "2024-04-28", 26, "2024-05-29"),
        _fact("2023-01-30", "2023-04-30", 7, "2024-05-29"),
    ]
    assert trailing_year(facts) == (79, date(2024, 4, 28))


def test_a_figure_counts_from_the_session_after_its_filing_and_goes_stale():
    history = readings(_two_years(), REVENUE, "revenue")
    assert [row.value for row in history] == [400, 460, 520]
    assert known(history, date(2024, 2, 15), 200) is None
    assert known(history, date(2024, 2, 16), 200).value == 400
    assert known(history, date(2024, 5, 1), 200).value == 400
    assert known(history, date(2024, 5, 2), 200).value == 460
    assert known(history, date(2025, 6, 1), 200) is None


def test_a_restatement_does_not_reach_back():
    facts = [*_two_years()[:1], _fact("2023-01-01", "2023-12-31", 390, "2024-06-01")]
    history = readings(facts, REVENUE, "revenue")
    assert known(history, date(2024, 5, 1), 200).value == 400
    assert known(history, date(2024, 6, 3), 200).value == 390


def test_concepts_are_not_mixed_and_the_fresher_one_wins():
    other = _two_years(tag="Other")
    history = readings([_two_years()[0], *other], REVENUE, "revenue")
    # The preferred concept stopped after the annual report. The tie at year end goes to it.
    assert [(row.value, row.concept) for row in history] == [
        (400, "us-gaap:Revenues"),
        (460, "us-gaap:Other"),
        (520, "us-gaap:Other"),
    ]


def test_another_currency_is_not_read_as_dollars():
    assert readings(_two_years(unit="TWD"), REVENUE, "revenue") == []


def test_share_count_takes_the_latest_date_and_the_shortest_period():
    average = [
        _fact("2024-01-01", "2024-06-30", 11, "2024-08-01", unit="shares"),
        _fact("2024-04-01", "2024-06-30", 12, "2024-08-01", unit="shares"),
    ]
    assert share_count(average)[0] == 12
    assert share_count([*average, _fact(None, "2024-07-20", 13, "2024-08-01", unit="shares")])[0] == 13
    assert share_count([]) is None


def test_split_factor_is_open_on_the_left_and_closed_on_the_right():
    splits = [Split("AAA", date(2024, 6, 10), 10, 1)]
    assert split_factor(splits, date(2024, 5, 29), date(2024, 7, 1)) == 10
    assert split_factor(splits, date(2024, 6, 10), date(2024, 7, 1)) == 1
    assert split_factor(splits, date(2024, 5, 29), date(2024, 6, 9)) == 1


SESSIONS = [date(2024, 5, 31), date(2024, 6, 7), date(2024, 6, 10), date(2024, 6, 28), date(2024, 7, 1)]


def _bars(symbol, closes):
    return [
        SealedBar(symbol, day, c, c, c, c, c, 1, "20240701T230000Z", "")
        for day, c in zip(SESSIONS, closes, strict=True)
    ]


def _study():
    study = load_study(Path(__file__).resolve().parents[1] / "configs" / "study.toml")
    return replace(study, index_name="Test Index", index_start=SESSIONS[0], capex_buyers=("AAA", "BBB"))


def _company(ticker, revenue, income, capex, shares):
    flows = {
        "Revenues": revenue,
        "NetIncomeLoss": income,
        "PaymentsToAcquirePropertyPlantAndEquipment": capex,
    }
    rows = [
        _fact("2023-01-01", "2023-12-31", value, "2024-02-15", tag=tag, ticker=ticker)
        for tag, value in flows.items()
    ]
    return [*rows, _count(ticker, shares)]


def _count(ticker, shares):
    tag = "EntityCommonStockSharesOutstanding"
    return _fact(
        None, "2024-02-01", shares, "2024-02-15", tag=tag, ticker=ticker, taxonomy="dei", unit="shares"
    )


def _valuation(names=None, extra=()):
    # AAA splits ten for one on 10 June. Its closes are on the new basis throughout, as
    # the vendor serves them, while its share count was filed before the split.
    aaa = _bars("AAA", [10, 10, 10, 20, 20])
    bbb = _bars("BBB", [50, 50, 50, 50, 100])
    bars = aaa + bbb
    names = names or [Name("AAA", "A", "circle", ""), Name("BBB", "B", "circle", "")]
    headline = equal_weight_index(bars, ["AAA", "BBB"], start=SESSIONS[0])
    facts = [*_company("AAA", 100, 20, 8, 30), *_company("BBB", 50, -30, 4, 2), *extra]
    return build_valuation(
        _study(), headline, bars, bars, facts, [Split("AAA", date(2024, 6, 10), 10, 1)], names
    )


def test_a_split_leaves_no_step_in_market_cap():
    cap = _valuation().name("AAA").market_cap
    # 30 old shares are 300 new ones: 3,000 dollars on both sides of the split.
    assert [cap[day] for day in SESSIONS] == [3000, 3000, 3000, 6000, 6000]


def test_an_ads_ratio_divides_the_share_count():
    value = _valuation([Name("AAA", "A", "circle", "", shares_per_listing=5)])
    assert value.name("AAA").market_cap[SESSIONS[0]] == 600


def test_ratios_and_the_group():
    value = _valuation()
    first = SESSIONS[0]
    assert value.name("AAA").ps[first] == 30 and value.name("AAA").pe[first] == 150
    # A loss has no price to earnings, but it counts in the group's.
    assert first not in value.name("BBB").pe
    point = value.group[0]
    assert (point.names, point.held) == (2, 2)
    assert point.ps == pytest.approx(3100 / 150)
    assert point.pe is None  # 20 less 30 is a loss
    assert value.buyer_capex[0] == (first, 12)


def test_the_cap_weighted_index_weighs_by_market_cap_at_month_end():
    index = _valuation().cap_index
    assert dict(index[0].weights) == pytest.approx({"AAA": 3000 / 3100, "BBB": 100 / 3100})
    # Reset on 28 June to 6,000 and 100. BBB then doubles.
    assert index[-1].ret == pytest.approx(100 / 6100)


def test_nothing_is_built_without_facts():
    bars = _bars("AAA", [10, 10, 10, 10, 10])
    headline = equal_weight_index(bars, ["AAA"], start=SESSIONS[0])
    assert build_valuation(_study(), headline, bars, bars, [], [], [Name("AAA", "A", "circle", "")]) is None


def test_the_report_names_the_index_and_says_why_a_name_is_blank():
    foreign = [
        _fact("2023-01-01", "2023-12-31", 9, "2024-02-15", ticker="CCC", unit="TWD"),
        _count("CCC", 9),
    ]
    names = [Name(t, t, "circle", "") for t in ("AAA", "BBB", "CCC", "DDD")]
    value = _valuation(names, foreign)
    text = render_valuation(value)
    assert "| DDD |" in text and "no SEC facts" in text
    assert "no price beside a current share count" in text  # CCC
    assert len(group_rows(value)) == len(SESSIONS)
    assert dollars(3.2e12) == "$3.20T" and dollars(-4.5e9) == "-$4.5B" and dollars(None) == ""
