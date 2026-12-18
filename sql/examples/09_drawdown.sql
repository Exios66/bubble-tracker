-- Peak level, the worst drawdown from a running peak, and where the last session
-- sits relative to that peak. A drawdown that has not recovered stays open.
WITH path AS (
    SELECT
        session,
        level,
        max(level) OVER (ORDER BY session) AS peak
    FROM index_daily
)

SELECT
    arg_max(session, level) AS peak_session,
    round(max(level), 1) AS peak_level,
    arg_min(session, level / peak) AS trough_session,
    round(100 * (min(level / peak) - 1), 1) AS max_drawdown_pct,
    round(100 * (arg_max(level, session) / max(level) - 1), 1) AS last_from_peak_pct
FROM path;
