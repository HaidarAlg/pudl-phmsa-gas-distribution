# PHMSA gas: consistency tests, duplicate distribution reports, and transmission tables

## Overview

Three related changes to the PHMSA gas data:

1. **Consistency and plausibility tests for the distribution tables**, which only had tests
   for non-null columns, row counts, uniqueness and foreign keys, plus the Notable
   Irregularities they uncover, and a fix for padded `operating_state` values.
2. **Duplicate distribution reports are dropped** in the transform instead of only being
   documented.
3. **Six new tables from the gas transmission and gathering annual report** (Form F
   7100.2-1), which PUDL already extracts but did not transform.

## What's new

### Generic dbt tests

Four reusable tests, each with a dbt unit test and documentation in
`generic_tests/schema.yml`:

* `expect_grouped_sum_matches_reference`: two tables agree on a total, group by group.
* `expect_no_duplicate_value_records`: the same report kept under two ids.
* `expect_no_single_period_spikes`: a value that jumps for one period and returns.
* `expect_category_value_not_exceeding`: a subset category never exceeds its superset.

### Distribution tests

16 tests on six distribution tables. Known cases are tolerated with `error_if` at the
counts this branch's ETL produces:

| Rule | Table | Known cases |
|---|---|---|
| Materials sum to the total, miles / services (1984+) | `_by_material` | 5 / 8 |
| No report kept twice | `_by_material` | 176 (operator id 0 only) |
| No one-year spike in an operator's miles (2004+) | `_by_material` | 2 |
| Decade totals match material totals, miles / services | `by_install_decade` | 110 / 214 |
| Material-and-size total matches material total | `_by_material_and_size` | 1,424 |
| Hazardous leaks <= all leaks, mains / services | `_leaks` | 44 / 58 |
| Unaccounted-for gas fraction in [-1, 1] | `_misc` | 21 |
| EFVs installed <= EFVs in system | `_misc` | 15 |
| `operating_state` not padded (5 tables) | several | 0 |

### Duplicate distribution reports

Some systems appear in two reports for the same operator, state and year, usually an
initial filing and a later correction, both kept in the raw data. In 1997 they added about
51,000 miles of main to the national total. `_drop_duplicate_reports` keeps the most
recently filed report of each set with identical total miles of main and services (latest
filing or correction date, then highest report id). For the placeholder operator id 0,
which pools unidentified operators, the whole report must be identical as well. The full
ETL drops 674 reports; row counts, thresholds and the docs are updated. **This changes the
published numbers, so the rule is the main thing to review**: of the 793 sets the test
flagged, 285 are identical in every quantity and the rest differ in details such as the
size breakdown, which is what a corrected resubmission looks like.

### Gas transmission and gathering tables

`pudl.transform.phmsagas_transmission` adds:

| Table | Form part | Years |
|---|---|---|
| `core_phmsagas__yearly_transmission_operators` | A | 1990- |
| `core_phmsagas__yearly_transmission_miles_by_install_decade` | J | 2001- |
| `core_phmsagas__yearly_transmission_miles_by_material` | D | 2010- (sparse in 2010-2011) |
| `core_phmsagas__yearly_transmission_miles_by_class_location` | L | 2001- |
| `core_phmsagas__yearly_transmission_miles_by_nps` | H, I | 1990- |
| `core_phmsagas__yearly_transmission_leaks` | M1 | 1990- |

Each is broken down by state, onshore or offshore, and transmission or gathering pipe
(types A, B and C from 2022), keeping each category's reported total for checking. Tables
are keyed on report, operator, interstate or intrastate part, and state: reports are split
into parts from 2010, and some 1990-1993 report ids are shared by two operators. States are
mapped from names and codes, offshore pipe gets outer continental shelf regions, and
1995-1997 two-digit years are fixed. dbt tests check each breakdown against its total and
the four mileage breakdowns against each other; the known disagreements (decade vs class
location 369, vs pipe size 120, vs material 12; leak causes vs total 88) are documented.

Not yet integrated, as follow-ups: inspections and assessments, MAOP, pressure tests, SMYS,
HCA determination, material verification, excavation damage and known leaks, volumes
transported, and per-report miles by material for 1990-2011 from the summary page.

## Testing

On a Linux runner (GitHub Actions on my fork):

* `pixi run pytest-unit`: all pass, including new unit tests for the transforms.
* The full PHMSA ETL for all years (`dg launch --assets "group:raw_phmsagas or
  group:core_phmsagas"` with `dg_full.yml`).
* `dbt_helper update-tables --schema --row-counts` for the PHMSA tables, then
  `dbt_helper validate --asset-select "group:core_phmsagas"` and the dbt unit tests: all
  pass, with the known cases above as warnings.

Not run: `pixi run pytest-ci` and the docs build.

## Questions for reviewers

* Is keeping the latest filing the right rule for duplicate distribution reports?
* `commodity` is normalized in `core_phmsagas__yearly_distribution_by_install_decade` but
  raw in the other distribution tables; worth aligning in a follow-up?
* About 700 rows per transmission page from the 1990s have a state that cannot be read
  (`NB`, `TS`, `OFFSHORE`, a ZIP code) and are dropped. Should some be mapped (e.g. `NB` to
  `NE`) instead?
