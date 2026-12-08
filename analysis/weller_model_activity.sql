-- =====================================================================================
-- Activity inputs for the age-by-material model of Weller et al. (2020).
--
-- Run after weller_2020_reproduction.sql, which defines the PUDL views and the
-- duplicate_reports and miles_by_report_material tables used here.
--
-- PHMSA reports miles of main by material (Part B1) and by decade of installation
-- (Part B4), but never the two together. The model needs both margins for each year:
-- the material margin in the paper's four classes, and the decade margin.
-- =====================================================================================

-- Material margin, 2004 onward (decades of installation start in 2004).
CREATE OR REPLACE TABLE activity_by_material AS
SELECT
    report_year,
    weller_class,
    SUM(mains_miles) AS miles
FROM miles_by_report_material
WHERE report_year >= 2004
GROUP BY ALL
ORDER BY report_year, weller_class;

-- Decade margin, with the same duplicate reports dropped. Values are already clipped at
-- zero by PUDL. Decades named as in PUDL: unknown_decade, pre_1940, 1940s ... 2020s.
CREATE OR REPLACE TABLE activity_by_decade AS
SELECT
    EXTRACT(year FROM d.report_date)::INTEGER AS report_year,
    d.install_decade,
    SUM(d.mains_miles) AS miles
FROM by_install_decade AS d
ANTI JOIN duplicate_reports AS dup USING (report_id, report_date)
WHERE d.mains_miles IS NOT NULL
GROUP BY ALL
ORDER BY report_year, install_decade;

-- How far apart the two margins are each year (they should describe the same pipe).
CREATE OR REPLACE TABLE activity_margin_check AS
SELECT
    m.report_year,
    ROUND(m.miles) AS material_total,
    ROUND(d.miles) AS decade_total,
    ROUND(d.miles - m.miles) AS difference
FROM (SELECT report_year, SUM(miles) AS miles FROM activity_by_material GROUP BY 1) AS m
JOIN (SELECT report_year, SUM(miles) AS miles FROM activity_by_decade GROUP BY 1) AS d
    USING (report_year)
ORDER BY report_year;
