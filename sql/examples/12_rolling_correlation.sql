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
