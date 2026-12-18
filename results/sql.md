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

## Calendar-year returns. The first year starts at the index base, not on 1 January. A later year runs from the previous year's last session to this year's last session.

```sql
-- Calendar-year returns. The first year starts at the index base, not on 1 January.
-- A later year runs from the previous year's last session to this year's last session.
WITH bounds AS (
    SELECT min(session) AS first_session, max(session) AS last_session
    FROM index_daily
),

index_year AS (
    SELECT
        year(session) AS y,
        max(session) AS session,
        arg_max(level, session) AS level
    FROM index_daily
    GROUP BY 1
),

index_base AS (
    SELECT arg_min(level, session) AS level FROM index_daily
),

spy_year AS (
    SELECT year(b.session) AS y, arg_max(b.adj_close, b.session) AS px
    FROM bars AS b
    CROSS JOIN bounds AS x
    WHERE b.ticker = 'SPY'
      AND b.session BETWEEN x.first_session AND x.last_session
    GROUP BY 1
),

spy_base AS (
    SELECT arg_min(b.adj_close, b.session) AS px
    FROM bars AS b
    CROSS JOIN bounds AS x
    WHERE b.ticker = 'SPY'
      AND b.session BETWEEN x.first_session AND x.last_session
),

smh_year AS (
    SELECT year(b.session) AS y, arg_max(b.adj_close, b.session) AS px
    FROM bars AS b
    CROSS JOIN bounds AS x
    WHERE b.ticker = 'SMH'
      AND b.session BETWEEN x.first_session AND x.last_session
    GROUP BY 1
),

smh_base AS (
    SELECT arg_min(b.adj_close, b.session) AS px
    FROM bars AS b
    CROSS JOIN bounds AS x
    WHERE b.ticker = 'SMH'
      AND b.session BETWEEN x.first_session AND x.last_session
)

SELECT
    i.y AS year,
    i.session AS last_session,
    round(100 * (i.level / coalesce(lag(i.level) OVER (ORDER BY i.y), b.level) - 1), 1) AS index_pct,
    round(100 * (s.px / coalesce(lag(s.px) OVER (ORDER BY i.y), sb.px) - 1), 1) AS spy_pct,
    round(100 * (m.px / coalesce(lag(m.px) OVER (ORDER BY i.y), mb.px) - 1), 1) AS smh_pct
FROM index_year AS i
CROSS JOIN index_base AS b
LEFT JOIN spy_year AS s USING (y)
LEFT JOIN smh_year AS m USING (y)
LEFT JOIN spy_base AS sb ON true
LEFT JOIN smh_base AS mb ON true
ORDER BY i.y;
```

| year | last_session | index_pct | spy_pct | smh_pct |
|---|---|---|---|---|
| 2022 | 2022-12-30 | -8.3 | -5.8 | -9.9 |
| 2023 | 2023-12-29 | 163.8 | 26.2 | 73.4 |
| 2024 | 2024-12-31 | 75.3 | 24.9 | 39.1 |
| 2025 | 2025-12-31 | 74.4 | 17.7 | 49.2 |
| 2026 | 2026-12-17 | 15.6 | 6.3 | 30.0 |

## Peak level, the worst drawdown from a running peak, and where the last session sits relative to that peak. A drawdown that has not recovered stays open.

```sql
-- Peak level, the worst drawdown from a running peak, and where the last session
-- sits relative to that peak. A drawdown that has not recovered stays open.
WITH path AS (
    SELECT
        session,
        level,
        max(level) OVER (ORDER BY session) AS peak
    FROM index_daily
)

SELECT
    arg_max(session, level) AS peak_session,
    round(max(level), 1) AS peak_level,
    arg_min(session, level / peak) AS trough_session,
    round(100 * (min(level / peak) - 1), 1) AS max_drawdown_pct,
    round(100 * (arg_max(level, session) / max(level) - 1), 1) AS last_from_peak_pct
FROM path;
```

| peak_session | peak_level | trough_session | max_drawdown_pct | last_from_peak_pct |
|---|---|---|---|---|
| 2026-06-02 | 1242.8 | 2026-11-20 | -41.0 | -31.2 |

## Monthly index returns. top5_log_share is the five strongest months' share of the summed log return. It is a concentration of the path, not a forecast.

```sql
-- Monthly index returns. top5_log_share is the five strongest months' share of
-- the summed log return. It is a concentration of the path, not a forecast.
WITH month_end AS (
    SELECT
        date_trunc('month', session) AS month,
        arg_max(level, session) AS level
    FROM index_daily
    GROUP BY 1
),

rets AS (
    SELECT
        month,
        ln(level / lag(level) OVER (ORDER BY month)) AS log_ret
    FROM month_end
),

kept AS (
    SELECT month, log_ret
    FROM rets
    WHERE log_ret IS NOT NULL
),

top AS (
    SELECT log_ret
    FROM kept
    ORDER BY log_ret DESC
    LIMIT 5
)

SELECT
    (SELECT count(*) FROM kept) AS months,
    (SELECT count(*) FROM kept WHERE log_ret > 0) AS up_months,
    round((SELECT sum(log_ret) FROM top) / (SELECT sum(log_ret) FROM kept), 3) AS top5_log_share;
```

| months | up_months | top5_log_share |
|---|---|---|
| 49 | 31 | 0.571 |

## Correlation of the daily index return with SPY and with SMH, by calendar year. Both benchmark returns use that ticker's own previous sealed close.

```sql
-- Correlation of the daily index return with SPY and with SMH, by calendar year.
-- Both benchmark returns use that ticker's own previous sealed close.
WITH bench AS (
    SELECT
        ticker,
        session,
        adj_close / lag(adj_close) OVER (PARTITION BY ticker ORDER BY session) - 1 AS ret
    FROM bars
    WHERE ticker IN ('SPY', 'SMH')
)

SELECT
    year(i.session) AS year,
    count(*) AS sessions,
    round(corr(i.ret, s.ret), 2) AS corr_spy,
    round(corr(i.ret, m.ret), 2) AS corr_smh
FROM index_daily AS i
INNER JOIN bench AS s
    ON s.ticker = 'SPY' AND s.session = i.session
INNER JOIN bench AS m
    ON m.ticker = 'SMH' AND m.session = i.session
WHERE i.ret IS NOT NULL
  AND s.ret IS NOT NULL
  AND m.ret IS NOT NULL
GROUP BY 1
ORDER BY 1;
```

| year | sessions | corr_spy | corr_smh |
|---|---|---|---|
| 2022 | 21 | 0.91 | 0.9 |
| 2023 | 250 | 0.72 | 0.8 |
| 2024 | 252 | 0.79 | 0.84 |
| 2025 | 250 | 0.75 | 0.86 |
| 2026 | 242 | 0.81 | 0.89 |

## Correlation over the latest 63 sessions, and the range of that window across the sealed sample. A window needs 63 paired sessions.

```sql
-- Correlation over the latest 63 sessions, and the range of that window
-- across the sealed sample. A window needs 63 paired sessions.
WITH bench AS (
    SELECT
        ticker,
        session,
        adj_close / lag(adj_close) OVER (PARTITION BY ticker ORDER BY session) - 1 AS ret
    FROM bars
    WHERE ticker IN ('SPY', 'SMH')
),

paired AS (
    SELECT
        i.session,
        i.ret AS index_ret,
        s.ret AS spy_ret,
        m.ret AS smh_ret,
        row_number() OVER (ORDER BY i.session) AS n
    FROM index_daily AS i
    INNER JOIN bench AS s
        ON s.ticker = 'SPY' AND s.session = i.session
    INNER JOIN bench AS m
        ON m.ticker = 'SMH' AND m.session = i.session
    WHERE i.ret IS NOT NULL
      AND s.ret IS NOT NULL
      AND m.ret IS NOT NULL
),

rolled AS (
    SELECT
        session,
        n,
        corr(index_ret, spy_ret) OVER (
            ORDER BY session ROWS BETWEEN 62 PRECEDING AND CURRENT ROW
        ) AS corr_spy,
        corr(index_ret, smh_ret) OVER (
            ORDER BY session ROWS BETWEEN 62 PRECEDING AND CURRENT ROW
        ) AS corr_smh
    FROM paired
)

SELECT
    count(*) AS windows,
    round(median(corr_spy), 2) AS median_spy,
    round(min(corr_spy), 2) AS min_spy,
    round(max(corr_spy), 2) AS max_spy,
    round(median(corr_smh), 2) AS median_smh,
    round(arg_max(corr_spy, session), 2) AS latest_spy,
    round(arg_max(corr_smh, session), 2) AS latest_smh
FROM rolled
WHERE n >= 63;
```

| windows | median_spy | min_spy | max_spy | median_smh | latest_spy | latest_smh |
|---|---|---|---|---|---|---|
| 953 | 0.76 | 0.49 | 0.88 | 0.84 | 0.86 | 0.96 |

## Largest single weight between rebalances, and the highest concentration. Equal weight on n names is 1/n. A drifted weight above that is the path between month-end resets, not a different index rule.

```sql
-- Largest single weight between rebalances, and the highest concentration.
-- Equal weight on n names is 1/n. A drifted weight above that is the path
-- between month-end resets, not a different index rule.
SELECT
    w.session,
    w.ticker,
    round(100 * w.weight, 1) AS weight_pct,
    i.n_names,
    round(100.0 / i.n_names, 1) AS equal_weight_pct,
    round(i.hhi, 4) AS hhi
FROM index_weight AS w
INNER JOIN index_daily AS i USING (session)
ORDER BY w.weight DESC, w.session, w.ticker
LIMIT 1;
```

| session | ticker | weight_pct | n_names | equal_weight_pct | hhi |
|---|---|---|---|---|---|
| 2023-05-25 | APLD | 15.6 | 15 | 6.7 | 0.0763 |

## Calendar-year return of each sleeve. A sleeve that starts after the index base is measured from its own first level in that first year.

```sql
-- Calendar-year return of each sleeve. A sleeve that starts after the index
-- base is measured from its own first level in that first year.
WITH sleeve_year AS (
    SELECT
        sleeve,
        year(session) AS y,
        arg_max(level, session) AS level,
        arg_min(level, session) AS first_level
    FROM sleeve_daily
    GROUP BY 1, 2
)

SELECT
    sleeve,
    y AS year,
    round(
        100 * (
            level / coalesce(lag(level) OVER (PARTITION BY sleeve ORDER BY y), first_level) - 1
        ),
        1
    ) AS return_pct
FROM sleeve_year
ORDER BY sleeve, y;
```

| sleeve | year | return_pct |
|---|---|---|
| capacity | 2022 | -9.0 |
| capacity | 2023 | 355.1 |
| capacity | 2024 | 108.9 |
| capacity | 2025 | 126.2 |
| capacity | 2026 | -1.9 |
| circle | 2022 | -7.4 |
| circle | 2023 | 107.1 |
| circle | 2024 | 56.3 |
| circle | 2025 | 52.6 |
| circle | 2026 | 9.6 |
| fabrication | 2022 | -9.9 |
| fabrication | 2023 | 47.5 |
| fabrication | 2024 | 53.2 |
| fabrication | 2025 | 33.8 |
| fabrication | 2026 | 49.3 |
| named | 2026 | -5.3 |
