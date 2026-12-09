# PHMSA gas transmission: reports and operators table

# Overview

Split out of #5834, as requested there. Part of #2848. Stacked on #5836: until the PRs below it merge, this PR also shows their commits; only the last commit is new here. The transmission tables use a generic test from it.

The gas transmission and gathering annual report (Form F 7100.2-1) is already extracted
but not transformed. This is one of six stacked PRs that add one table each:

1. #5838: reports and operators (Part A), with the shared cleaning code
2. #5839: miles by nominal pipe size (Parts H and I)
3. #5840: miles by class location (Part L)
4. #5841: miles by material (Part D)
5. #5842: miles by decade installed (Part J), cross-checked against 2-4
6. #5843: leaks and failures by cause (Part M1)

## What problem does this address?

`core_phmsagas__yearly_transmission_operators` does not exist yet: PUDL extracts this page of the transmission report but does
not transform it.

## What did you change?

`pudl.transform.phmsagas_transmission` with the code the other transmission tables
share: cleaning report ids, two-digit 1995-1997 years, commodity groups, interstate or
intrastate parts (from 2010) and states (names, codes and outer continental shelf
regions), and dropping rows without a readable state or that repeat a report and state.

`core_phmsagas__yearly_transmission_operators` has one row per report from 1990 (Part
A): the operator, its office and headquarters addresses (ZIP codes normalized), the
states it reports for, and the filing type and dates. The raw page repeats a report per
state, so the first non-empty value of each column is kept. The distribution reports'
foreign key now excludes the transmission tables, which are numbered separately. The
not-null test is limited to the years each column is reported (office addresses
1990-2009, parent names 2010-2011, correction dates 1990-1999).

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
* The full PHMSA ETL, dbt validation and pipeline tests ran on the top of this
  stack (#5843), which contains this table with exactly the same code, metadata and
  tests.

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
  data validations using dbt (on the top of the stack, as above).
## Questions for reviewers

* About 700 rows per transmission page from the 1990s have a state that cannot be read
  (`NB`, `TS`, `OFFSHORE`, a ZIP code) and are dropped. Should some be mapped (e.g. `NB` to
  `NE`) instead?
