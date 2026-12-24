"""Turn one vendor payload into rows. Nothing here writes a ledger."""

from __future__ import annotations

import csv
import io
import json
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from bubble.types import Bar, ComponentPoint, Dividend, FearPoint, IntradayBar, YieldPoint

NY = ZoneInfo("America/New_York")
CLOSE = time(16, 0)

# Treasury par yields, in percent. Headers are the curve's own names.
# "1.5 Month" is on the current curve and is kept so a column is not dropped.
YIELD_COLUMNS = {
    "1 Mo": "DGS1MO",
    "1.5 Month": "DGS1_5MO",
    "2 Mo": "DGS2MO",
    "3 Mo": "DGS3MO",
    "4 Mo": "DGS4MO",
    "6 Mo": "DGS6MO",
    "1 Yr": "DGS1",
    "2 Yr": "DGS2",
    "3 Yr": "DGS3",
    "5 Yr": "DGS5",
    "7 Yr": "DGS7",
    "10 Yr": "DGS10",
    "20 Yr": "DGS20",
    "30 Yr": "DGS30",
}


def session_is_complete(session: date, as_of: datetime) -> bool:
    """True once 16:00 America/New_York on `session` has been reached."""
    if as_of.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")
    close_at = datetime.combine(session, CLOSE, tzinfo=NY)
    return as_of >= close_at


def parse_yahoo_chart(payload: bytes, *, as_of: datetime) -> list[Bar]:
    """Daily bars from a Yahoo chart payload. The open session is left out."""
    body = json.loads(payload)
    chart = body.get("chart") or {}
    if chart.get("error"):
        raise ValueError(f"yahoo chart error: {chart['error']}")
    result = chart.get("result") or []
    if not result:
        raise ValueError("yahoo chart returned no result")
    block = result[0]
    symbol = str(block["meta"]["symbol"])
    stamps = block.get("timestamp") or []
    quote = (block.get("indicators") or {}).get("quote") or [{}]
    adj = (block.get("indicators") or {}).get("adjclose") or [{}]
    q = quote[0]
    a = adj[0]
    opens = q.get("open") or []
    highs = q.get("high") or []
    lows = q.get("low") or []
    closes = q.get("close") or []
    volumes = q.get("volume") or []
    adjcloses = a.get("adjclose") or []
    by_session: dict[date, Bar] = {}
    for i, stamp in enumerate(stamps):
        if stamp is None:
            continue
        session = datetime.fromtimestamp(int(stamp), tz=NY).date()
        if not session_is_complete(session, as_of):
            continue
        row = _yahoo_row(symbol, session, i, opens, highs, lows, closes, adjcloses, volumes)
        if row is not None:
            by_session[session] = row
    return [by_session[key] for key in sorted(by_session)]


def parse_yahoo_dividends(payload: bytes, *, as_of: datetime) -> list[Dividend]:
    """Dividends the payload lists, on their ex-dividend sessions. The open session is left out."""
    block = json.loads(payload)["chart"]["result"][0]
    symbol = str(block["meta"]["symbol"])
    out = []
    for event in ((block.get("events") or {}).get("dividends") or {}).values():
        session = datetime.fromtimestamp(int(event["date"]), tz=NY).date()
        if session_is_complete(session, as_of):
            out.append(Dividend(symbol, session, float(event["amount"])))
    return sorted(out, key=lambda row: row.session)


def parse_yahoo_splits(payload: bytes, *, as_of: datetime) -> list[tuple[date, float]]:
    """(first session on the new basis, new shares per old share) for each split the payload lists."""
    block = json.loads(payload)["chart"]["result"][0]
    out = []
    for event in ((block.get("events") or {}).get("splits") or {}).values():
        session = datetime.fromtimestamp(int(event["date"]), tz=NY).date()
        if session_is_complete(session, as_of):
            out.append((session, float(event["numerator"]) / float(event["denominator"])))
    return sorted(out)


def empty_sessions(payload: bytes, *, as_of: datetime) -> list[date]:
    """Completed sessions the payload lists without prices. The vendor does this for a past day at times."""
    block = json.loads(payload)["chart"]["result"][0]
    kept = {bar.session for bar in parse_yahoo_chart(payload, as_of=as_of)}
    stamps = [int(stamp) for stamp in block.get("timestamp") or [] if stamp is not None]
    listed = {datetime.fromtimestamp(stamp, tz=NY).date() for stamp in stamps}
    return sorted(day for day in listed - kept if session_is_complete(day, as_of))


OPEN = time(9, 30)


def parse_yahoo_intraday(payload: bytes, *, as_of: datetime) -> list[IntradayBar]:
    """Regular-session intraday bars of completed sessions.

    A bar is kept when it starts at or after 09:30 and before 16:00 New York time.
    The vendor adds a zero-length 16:00 bar to the latest session only, so it is
    dropped rather than kept on one day and missing on the rest. On an early close it
    stamps the same zero-volume bar at the early close, and on a delayed open (a
    listing day) a zero-volume reference bar before the first trade. So zero-volume
    bars at either end of a session are dropped too. Every bar of a
    session that has not reached 16:00 at `as_of` is dropped, so a bar that was still
    forming is never sealed.
    """
    body = json.loads(payload)
    chart = body.get("chart") or {}
    if chart.get("error"):
        raise ValueError(f"yahoo chart error: {chart['error']}")
    result = chart.get("result") or []
    if not result:
        raise ValueError("yahoo chart returned no result")
    block = result[0]
    symbol = str(block["meta"]["symbol"])
    stamps = block.get("timestamp") or []
    q = ((block.get("indicators") or {}).get("quote") or [{}])[0]
    opens, highs, lows, closes = (q.get(key) or [] for key in ("open", "high", "low", "close"))
    volumes = q.get("volume") or []
    by_stamp: dict[int, IntradayBar] = {}
    for i, stamp in enumerate(stamps):
        if stamp is None:
            continue
        start = datetime.fromtimestamp(int(stamp), tz=NY)
        if not OPEN <= start.time() < CLOSE:
            continue
        if not session_is_complete(start.date(), as_of):
            continue
        try:
            op, hi, lo, cl = opens[i], highs[i], lows[i], closes[i]
        except IndexError:
            continue
        if None in (op, hi, lo, cl):
            continue
        vol = 0 if i >= len(volumes) or volumes[i] is None else int(round(volumes[i]))
        by_stamp[int(stamp)] = IntradayBar(
            symbol=symbol,
            session=start.date(),
            bar_time=start.strftime("%H:%M"),
            stamp=datetime.fromtimestamp(int(stamp), tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            open=float(op),
            high=float(hi),
            low=float(lo),
            close=float(cl),
            volume=vol,
        )
    return _trim_untraded([by_stamp[key] for key in sorted(by_stamp)])


def _trim_untraded(bars: list[IntradayBar]) -> list[IntradayBar]:
    sessions: dict[date, list[IntradayBar]] = {}
    for bar in bars:
        sessions.setdefault(bar.session, []).append(bar)
    kept: list[IntradayBar] = []
    for day in sorted(sessions):
        rows = sessions[day]
        traded = [i for i, bar in enumerate(rows) if bar.volume > 0]
        if traded:
            kept.extend(rows[traded[0] : traded[-1] + 1])
    return kept


def _yahoo_row(
    symbol: str,
    session: date,
    i: int,
    opens: list,
    highs: list,
    lows: list,
    closes: list,
    adjcloses: list,
    volumes: list,
) -> Bar | None:
    try:
        op, hi, lo, cl, adj = opens[i], highs[i], lows[i], closes[i], adjcloses[i]
    except IndexError:
        return None
    if None in (op, hi, lo, cl, adj):
        return None
    vol = 0 if i >= len(volumes) or volumes[i] is None else int(round(volumes[i]))
    return Bar(symbol, session, float(op), float(hi), float(lo), float(cl), float(adj), vol)


def parse_treasury_csv(payload: bytes) -> tuple[list[YieldPoint], list[str]]:
    """Par yields in percent. A blank cell is a missing day, not a zero.

    Returns the points and the header names this parser does not know. Unknown
    headers are reported and not stored, so a renamed column fails a review
    instead of entering the ledger under a guessed series id.
    """
    text = payload.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if reader.fieldnames is None:
        raise ValueError("treasury csv has no header")
    headers = [name.strip() for name in reader.fieldnames if name and name.strip()]
    skipped = [name for name in headers if name != "Date" and name not in YIELD_COLUMNS]
    points: list[YieldPoint] = []
    for raw in reader:
        session_text = (raw.get("Date") or "").strip()
        if not session_text:
            continue
        session = datetime.strptime(session_text, "%m/%d/%Y").date()
        for header, series in YIELD_COLUMNS.items():
            cell = (raw.get(header) or "").strip()
            if not cell or cell.upper() in {"N/A", "NA"}:
                continue
            points.append(YieldPoint(series, session, float(cell)))
    points.sort(key=lambda row: (row.series, row.session))
    return points, skipped


def parse_fear_greed(payload: bytes, *, as_of: datetime) -> tuple[list[FearPoint], list[ComponentPoint]]:
    """CNN Fear & Greed history and the component series beside it.

    A timestamp at exactly 00:00:00 UTC is a date stamp for that UTC date.
    CNN uses that for completed days. Converting it to New York would move
    the print onto the previous evening. Any other timestamp is an instant,
    and its session is the New York date, dropped if that session is still open.
    """
    body = json.loads(payload)
    history = body.get("fear_and_greed_historical")
    if not isinstance(history, dict) or "data" not in history:
        raise ValueError("cnn payload has no fear_and_greed_historical.data")
    fear = _collapse_fear(history["data"], as_of)
    components: list[ComponentPoint] = []
    for name, block in body.items():
        if name in {"fear_and_greed", "fear_and_greed_historical"}:
            continue
        if not isinstance(block, dict) or "data" not in block:
            continue
        components.extend(_collapse_component(name, block["data"], as_of))
    components.sort(key=lambda row: (row.component, row.session))
    return fear, components


def settled(rows: list, last_session: date | None = None) -> list:
    """The rows without the newest session of the payload.

    `last_session` is the newest trading session of the same pull. CNN also lists market
    holidays, and a holiday's row says nothing about whether the session before it is final.

    CNN keeps moving a day's reading until the next session has data: the readings taken on the
    evenings of 18, 21 and 22 Dec 2026 were 3 to 5 points from the ones shown a session later.
    """
    if not rows:
        return []
    newest = max(row.session for row in rows)
    if last_session is not None:
        newest = min(newest, last_session)
    return [row for row in rows if row.session < newest]


def cnn_session(milliseconds: float) -> tuple[date, datetime]:
    instant = datetime.fromtimestamp(milliseconds / 1000.0, tz=UTC)
    midnight = (
        instant.hour == 0
        and instant.minute == 0
        and instant.second == 0
        and instant.microsecond == 0
    )
    if midnight:
        return instant.date(), instant
    ny = instant.astimezone(NY)
    return ny.date(), instant


def _collapse_fear(rows: list[dict], as_of: datetime) -> list[FearPoint]:
    chosen: dict[date, tuple[datetime, FearPoint]] = {}
    for row in rows:
        session, instant = cnn_session(float(row["x"]))
        if not session_is_complete(session, as_of):
            continue
        point = FearPoint(session, float(row["y"]), str(row.get("rating") or "").strip())
        previous = chosen.get(session)
        if previous is None or instant >= previous[0]:
            chosen[session] = (instant, point)
    return [chosen[key][1] for key in sorted(chosen)]


def _collapse_component(name: str, rows: list[dict], as_of: datetime) -> list[ComponentPoint]:
    chosen: dict[date, tuple[datetime, ComponentPoint]] = {}
    for row in rows:
        session, instant = cnn_session(float(row["x"]))
        if not session_is_complete(session, as_of):
            continue
        point = ComponentPoint(name, session, float(row["y"]), str(row.get("rating") or "").strip())
        previous = chosen.get(session)
        if previous is None or instant >= previous[0]:
            chosen[session] = (instant, point)
    return [chosen[key][1] for key in sorted(chosen)]
