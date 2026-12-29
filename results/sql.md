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
| bars | 31152 |
| fear | 1041 |
| fear_components | 9363 |
| names | 33 |
| revisions | 1426 |
| yields | 16451 |

## Return of each constituent's chained level, from its first sealed print to its last.

```sql
-- Return of each constituent's chained level, from its first sealed print to its last.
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
| VRT | capacity | 2022-11-01 | 2026-12-28 | 1170.6 |
| NVDA | circle | 2022-11-01 | 2026-12-28 | 952.9 |
| AVGO | circle | 2022-11-01 | 2026-12-28 | 817.6 |
| AMD | circle | 2022-11-01 | 2026-12-28 | 711.5 |
| META | circle | 2022-11-01 | 2026-12-28 | 673.8 |
| ANET | capacity | 2022-11-01 | 2026-12-28 | 635.1 |
| TSM | fabrication | 2022-11-01 | 2026-12-28 | 502.1 |
| APLD | capacity | 2022-11-01 | 2026-12-28 | 420.1 |
| NBIS | capacity | 2024-10-21 | 2026-12-28 | 369.3 |
| IREN | capacity | 2022-11-01 | 2026-12-28 | 312.1 |
| SMCI | capacity | 2022-11-01 | 2026-12-28 | 272.0 |
| GOOGL | circle | 2022-11-01 | 2026-12-28 | 224.0 |
| ASML | fabrication | 2022-11-01 | 2026-12-28 | 205.9 |
| ARM | fabrication | 2023-09-14 | 2026-12-28 | 194.3 |
| AMZN | circle | 2022-11-01 | 2026-12-28 | 183.1 |
| MSFT | circle | 2022-11-01 | 2026-12-28 | 110.4 |
| ORCL | circle | 2022-11-01 | 2026-12-28 | 60.5 |
| ANT | circle | 2026-11-19 | 2026-12-28 | 58.6 |
| CRWV | circle | 2025-03-28 | 2026-12-28 | 44.5 |
| SPCX | named | 2026-06-12 | 2026-12-28 | -4.0 |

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
        (SELECT value FROM study WHERE key = 'index_name') AS series,
        0 AS sort_key,
        last_level / first_level - 1 AS total_return
    FROM bounds

    UNION ALL

    SELECT
        b.ticker,
        1,
        arg_max(b.level, b.session) / arg_min(b.level, b.session) - 1
    FROM tr_level AS b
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
| AI Build-out Index | 777.0 |
| SMH | 307.9 |
| XLK | 153.6 |
| QQQ | 137.3 |
| SPY | 91.4 |
| VTI | 89.0 |
| DIA | 56.0 |
| IWM | 50.4 |
| HYG | 29.1 |
| SHY | 15.5 |
| LQD | 14.8 |
| AGG | 13.1 |
| IEF | 7.7 |
| TLT | -8.1 |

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
| DGS10 | 3.68 | 5.04 | 136 |
| DGS2 | 4.38 | 4.85 | 47 |
| DGS30 | 3.80 | 5.44 | 164 |
| DGS3MO | 4.37 | 4.50 | 13 |

## Mean index return over the five sessions after a sealed Fear & Greed rating.

```sql
-- Mean index return over the five sessions after a sealed Fear & Greed rating.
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
| extreme fear | 110 | 1.7 |
| extreme greed | 75 | 1.0 |
| fear | 307 | 0.2 |
| greed | 365 | 2.2 |
| neutral | 159 | 0.8 |

## SpaceX and Anthropic. in_index_from is the first session whose index return used a non-zero weight. return_pct is the chained level (from sealed returns) from the first sealed print to the last.

```sql
-- SpaceX and Anthropic. in_index_from is the first session whose index return
-- used a non-zero weight. return_pct is the chained level (from sealed
-- returns) from the first sealed print to the last.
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
| ANT | Anthropic | 2026-11-19 | 2026-12-28 | 2026-12-01 | 58.6 |
| SPCX | SpaceX | 2026-06-12 | 2026-12-28 | 2026-07-01 | -4.0 |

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
| 0.03 | 1007 |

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
    SELECT year(b.session) AS y, arg_max(b.level, b.session) AS px
    FROM tr_level AS b
    CROSS JOIN bounds AS x
    WHERE b.ticker = 'SPY'
      AND b.session BETWEEN x.first_session AND x.last_session
    GROUP BY 1
),

spy_base AS (
    SELECT arg_min(b.level, b.session) AS px
    FROM tr_level AS b
    CROSS JOIN bounds AS x
    WHERE b.ticker = 'SPY'
      AND b.session BETWEEN x.first_session AND x.last_session
),

smh_year AS (
    SELECT year(b.session) AS y, arg_max(b.level, b.session) AS px
    FROM tr_level AS b
    CROSS JOIN bounds AS x
    WHERE b.ticker = 'SMH'
      AND b.session BETWEEN x.first_session AND x.last_session
    GROUP BY 1
),

smh_base AS (
    SELECT arg_min(b.level, b.session) AS px
    FROM tr_level AS b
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
| 2026 | 2026-12-28 | 18.5 | 9.5 | 25.8 |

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
| 2026-06-02 | 1242.8 | 2026-11-20 | -41.0 | -29.4 |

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
| 49 | 31 | 0.565 |

## Correlation of the daily index return with SPY and with SMH, by calendar year. Both benchmark returns are the sealed daily returns of that ticker.

```sql
-- Correlation of the daily index return with SPY and with SMH, by calendar year.
-- Both benchmark returns are the sealed daily returns of that ticker.
WITH bench AS (
    SELECT ticker, session, ret
    FROM daily_return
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
| 2026 | 248 | 0.81 | 0.89 |

## Correlation over the latest 63 sessions, and the range of that window across the sealed sample. A window needs 63 paired sessions.

```sql
-- Correlation over the latest 63 sessions, and the range of that window
-- across the sealed sample. A window needs 63 paired sessions.
WITH bench AS (
    SELECT ticker, session, ret
    FROM daily_return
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
| 959 | 0.77 | 0.49 | 0.88 | 0.84 | 0.85 | 0.95 |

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
| capacity | 2026 | -0.2 |
| circle | 2022 | -7.4 |
| circle | 2023 | 107.1 |
| circle | 2024 | 56.3 |
| circle | 2025 | 52.6 |
| circle | 2026 | 14.4 |
| fabrication | 2022 | -9.9 |
| fabrication | 2023 | 47.5 |
| fabrication | 2024 | 53.2 |
| fabrication | 2025 | 33.8 |
| fabrication | 2026 | 46.8 |
| named | 2026 | -4.0 |

## The last two months: every name and benchmark from the base close to the last. The base is the last index session on or before the same day two months earlier. A name that lists inside the window is measured from its first close. Two is report.recent_months in study.toml, and results/recent.md uses the same rule.

```sql
-- The last two months: every name and benchmark from the base close to the last.
-- The base is the last index session on or before the same day two months
-- earlier. A name that lists inside the window is measured from its first close.
-- Two is report.recent_months in study.toml, and results/recent.md uses the same rule.
WITH bounds AS (
    SELECT
        max(session) AS last_session,
        coalesce(
            max(session) FILTER (
                WHERE session <= (SELECT max(session) FROM index_daily)
                    - to_months((SELECT value::INTEGER FROM study WHERE key = 'recent_months'))
            ),
            min(session)
        ) AS base_session
    FROM index_daily
),

windowed AS (
    SELECT
        (SELECT value FROM study WHERE key = 'index_name') AS series,
        'index' AS role,
        'index' AS group_name,
        min(i.session) AS from_session,
        arg_max(i.level, i.session) / arg_min(i.level, i.session) - 1 AS total_return
    FROM index_daily AS i
    CROSS JOIN bounds AS b
    WHERE i.session BETWEEN b.base_session AND b.last_session

    UNION ALL

    SELECT
        n.ticker,
        n.role,
        n.group_name,
        min(t.session),
        arg_max(t.level, t.session) / arg_min(t.level, t.session) - 1
    FROM tr_level AS t
    INNER JOIN names AS n USING (ticker)
    CROSS JOIN bounds AS b
    WHERE t.session BETWEEN b.base_session AND b.last_session
    GROUP BY n.ticker, n.role, n.group_name
)

SELECT series, role, group_name, from_session, round(100 * total_return, 1) AS return_pct
FROM windowed
ORDER BY
    CASE role WHEN 'index' THEN 0 WHEN 'benchmark' THEN 1 ELSE 2 END,
    return_pct DESC,
    series;
```

| series | role | group_name | from_session | return_pct |
|---|---|---|---|---|
| AI Build-out Index | index | index | 2026-10-28 | -13.6 |
| IEF | benchmark | bond_etf | 2026-10-28 | 0.9 |
| AGG | benchmark | bond_etf | 2026-10-28 | 0.5 |
| SHY | benchmark | bond_etf | 2026-10-28 | 0.5 |
| LQD | benchmark | bond_etf | 2026-10-28 | 0.1 |
| HYG | benchmark | bond_etf | 2026-10-28 | -0.1 |
| TLT | benchmark | bond_etf | 2026-10-28 | -0.4 |
| DIA | benchmark | us_equity | 2026-10-28 | -3.6 |
| VTI | benchmark | us_equity | 2026-10-28 | -3.7 |
| SPY | benchmark | us_equity | 2026-10-28 | -4.1 |
| IWM | benchmark | us_equity | 2026-10-28 | -4.6 |
| QQQ | benchmark | us_equity | 2026-10-28 | -6.3 |
| XLK | benchmark | sector | 2026-10-28 | -12.3 |
| SMH | benchmark | sector | 2026-10-28 | -20.2 |
| ANT | constituent | circle | 2026-11-19 | 58.6 |
| ANET | constituent | capacity | 2026-10-28 | 25.7 |
| META | constituent | circle | 2026-10-28 | 19.1 |
| AVGO | constituent | circle | 2026-10-28 | 15.1 |
| AMZN | constituent | circle | 2026-10-28 | 7.6 |
| SPCX | constituent | named | 2026-10-28 | 6.4 |
| CRWV | constituent | circle | 2026-10-28 | -9.6 |
| GOOGL | constituent | circle | 2026-10-28 | -10.6 |
| MSFT | constituent | circle | 2026-10-28 | -12.5 |
| ASML | constituent | fabrication | 2026-10-28 | -15.7 |
| AMD | constituent | circle | 2026-10-28 | -16.3 |
| ORCL | constituent | circle | 2026-10-28 | -18.6 |
| TSM | constituent | fabrication | 2026-10-28 | -20.6 |
| ARM | constituent | fabrication | 2026-10-28 | -20.7 |
| VRT | constituent | capacity | 2026-10-28 | -22.7 |
| SMCI | constituent | capacity | 2026-10-28 | -25.4 |
| NVDA | constituent | circle | 2026-10-28 | -34.0 |
| APLD | constituent | capacity | 2026-10-28 | -41.6 |
| NBIS | constituent | capacity | 2026-10-28 | -48.5 |
| IREN | constituent | capacity | 2026-10-28 | -51.6 |

## Every sealed 15-minute session, by ticker. Realized volatility is the root mean of each session's sum of squared 15-minute log returns, times sqrt(252). The first bar counts from its open; the overnight gap is not in it.

```sql
-- Every sealed 15-minute session, by ticker. Realized volatility is the root mean
-- of each session's sum of squared 15-minute log returns, times sqrt(252). The
-- first bar counts from its open; the overnight gap is not in it.
WITH per_session AS (
    SELECT ticker, session, coalesce(sum(log_ret * log_ret), 0) AS realized_var
    FROM intraday_return
    GROUP BY ticker, session
)

SELECT
    p.ticker,
    min(p.session) AS first_session,
    max(p.session) AS last_session,
    count(*) AS sessions,
    sum(s.bars) AS bars,
    round(100 * sqrt(avg(p.realized_var) * 252), 1) AS realized_vol_pct
FROM per_session AS p
INNER JOIN intraday_session AS s USING (ticker, session)
GROUP BY p.ticker
ORDER BY realized_vol_pct DESC, ticker;
```

| ticker | first_session | last_session | sessions | bars | realized_vol_pct |
|---|---|---|---|---|---|
| IREN | 2026-10-23 | 2026-12-28 | 45 | 1147 | 103.3 |
| CRWV | 2026-10-23 | 2026-12-28 | 45 | 1147 | 101.1 |
| NBIS | 2026-10-23 | 2026-12-28 | 45 | 1147 | 99.6 |
| ANT | 2026-11-19 | 2026-12-28 | 26 | 644 | 92.5 |
| APLD | 2026-10-23 | 2026-12-28 | 45 | 1147 | 92.0 |
| AMD | 2026-10-23 | 2026-12-28 | 45 | 1147 | 66.1 |
| SMCI | 2026-10-23 | 2026-12-28 | 45 | 1147 | 65.2 |
| ARM | 2026-10-23 | 2026-12-28 | 45 | 1147 | 64.7 |
| VRT | 2026-10-23 | 2026-12-28 | 45 | 1146 | 62.8 |
| ORCL | 2026-10-23 | 2026-12-28 | 45 | 1146 | 58.8 |
| ANET | 2026-10-23 | 2026-12-28 | 45 | 1147 | 52.5 |
| NVDA | 2026-10-23 | 2026-12-28 | 45 | 1147 | 50.9 |
| SPCX | 2026-10-23 | 2026-12-28 | 45 | 1147 | 48.7 |
| AVGO | 2026-10-23 | 2026-12-28 | 45 | 1147 | 45.8 |
| SMH | 2026-10-23 | 2026-12-28 | 45 | 1147 | 41.7 |
| TSM | 2026-10-23 | 2026-12-28 | 45 | 1146 | 37.9 |
| ASML | 2026-10-23 | 2026-12-28 | 45 | 1147 | 33.5 |
| META | 2026-10-23 | 2026-12-28 | 45 | 1147 | 32.7 |
| AMZN | 2026-10-23 | 2026-12-28 | 45 | 1147 | 29.7 |
| XLK | 2026-10-23 | 2026-12-28 | 45 | 1147 | 29.0 |
| GOOGL | 2026-10-23 | 2026-12-28 | 45 | 1147 | 28.7 |
| MSFT | 2026-10-23 | 2026-12-28 | 45 | 1147 | 25.1 |
| QQQ | 2026-10-23 | 2026-12-28 | 45 | 1147 | 22.5 |
| IWM | 2026-10-23 | 2026-12-28 | 45 | 1146 | 15.6 |
| SPY | 2026-10-23 | 2026-12-28 | 45 | 1146 | 14.8 |
| VTI | 2026-10-23 | 2026-12-28 | 45 | 1146 | 14.8 |
| DIA | 2026-10-23 | 2026-12-28 | 45 | 1146 | 12.2 |
| TLT | 2026-10-23 | 2026-12-28 | 45 | 1147 | 7.0 |
| LQD | 2026-10-23 | 2026-12-28 | 45 | 1146 | 4.0 |
| IEF | 2026-10-23 | 2026-12-28 | 45 | 1147 | 3.9 |
| HYG | 2026-10-23 | 2026-12-28 | 45 | 1146 | 3.1 |
| AGG | 2026-10-23 | 2026-12-28 | 45 | 1147 | 3.0 |
| SHY | 2026-10-23 | 2026-12-28 | 45 | 1148 | 1.1 |

## Rising explosive episodes of the index and its names, longest first. Derived from results/explosive_episodes.csv: a run of at least the configured number of sessions with the BSADF above its 95% critical value.

```sql
-- Rising explosive episodes of the index and its names, longest first.
-- Derived from results/explosive_episodes.csv: a run of at least the configured
-- number of sessions with the BSADF above its 95% critical value.
SELECT
    CASE e.series
        WHEN 'INDEX' THEN (SELECT value FROM study WHERE key = 'index_name')
        ELSE e.series
    END AS series,
    e.first_session,
    e.last_session,
    e.sessions,
    round(100 * e.ret, 1) AS return_pct,
    round(e.peak_bsadf, 2) AS peak_bsadf
FROM explosive_episodes AS e
LEFT JOIN names AS n ON n.ticker = e.series
WHERE e.direction = 'rising'
    AND (e.series = 'INDEX' OR n.role = 'constituent')
ORDER BY e.sessions DESC, e.first_session, e.series
LIMIT 10;
```

| series | first_session | last_session | sessions | return_pct | peak_bsadf |
|---|---|---|---|---|---|
| IREN | 2025-08-28 | 2025-11-12 | 54 | 149.2 | 2.25 |
| AI Build-out Index | 2023-05-17 | 2023-07-19 | 43 | 40.5 | 2.47 |
| AI Build-out Index | 2024-02-02 | 2024-04-01 | 40 | 27.2 | 2.07 |
| VRT | 2023-08-01 | 2023-09-20 | 36 | 42.7 | 1.43 |
| SMCI | 2024-01-29 | 2024-03-18 | 35 | 111.0 | 3.4 |
| VRT | 2023-06-07 | 2023-07-25 | 33 | 29.9 | 1.0 |
| SMCI | 2023-06-27 | 2023-08-08 | 30 | 60.5 | 1.11 |
| NVDA | 2024-02-22 | 2024-04-03 | 29 | 31.9 | 2.2 |
| IREN | 2025-06-26 | 2025-07-25 | 21 | 49.3 | 1.72 |
| GOOGL | 2025-11-17 | 2025-12-15 | 20 | 11.6 | 1.42 |
