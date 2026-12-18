-- Adjusted-close return from each constituent's first sealed print to its last.
SELECT
    ticker,
    group_name AS sleeve,
    first_session,
    last_session,
    round(100 * total_return, 1) AS return_pct
FROM name_return
WHERE role = 'constituent'
ORDER BY total_return DESC;
