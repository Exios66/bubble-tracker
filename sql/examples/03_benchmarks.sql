-- Index return against the equity and bond ETFs, from each series' first
-- print inside the index window to its last.
WITH bounds AS (
    SELECT
        min(session) AS first_session,
        max(session) AS last_session,
        arg_min(level, session) AS first_level,
        arg_max(level, session) AS last_level
    FROM index_daily
),

compared AS (
    SELECT
        (SELECT value FROM study WHERE key = 'index_name') AS series,
        0 AS sort_key,
        last_level / first_level - 1 AS total_return
    FROM bounds

    UNION ALL

    SELECT
        b.ticker,
        1,
        arg_max(b.level, b.session) / arg_min(b.level, b.session) - 1
    FROM tr_level AS b
    INNER JOIN bounds AS x
        ON b.session BETWEEN x.first_session AND x.last_session
    WHERE b.ticker IN (
        'SPY', 'QQQ', 'IWM', 'DIA', 'VTI', 'XLK', 'SMH',
        'AGG', 'TLT', 'IEF', 'SHY', 'LQD', 'HYG'
    )
    GROUP BY b.ticker
)

SELECT series, round(100 * total_return, 1) AS return_pct
FROM compared
ORDER BY sort_key, return_pct DESC;
