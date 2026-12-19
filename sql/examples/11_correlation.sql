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
