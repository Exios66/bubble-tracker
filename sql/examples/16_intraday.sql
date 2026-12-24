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
