-- Mean AI Build-out Index return over the five sessions after a sealed Fear & Greed rating.
SELECT
    rating,
    count(*) AS sessions,
    round(100 * avg(forward_5), 1) AS mean_next_5_sessions_pct
FROM fear_forward
GROUP BY rating
ORDER BY rating;
