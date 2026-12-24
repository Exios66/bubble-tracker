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
