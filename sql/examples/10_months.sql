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
