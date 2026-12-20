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
