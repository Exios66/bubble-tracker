import json
from datetime import UTC, date, datetime

import pytest

from bubble.parse import parse_fear_greed, parse_treasury_csv, parse_yahoo_chart

AS_OF_OPEN = datetime(2026, 12, 18, 15, 0, tzinfo=UTC)  # 10:00 ET, session still open
AS_OF_CLOSE = datetime(2026, 12, 18, 21, 0, tzinfo=UTC)  # 16:00 ET


def _yahoo(*stamps_and_closes: tuple[int, float]) -> bytes:
    stamps = [row[0] for row in stamps_and_closes]
    closes = [row[1] for row in stamps_and_closes]
    n = len(stamps)
    body = {
        "chart": {
            "result": [
                {
                    "meta": {"symbol": "AAA"},
                    "timestamp": stamps,
                    "indicators": {
                        "quote": [
                            {
                                "open": closes,
                                "high": closes,
                                "low": closes,
                                "close": closes,
                                "volume": [10] * n,
                            }
                        ],
                        "adjclose": [{"adjclose": closes}],
                    },
                }
            ],
            "error": None,
        }
    }
    return json.dumps(body).encode()


def test_yahoo_drops_the_open_session_and_keeps_yesterday():
    # 14:30 UTC is 09:30 ET. 1797517800 is 2026-12-17, 1797604200 is 2026-12-18.
    payload = _yahoo((1797517800, 10.0), (1797604200, 11.0))
    rows = parse_yahoo_chart(payload, as_of=AS_OF_OPEN)
    assert [row.session for row in rows] == [date(2026, 12, 17)]
    assert rows[0].symbol == "AAA"
    assert rows[0].adj_close == 10.0


def test_yahoo_keeps_today_once_the_close_has_passed():
    payload = _yahoo((1797517800, 10.0), (1797604200, 11.0))
    rows = parse_yahoo_chart(payload, as_of=AS_OF_CLOSE)
    assert [row.session for row in rows] == [date(2026, 12, 17), date(2026, 12, 18)]


def test_yahoo_skips_a_null_close():
    body = json.loads(_yahoo((1797517800, 10.0)))
    body["chart"]["result"][0]["indicators"]["quote"][0]["close"] = [None]
    rows = parse_yahoo_chart(json.dumps(body).encode(), as_of=AS_OF_CLOSE)
    assert rows == []


def test_yahoo_error_raises():
    payload = json.dumps({"chart": {"result": None, "error": {"code": "bad"}}}).encode()
    with pytest.raises(ValueError, match="yahoo chart error"):
        parse_yahoo_chart(payload, as_of=AS_OF_CLOSE)


def test_treasury_percent_blank_cell_and_unknown_header():
    payload = (
        b'Date,"1 Mo","1.5 Month","3 Mo","2 Yr","10 Yr","Foo"\n'
        b"12/17/2026,4.31,4.34,4.40,4.81,4.99,1\n"
        b"12/16/2026,4.30,4.34,,4.71,4.90,1\n"
    )
    points, skipped = parse_treasury_csv(payload)
    by_key = {(row.series, row.session): row.value for row in points}
    assert by_key[("DGS10", date(2026, 12, 17))] == 4.99
    assert by_key[("DGS2", date(2026, 12, 16))] == 4.71
    assert by_key[("DGS1_5MO", date(2026, 12, 17))] == 4.34
    assert ("DGS3MO", date(2026, 12, 16)) not in by_key
    assert skipped == ["Foo"]


def test_fear_greed_midnight_utc_is_that_date_and_the_live_point_is_dropped():
    payload = json.dumps(
        {
            "fear_and_greed": {"score": 39.0, "rating": "fear"},
            "fear_and_greed_historical": {
                "data": [
                    {"x": 1667260800000.0, "y": 63.5, "rating": "greed"},
                    {"x": 1797605843000.0, "y": 39.4, "rating": "fear"},
                ]
            },
            "market_volatility_vix": {
                "data": [
                    {"x": 1667260800000.0, "y": 25.81, "rating": "fear"},
                    {"x": 1797605843000.0, "y": 19.8, "rating": "fear"},
                ]
            },
        }
    ).encode()
    fear, components = parse_fear_greed(payload, as_of=AS_OF_OPEN)
    assert [(row.session, row.score, row.rating) for row in fear] == [
        (date(2022, 11, 1), 63.5, "greed")
    ]
    assert [(row.component, row.session, row.value) for row in components] == [
        ("market_volatility_vix", date(2022, 11, 1), 25.81)
    ]


def test_naive_as_of_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        parse_yahoo_chart(_yahoo((1797517800, 1.0)), as_of=datetime(2026, 12, 18, 21, 0))
