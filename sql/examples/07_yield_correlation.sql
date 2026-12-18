-- Correlation of the daily index return with the change in the 10-year yield
-- from the previous index session. A session missing either yield is left out.
WITH paired AS (
    SELECT
        i.ret,
        c.y10 - lag(c.y10) OVER (ORDER BY i.session) AS d10
    FROM index_daily AS i
    LEFT JOIN curve AS c USING (session)
)

SELECT
    round(corr(ret, d10), 2) AS corr_index_d10,
    count(*) AS sessions
FROM paired
WHERE ret IS NOT NULL
  AND d10 IS NOT NULL;
