# PHMSA gas distribution: consistency tests and padded operating_state fix

# Overview

Split out of #5834, as requested there. Part of #2848. The other PRs from the split:
#5837 (dropping duplicate distribution reports, stacked on this one) and the six
transmission tables, #5838 to #5843.

## What problem does this address?

The PHMSA distribution tables only had tests for non-null columns, row counts, uniqueness
and foreign keys, and the data source page listed no Notable Irregularities. Nothing
checked that the parts of Form F 7100.1-1 agree with each other, that values are
physically possible, or that a report is not counted twice. Every `operating_state` from
1994-1997 was also padded to 40 characters, so grouping those years by state failed.

## What did you change?

### Generic dbt tests

Four reusable tests, each with a dbt unit test and documentation in
`generic_tests/schema.yml`:

* `expect_grouped_sum_matches_reference`: two tables agree on a total, group by group.
* `expect_no_duplicate_value_records`: the same report kept under two ids.
* `expect_no_single_period_spikes`: a value that jumps for one period and returns.
* `expect_category_value_not_exceeding`: a subset category never exceeds its superset.

### Distribution tests

16 tests on six distribution tables. Known cases are tolerated with `error_if`:

| Rule | Table | Known cases |
|---|---|---|
| Materials sum to the total, miles / services (1984+) | `_by_material` | 6 / 8 |
| No report kept twice | `_by_material` | 793 |
| No one-year spike in an operator's miles (2004+) | `_by_material` | 2 |
| Decade totals match material totals, miles / services | `by_install_decade` | 116 / 215 |
| Material-and-size total matches material total | `_by_material_and_size` | 1,435 |
| Hazardous leaks <= all leaks, mains / services | `_leaks` | 44 / 58 |
| Unaccounted-for gas fraction in [-1, 1] | `_misc` | 21 |
| EFVs installed <= EFVs in system | `_misc` | 15 |
| `operating_state` not padded (5 tables) | several | 0 |

The cases are described in a new Notable Irregularities section of the PHMSA data source
page. #5837 then drops the duplicate reports and lowers these counts.

### `operating_state` padding

`_core_phmsagas__yearly_distribution` strips the padding, with a unit test.

## Documentation

- [x] Update `docs/release_notes.rst`
- [x] Update relevant Data Source jinja templates (`docs/templates/phmsagas_child.rst.jinja`).
- [ ] Update relevant table or source description metadata (no table metadata changes).
- [x] Review and update any other aspects of the documentation that might be affected by
  this PR.

## Testing

On Linux runners (GitHub Actions on my fork), on this branch:

* `prek` on the changed files, `pixi run pyrefly-check`, `dg check defs`,
  `pixi lock --check`, `pixi run docs-check` and `pixi run docs-build`: pass.
* `pixi run pytest-unit` and `pixi run pytest-integration`: pass.
* `pixi run pytest-pipeline` (the fast ETL and the dbt validation of every table): pass.
* The full PHMSA ETL for all years (`dg launch --assets "group:raw_phmsagas or
  group:core_phmsagas"` with `dg_full.yml`); regenerating the PHMSA schemas and row
  counts with `dbt_helper update-tables` changes nothing; `dbt_helper validate
  --asset-select "group:core_phmsagas"` and the dbt unit tests pass, with the known cases
  above as warnings.

## To-do list

- [x] Run `pixi run pytest-unit` and `pixi run pytest-integration` and fix any issues
  that come up.
- [x] For PRs that alter manually specified dbt data tests or any table schema, update the
  dbt schemas.
- [x] Run the parts of `pixi run pytest-ci` (docs check, unit, integration and pipeline
  tests).
- [x] Review the PR yourself and call out any questions or issues you have.
- [x] For PRs that might change the row counts of any table, update the expected
  row-counts.
- [x] Run the pre-commit hooks (`prek`) on the changed files.
- [x] For PRs that change the PUDL outputs significantly, run the full ETL and then run the
  data validations using dbt (the full PHMSA ETL, as above).

## Questions for reviewers

* `commodity` is normalized in `core_phmsagas__yearly_distribution_by_install_decade` but
  raw in the other distribution tables; worth aligning in a follow-up?
