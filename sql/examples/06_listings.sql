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
