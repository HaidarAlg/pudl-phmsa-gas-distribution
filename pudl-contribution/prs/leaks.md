# PHMSA gas transmission: leaks and failures by cause

# Overview

Split out of #5834, as requested there. Part of #2848. Stacked on #5842: until the PRs below it merge, this PR also shows their commits; only the last commit is new here.

The gas transmission and gathering annual report (Form F 7100.2-1) is already extracted
but not transformed. This is one of six stacked PRs that add one table each:

1. #5838: reports and operators (Part A), with the shared cleaning code
2. #5839: miles by nominal pipe size (Parts H and I)
3. #5840: miles by class location (Part L)
4. #5841: miles by material (Part D)
5. #5842: miles by decade installed (Part J), cross-checked against 2-4
6. #5843: leaks and failures by cause (Part M1)

## What problem does this address?

`core_phmsagas__yearly_transmission_leaks` does not exist yet: PUDL extracts this page of the transmission report but does
not transform it.

## What did you change?

`core_phmsagas__yearly_transmission_leaks` (Part M1, from 1990): leaks repaired during
the year by cause, onshore or offshore, type of system and type of area (high
consequence areas and the rest; from 2022 also moderate consequence areas and other
class locations), and failures in high consequence areas. The misspelled raw cause
`other_outside_force_damange` is corrected. A dbt test checks the causes against the
reported total (88 known exceptions). Covers Part M1 of #5265, not the rest of Part M.

Metadata, dbt schema and tests, expected row counts, a unit test, release notes and a
bullet in the Notable Irregularities section of the PHMSA data source page.

## Documentation

- [x] Update `docs/release_notes.rst`
- [x] Update relevant Data Source jinja templates (`docs/templates/phmsagas_child.rst.jinja`).
- [x] Update relevant table or source description metadata
  (`src/pudl/metadata/resources/phmsagas.py`, `fields.py`).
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
