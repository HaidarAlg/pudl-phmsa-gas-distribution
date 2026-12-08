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

Failing groups on the nightly data, and after the transform fix
([`dbt_findings.csv`](analysis/results/dbt_findings.csv)):

| Rule | Table | Failing | After fix | Years |
|---|---|---:|---:|---|
| Materials add up to the total (miles of main) | `_by_material` | 6 | 6 | 1993-2008 |
| Materials add up to the total (services) | `_by_material` | 8 | 8 | 1998-2009 |
| No report kept twice | `_by_material` | 793 | 793 | mostly 1978-1981, 1997 |
| No one-year spike in an operator's miles | `_by_material` | 2 | 2 | 2007, 2012 |
| Decade totals match material totals, miles (B4 vs B1) | `by_install_decade` | 116 | 116 | 2004-2012 |
| Decade totals match material totals, services (B4 vs B1) | `by_install_decade` | 219 | 219 | 2004-2012, 2022-2025 |
| Material-and-size total matches material total (B3 vs B1) | `_by_material_and_size` | 1,435 | 1,435 | 1984-2006 |
| Hazardous leaks do not exceed all leaks (mains) | `_leaks` | 44 | 44 | 2011-2014 |
| Hazardous leaks do not exceed all leaks (services) | `_leaks` | 58 | 58 | 2011-2014 |
| Unaccounted-for gas fraction between -1 and 1 | `_misc` | 21 | 21 | 1970-2012 |
| EFVs installed do not exceed EFVs in the system | `_misc` | 15 | 15 | 2010-2014 |
| `operating_state` has no padding | 5 tables | 921,922 rows | 0 | 1994-1997 |

The known cases are tolerated with `error_if` thresholds at exactly these counts, so the
build fails as soon as a new case appears. The most important findings:

* **Duplicate reports.** The same operator, state and year appear under two report ids with
  identical miles and services, usually an initial and a supplemental filing. In 1997 they
  add about 51,000 miles, which is why national miles of main jump from about 1,002,000 in
  1996 to 1,075,000 in 1997 and fall back to 1,022,000 in 1998.
* **Parts of the form that disagree.** Miles of main are reported three times (by
  material, by material and size, by decade). Parts B1 and B3 disagree for 1,435 reports in
  1984-2006; in 1993 the size table carries about 71,000 more miles nationally. One 1993
  report gives a total of 20,343 miles but only 3 miles by material. On miles of main, all
  three parts agree in every report from 2013 on.
* **Padded state codes.** Every state in the 1994-1997 raw files is padded to 40
  characters (`"TX"` followed by 38 spaces), so grouping those years by state silently
  fails. This is a cleaning bug, fixed in PUDL's transform rather than tolerated.
* **Other traps for users.** Before 2004 a report can cover several states (425 list
  several) and many have no state at all; from 2010 `report_id` starts with the filing year,
  not the report year; `commodity` is cleaned in one table and raw in the others.

All of these are now described in the Notable Irregularities section of PUDL's PHMSA page.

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

## 3. Extensions

### Over time

![Leaks over time](figures/leaks_series.png)

Holding the 2017 factors fixed, estimated leaks rise from 448,000 in 1984 to 695,000 in 2025,
because total miles grow, mostly plastic, which the paper's factors give 0.43 leaks per mile.
Over the same period, leaks on mains repaired and reported to PHMSA fall from 262,000 to
93,000, and cast iron and bare steel fall from 21.9% of miles to 3.3%. The two series measure
different things (leaks present versus leaks eliminated during the year), but together they
show the limit of material-only factors: the paper's age model would give newer plastic far
fewer leaks than the 2017 average plastic pipe, so the rising line is an illustration, not
an estimate.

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

## 4. Limits

* The reproduction uses the paper's published material-level factors, not its age model,
  whose parameters are in its Supporting Information. For 2017 it checks the activity data
  and the arithmetic; for other years and for states it assumes 2017's age mix within each
  material.
* Weller's leak rates come from surveys of four cities. Applying them nationally, as the
  paper does, inherits that limitation.
* The EPA figure is the 2017 inventory value cited by Weller et al., not recomputed here.
* Before 2004 reports can cover several states and before 1984 the form did not break out
  the four materials, so the national series starts in 1984 and the state table uses 2017.
