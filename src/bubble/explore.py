"""Read the sealed path back out of DuckDB and write the exploratory note."""

from __future__ import annotations

from pathlib import Path

import duckdb


def render_exploration(connection: duckdb.DuckDBPyConnection) -> str:
    years = _rows(connection, "08_calendar_years.sql")
    drawdown = _one(connection, "09_drawdown.sql")
    months = _one(connection, "10_months.sql")
    corr = _rows(connection, "11_correlation.sql")
    rolling = _one(connection, "12_rolling_correlation.sql")
    weight = _one(connection, "13_weights.sql")
    sleeves = _rows(connection, "14_sleeve_years.sql")
    lines = [
        "# The sealed path",
        "",
        "These cuts read the DuckDB database built from the sealed ledger.",
        "They describe that sample. They are not a forecast, and they are not a",
        "claim that a bubble has been confirmed or ruled out.",
        "",
        "The queries are in `sql/examples/08` through `sql/examples/14`.",
        "The same results are printed in [`sql.md`](sql.md).",
        "",
    ]
    if drawdown and drawdown[0] is not None:
        lines.extend(
            [
                "## Peak and drawdown",
                "",
                (
                    f"The index peaked at {drawdown[1]} on {drawdown[0]}. "
                    f"The worst drawdown from a running peak was {drawdown[3]}%, "
                    f"with the trough on {drawdown[2]}. "
                    f"On the last sealed session the index was {drawdown[4]}% "
                    f"from that peak."
                ),
                "",
            ]
        )
    if years:
        lines.extend(
            [
                "## Calendar years",
                "",
                "The first year starts on the index base. A later year runs from the",
                "previous year's last session to this year's last session.",
                "",
                f"| Year | Last session | {_index_name(connection)} | SPY | SMH |",
                "|---|---|---:|---:|---:|",
            ]
        )
        for year, session, index_pct, spy_pct, smh_pct in years:
            lines.append(
                f"| {year} | {session} | {_pct(index_pct)} | {_pct(spy_pct)} | {_pct(smh_pct)} |"
            )
        lines.append("")
    if sleeves:
        lines.extend(
            [
                "## Sleeves by calendar year",
                "",
                "Each sleeve is equal-weight on its own names. A sleeve that lists later",
                "is measured from its own first level in that first year.",
                "",
                "| Sleeve | Year | Return |",
                "|---|---|---:|",
            ]
        )
        for sleeve, year, ret in sleeves:
            lines.append(f"| {sleeve} | {year} | {_pct(ret)} |")
        lines.append("")
    if months and months[0]:
        share = months[2]
        share_pct = "" if share is None else f"{100 * float(share):.1f}%"
        lines.extend(
            [
                "## Months",
                "",
                (
                    f"{months[1]} of {months[0]} monthly returns were positive. "
                    f"The five strongest months account for {share_pct} of the summed log return."
                ),
                "",
            ]
        )
    if corr:
        lines.extend(
            [
                "## Correlation with SPY and SMH",
                "",
                "Daily index returns against each benchmark's own daily adjusted-close return.",
                "",
                "| Year | Sessions | SPY | SMH |",
                "|---|---:|---:|---:|",
            ]
        )
        for year, sessions, corr_spy, corr_smh in corr:
            lines.append(
                f"| {year} | {sessions} | {_corr(corr_spy)} | {_corr(corr_smh)} |"
            )
        lines.append("")
    if rolling and rolling[0]:
        lines.extend(
            [
                (
                    f"Over {rolling[0]} windows of 63 sessions, the median correlation was "
                    f"{_corr(rolling[1])} with SPY and {_corr(rolling[4])} with SMH. "
                    f"The latest window was {_corr(rolling[5])} with SPY and {_corr(rolling[6])} with SMH."
                ),
                "",
            ]
        )
    if weight and weight[0] is not None:
        lines.extend(
            [
                "## Weights between rebalances",
                "",
                (
                    f"The largest weight was {weight[1]} at {weight[2]}% on {weight[0]}, "
                    f"with {weight[3]} names. Equal weight that day was {weight[4]}%. "
                    f"The Herfindahl index that day was {weight[5]}."
                ),
                "",
            ]
        )
    return "\n".join(lines)


def _index_name(connection: duckdb.DuckDBPyConnection) -> str:
    row = connection.execute("SELECT value FROM study WHERE key = 'index_name'").fetchone()
    return row[0] if row else "Index"


def _rows(connection: duckdb.DuckDBPyConnection, name: str) -> list[tuple]:
    return connection.execute(_sql(name)).fetchall()


def _one(connection: duckdb.DuckDBPyConnection, name: str) -> tuple | None:
    rows = _rows(connection, name)
    if not rows:
        return None
    return rows[0]


def _sql(name: str) -> str:
    path = _examples() / name
    return path.read_text()


def _examples() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "sql" / "examples"
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("sql/examples not found from the package location")


def _pct(value: object) -> str:
    if value is None:
        return ""
    return f"{float(value):+.1f}%"


def _corr(value: object) -> str:
    if value is None:
        return ""
    return f"{float(value):.2f}"
