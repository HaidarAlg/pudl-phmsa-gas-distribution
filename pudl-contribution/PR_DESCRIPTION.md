# Add consistency and plausibility tests for PHMSA gas distribution tables

## Overview

The PHMSA gas distribution tables only had tests for non-null columns, row counts, uniqueness and foreign keys. This PR adds tests that check the tables against each other and against physical sense, documents what they find in the data source page's empty "Notable Irregularities" section, and fixes the one issue that is a PUDL cleaning bug.

## What's new

**Four generic dbt tests**, each with a dbt unit test and documentation in `generic_tests/schema.yml`:

* `expect_grouped_sum_matches_reference`: two tables agree on a total, group by group (with `atol`/`rtol`).
* `expect_no_duplicate_value_records`: the same report kept under two ids (same entity and period, identical values).
* `expect_no_single_period_spikes`: a value that jumps by more than `max_ratio` for one period and returns.
* `expect_category_value_not_exceeding`: a subset category (e.g. hazardous leaks) never exceeds its superset.

**16 tests on the PHMSA distribution tables.** Failing groups on the 2026-12-08 nightly are tolerated with `error_if` and described in the docs:

| Rule | Table | Known cases |
|---|---|---|
| Materials sum to the total, miles / services (1984+) | `_by_material` | 6 / 8 |
| No report kept twice | `_by_material` | 793 (mostly 1978-81, 1997) |
| No one-year spike in an operator's miles (2004+) | `_by_material` | 2 |
| Decade totals match material totals, miles / services (Part B4 vs B1) | `by_install_decade` | 116 / 219 |
| Material-and-size total matches material total (Part B3 vs B1) | `_by_material_and_size` | 1,435 (1984-2006) |
| Hazardous leaks <= all leaks, mains / services | `_leaks` | 44 / 58 (2011-14) |
| Unaccounted-for gas fraction in [-1, 1] | `_misc` | 21 |
| EFVs installed <= EFVs in system | `_misc` | 15 |
| `operating_state` not padded (5 tables) | several | 0 after the fix |

**Bug fix:** every `operating_state` in the 1994-1997 raw data is padded to 40 characters (`"TX"` + 38 spaces), which breaks joins and group-bys on state. `_core_phmsagas__yearly_distribution` now strips it, with a unit test. Stripping creates no new primary-key duplicates.

**Docs:** Notable Irregularities on the PHMSA data source page, and release notes.

## Testing

* `dbt test --select tag:unit`: all pass, including the four new unit tests.
* All PHMSA tests against the nightly Parquet files: existing tests pass; new tests report the counts above; the padding tests fail (85,250 rows in `_by_material`), as expected before the fix.
* The same tests against the nightly files with `operating_state` trimmed (what the fix produces): 0 errors.
* `ruff check` / `ruff format --check` on the changed Python.
* Still to run in the pixi environment: `pixi run pytest-unit`, `dbt_helper update-tables --schema` for the six tables (the generated `schema.yml` files were edited to match `schema.human.yml` and should produce no diff), and a fast ETL plus `dbt_helper validate` for the transform change.

## Questions for reviewers

* Should exact duplicate reports (793 groups) be dropped in the transform rather than tolerated? This PR only documents them, since which copy to keep is a judgment call.
* `commodity` is normalized in `core_phmsagas__yearly_distribution_by_install_decade` but raw in the other distribution tables. Worth aligning in a follow-up?
