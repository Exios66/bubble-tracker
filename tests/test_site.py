import json
from dataclasses import replace
from datetime import date
from types import SimpleNamespace

import pytest

from bubble.site import _aligned, _day, stamp_headline, stamp_title, write_site
from bubble.types import IntradayBar, SealedBar

D1, D2, D3 = date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 18)


def test_aligned_rebases_to_100_and_is_null_before_a_listing():
    sessions = [D1, D2, D3]
    assert _aligned(sessions, {D2: 50.0, D3: 75.0}) == [None, 100.0, 150.0]
    # Only ratios are read, so the base cancels: five significant figures either way.
    levels = _aligned(sessions, {D1: 3.0, D2: 3.1, D3: 26.43})
    assert levels[2] / levels[0] - 1 == pytest.approx(26.43 / 3.0 - 1, abs=1e-4)
    # The last level is kept finer: 876.948239 is +776.9%, and at five figures it would read +777.0%.
    assert _aligned(sessions, {D1: 100.0, D2: 869.56253, D3: 876.948239}) == [100.0, 869.56, 876.94824]
    # A yield or a score keeps its own units.
    assert _aligned(sessions, {D1: 4.981, D3: 5.0}, rebase=False, digits=2) == [4.98, None, 5.0]


def _intraday(symbol: str, stamp: str, close: float) -> IntradayBar:
    return IntradayBar(symbol, D3, stamp, f"{D3}T{stamp}:00Z", close, close, close, close, 1)


def _daily(symbol: str, session: date, close: float) -> SealedBar:
    return SealedBar(symbol, session, close, close, close, close, close, 1, "s", "t")


def test_the_last_session_is_measured_from_the_previous_close_and_weighted_like_the_index():
    raw = [
        _daily("AAA", D1, 90.0),
        _daily("AAA", D2, 200.0),
        _daily("BBB", D2, 50.0),
        _daily("SPY", D2, 400.0),
        # AAA split 2:1 before the last session: 200 the day before is 100 on the new basis.
        _daily("AAA", D3, 104.0),
    ]
    bars = [
        _intraday("AAA", "09:30", 102.0),
        _intraday("AAA", "09:45", 104.0),
        # BBB has no 09:30 bar: it is flat until its first bar, then holds its last move.
        _intraday("BBB", "09:45", 45.0),
        _intraday("SPY", "09:30", 404.0),
        _intraday("SPY", "09:45", 402.0),
        # An earlier session is not the last session.
        replace(_intraday("AAA", "09:30", 1.0), session=D2),
    ]
    result = SimpleNamespace(
        headline=[SimpleNamespace(session=D3, weights=(("AAA", 0.75), ("BBB", 0.25)))],
    )
    levels = [
        replace(_daily("AAA", D2, 0.0), adj_close=50.0),
        replace(_daily("AAA", D3, 0.0), adj_close=52.0),
    ]
    day = _day(result, levels, raw, bars, ["AAA", "BBB"])
    assert day["session"] == "2026-12-18"
    assert day["stamps"] == ["09:30", "09:45"]
    assert day["series"]["AAA"] == [pytest.approx(0.02), pytest.approx(0.04)]
    assert day["series"]["BBB"] == [0.0, pytest.approx(-0.10)]
    assert day["series"]["SPY"] == [pytest.approx(0.01), pytest.approx(0.005)]
    assert day["index"] == [pytest.approx(0.75 * 0.02), pytest.approx(0.75 * 0.04 - 0.25 * 0.10)]


def test_no_intraday_bars_means_no_day():
    assert _day(SimpleNamespace(headline=[]), [], [], [], []) is None


def test_site_json_is_strict_json(tmp_path):
    path = tmp_path / "docs" / "data" / "site.json"
    write_site(path, {"index": [100.0, None, 101.5]})
    assert json.loads(path.read_text()) == {"index": [100.0, None, 101.5]}
    with pytest.raises(ValueError):
        write_site(path, {"index": [float("nan")]})


def test_the_configured_title_is_written_into_the_page(tmp_path):
    page = tmp_path / "index.html"
    page.write_text(
        "<title>Old Ledger: twenty AI companies</title>\n"
        '<meta property="og:title" content="Old Ledger">\n'
        '<p class="mark"><a href="./">Old Ledger</a></p>\n'
    )
    stamp_title(page, "R&D Ledger")
    text = page.read_text()
    assert "<title>R&amp;D Ledger: twenty AI companies</title>" in text
    assert 'content="R&amp;D Ledger"' in text
    assert '<a href="./">R&amp;D Ledger</a>' in text
    page.write_text("<title>No masthead: here</title>")
    with pytest.raises(ValueError):
        stamp_title(page, "New")


def test_the_opening_figures_are_written_into_the_page(tmp_path):
    page = tmp_path / "index.html"
    page.write_text(
        '<h1 id="headline">old\nfigure</h1>\n<p class="deck" id="deck">old</p>\n<p class="deck">kept</p>\n'
    )
    site = {
        "meta": {"index_name": "R&D Index", "anchor": "2022-11-30", "last": "2026-12-01"},
        "index": [100.0, 1234.5],
        "benchmarks": [{"ticker": "SPY", "levels": [None, 50.0, 75.0]}],
    }
    stamp_headline(page, site)
    text = page.read_text()
    assert "$100 put into the R&amp;D Index on 30 Nov 2022 was worth" in text
    assert '<span class="figure">$1,234.50</span> at the close on 1 Dec 2026.</h1>' in text
    assert '<span class="figure">$150.00</span>.</p>' in text
    assert "old" not in text and '<p class="deck">kept</p>' in text
    page.write_text('<h1 id="headline">no deck</h1>')
    with pytest.raises(ValueError):
        stamp_headline(page, site)
