-- =====================================================================================
-- Reproduction of the activity side of Weller, Hamburg & von Fischer (2020),
-- "A National Estimate of Methane Leakage from Pipeline Mains in Natural Gas Local
-- Distribution Systems", Environ. Sci. Technol. 54, 8958-8967. doi:10.1021/acs.est.0c00437
--
-- Built entirely on PUDL's published PHMSA gas distribution tables (DuckDB SQL).
-- Run with run_reproduction.py, which sets the parquet_dir variable, or in the DuckDB CLI:
--     SET VARIABLE parquet_dir = '/path/to/pudl/parquet';
--     .read weller_2020_reproduction.sql
--
-- Method (paper section 1): emissions = activity (miles of main, PHMSA)
--                                     x activity factor (leaks per mile)
--                                     x emission factor (methane per leak).
-- The paper estimates its activity factors from a Bayesian Poisson model of pipe age and
-- material, applied to 100 simulated age-by-material pipe tables. Those model parameters
-- are in its Supporting Information, which we do not use. Instead we use the
-- material-level results it reports for 2017 (Table 2 leaks per mile, Table 3 emission
-- factors), which already average over age. Applying them to PUDL's 2017 miles checks the
-- activity data and the arithmetic; applying them to other years or states assumes the
-- 2017 age mix within each material, which is an extrapolation (see the notes at the end).
-- =====================================================================================

-- -------------------------------------------------------------------------------------
-- 0. Inputs
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE VIEW by_material AS
SELECT * FROM read_parquet(getvariable('parquet_dir') || '/_core_phmsagas__yearly_distribution_by_material.parquet');

CREATE OR REPLACE VIEW by_install_decade AS
SELECT * FROM read_parquet(getvariable('parquet_dir') || '/core_phmsagas__yearly_distribution_by_install_decade.parquet');

CREATE OR REPLACE VIEW leaks AS
SELECT * FROM read_parquet(getvariable('parquet_dir') || '/_core_phmsagas__yearly_distribution_leaks.parquet');

-- Minutes per year, to turn g/min into g/yr; 1 Tg = 1e12 g.
CREATE OR REPLACE MACRO g_per_min_to_tg_per_year(x) AS x * 525600 / 1e12;

-- Paper values. Weller Table 2 (2017 leaks per mile, 95% credible interval, and total
-- leaks in thousands), Table 3 (emission factors, g CH4/min per leak) and Table 1
-- (2017 PHMSA miles by material, rounded to the nearest 100).
CREATE OR REPLACE TABLE weller_factors AS
SELECT * FROM (VALUES
    ('bare_steel',   0.51, 0.17, 0.93, 2.24, 1.22, 3.40,  46600,  23.7),
    ('cast_iron',    1.00, 0.40, 1.74, 1.72, 0.94, 2.64,  25100,  25.2),
    ('coated_steel', 0.61, 0.23, 1.06, 2.00, 1.10, 3.05, 486300, 296.0),
    ('plastic',      0.43, 0.17, 0.74, 2.03, 1.10, 3.12, 738100, 314.1)
) AS t(
    weller_class, leaks_per_mile, leaks_per_mile_lo, leaks_per_mile_hi,
    ef_g_per_min, ef_lo, ef_hi, paper_miles, paper_leaks_thousands
);

-- Lamb et al. (2015) factors, the basis of EPA's current distribution-mains estimate:
-- "equivalent leaks" per mile (as tabulated in Weller Table 2) and emission factors
-- (Lamb Table 1, g CH4/min per leak). Lamb splits steel by cathodic protection, not by
-- coating, which PHMSA also reports.
CREATE OR REPLACE TABLE lamb_factors AS
SELECT * FROM (VALUES
    ('unprotected_steel', 2.51, 0.77),
    ('cast_iron',         2.88, 0.90),
    ('protected_steel',   0.11, 1.21),
    ('plastic',           0.05, 0.33)
) AS t(lamb_class, leaks_per_mile, ef_g_per_min);

-- How PUDL's material categories map onto each study's classes. Weller (section 2.1)
-- ignores cathodic protection, puts copper with bare steel, ductile and reconditioned
-- cast iron with cast iron, and "other" with coated steel. For Lamb we split steel by
-- cathodic protection, as PHMSA and the EPA inventory do, and use the same choices for
-- copper and "other".
CREATE OR REPLACE TABLE material_map AS
SELECT * FROM (VALUES
    ('cathodically_protected_steel_bare',   'bare_steel',   'protected_steel'),
    ('unprotected_steel_bare',              'bare_steel',   'unprotected_steel'),
    ('copper',                              'bare_steel',   'unprotected_steel'),
    ('cathodically_protected_steel_coated', 'coated_steel', 'protected_steel'),
    ('unprotected_steel_coated',            'coated_steel', 'unprotected_steel'),
    ('other',                               'coated_steel', 'protected_steel'),
    ('other_alt',                           'coated_steel', 'protected_steel'),
    ('cast_or_wrought_iron',                'cast_iron',    'cast_iron'),
    ('ductile_iron',                        'cast_iron',    'cast_iron'),
    ('reconditioned_cast_iron',             'cast_iron',    'cast_iron'),
    ('plastic',                             'plastic',      'plastic')
) AS t(material, weller_class, lamb_class);

-- -------------------------------------------------------------------------------------
-- 1. Clean activity data
-- -------------------------------------------------------------------------------------
-- Reports to drop: exact duplicates of another report from the same operator, state and
-- year (same total miles and services, different report_id). This is the rule of the
-- expect_no_duplicate_value_records dbt test; we keep the lowest report_id of each set.
-- It changes nothing in 2017, but matters a lot in 1978-1981 and 1997.
CREATE OR REPLACE TABLE duplicate_reports AS
WITH totals AS (
    SELECT
        report_id, report_date, operator_id_phmsa, TRIM(operating_state) AS state,
        mains_miles, services,
        ROW_NUMBER() OVER (
            PARTITION BY operator_id_phmsa, TRIM(operating_state), report_date,
                mains_miles, services
            ORDER BY report_id
        ) AS copy_number
    FROM by_material
    WHERE material = 'total' AND mains_miles > 0
)
SELECT report_id, report_date, mains_miles
FROM totals
WHERE copy_number > 1;

-- Miles of main by report and material, 1984 onward (before 1984 PHMSA only broke out
-- cathodically protected steel, so the four classes cannot be formed).
CREATE OR REPLACE TABLE miles_by_report_material AS
SELECT
    EXTRACT(year FROM m.report_date)::INTEGER AS report_year,
    m.report_id,
    m.operator_id_phmsa,
    TRIM(m.operating_state) AS state,
    m.material,
    map.weller_class,
    map.lamb_class,
    m.mains_miles
FROM by_material AS m
JOIN material_map AS map USING (material)
ANTI JOIN duplicate_reports AS d USING (report_id, report_date)
WHERE m.report_date >= DATE '1984-01-01'
    AND m.mains_miles IS NOT NULL;

-- -------------------------------------------------------------------------------------
-- 2. Activity check against Weller Table 1 (2017)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE check_table1_material AS
SELECT
    f.weller_class,
    ROUND(SUM(r.mains_miles)) AS pudl_miles,
    f.paper_miles,
    ROUND(SUM(r.mains_miles) - f.paper_miles) AS difference,
    ROUND(100 * (SUM(r.mains_miles) - f.paper_miles) / f.paper_miles, 2) AS pct_difference
FROM miles_by_report_material AS r
JOIN weller_factors AS f USING (weller_class)
WHERE r.report_year = 2017
GROUP BY f.weller_class, f.paper_miles
UNION ALL
SELECT
    'total',
    ROUND(SUM(mains_miles)),
    1296100,
    ROUND(SUM(mains_miles) - 1296100),
    ROUND(100 * (SUM(mains_miles) - 1296100) / 1296100, 2)
FROM miles_by_report_material
WHERE report_year = 2017
ORDER BY pudl_miles;

-- Install-decade marginal of Table 1. PUDL splits the 2010s into 2010s and 2020s
-- columns; in 2017 data the 2020s column holds nothing.
CREATE OR REPLACE TABLE check_table1_decade AS
WITH paper AS (
    SELECT * FROM (VALUES
        ('unknown_decade', 85000), ('pre_1940', 53700), ('1940s', 22000),
        ('1950s', 99300), ('1960s', 187100), ('1970s', 130500), ('1980s', 156000),
        ('1990s', 234900), ('2000s', 205700), ('2010s', 121800)
    ) AS t(install_decade, paper_miles)
),
pudl AS (
    SELECT
        CASE WHEN install_decade = '2020s' THEN '2010s' ELSE install_decade END
            AS install_decade,
        SUM(mains_miles) AS pudl_miles
    FROM by_install_decade
    WHERE report_date = DATE '2017-01-01'
    GROUP BY 1
)
SELECT
    install_decade,
    ROUND(pudl.pudl_miles) AS pudl_miles,
    paper.paper_miles,
    ROUND(pudl.pudl_miles - paper.paper_miles) AS difference,
    ROUND(100 * (pudl.pudl_miles - paper.paper_miles) / paper.paper_miles, 2)
        AS pct_difference
FROM paper
LEFT JOIN pudl USING (install_decade)
ORDER BY CASE install_decade WHEN 'unknown_decade' THEN 0 WHEN 'pre_1940' THEN 1 ELSE 2 END,
    install_decade;

-- -------------------------------------------------------------------------------------
-- 3. Leaks and emissions, 2017, by material (reproducing Weller Tables 2 and 3)
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE weller_2017_by_material AS
WITH miles AS (
    SELECT weller_class, SUM(mains_miles) AS miles
    FROM miles_by_report_material
    WHERE report_year = 2017
    GROUP BY weller_class
)
SELECT
    weller_class,
    ROUND(miles) AS miles,
    f.leaks_per_mile,
    ROUND(miles * f.leaks_per_mile / 1000, 1) AS leaks_thousands,
    f.paper_leaks_thousands,
    f.ef_g_per_min,
    ROUND(g_per_min_to_tg_per_year(miles * f.leaks_per_mile * f.ef_g_per_min), 4)
        AS emissions_tg_per_year
FROM miles
JOIN weller_factors AS f USING (weller_class)
ORDER BY emissions_tg_per_year DESC;

-- -------------------------------------------------------------------------------------
-- 4. National comparison
-- -------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE lamb_2017_by_material AS
WITH miles AS (
    SELECT lamb_class, SUM(mains_miles) AS miles
    FROM miles_by_report_material
    WHERE report_year = 2017
    GROUP BY lamb_class
)
SELECT
    lamb_class,
    ROUND(miles) AS miles,
    l.leaks_per_mile,
    ROUND(miles * l.leaks_per_mile / 1000, 1) AS leaks_thousands,
    l.ef_g_per_min,
    ROUND(g_per_min_to_tg_per_year(miles * l.leaks_per_mile * l.ef_g_per_min), 4)
        AS emissions_tg_per_year
FROM miles
JOIN lamb_factors AS l USING (lamb_class)
ORDER BY emissions_tg_per_year DESC;

CREATE OR REPLACE TABLE reported_leaks AS
SELECT
    EXTRACT(year FROM report_date)::INTEGER AS report_year,
    SUM(mains) AS main_leaks_repaired
FROM leaks
ANTI JOIN duplicate_reports AS d USING (report_id, report_date)
WHERE leak_severity = 'all_leaks'
    AND leak_source <> 'total'
GROUP BY 1;

CREATE OR REPLACE TABLE national_comparison AS
SELECT * FROM (
    SELECT 1 AS sort, 'This reproduction: Weller factors x PUDL 2017 miles' AS estimate,
        ROUND(SUM(leaks_thousands), 1) AS leaks_thousands,
        ROUND(SUM(emissions_tg_per_year), 3) AS emissions_tg_per_year,
        NULL AS low_tg, NULL AS high_tg
    FROM weller_2017_by_material
    UNION ALL
    SELECT 2, 'Weller et al. 2020, sum of Table 2 materials', 659.1,
        NULL, NULL, NULL
    UNION ALL
    SELECT 3, 'Weller et al. 2020, headline (mean of simulations)', 630.0,
        0.69, 0.25, 1.23
    UNION ALL
    SELECT 4, 'Lamb 2015 factors x PUDL 2017 miles', ROUND(SUM(leaks_thousands), 1),
        ROUND(SUM(emissions_tg_per_year), 3), NULL, NULL
    FROM lamb_2017_by_material
    UNION ALL
    SELECT 5, 'EPA GHG inventory 2017, distribution mains (as cited by Weller)', NULL,
        0.143, NULL, NULL
    UNION ALL
    SELECT 6, 'Leaks on mains repaired in 2017, reported to PHMSA (Part C)',
        ROUND(main_leaks_repaired / 1000, 1), NULL, NULL, NULL
    FROM reported_leaks WHERE report_year = 2017
)
ORDER BY sort;

-- -------------------------------------------------------------------------------------
-- 5. Extensions
-- -------------------------------------------------------------------------------------
-- 5a. National time series, 1984-2025, holding the 2017 factors fixed. The change over
-- time therefore only reflects the material mix (e.g. cast iron and bare steel being
-- replaced by plastic), not ageing of the remaining pipe.
CREATE OR REPLACE TABLE national_series AS
WITH miles AS (
    SELECT report_year, weller_class, SUM(mains_miles) AS miles
    FROM miles_by_report_material
    GROUP BY ALL
),
by_year AS (
    SELECT
        report_year,
        SUM(miles) AS total_miles,
        SUM(miles) FILTER (WHERE weller_class IN ('cast_iron', 'bare_steel'))
            AS leak_prone_miles,
        SUM(miles * f.leaks_per_mile) AS leaks,
        SUM(g_per_min_to_tg_per_year(miles * f.leaks_per_mile * f.ef_g_per_min))
            AS emissions_tg_per_year
    FROM miles
    JOIN weller_factors AS f USING (weller_class)
    GROUP BY report_year
)
SELECT
    by_year.report_year,
    ROUND(total_miles) AS total_miles,
    ROUND(100 * leak_prone_miles / total_miles, 2) AS pct_cast_iron_or_bare_steel,
    ROUND(leaks / 1000, 1) AS est_leaks_thousands,
    ROUND(main_leaks_repaired / 1000, 1) AS reported_main_leaks_repaired_thousands,
    ROUND(emissions_tg_per_year, 4) AS emissions_tg_per_year
FROM by_year
LEFT JOIN reported_leaks USING (report_year)
ORDER BY report_year;

-- 5b. States, 2017: where the estimated emissions are, and how leak-prone each state's
-- mains are (emissions per mile relative to the national average).
CREATE OR REPLACE TABLE states_2017 AS
WITH by_state AS (
    SELECT
        state,
        SUM(mains_miles) AS miles,
        SUM(mains_miles) FILTER (WHERE weller_class IN ('cast_iron', 'bare_steel'))
            AS leak_prone_miles,
        SUM(g_per_min_to_tg_per_year(mains_miles * f.leaks_per_mile * f.ef_g_per_min))
            AS emissions_tg_per_year
    FROM miles_by_report_material
    JOIN weller_factors AS f USING (weller_class)
    WHERE report_year = 2017
    GROUP BY state
)
SELECT
    state,
    ROUND(miles) AS miles,
    ROUND(100 * leak_prone_miles / miles, 1) AS pct_cast_iron_or_bare_steel,
    ROUND(emissions_tg_per_year * 1000, 2) AS emissions_gg_per_year,
    ROUND(100 * emissions_tg_per_year / SUM(emissions_tg_per_year) OVER (), 2)
        AS pct_of_national,
    ROUND(
        (emissions_tg_per_year / miles)
        / (SUM(emissions_tg_per_year) OVER () / SUM(miles) OVER ()),
        3
    ) AS emissions_per_mile_vs_national
FROM by_state
ORDER BY emissions_tg_per_year DESC;

-- 5c. What the data irregularities found by the dbt tests would do to a naive estimate:
-- the same calculation without dropping duplicate reports, by year.
CREATE OR REPLACE TABLE duplicate_impact AS
WITH naive AS (
    SELECT
        EXTRACT(year FROM m.report_date)::INTEGER AS report_year,
        SUM(g_per_min_to_tg_per_year(m.mains_miles * f.leaks_per_mile * f.ef_g_per_min))
            AS naive_tg,
        SUM(m.mains_miles) AS naive_miles
    FROM by_material AS m
    JOIN material_map USING (material)
    JOIN weller_factors AS f USING (weller_class)
    WHERE m.report_date >= DATE '1984-01-01'
    GROUP BY 1
)
SELECT
    report_year,
    ROUND(naive_miles) AS naive_miles,
    s.total_miles AS deduplicated_miles,
    ROUND(naive_miles - s.total_miles) AS double_counted_miles,
    ROUND(naive_tg, 4) AS naive_emissions_tg,
    s.emissions_tg_per_year AS deduplicated_emissions_tg,
    ROUND(100 * (naive_tg - s.emissions_tg_per_year) / s.emissions_tg_per_year, 2)
        AS pct_overstatement
FROM naive
JOIN national_series AS s USING (report_year)
WHERE ABS(naive_miles - s.total_miles) > 0.5
ORDER BY report_year;
