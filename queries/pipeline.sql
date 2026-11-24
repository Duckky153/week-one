-- Sample data. Open deals in Northpane's CRM export, and how many list a given competitor.
-- Run by engine.py against sample/crm/deals.csv loaded into a table named deals.
SELECT
  COUNT(*) AS open_deals,
  SUM(CASE WHEN competitor = :competitor THEN 1 ELSE 0 END) AS listing_competitor
FROM deals
WHERE stage NOT IN ('Closed won', 'Closed lost');
