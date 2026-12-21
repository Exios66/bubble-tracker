"""DuckDB database built from the sealed CSVs.

The CSV ledger stays the receipt. The database is the surface for SQL: typed
tables, primary keys on the seal, and views for returns, the curve, and the
fear-and-greed window. `make sql` rebuilds it.
"""

from __future__ import annotations

from pathlib import Path

import duckdb

from bubble.config import Name, load_study, load_universe
from bubble.explore import render_exploration
from bubble.index import equal_weight_index
from bubble.ledger import read_table
from bubble.returns import chain_levels
from bubble.types import Bar, SealedBar, SealedReturn


def sql_dir() -> Path:
    """The sql/ directory at the repository root, whether or not the package is installed editable."""
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "sql" / "schema.sql"
        if candidate.exists():
            return candidate.parent
    raise FileNotFoundError("sql/schema.sql not found from the package location")


def database_path(root: Path) -> Path:
    return root / "data" / "ledger" / "bubble.duckdb"


def build_database(root: Path, *, database: Path | None = None) -> duckdb.DuckDBPyConnection:
    """Rebuild the database from the ledger and the universe file. Replaces any file at the path."""
    path = database or database_path(root)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    wal = path.with_suffix(path.suffix + ".wal")
    wal.unlink(missing_ok=True)
    connection = duckdb.connect(str(path))
    try:
        _execute_script(connection, (sql_dir() / "schema.sql").read_text())
        _load_study(connection, root)
        _load_names(connection, root)
        _load_csv(connection, "bars", root / "data" / "ledger" / "bars.csv", _BARS, _BAR_COLUMNS)
        _load_csv(
            connection, "returns", root / "data" / "ledger" / "returns.csv", _RETURNS, _RETURN_COLUMNS
        )
        _load_levels(connection, root)
        intraday = root / "data" / "ledger" / "intraday.csv"
        if intraday.exists() and intraday.stat().st_size > 0:
            # A ledger sealed before intraday capture has no file. It loads empty.
            _load_csv(connection, "intraday", intraday, _INTRADAY, _INTRADAY_COLUMNS)
        _load_csv(connection, "yields", root / "data" / "ledger" / "yields.csv", _YIELDS, _YIELD_COLUMNS)
        _load_csv(connection, "fear", root / "data" / "ledger" / "fear.csv", _FEAR, _FEAR_COLUMNS)
        _load_csv(
            connection,
            "fear_components",
            root / "data" / "ledger" / "fear_components.csv",
            _COMPONENTS,
            _COMPONENT_COLUMNS,
        )
        _load_csv(
            connection,
            "revisions",
            root / "data" / "ledger" / "revisions.csv",
            _REVISIONS,
            _REVISION_COLUMNS,
        )
        _load_index(connection, root)
        _load_explosive(connection, root)
        _load_valuation(connection, root)
        _execute_script(connection, (sql_dir() / "views.sql").read_text())
    except Exception:
        connection.close()
        path.unlink(missing_ok=True)
        raise
    return connection


def _load_study(connection: duckdb.DuckDBPyConnection, root: Path) -> None:
    study = load_study(root / "configs" / "study.toml")
    connection.executemany(
        "INSERT INTO study VALUES (?, ?)",
        [("index_name", study.index_name), ("title", study.title)],
    )


def publish(root: Path) -> Path:
    """Rebuild the database and write results/sql.md from sql/examples."""
    connection = build_database(root)
    try:
        text = render_examples(connection, sql_dir() / "examples")
        exploration = render_exploration(connection)
    finally:
        connection.close()
    destination = root / "results" / "sql.md"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text)
    report = root / "results" / "exploration.md"
    report.write_text(exploration)
    print(f"wrote {database_path(root)}")
    print(f"wrote {destination}")
    print(f"wrote {report}")
    return destination


def render_examples(connection: duckdb.DuckDBPyConnection, directory: Path) -> str:
    lines = [
        "# Queries on the sealed ledger",
        "",
        "The database is `data/ledger/bubble.duckdb`, rebuilt from the CSV ledger by `make sql`.",
        "The CSVs remain the receipt. These queries are the files in `sql/examples/`.",
        "",
    ]
    for path in sorted(directory.glob("*.sql")):
        sql = path.read_text().strip()
        lines.extend([f"## {_title(sql, path.stem)}", "", "```sql", sql, "```", ""])
        cursor = connection.execute(sql)
        columns = [item[0] for item in cursor.description]
        rows = cursor.fetchall()
        lines.extend([_markdown(columns, rows), ""])
    return "\n".join(lines)


def _title(sql: str, stem: str) -> str:
    lines: list[str] = []
    for line in sql.splitlines():
        stripped = line.strip()
        if stripped.startswith("--"):
            lines.append(stripped[2:].strip())
            continue
        if lines:
            break
    return " ".join(lines) if lines else stem


def _markdown(columns: list[str], rows: list[tuple]) -> str:
    header = "| " + " | ".join(columns) + " |"
    rule = "|" + "|".join("---" for _ in columns) + "|"
    body = ["| " + " | ".join(_cell(value) for value in row) + " |" for row in rows]
    if not body:
        body = ["| " + " | ".join("" for _ in columns) + " |"]
    return "\n".join([header, rule, *body])


def _cell(value: object) -> str:
    if value is None:
        return ""
    return str(value)


def _execute_script(connection: duckdb.DuckDBPyConnection, script: str) -> None:
    for statement in _statements(script):
        connection.execute(statement)


def _statements(script: str) -> list[str]:
    kept: list[str] = []
    for chunk in script.split(";"):
        lines = [line for line in chunk.splitlines() if not line.strip().startswith("--")]
        text = "\n".join(lines).strip()
        if text:
            kept.append(text)
    return kept


def _load_names(connection: duckdb.DuckDBPyConnection, root: Path) -> None:
    constituents, benchmarks = load_universe(root / "configs" / "universe.toml")
    rows = [_name_row(row, "constituent") for row in constituents]
    rows.extend(_name_row(row, "benchmark") for row in benchmarks)
    connection.executemany("INSERT INTO names VALUES (?, ?, ?, ?, ?)", rows)


def _name_row(row: Name, role: str) -> tuple[str, str, str, str, str]:
    return (row.ticker, row.name, role, row.group, row.reason)


def _load_csv(
    connection: duckdb.DuckDBPyConnection,
    table: str,
    path: Path,
    select: str,
    columns: dict[str, str],
) -> None:
    if not path.exists():
        raise FileNotFoundError(path)
    literal = "'" + path.as_posix().replace("'", "''") + "'"
    declared = ", ".join(f"'{name}': '{kind}'" for name, kind in columns.items())
    connection.execute(
        f"INSERT INTO {table} {select} "
        f"FROM read_csv({literal}, header = true, columns = {{{declared}}})"
    )


def _load_explosive(connection: duckdb.DuckDBPyConnection, root: Path) -> None:
    """The derived explosive-growth tables, if analyze has written them."""
    results = root / "results"
    daily = results / "explosive_daily.csv"
    if daily.exists() and daily.stat().st_size > 0:
        _load_csv(connection, "explosive", daily, _EXPLOSIVE, _EXPLOSIVE_COLUMNS)
    episodes = results / "explosive_episodes.csv"
    if episodes.exists() and episodes.stat().st_size > 0:
        _load_csv(connection, "explosive_episodes", episodes, _EPISODES, _EPISODE_COLUMNS)


def _load_valuation(connection: duckdb.DuckDBPyConnection, root: Path) -> None:
    """The sealed SEC facts and splits, and the valuation tables analyze derives."""
    for table, path, select, columns in (
        ("facts", root / "data" / "ledger" / "facts.csv", _FACTS, _FACT_COLUMNS),
        ("splits", root / "data" / "ledger" / "splits.csv", _SPLITS, _SPLIT_COLUMNS),
        ("valuation", root / "results" / "valuation_daily.csv", _VALUATION, _VALUATION_COLUMNS),
        ("valuation_group", root / "results" / "valuation_group.csv", _GROUP, _GROUP_COLUMNS),
    ):
        if path.exists() and path.stat().st_size > 0:
            _load_csv(connection, table, path, select, columns)


def _load_levels(connection: duckdb.DuckDBPyConnection, root: Path) -> None:
    """Fill tr_level with the level chained from sealed returns, as the report does."""
    ledger = root / "data" / "ledger"
    chained = chain_levels(
        read_table(ledger / "bars.csv", SealedBar),
        read_table(ledger / "returns.csv", SealedReturn),
    )
    connection.executemany(
        "INSERT INTO tr_level VALUES (?, ?, ?)",
        [(bar.symbol, bar.session, bar.adj_close) for bar in chained],
    )


def _load_index(connection: duckdb.DuckDBPyConnection, root: Path) -> None:
    study = load_study(root / "configs" / "study.toml")
    constituents, _benchmarks = load_universe(root / "configs" / "universe.toml")
    prices = connection.execute(
        """
        SELECT b.ticker, b.session, b.level
        FROM tr_level AS b
        INNER JOIN names AS n USING (ticker)
        WHERE n.role = 'constituent'
        """
    ).fetchall()
    bars = [
        Bar(ticker, session, price, price, price, price, price, 0)
        for ticker, session, price in prices
    ]
    points = equal_weight_index(
        bars,
        [row.ticker for row in constituents],
        start=study.index_start,
        base_level=study.base_level,
    )
    connection.executemany(
        "INSERT INTO index_daily VALUES (?, ?, ?, ?, ?)",
        [(point.session, point.level, point.ret, point.n_names, point.hhi) for point in points],
    )
    connection.executemany(
        "INSERT INTO index_weight VALUES (?, ?, ?)",
        [
            (point.session, ticker, weight)
            for point in points
            for ticker, weight in point.weights
        ],
    )
    sleeves = []
    for sleeve in dict.fromkeys(row.group for row in constituents):
        tickers = [row.ticker for row in constituents if row.group == sleeve]
        sleeves.extend(
            (sleeve, point.session, point.level, point.ret, point.n_names)
            for point in equal_weight_index(
                bars, tickers, start=study.index_start, base_level=study.base_level
            )
        )
    if sleeves:
        connection.executemany("INSERT INTO sleeve_daily VALUES (?, ?, ?, ?, ?)", sleeves)


_BARS = """
SELECT
    symbol, session, open, high, low, close, adj_close, volume::BIGINT,
    snapshot_id, sealed_at
"""

_RETURNS = """
SELECT symbol, session, prev_session, ret, snapshot_id, sealed_at
"""

_INTRADAY = """
SELECT symbol, session, bar_time, stamp, open, high, low, close, volume::BIGINT, snapshot_id, sealed_at
"""

_EXPLOSIVE = """
SELECT series, session, bsadf, cv95
"""

_EPISODES = """
SELECT series, "start", "end", sessions, ongoing, direction, peak_session, peak_bsadf, "return"
"""

_YIELDS = """
SELECT series, session, value, snapshot_id, sealed_at
"""

_FEAR = """
SELECT session, score, rating, snapshot_id, sealed_at
"""

_COMPONENTS = """
SELECT component, session, value, rating, snapshot_id, sealed_at
"""

_REVISIONS = """
SELECT kind, key, session, field, sealed_value, vendor_value, snapshot_id, observed_at
"""

_FACTS = """
SELECT ticker, taxonomy, tag, unit, "start", "end",
    CASE WHEN "start" IS NULL THEN 0 ELSE "end" - "start" + 1 END,
    accn, value, form, filed, fy, fp, snapshot_id, sealed_at
"""

_SPLITS = """
SELECT symbol, session, numerator, denominator, snapshot_id, sealed_at
"""

_VALUATION = """
SELECT ticker, session, market_cap, price_to_sales, price_to_earnings
"""

_GROUP = """
SELECT session, names, market_cap, revenue, net_income, buyer_capex, cap_weighted_level
"""

_BAR_COLUMNS = {
    "symbol": "VARCHAR",
    "session": "DATE",
    "open": "DOUBLE",
    "high": "DOUBLE",
    "low": "DOUBLE",
    "close": "DOUBLE",
    "adj_close": "DOUBLE",
    "volume": "BIGINT",
    "snapshot_id": "VARCHAR",
    "sealed_at": "VARCHAR",
}
_RETURN_COLUMNS = {
    "symbol": "VARCHAR",
    "session": "DATE",
    "prev_session": "DATE",
    "ret": "DOUBLE",
    "snapshot_id": "VARCHAR",
    "sealed_at": "VARCHAR",
}
_INTRADAY_COLUMNS = {
    "symbol": "VARCHAR",
    "session": "DATE",
    "bar_time": "VARCHAR",
    "stamp": "VARCHAR",
    "open": "DOUBLE",
    "high": "DOUBLE",
    "low": "DOUBLE",
    "close": "DOUBLE",
    "volume": "BIGINT",
    "snapshot_id": "VARCHAR",
    "sealed_at": "VARCHAR",
}
_EXPLOSIVE_COLUMNS = {
    "series": "VARCHAR",
    "session": "DATE",
    "bsadf": "DOUBLE",
    "cv95": "DOUBLE",
}
_EPISODE_COLUMNS = {
    "series": "VARCHAR",
    "start": "DATE",
    "end": "DATE",
    "sessions": "INTEGER",
    "ongoing": "BOOLEAN",
    "direction": "VARCHAR",
    "peak_session": "DATE",
    "peak_bsadf": "DOUBLE",
    "return": "DOUBLE",
}
_FACT_COLUMNS = {
    "ticker": "VARCHAR",
    "taxonomy": "VARCHAR",
    "tag": "VARCHAR",
    "unit": "VARCHAR",
    "start": "DATE",
    "end": "DATE",
    "accn": "VARCHAR",
    "value": "DOUBLE",
    "form": "VARCHAR",
    "filed": "DATE",
    "fy": "VARCHAR",
    "fp": "VARCHAR",
    "snapshot_id": "VARCHAR",
    "sealed_at": "VARCHAR",
}
_SPLIT_COLUMNS = {
    "symbol": "VARCHAR",
    "session": "DATE",
    "numerator": "DOUBLE",
    "denominator": "DOUBLE",
    "snapshot_id": "VARCHAR",
    "sealed_at": "VARCHAR",
}
_VALUATION_COLUMNS = {
    "ticker": "VARCHAR",
    "session": "DATE",
    "market_cap": "DOUBLE",
    "price_to_sales": "DOUBLE",
    "price_to_earnings": "DOUBLE",
}
_GROUP_COLUMNS = {
    "session": "DATE",
    "names": "INTEGER",
    "market_cap": "DOUBLE",
    "revenue": "DOUBLE",
    "net_income": "DOUBLE",
    "buyer_capex": "DOUBLE",
    "cap_weighted_level": "DOUBLE",
}
_YIELD_COLUMNS = {
    "series": "VARCHAR",
    "session": "DATE",
    "value": "DOUBLE",
    "snapshot_id": "VARCHAR",
    "sealed_at": "VARCHAR",
}
_FEAR_COLUMNS = {
    "session": "DATE",
    "score": "DOUBLE",
    "rating": "VARCHAR",
    "snapshot_id": "VARCHAR",
    "sealed_at": "VARCHAR",
}
_COMPONENT_COLUMNS = {
    "component": "VARCHAR",
    "session": "DATE",
    "value": "DOUBLE",
    "rating": "VARCHAR",
    "snapshot_id": "VARCHAR",
    "sealed_at": "VARCHAR",
}
_REVISION_COLUMNS = {
    "kind": "VARCHAR",
    "key": "VARCHAR",
    "session": "DATE",
    "field": "VARCHAR",
    "sealed_value": "VARCHAR",
    "vendor_value": "VARCHAR",
    "snapshot_id": "VARCHAR",
    "observed_at": "VARCHAR",
}
