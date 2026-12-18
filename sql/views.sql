-- Daily adjusted-close return of one sealed series. The first print of a
-- ticker has no return.

CREATE VIEW daily_return AS
SELECT
    ticker,
    session,
    adj_close,
    adj_close / lag(adj_close) OVER (PARTITION BY ticker ORDER BY session) - 1 AS ret
FROM bars;

-- First sealed print to last sealed print, for every name that has a bar.

CREATE VIEW name_return AS
SELECT
    n.ticker,
    n.name,
    n.role,
    n.group_name,
    min(b.session) AS first_session,
    max(b.session) AS last_session,
    arg_min(b.adj_close, b.session) AS first_adj,
    arg_max(b.adj_close, b.session) AS last_adj,
    arg_max(b.adj_close, b.session) / arg_min(b.adj_close, b.session) - 1 AS total_return
FROM names AS n
INNER JOIN bars AS b USING (ticker)
GROUP BY n.ticker, n.name, n.role, n.group_name;

-- One row per session of the par curve, in percent.

CREATE VIEW curve AS
SELECT
    session,
    max(value) FILTER (WHERE series = 'DGS3MO') AS y3m,
    max(value) FILTER (WHERE series = 'DGS2') AS y2,
    max(value) FILTER (WHERE series = 'DGS10') AS y10,
    max(value) FILTER (WHERE series = 'DGS30') AS y30
FROM yields
GROUP BY session;

-- Index session, the equity benchmarks, the fear score, and the 10-year yield.
-- d10 is the change from the previous index session, and it is null when either
-- session has no sealed yield.

CREATE VIEW index_vs_market AS
SELECT
    i.session,
    i.level AS index_level,
    i.ret AS index_ret,
    spy.ret AS spy_ret,
    qqq.ret AS qqq_ret,
    f.score AS fear_score,
    f.rating AS fear_rating,
    c.y10,
    c.y10 - lag(c.y10) OVER (ORDER BY i.session) AS d10
FROM index_daily AS i
LEFT JOIN daily_return AS spy
    ON spy.ticker = 'SPY' AND spy.session = i.session
LEFT JOIN daily_return AS qqq
    ON qqq.ticker = 'QQQ' AND qqq.session = i.session
LEFT JOIN fear AS f
    ON f.session = i.session
LEFT JOIN curve AS c
    ON c.session = i.session;

-- Compound index return over the five sessions after the fear print.
-- A day without five later sessions is absent.

CREATE VIEW fear_forward AS
WITH ordered AS (
    SELECT
        session,
        lead(ret, 1) OVER w AS r1,
        lead(ret, 2) OVER w AS r2,
        lead(ret, 3) OVER w AS r3,
        lead(ret, 4) OVER w AS r4,
        lead(ret, 5) OVER w AS r5
    FROM index_daily
    WINDOW w AS (ORDER BY session)
)

SELECT
    f.session,
    lower(f.rating) AS rating,
    f.score,
    (1 + o.r1) * (1 + o.r2) * (1 + o.r3) * (1 + o.r4) * (1 + o.r5) - 1 AS forward_5
FROM fear AS f
INNER JOIN ordered AS o USING (session)
WHERE o.r1 IS NOT NULL
  AND o.r2 IS NOT NULL
  AND o.r3 IS NOT NULL
  AND o.r4 IS NOT NULL
  AND o.r5 IS NOT NULL;
