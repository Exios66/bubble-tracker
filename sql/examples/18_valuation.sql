-- Price to trailing sales of each name on its first session with one and on the last,
-- dearest first. Derived from results/valuation_daily.csv; empty until SEC facts are sealed.
SELECT
    v.ticker,
    min(v.session) AS first_session,
    round(arg_min(v.price_to_sales, v.session), 1) AS first_ps,
    round(arg_max(v.price_to_sales, v.session), 1) AS last_ps,
    round(max(v.price_to_sales), 1) AS highest_ps,
    round(arg_max(v.market_cap, v.session) / 1e9) AS market_cap_bn
FROM valuation AS v
WHERE v.price_to_sales IS NOT NULL
GROUP BY v.ticker
ORDER BY last_ps DESC, v.ticker;
