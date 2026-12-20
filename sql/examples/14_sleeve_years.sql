-- Calendar-year return of each sleeve. A sleeve that starts after the index
-- base is measured from its own first level in that first year.
WITH sleeve_year AS (
    SELECT
        sleeve,
        year(session) AS y,
        arg_max(level, session) AS level,
        arg_min(level, session) AS first_level
    FROM sleeve_daily
    GROUP BY 1, 2
)

SELECT
    sleeve,
    y AS year,
    round(
        100 * (
            level / coalesce(lag(level) OVER (PARTITION BY sleeve ORDER BY y), first_level) - 1
        ),
        1
    ) AS return_pct
FROM sleeve_year
ORDER BY sleeve, y;
