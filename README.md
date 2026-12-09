# PHMSA gas distribution data in PUDL: data tests and a Weller et al. (2020) reproduction

SQL data-quality tests and new tables for the PHMSA gas pipeline data in
[PUDL](https://github.com/catalyst-cooperative/pudl) (Catalyst Cooperative's open energy
database), and a reproduction of the pipeline-mileage side of

> Weller, Z. D., Hamburg, S. P. & von Fischer, J. C. (2020). A National Estimate of Methane
> Leakage from Pipeline Mains in Natural Gas Local Distribution Systems. *Environmental
> Science & Technology* 54, 8958-8967. https://doi.org/10.1021/acs.est.0c00437

on PUDL's published data. Findings and figures are in **[REPORT.md](REPORT.md)**.

## Results in brief

**Data tests.** 16 new dbt tests, built on four new reusable generic tests, check that the
parts of PHMSA Form F 7100.1-1 agree with each other, that values are physically possible
and that no report is counted twice. They found:

* 793 groups of duplicate reports (mostly 1978-1981 and 1997; about 51,000 extra miles of
  main in 1997);
* 1,435 reports where Part B3 and Part B1 disagree on miles of main (1984-2006), and 116
  where Part B4 and Part B1 disagree (2004-2012);
* hazardous leaks exceeding all leaks, implausible unaccounted-for gas, and two one-year
  mileage spikes;
* every `operating_state` from 1994-1997 padded to 40 characters, which I fixed in PUDL's
  transform.

**Duplicate reports removed.** PUDL's transform now keeps only the latest filing of each
report kept twice, dropping 674 reports; 1997 national miles of main fall by about 51,000.

**Transmission and gathering tables.** Six new PUDL tables from the gas transmission and
gathering annual report (Form F 7100.2-1), 1990-2025: reports, miles of pipe by decade
installed, material, class location and pipe size, and leaks by cause. About 300,000 miles
of transmission pipe, over half of it installed before 1970.

**Reproduction.** With the paper's 2017 factors, PUDL's data gives **0.702 Tg CH4/yr** from
distribution mains, against the paper's 0.69 Tg/yr; 2017 miles of main match the paper's
Table 1 to 0.09%.

**The paper's statistical model.** The paper's estimate comes from a Bayesian model of leaks
by pipe age and material, applied to sampled tables of miles by age and material, with
uncertainty propagated to the total. [`weller_model.py`](analysis/weller_model.py) implements
it from the paper's Supporting Information. With the paper's own inputs it reproduces the
published 0.69 Tg/yr (95% interval 0.25-1.23) as 0.706 (0.245-1.294), and the paper's
per-material results and uncertainty analysis. On PUDL's 2017 data it gives **0.702 Tg/yr
(0.241-1.283)**, and 0.58 Tg/yr in 2004 rising to 0.78 in 2025 as the pipe ages.

| 2017 | This reproduction | Weller et al. |
|---|---|---|
| Miles of main | 1,297,212 | 1,296,100 |
| Leaks on mains | 663,300 | 659,100 (Table 2) |
| Methane, Tg/yr | 0.702 | 0.69 (95% CI 0.25-1.23) |
| Age-by-material model, 95% interval | 0.702 (0.241-1.283) | 0.69 (0.25-1.23) |
| Same miles with Lamb (2015) factors | 0.127 | EPA inventory: 0.143 |

## The contribution to PUDL

The contribution was first opened as one pull request,
[catalyst-cooperative/pudl#5834](https://github.com/catalyst-cooperative/pudl/pull/5834).
At the maintainers' request it was split into eight stacked pull requests: one for the
distribution tests, one for the duplicate removal, and one per new transmission table.
Each is a branch of [my PUDL fork](https://github.com/HaidarAlg/pudl), and each PR targets
PUDL's `main`; a stacked PR shows the commits of the PRs below it until they merge.

| PR | Branch | Stacked on | What |
|---|---|---|---|
| [#5836](https://github.com/catalyst-cooperative/pudl/pull/5836) | `phmsagas-distribution-tests` | `main` | four generic dbt tests (`expect_grouped_sum_matches_reference`, `expect_no_duplicate_value_records`, `expect_no_single_period_spikes`, `expect_category_value_not_exceeding`), the `operating_state` padding fix, 16 tests on six distribution tables, Notable Irregularities on the PHMSA data source page |
| [#5837](https://github.com/catalyst-cooperative/pudl/pull/5837) | `phmsagas-drop-duplicate-reports` | [#5836](https://github.com/catalyst-cooperative/pudl/pull/5836) | keep the latest filing of each duplicated distribution report (674 dropped), with updated row counts, thresholds and docs |
| [#5838](https://github.com/catalyst-cooperative/pudl/pull/5838) | `phmsagas-transmission-operators` | [#5836](https://github.com/catalyst-cooperative/pudl/pull/5836) | transmission reports and operators (Part A) and the cleaning the other tables share |
| [#5839](https://github.com/catalyst-cooperative/pudl/pull/5839) | `phmsagas-transmission-miles-by-nps` | [#5838](https://github.com/catalyst-cooperative/pudl/pull/5838) | miles of pipe by nominal pipe size (Parts H and I) |
| [#5840](https://github.com/catalyst-cooperative/pudl/pull/5840) | `phmsagas-transmission-miles-by-class-location` | [#5839](https://github.com/catalyst-cooperative/pudl/pull/5839) | miles of pipe by class location (Part L) |
| [#5841](https://github.com/catalyst-cooperative/pudl/pull/5841) | `phmsagas-transmission-miles-by-material` | [#5840](https://github.com/catalyst-cooperative/pudl/pull/5840) | miles of pipe by material (Part D) |
| [#5842](https://github.com/catalyst-cooperative/pudl/pull/5842) | `phmsagas-transmission-miles-by-install-decade` | [#5841](https://github.com/catalyst-cooperative/pudl/pull/5841) | miles of pipe by decade installed (Part J), checked against the three tables above |
| [#5843](https://github.com/catalyst-cooperative/pudl/pull/5843) | `phmsagas-transmission-leaks` | [#5842](https://github.com/catalyst-cooperative/pudl/pull/5842) | leaks and failures by cause (Part M1) |

[`pudl-contribution/`](pudl-contribution) holds each PR's commits as a patch series
(`patches/<n>-<pr>/`), its description (`prs/<pr>.md`, title on the first line), and the
new generic tests and their unit tests.

Each branch was checked on GitHub Actions (Linux) on the fork: the pre-commit hooks,
Pyrefly, Dagster definitions, the lockfile, the docs check and full docs build,
`pytest-unit` and `pytest-integration`. The tests, duplicate-removal and leaks branches
(the last includes all six transmission tables) also ran `pytest-pipeline` (the fast ETL
with every table's dbt validation) and the full PHMSA ETL for all years with dbt
validation of the PHMSA tables, after which regenerating the dbt schemas and row counts
changes nothing. The split was checked against PUDL's PHMSA archive of 9 December 2026,
which revised some 2023-2025 filings; the known-case counts in the PRs come from it.

## Repository layout

```
analysis/
  weller_2020_reproduction.sql   the reproduction, in DuckDB SQL
  run_reproduction.py            runs it and writes results/*.csv
  weller_model.py                the paper's age-by-material Bayesian model
  weller_model_activity.sql      PUDL's material and decade margins for the model
  run_weller_model.py            validates the model against the paper, then runs it on PUDL
  transmission_summary.py        national summaries of the new transmission tables
  make_figures.py                draws figures/*.png
  results/                       result tables, including dbt_findings.csv
figures/                         figures used in REPORT.md
pudl-contribution/               patches, new dbt tests and PR descriptions
scripts/
  download_pudl_phmsa.py         downloads the eight PHMSA tables from PUDL's nightly build
  make_trimmed_parquet.py        copies them with operating_state trimmed (the fix)
  run_dbt_phmsa.sh               runs the PHMSA dbt tests on both copies
  summarize_dbt_runs.py          tabulates the dbt logs
  add_phmsagas_tests.py          writes the new tests into PUDL's schema files
  phmsagas_known_failures.json   known failures tolerated by each test (error_if)
```

## Reproducing

Python 3.12, then:

```bash
pip install -r requirements.txt   # includes numpy and scipy for the model
python scripts/download_pudl_phmsa.py              # -> data/parquet (about 16 MB)
python analysis/run_reproduction.py data/parquet   # -> analysis/results
python analysis/run_weller_model.py data/parquet   # -> analysis/results/weller_model_*
python analysis/make_figures.py                    # -> figures
```

The dbt tests need a checkout of the combined contribution branch (the version of
[#5834](https://github.com/catalyst-cooperative/pudl/pull/5834), before the split):

```bash
git clone --depth 1 -b phmsagas-distribution-dbt-tests https://github.com/HaidarAlg/pudl.git
python scripts/make_trimmed_parquet.py
bash scripts/run_dbt_phmsa.sh pudl
python scripts/summarize_dbt_runs.py
```

The transmission summaries need the new tables, which PUDL only builds on the contribution
branches until they are merged. Run the ETL of `phmsagas-transmission-leaks`, which has
all six (`pixi run dg launch --assets "group:raw_phmsagas or group:core_phmsagas"`), and
point `python analysis/transmission_summary.py $PUDL_OUTPUT/parquet` at its output.

The committed results come from the PUDL nightly build of 8 December 2026. The nightly
build is refreshed daily, so a later download can give slightly different numbers.

Inside PUDL itself, the usual route is `pixi run dbt_helper validate` and
`pixi run pytest-unit` (PUDL development needs Linux, WSL or the devcontainer).

## Data and credits

PHMSA gas distribution data via PUDL, which is published under CC-BY-4.0:
Catalyst Cooperative, *PUDL Data Release*, https://doi.org/10.5281/zenodo.3653158. The
emission factors and leak rates are from Weller et al. (2020) and Lamb et al. (2015),
*Environ. Sci. Technol.* 49, 5161-5169.
