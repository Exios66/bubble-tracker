"""The written record. Every number comes from the measurement, not from a second fetch."""

from __future__ import annotations

from bubble.measure import Measurement, series_drawdown, series_vol, sleeve_total
from bubble.stats import STANDS_OUT

YIELD_LABEL = {
    "DGS3MO": "3-month",
    "DGS2": "2-year",
    "DGS10": "10-year",
    "DGS30": "30-year",
}


def render_summary(
    measurement: Measurement,
    *,
    snapshot_id: str,
    n_bars: int,
    n_yields: int,
    n_fear: int,
    n_revisions: int,
    fear_horizon: int,
    title: str,
) -> str:
    name = measurement.index_name
    index_return = measurement.total_returns.get(name)
    spy = measurement.total_returns.get("SPY")
    lines = [
        f"# {title}",
        "",
        (
            f"Sealed through {measurement.last_session.isoformat()}. "
            f"Snapshot `{snapshot_id}`. The {name} is equal-weight, "
            f"rebalanced at the last session of each month, and set to 100 on "
            f"{measurement.anchor.isoformat()}."
        ),
        "",
        _lead(index_return, spy, measurement),
        "",
        "## Index and benchmarks",
        "",
        _return_table(measurement),
        "",
        _path_sentence(measurement),
        "",
        "## Trailing windows",
        "",
        "A window is N sealed prints of that series, ending on its last print, not N calendar days.",
        "",
        _trailing_table(measurement),
        "",
        "## Sleeves",
        "",
        _sleeve_table(measurement),
        "",
        "## Constituents",
        "",
        (
            "Return is the level on the last sealed session divided by the level on the first sealed "
            "session, minus one. The level is chained from each session's sealed return, so a "
            "dividend paid between two pulls stays in it, and one the vendor posts late is added on its "
            "ex-date. `Since anchor` uses the first sealed print on "
            "or after the index base date, so a listing that begins later is measured from its own "
            "first close. `In the index from` is the first session whose return used a non-zero weight. "
            "SpaceX (SPCX) and Anthropic (ANT) are in this table."
        ),
        "",
        _constituent_table(measurement),
        "",
        "## Treasury yields",
        "",
        (
            "Yields are the US Treasury par curve, in percent, from the daily curve published by "
            "the Treasury. They are not a CBOE yield index."
        ),
        "",
        _yield_table(measurement),
        "",
        _corr_sentence(measurement),
        "",
        "## Fear and greed",
        "",
        (
            f"The next column is the mean {name} return over the "
            f"{fear_horizon} sessions after a day with that rating. "
            "The last row is every rated day, the figure to compare the others with. The windows "
            "overlap, so t allows for that. Five ratings are compared, so one stands out from the "
            f"other days only with a t beyond {STANDS_OUT} either way. " + _standing_out(measurement)
        ),
        "",
        _fear_table(measurement, fear_horizon),
        "",
        "## What is sealed",
        "",
        (
            f"{n_bars} equity and ETF bars, {n_yields} yield points, {n_fear} fear-and-greed days. "
            f"Vendor revisions recorded and not applied: {n_revisions}."
        ),
        "",
        (
            "Rows dated before the first snapshot were not observed by this ledger on those days. "
            "They are what the vendor published at that snapshot, and a later pull does not replace them. "
            "Each later session is sealed from the first pull that holds it. "
            "A session that has not reached 16:00 America/New_York is not sealed."
        ),
        "",
    ]
    return "\n".join(lines)


def _lead(index_return, spy, measurement: Measurement) -> str:
    if index_return is None:
        return "The index return could not be computed."
    sentence = (
        f"From {measurement.anchor.isoformat()} to {measurement.last_session.isoformat()} "
        f"the {measurement.index_name} returned {_pct(index_return)}."
    )
    if spy is not None:
        sentence += f" SPY returned {_pct(spy)} over its own sealed prints from the same rebase."
    return sentence


def _path_sentence(measurement: Measurement) -> str:
    drawdown = series_drawdown(measurement.headline)
    vol = series_vol(measurement.headline)
    beta = measurement.beta_spy
    parts = []
    if drawdown is not None:
        parts.append(f"The index drawdown from its running peak was {_pct(drawdown)} at the worst point.")
    if vol is not None:
        parts.append(f"Annualized volatility of daily returns was {_pct(vol)}.")
    if beta is not None:
        parts.append(
            f"The slope of daily index returns on SPY was {beta:.2f} over {measurement.beta_spy_n} sessions."
        )
    return " ".join(parts)


def _return_table(measurement: Measurement) -> str:
    order = [
        measurement.index_name,
        "SPY",
        "QQQ",
        "IWM",
        "DIA",
        "VTI",
        "XLK",
        "SMH",
        "AGG",
        "TLT",
        "IEF",
        "SHY",
        "LQD",
        "HYG",
    ]
    lines = ["| Series | Return from its rebase |", "|---|---:|"]
    for symbol in order:
        lines.append(f"| {symbol} | {_pct(measurement.total_returns.get(symbol))} |")
    return "\n".join(lines)


def _trailing_table(measurement: Measurement) -> str:
    if not measurement.trailing:
        return ""
    horizons = [key for key in measurement.trailing[0] if key.startswith("s") and key[1:].isdigit()]
    header = "| Series | Since rebase | " + " | ".join(_horizon_label(key) for key in horizons) + " |"
    rule = "|---|---:|" + "---:|" * len(horizons)
    lines = [header, rule]
    for row in measurement.trailing:
        cells = [_pct(row.get("since_anchor"))] + [_pct(row.get(key)) for key in horizons]
        lines.append(f"| {row['symbol']} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _sleeve_table(measurement: Measurement) -> str:
    lines = ["| Sleeve | Return | Names at the last session |", "|---|---:|---:|"]
    for sleeve, points in measurement.sleeves.items():
        # A sleeve whose last name left has no point on the last session.
        n_names = points[-1].n_names if points and points[-1].session == measurement.last_session else 0
        lines.append(f"| {sleeve} | {_pct(sleeve_total(points))} | {n_names} |")
    return "\n".join(lines)


def _constituent_table(measurement: Measurement) -> str:
    lines = [
        "| Symbol | Sleeve | First close | In the index from | Sealed return | Since anchor |",
        "|---|---|---|---|---:|---:|",
    ]
    for row in measurement.constituents:
        lines.append(
            "| {symbol} | {sleeve} | {first} | {entered} | {sealed} | {since} |".format(
                symbol=row["symbol"],
                sleeve=row["sleeve"],
                first=_date(row["first_close"]),
                entered=_date(row["in_index_from"])
                + (f", until {_date(row['in_index_until'])}" if row["in_index_until"] else ""),
                sealed=_pct(row["return_sealed"]),
                since=_pct(row["return_since_anchor"]),
            )
        )
    return "\n".join(lines)


def _yield_table(measurement: Measurement) -> str:
    lines = ["| Yield | First | Last | Change |", "|---|---:|---:|---:|"]
    for row in measurement.yield_changes:
        label = YIELD_LABEL.get(row["series"], row["series"])
        start = row.get("start")
        end = row.get("end")
        lines.append(
            f"| {label} | {_num(start)} | {_num(end)} | {_bp(row.get('change_bp'))} |"
        )
    return "\n".join(lines)


def _corr_sentence(measurement: Measurement) -> str:
    if measurement.corr_10y is None:
        return "There were not enough overlapping sessions to compare the index with the 10-year yield."
    return (
        f"Correlation of the daily index return with the same-day change in the 10-year yield "
        f"was {measurement.corr_10y:.2f} over {measurement.corr_10y_n} sessions."
    )


def _standing_out(measurement: Measurement) -> str:
    names = [
        row["rating"]
        for row in measurement.fear_buckets
        if row["t_vs_other_days"] is not None and abs(row["t_vs_other_days"]) > STANDS_OUT
    ]
    return f"Those that do: {', '.join(names)}." if names else "None does."


def _fear_table(measurement: Measurement, fear_horizon: int) -> str:
    if not measurement.fear_buckets:
        return f"No fear-and-greed rating had {fear_horizon} later index sessions."
    lines = [
        "| Rating | Sessions | Mean forward return | t against the other days |",
        "|---|---:|---:|---:|",
    ]
    for row in measurement.fear_buckets:
        lines.append(
            f"| {row['rating']} | {row['sessions']} | {_pct(row['mean_forward_return'])} | "
            f"{_num(row['t_vs_other_days'])} |"
        )
    return "\n".join(lines)


def _horizon_label(key: str) -> str:
    count = int(key[1:])
    unit = "session" if count == 1 else "sessions"
    return f"{count} {unit}"


def _pct(value) -> str:
    if value is None:
        return "—"
    return f"{value * 100:.1f}%"


def _num(value) -> str:
    if value is None:
        return "—"
    return f"{value:.2f}"


def _bp(value) -> str:
    if value is None:
        return "—"
    return f"{value:+.0f} bp"


def _date(value) -> str:
    if value is None:
        return "—"
    return value.isoformat()
