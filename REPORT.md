# PHMSA gas distribution data in PUDL: what the data tests found, and a reproduction of Weller et al. (2020)

Data: PUDL nightly build of 8 December 2026. All numbers below are in
[`analysis/results/`](analysis/results) and are produced by the scripts in this repository.

## 1. Data tests

Before this work the PHMSA distribution tables in PUDL had tests for non-null columns,
row counts per year, uniqueness and foreign keys. None checked that the tables agree with
each other, that values are physically possible, or that an operator's mileage behaves
plausibly over time. PUDL's data source page also had an empty "Notable Irregularities"
section.

### New generic tests

Four reusable dbt tests, each a SQL query that returns the failing rows, with dbt unit
tests on mock data ([`pudl-contribution/dbt`](pudl-contribution/dbt)):

| Test | Checks that |
|---|---|
| `expect_grouped_sum_matches_reference` | two tables agree on a total for each group (absolute and relative tolerance) |
| `expect_no_duplicate_value_records` | no entity and period has two ids carrying identical values (a report kept twice) |
| `expect_no_single_period_spikes` | no value jumps by more than a ratio for one period and then returns |
| `expect_category_value_not_exceeding` | a subset category (e.g. hazardous leaks) never exceeds the category containing it |

### What they found

Failing groups on the nightly data, on the same data with the padded states trimmed, and
on the tables built by the contribution branch's own ETL, which also drops duplicate
reports ([`dbt_findings.csv`](analysis/results/dbt_findings.csv)):

| Rule | Table | Nightly | States trimmed | Branch ETL | Years |
|---|---|---:|---:|---:|---|
| Materials add up to the total (miles of main) | `_by_material` | 6 | 6 | 5 | 1993-2008 |
| Materials add up to the total (services) | `_by_material` | 8 | 8 | 8 | 1998-2009 |
| No report kept twice | `_by_material` | 793 | 793 | 176 | mostly 1978-1981, 1997 |
| No one-year spike in an operator's miles | `_by_material` | 2 | 2 | 2 | 2007, 2012 |
| Decade totals match material totals, miles (B4 vs B1) | `by_install_decade` | 116 | 116 | 110 | 2004-2012 |
| Decade totals match material totals, services (B4 vs B1) | `by_install_decade` | 219 | 219 | 214 | 2004-2012, 2022-2025 |
| Material-and-size total matches material total (B3 vs B1) | `_by_material_and_size` | 1,435 | 1,435 | 1,424 | 1984-2006 |
| Hazardous leaks do not exceed all leaks (mains) | `_leaks` | 44 | 44 | 44 | 2011-2014 |
| Hazardous leaks do not exceed all leaks (services) | `_leaks` | 58 | 58 | 58 | 2011-2014 |
| Unaccounted-for gas fraction between -1 and 1 | `_misc` | 21 | 21 | 21 | 1970-2012 |
| EFVs installed do not exceed EFVs in the system | `_misc` | 15 | 15 | 15 | 2010-2014 |
| `operating_state` has no padding | 5 tables | 921,922 rows | 0 | 0 | 1994-1997 |

The known cases are tolerated with `error_if` thresholds at exactly the branch ETL's
counts, so the build fails as soon as a new case appears. The most important findings:

* **Duplicate reports.** The same operator, state and year appear under two report ids with
  identical miles and services, usually an initial and a supplemental filing. In 1997 they
  added about 51,000 miles, which is why national miles of main jumped from about 1,002,000
  in 1996 to 1,075,000 in 1997 and fell back to 1,022,000 in 1998. The transform now drops
  them (section 1.1).
* **Parts of the form that disagree.** Miles of main are reported three times (by
  material, by material and size, by decade). Parts B1 and B3 disagree for 1,435 reports in
  1984-2006 (1,424 after the duplicates are dropped); in 1993 the size table carries about 71,000 more miles nationally. One 1993
  report gives a total of 20,343 miles but only 3 miles by material. On miles of main, all
  three parts agree in every report from 2013 on.
* **Padded state codes.** Every state in the 1994-1997 raw files is padded to 40
  characters (`"TX"` followed by 38 spaces), so grouping those years by state silently
  fails. This is a cleaning bug, fixed in PUDL's transform rather than tolerated.
* **Other traps for users.** Before 2004 a report can cover several states (425 list
  several) and many have no state at all; from 2010 `report_id` starts with the filing year,
  not the report year; `commodity` is cleaned in one table and raw in the others.

All of these are now described in the Notable Irregularities section of PUDL's PHMSA page.

### 1.1 Removing the duplicate reports

Documenting the duplicates leaves every user to deal with them, so the transform now
decides which copy to keep (`_drop_duplicate_reports` in PUDL's
`pudl.transform.phmsagas`):

* **What counts as a duplicate.** Reports from the same operator, state and year with
  exactly the same total miles of main and number of services (and some mains). A second,
  different system with identical totals to the mile and the service is implausible. Of the
  793 such sets, only 285 are identical in every reported quantity; the rest differ in the
  details (the size breakdown in 358, leaks in 187, the material split in 166), which is what
  a corrected resubmission looks like.
* **Which copy to keep.** The most recently filed: the later of the filing and correction
  dates, then the higher report id. Before 1984 no filing dates were recorded; where both
  copies have different dates, the higher id was filed later in 57 of 72 cases.
* **Operator id 0.** PHMSA's placeholder for an unidentified operator pools many operators,
  so for it a report is only dropped when its whole contents are identical.

PUDL's ETL drops 674 reports. 1997 national miles of main fall from 1,074,562 to 1,023,432,
exactly the total the reproduction in section 2 computes by removing the same duplicates in
SQL. The 176 remaining flagged sets are all operator-0 reports whose details differ. The
choice changes PUDL's published numbers, so it is the main point to argue with the
maintainers in the pull request.

### 1.2 Gas transmission and gathering tables

PUDL extracted the transmission and gathering annual report (Form F 7100.2-1) but did not
transform it. The branch adds six tables from 1990
(`pudl.transform.phmsagas_transmission`):

| Table | Form part | Years |
|---|---|---|
| `core_phmsagas__yearly_transmission_operators` | A | 1990- |
| `core_phmsagas__yearly_transmission_miles_by_install_decade` | J | 2001- |
| `core_phmsagas__yearly_transmission_miles_by_material` | D | 2010- (sparse in 2010-2011) |
| `core_phmsagas__yearly_transmission_miles_by_class_location` | L | 2001- |
| `core_phmsagas__yearly_transmission_miles_by_nps` | H, I | 1990- |
| `core_phmsagas__yearly_transmission_leaks` | M1 | 1990- |

Each raw page has one column per location, type of system and category, e.g.
`onshore_type_a_gathering_pipe_plastic_miles`. One regular expression per page names the
parts, and the tables keep onshore and offshore, transmission and gathering (types A, B and
C from 2022) apart, with each category's reported total kept for checking. Getting them
right needed:

* **Keys.** From 2010 a report is split into interstate and intrastate parts, and in
  1990-1993 some report ids are shared by two operators, so each table is keyed on report,
  operator, part and state.
* **States.** Reported as names ("NEW YORK"), codes or, offshore, outer continental shelf
  regions, including the Gulf's 2025 rename ("OCS-GULF OF AMERICA"), all mapped to codes.
* **Years.** 1995-1997 report years are two digits.

dbt tests check each breakdown against its reported total and the four mileage breakdowns
against each other. They find the same kind of disagreement as in distribution: decade
totals differ from class-location totals for 369 report parts, from pipe-size totals for
120 and from material totals for 12, and leaks by cause miss the reported total for 88.

What the new tables show for 2025 ([`transmission_*.csv`](analysis/results)):

![Transmission pipe by decade installed](figures/transmission_by_decade.png)

* About 300,000 miles of transmission pipe, a figure stable since 2002. Over half (52%) was
  installed before 1970, and 43% in the 1950s and 1960s alone.
* 79% of it runs through class 1 (rural) locations and 0.3% through class 4 (dense urban).
* Type C gathering lines, the rural gathering pipe regulated since PHMSA's 2021 gathering
  rule and reported from 2022, add about 95,000 miles, a third of the transmission system.
* Equipment causes 60% of the leaks on transmission pipe repaired in 2021-2025, external
  corrosion 13% and construction 9%.

## 2. Reproducing Weller et al. (2020)

### Method

Weller et al. estimate emissions from distribution mains as

> miles of main (PHMSA) x leaks per mile x methane per leak,

for four materials: bare steel, cast iron, coated steel and plastic. Their leaks per mile come
from a Bayesian Poisson model of pipe age and material, fitted to mobile surveys in four
cities and applied to 100 simulated age-by-material tables, because PHMSA reports miles by
material and by decade but not both together.

The reproduction ([`weller_2020_reproduction.sql`](analysis/weller_2020_reproduction.sql))
uses the material-level results the paper reports for 2017 (Table 2 leaks per mile, Table 3
emission factors), which already average over age, and applies them to PUDL's 2017 miles.
PUDL's materials are mapped as the paper describes: copper with bare steel, ductile and
reconditioned cast iron with cast iron, "other" with coated steel. Exact duplicate reports
are dropped first, with the same rule as the new dbt test (2017 has none).

### Activity data

PUDL's 2017 miles of main match the paper's Table 1 to within 1% for every material:

| Material | PUDL | Weller Table 1 | Difference |
|---|---:|---:|---:|
| Plastic | 739,235 | 738,100 | +0.15% |
| Coated steel | 485,911 | 486,300 | -0.08% |
| Bare steel | 47,036 | 46,600 | +0.94% |
| Cast iron | 25,030 | 25,100 | -0.28% |
| **Total** | **1,297,212** | **1,296,100** | **+0.09%** |

By decade of installation, every decade from the 1960s on agrees to within about 1%, but
PUDL has 14,354 more miles of unknown age and 10,823 fewer from before 1940 than the paper's
table. Later supplemental filings are a plausible cause, which this data cannot confirm. It
matters for the paper's age model, which treats unknown-age pipe as 35-65 years old and
pre-1940 pipe as 80.

### Leaks and emissions, 2017

| Material | Miles | Leaks/mile | Leaks (thousands) | Weller Table 2 | g CH4/min per leak | Tg CH4/yr |
|---|---:|---:|---:|---:|---:|---:|
| Plastic | 739,235 | 0.43 | 317.9 | 314.1 | 2.03 | 0.339 |
| Coated steel | 485,911 | 0.61 | 296.4 | 296.0 | 2.00 | 0.312 |
| Bare steel | 47,036 | 0.51 | 24.0 | 23.7 | 2.24 | 0.028 |
| Cast iron | 25,030 | 1.00 | 25.0 | 25.2 | 1.72 | 0.023 |
| **Total** | | | **663.3** | **659.1** | | **0.702** |

![National estimates](figures/national_estimates_2017.png)

| 2017 estimate | Leaks (thousands) | Tg CH4/yr |
|---|---:|---:|
| This reproduction | 663.3 | 0.702 |
| Weller et al., headline (mean of simulations) | 630 | 0.69 (95% CI 0.25-1.23) |
| Lamb et al. (2015) factors on the same PUDL miles | 291.8 | 0.127 |
| EPA inventory, mains (as cited by Weller et al.) | | 0.143 |
| Leaks on mains repaired in 2017, reported to PHMSA | 124.1 | |

The reproduction lands 1.7% above the paper's headline. That gap is expected: the headline is
the mean of the paper's simulations, while its own Table 2 materials sum to 659,100 leaks,
which the reproduction matches to within 1%. Lamb et al. (2015), the basis of EPA's current
factors, give 0.127 Tg/yr on the same miles, close to EPA's 0.143; Weller's estimate is
5.5 times that: it finds 2.3 times as many leaks and assigns each about 2.4 times as much
methane.

## 3. Weller's age-by-material model

The reproduction above uses the paper's published averages per material. The paper's
actual estimate comes from a Bayesian model of leaks by pipe age and material, propagated
with its uncertainty. [`weller_model.py`](analysis/weller_model.py) implements it from the
paper's Supporting Information (SI), and
[`run_weller_model.py`](analysis/run_weller_model.py) validates it against the paper and
runs it on PUDL.

### The model

* **Leak rates.** Leak indications per mile follow log(rate) = u + alpha_j + beta_j x age
  for material j, a Poisson regression fitted with rstanarm to 5,791 surveyed miles in four
  cities, with a city-by-material random intercept u (SI S3). The paper's posterior means and
  95% intervals of alpha and beta (SI Table S2) are used as a bivariate normal posterior.
* **The pipe table.** PHMSA reports miles by material and by decade, never both together, so
  the table of miles by age and material is sampled uniformly from every table consistent
  with both margins and the paper's constraints: no bare steel after 1979, no cast iron after
  1959, no plastic before 1960; plastic's share of each decade rises over time and cast
  iron's falls; unknown-age miles are ordered plastic <= coated steel <= bare steel <= cast
  iron (main text section 4). The sampler is hit-and-run, the algorithm of the R package
  limSolve the paper used, preconditioned so that independent chains agree.
* **Ages.** Each decade takes the midpoint of its age bin (2010s = 5 years in 2017), pre-1940
  pipe 80 years, and unknown-age pipe 45 (bare steel), 65 (cast iron), 35 (coated steel) or
  5 (plastic) years, as in the paper.
* **Leaks and emissions.** Each draw combines a sampled table, a draw of the regression
  parameters and of u, Poisson leak counts per cell, and emission factors with the mean and
  interval of the paper's Table 3 (lognormal, moving together across materials because one
  bias-correction model drives them all).

Two pieces are not published and are inferred:

* **The alpha-beta correlation** of each material is set so that the model reproduces the
  paper's per-material 95% intervals of leaks per mile (Table 2): -0.30 (bare steel), -0.54
  (cast iron), -0.36 (coated steel) and -0.30 (plastic).
* **The random intercept.** The SI reports its variance as 0.24. Used as a variance (standard
  deviation 0.49), the model's intervals are 1.5 to 1.8 times as wide as the published ones
  and its mean about 10% too high. Used as a standard deviation, with one intercept shared by the four
  materials in each draw, it reproduces them closely. The paper's results are therefore
  consistent with a standard deviation of 0.24, and that is what this implementation uses.

### Validation against the paper

With the paper's own 2017 margins, the model reproduces its published results (means and
95% highest posterior density intervals, as in the paper;
[`weller_model_validation.csv`](analysis/results/weller_model_validation.csv)):

| 2017, paper's inputs | This implementation | Weller et al. (2020) |
|---|---|---|
| Bare steel leaks (thousands) | 25.8 (7.8-48.7) | 23.7 (7.9-43.0) |
| Cast iron | 24.5 (9.7-42.1) | 25.2 (9.9-43.5) |
| Coated steel | 298.7 (110.0-528.8) | 296.0 (111.0-513.5) |
| Plastic | 318.6 (127.9-553.4) | 314.1 (122.8-547.0) |
| Total leaks | 667.5 (318.1-1,082.2) | 659.1 (310.0-1,061.1) |
| Leaks per mile | 0.515 (0.245-0.835) | 0.51 (0.24-0.82) |
| **Methane, Tg/yr** | **0.706 (0.245-1.294)** | **0.69 (0.25-1.23)** |

![Model validation](figures/model_validation_2017.png)

The paper's uncertainty analysis (SI Table S5), which fixes one input at a time at its mean,
is reproduced as well ([`weller_model_uncertainty.csv`](analysis/results/weller_model_uncertainty.csv)):

| Fixed input | This implementation, Tg/yr | Weller et al. SI Table S5 |
|---|---|---|
| None | 0.706 (0.245-1.294) | 0.692 (0.250-1.233) |
| Pipe table | 0.705 (0.236-1.284) | 0.690 (0.250-1.229) |
| Activity factors | 0.658 (0.343-1.007) | 0.658 (0.278-1.117) |
| Emission factors | 0.706 (0.336-1.145) | 0.692 (0.326-1.116) |

As in the paper, the pipe table contributes almost nothing to the uncertainty and the
emission factors the most. The sampled table matches the paper's (SI Tables S3 and S4) in 26
of its 27 cells: the median ratio of the spread across sampled tables to the paper's is 0.98
([`weller_model_table_check.csv`](analysis/results/weller_model_table_check.csv)). The
exception is bare steel installed in the 1970s, which the paper puts at 492 +- 284 miles
where a uniform sample of its stated constraints gives about 5,100 +- 4,100. The paper's
value looks like an unconverged chain near limSolve's starting point; the difference, about
4,600 miles, is 0.4% of all mains.

### On PUDL's data

With PUDL's 2017 margins, the model gives **0.702 Tg CH4/yr (95% interval 0.241-1.283)** and
664,000 leaks (317,000-1,077,000), 0.51 leaks per mile
([`weller_model_2017_pudl.csv`](analysis/results/weller_model_2017_pudl.csv)):

| Material | Miles | Leaks (thousands) | Leaks per mile | Tg CH4/yr |
|---|---:|---:|---:|---:|
| Plastic | 739,235 | 317.6 (129.2-553.9) | 0.43 | 0.339 |
| Coated steel | 485,911 | 296.1 (108.5-523.3) | 0.61 | 0.311 |
| Bare steel | 47,036 | 25.6 (8.0-48.5) | 0.55 | 0.030 |
| Cast iron | 25,030 | 24.2 (9.7-41.8) | 0.97 | 0.022 |
| **Total** | **1,297,212** | **663.6 (317.4-1,076.9)** | **0.51** | **0.702 (0.241-1.283)** |

PUDL's larger share of unknown-age pipe and smaller share of pre-1940 pipe in 2017 (section 2)
nearly cancel out in the total.

### 2004-2025, with pipe that ages

![Model series](figures/model_series.png)

Applied to each year from 2004, with every decade's pipe a year older each year, the model
gives 0.58 Tg/yr in 2004, 0.70 in 2017 and 0.78 in 2025
([`weller_model_series.csv`](analysis/results/weller_model_series.csv)). Replacing cast iron
and bare steel lowers the estimate, but the model's exponential age effect on the remaining
pipe and the growth of total mileage outweigh it. This is a property of the paper's model,
whose leak rates are fixed at their 2017 survey values: it has no term for better leak
detection, repair or materials over time, which is a plausible reason why leaks reported
repaired to PHMSA fall over the same years. The series orders unknown-age pipe by its share
of each material, not in miles: from 2018 the paper's ordering in miles has no solution,
because unknown-age pipe exceeds four times the shrinking cast iron total. On 2017 the two
orderings give 0.702 and 0.700 Tg/yr
([`weller_model_sensitivity.csv`](analysis/results/weller_model_sensitivity.csv)).

## 4. Extensions

### Over time, with material-only factors

![Leaks over time](figures/leaks_series.png)

Holding the 2017 factors fixed, estimated leaks rise from 448,000 in 1984 to 695,000 in 2025,
because total miles grow, mostly plastic, which the paper's factors give 0.43 leaks per mile.
Over the same period, leaks on mains repaired and reported to PHMSA fall from 262,000 to
93,000, and cast iron and bare steel fall from 21.9% of miles to 3.3%. The two series measure
different things (leaks present versus leaks eliminated during the year), but together they
show that leak rates fixed at one survey year cannot track how the system changes. The age
model of section 3 also rises.

### By state, 2017

| State | Miles | Cast iron or bare steel | Gg CH4/yr | Share of US |
|---|---:|---:|---:|---:|
| CA | 106,257 | 3.2% | 57.9 | 8.3% |
| TX | 107,863 | 5.5% | 57.4 | 8.2% |
| IL | 61,916 | 2.7% | 36.1 | 5.2% |
| MI | 58,987 | 6.2% | 32.4 | 4.6% |
| OH | 58,393 | 12.2% | 31.9 | 4.6% |
| NY | 49,126 | 18.2% | 27.7 | 3.9% |
| PA | 48,348 | 19.8% | 27.0 | 3.8% |

Emissions per mile range only from 0.85 to 1.24 times the national rate across states, even
where a fifth to a third of mains are cast iron or bare steel (MA, RI, DC), because the
paper's material-level factors are close together. Ranking states by leak risk would need the
age dimension, which PHMSA reports only separately from material. All states are in
[`states_2017.csv`](analysis/results/states_2017.csv).

### What the duplicate reports would do

A naive national sum that keeps the duplicate reports overstates 1997 emissions by 4.8% and
1998 by 0.75%; every other year from 1984 is off by less than 0.4%
([`duplicate_impact.csv`](analysis/results/duplicate_impact.csv)). 2017 has no duplicates, so
the reproduction is unaffected.

## 5. Limits

* Section 2 uses the paper's material-level factors; section 3 implements its age model from
  the published posterior summaries, not the posterior draws, so the correlation of each
  material's intercept and slope is calibrated rather than known, and the spread of the
  random intercept is inferred from the paper's results (section 3).
* Weller's leak rates come from surveys of four cities. Applying them nationally, as the
  paper does, inherits that limitation.
* The EPA figure is the 2017 inventory value cited by Weller et al., not recomputed here.
* Before 2004 reports can cover several states and before 1984 the form did not break out
  the four materials, so the national series starts in 1984 and the state table uses 2017.
