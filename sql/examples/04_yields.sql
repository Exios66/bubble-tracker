-- Treasury par yields, in percent, from the first print in the index window
-- to the last, and the change in basis points.
WITH windowed AS (
    SELECT y.series, y.session, y.value
    FROM yields AS y
    WHERE y.series IN ('DGS3MO', 'DGS2', 'DGS10', 'DGS30')
      AND y.session BETWEEN (SELECT min(session) FROM index_daily)
                        AND (SELECT max(session) FROM index_daily)
)

SELECT
    series,
    printf('%.2f', arg_min(value, session)) AS first_yield,
    printf('%.2f', arg_max(value, session)) AS last_yield,
    CAST(round(100 * (arg_max(value, session) - arg_min(value, session))) AS INTEGER) AS change_bp
FROM windowed
GROUP BY series
ORDER BY series;
