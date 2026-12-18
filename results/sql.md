# Queries on the sealed ledger

The database is `data/ledger/bubble.duckdb`, rebuilt from the CSV ledger by `make sql`.
The CSVs remain the receipt. These queries are the files in `sql/examples/`.

## How many sealed rows does each table hold?

```sql
-- How many sealed rows does each table hold?
SELECT 'bars' AS relation, count(*)::BIGINT AS rows FROM bars
UNION ALL
SELECT 'yields', count(*) FROM yields
UNION ALL
SELECT 'fear', count(*) FROM fear
UNION ALL
SELECT 'fear_components', count(*) FROM fear_components
UNION ALL
SELECT 'revisions', count(*) FROM revisions
UNION ALL
SELECT 'names', count(*) FROM names
ORDER BY relation;
```

| relation | rows |
|---|---|
| bars | 30954 |
| fear | 1036 |
| fear_components | 9318 |
| names | 33 |
| revisions | 0 |
| yields | 16367 |

## Adjusted-close return from each constituent's first sealed print to its last.

```sql
-- Adjusted-close return from each constituent's first sealed print to its last.
SELECT
    ticker,
    group_name AS sleeve,
    first_session,
    last_session,
    round(100 * total_return, 1) AS return_pct
FROM name_return
WHERE role = 'constituent'
ORDER BY total_return DESC;
```

| ticker | sleeve | first_session | last_session | return_pct |
|---|---|---|---|---|
| VRT | capacity | 2022-11-01 | 2026-12-17 | 1189.2 |
| NVDA | circle | 2022-11-01 | 2026-12-17 | 922.6 |
| AVGO | circle | 2022-11-01 | 2026-12-17 | 781.7 |
| AMD | circle | 2022-11-01 | 2026-12-17 | 750.1 |
| META | circle | 2022-11-01 | 2026-12-17 | 646.9 |
| ANET | capacity | 2022-11-01 | 2026-12-17 | 588.0 |
| TSM | fabrication | 2022-11-01 | 2026-12-17 | 517.7 |
| NBIS | capacity | 2024-10-21 | 2026-12-17 | 411.7 |
| APLD | capacity | 2022-11-01 | 2026-12-17 | 405.7 |
| IREN | capacity | 2022-11-01 | 2026-12-17 | 289.1 |
| SMCI | capacity | 2022-11-01 | 2026-12-17 | 254.0 |
| GOOGL | circle | 2022-11-01 | 2026-12-17 | 212.6 |
| ASML | fabrication | 2022-11-01 | 2026-12-17 | 204.6 |
| ARM | fabrication | 2023-09-14 | 2026-12-17 | 202.9 |
| AMZN | circle | 2022-11-01 | 2026-12-17 | 168.0 |
| MSFT | circle | 2022-11-01 | 2026-12-17 | 99.3 |
| ORCL | circle | 2022-11-01 | 2026-12-17 | 63.7 |
| ANT | circle | 2026-11-19 | 2026-12-17 | 41.5 |
| CRWV | circle | 2025-03-28 | 2026-12-17 | 29.0 |
| SPCX | named | 2026-06-12 | 2026-12-17 | -5.3 |

## Index return against the equity and bond ETFs, from each series' first print inside the index window to its last.

```sql
-- Index return against the equity and bond ETFs, from each series' first
-- print inside the index window to its last.
WITH bounds AS (
    SELECT
        min(session) AS first_session,
        max(session) AS last_session,
        arg_min(level, session) AS first_level,
        arg_max(level, session) AS last_level
    FROM index_daily
),

compared AS (
    SELECT
        'AI Circle Index' AS series,
        0 AS sort_key,
        last_level / first_level - 1 AS total_return
    FROM bounds

    UNION ALL

    SELECT
        b.ticker,
        1,
        arg_max(b.adj_close, b.session) / arg_min(b.adj_close, b.session) - 1
    FROM bars AS b
    INNER JOIN bounds AS x
        ON b.session BETWEEN x.first_session AND x.last_session
    WHERE b.ticker IN (
        'SPY', 'QQQ', 'IWM', 'DIA', 'VTI', 'XLK', 'SMH',
        'AGG', 'TLT', 'IEF', 'SHY', 'LQD', 'HYG'
    )
    GROUP BY b.ticker
)

SELECT series, round(100 * total_return, 1) AS return_pct
FROM compared
ORDER BY sort_key, return_pct DESC;
```

| series | return_pct |
|---|---|
| AI Circle Index | 755.1 |
| SMH | 321.6 |
| XLK | 150.4 |
| QQQ | 132.9 |
| SPY | 85.8 |
| VTI | 83.6 |
| DIA | 51.4 |
| IWM | 49.1 |
| HYG | 28.3 |
| SHY | 15.4 |
| LQD | 14.9 |
| AGG | 13.3 |
| IEF | 7.8 |
| TLT | -7.5 |

## Treasury par yields, in percent, from the first print in the index window to the last, and the change in basis points.

```sql
-- Treasury par yields, in percent, from the first print in the index window
-- to the last, and the change in basis points.
WITH windowed AS (
    SELECT y.series, y.session, y.value
    FROM yields AS y
    WHERE y.series IN ('DGS3MO', 'DGS2', 'DGS10', 'DGS30')
      AND y.session BETWEEN (SELECT min(session) FROM index_daily)
                        AND (SELECT max(session) FROM index_daily)
)

SELECT
    series,
    printf('%.2f', arg_min(value, session)) AS first_yield,
    printf('%.2f', arg_max(value, session)) AS last_yield,
    CAST(round(100 * (arg_max(value, session) - arg_min(value, session))) AS INTEGER) AS change_bp
FROM windowed
GROUP BY series
ORDER BY series;
```

| series | first_yield | last_yield | change_bp |
|---|---|---|---|
| DGS10 | 3.68 | 4.99 | 131 |
| DGS2 | 4.38 | 4.81 | 43 |
| DGS30 | 3.80 | 5.38 | 158 |
| DGS3MO | 4.37 | 4.40 | 3 |

## Mean AI Circle Index return over the five sessions after a sealed Fear & Greed rating.

```sql
-- Mean AI Circle Index return over the five sessions after a sealed Fear & Greed rating.
SELECT
    rating,
    count(*) AS sessions,
    round(100 * avg(forward_5), 1) AS mean_next_5_sessions_pct
FROM fear_forward
GROUP BY rating
ORDER BY rating;
```

| rating | sessions | mean_next_5_sessions_pct |
|---|---|---|
| extreme fear | 109 | 1.6 |
| extreme greed | 75 | 1.0 |
| fear | 302 | 0.1 |
| greed | 365 | 2.2 |
| neutral | 159 | 0.8 |

## SpaceX and Anthropic. in_index_from is the first session whose index return used a non-zero weight. return_pct is the adjusted close from the first sealed print to the last.

```sql
-- SpaceX and Anthropic. in_index_from is the first session whose index return
-- used a non-zero weight. return_pct is the adjusted close from the first
-- sealed print to the last.
SELECT
    n.ticker,
    n.name,
    p.first_session,
    p.last_session,
    held.in_index_from,
    round(100 * p.total_return, 1) AS return_pct
FROM names AS n
INNER JOIN name_return AS p USING (ticker)
LEFT JOIN (
    SELECT w.ticker, min(w.session) AS in_index_from
    FROM index_weight AS w
    INNER JOIN index_daily AS i USING (session)
    WHERE i.ret IS NOT NULL
      AND w.weight > 0
    GROUP BY w.ticker
) AS held USING (ticker)
WHERE n.ticker IN ('SPCX', 'ANT')
ORDER BY n.ticker;
```

| ticker | name | first_session | last_session | in_index_from | return_pct |
|---|---|---|---|---|---|
| ANT | Anthropic | 2026-11-19 | 2026-12-17 | 2026-12-01 | 41.5 |
| SPCX | SpaceX | 2026-06-12 | 2026-12-17 | 2026-07-01 | -5.3 |

## Correlation of the daily index return with the change in the 10-year yield from the previous index session. A session missing either yield is left out.

```sql
-- Correlation of the daily index return with the change in the 10-year yield
-- from the previous index session. A session missing either yield is left out.
WITH paired AS (
    SELECT
        i.ret,
        c.y10 - lag(c.y10) OVER (ORDER BY i.session) AS d10
    FROM index_daily AS i
    LEFT JOIN curve AS c USING (session)
)

SELECT
    round(corr(ret, d10), 2) AS corr_index_d10,
    count(*) AS sessions
FROM paired
WHERE ret IS NOT NULL
  AND d10 IS NOT NULL;
```

| corr_index_d10 | sessions |
|---|---|
| 0.03 | 1001 |
