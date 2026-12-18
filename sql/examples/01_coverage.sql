-- How many sealed rows does each table hold?
SELECT 'bars' AS relation, count(*)::BIGINT AS rows FROM bars
UNION ALL
SELECT 'yields', count(*) FROM yields
UNION ALL
SELECT 'fear', count(*) FROM fear
UNION ALL
SELECT 'fear_components', count(*) FROM fear_components
UNION ALL
SELECT 'revisions', count(*) FROM revisions
UNION ALL
SELECT 'names', count(*) FROM names
ORDER BY relation;
