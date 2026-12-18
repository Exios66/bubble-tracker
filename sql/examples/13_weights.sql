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
