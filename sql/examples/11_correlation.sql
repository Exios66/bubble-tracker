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
