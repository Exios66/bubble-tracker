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
