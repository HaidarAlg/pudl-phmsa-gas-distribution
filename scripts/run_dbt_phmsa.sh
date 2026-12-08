#!/usr/bin/env bash
# Run the PHMSA gas distribution dbt tests (old and new) against published Parquet files.
#
# Needs a PUDL checkout with the contribution branch, e.g.
#   git clone https://github.com/HaidarAlg/pudl.git -b phmsagas-distribution-dbt-tests
# and dbt-duckdb installed (inside PUDL use `pixi run dbt_helper validate` instead).
#
# Usage: scripts/run_dbt_phmsa.sh <path to pudl checkout>
# Writes out/dbt_run_parquet.log (nightly files) and out/dbt_run_parquet_trimmed.log
# (operating_state trimmed, as after the transform fix). Then run
# scripts/summarize_dbt_runs.py to tabulate them.
set -euo pipefail

PUDL_REPO="$(cd "$1" && pwd)"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/out"

export PUDL_OUTPUT="$ROOT/out"
export DBT_PROFILES_DIR="$PUDL_REPO/dbt"

SELECT="tag:unit"
for table in \
    core_phmsagas__yearly_distribution_operators \
    core_phmsagas__yearly_distribution_by_install_decade \
    _core_phmsagas__yearly_distribution_by_material \
    _core_phmsagas__yearly_distribution_by_material_and_size \
    _core_phmsagas__yearly_distribution_leaks \
    _core_phmsagas__yearly_distribution_filings \
    _core_phmsagas__yearly_distribution_misc \
    _core_phmsagas__yearly_distribution_excavation_damages; do
    SELECT="$SELECT source:pudl.$table"
done

cd "$PUDL_REPO/dbt"
dbt deps
dbt seed --target etl-fast
for data in parquet parquet_trimmed; do
    # dbt exits non-zero when a test fails, which is expected on the untrimmed files.
    PARQUET_BASE_PATH="$ROOT/data/$data" \
        dbt test --target etl-fast --select $SELECT --no-use-colors \
        | sed -E 's/^[0-9:]+ +//' > "$ROOT/out/dbt_run_$data.log" || true
    grep -E "^Done" "$ROOT/out/dbt_run_$data.log"
done
