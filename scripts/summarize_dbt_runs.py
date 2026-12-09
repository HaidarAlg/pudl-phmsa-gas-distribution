"""Summarize the dbt runs of the new PHMSA tests into one table.

Usage: python scripts/summarize_dbt_runs.py
Reads the dbt logs written by scripts/run_dbt_phmsa.sh (out/dbt_run_parquet.log on the
nightly files, out/dbt_run_parquet_trimmed.log on the same files with operating_state
trimmed, i.e. after the transform fix) and, if present, out/dbt_run_pudl_branch.log: the
same tests on the tables built by the contribution branch's ETL, which also drops
duplicate reports. Writes analysis/results/dbt_findings.csv.
"""

import json
import re
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

MATERIAL = "_core_phmsagas__yearly_distribution_by_material"
SIZE = "_core_phmsagas__yearly_distribution_by_material_and_size"
DECADE = "core_phmsagas__yearly_distribution_by_install_decade"
LEAKS = "_core_phmsagas__yearly_distribution_leaks"
MISC = "_core_phmsagas__yearly_distribution_misc"
DAMAGES = "_core_phmsagas__yearly_distribution_excavation_damages"
PADDING = "operating_state has no padding"

# (part of the dbt test name, table, rule, years with violations). Each part must match
# exactly one test in the logs.
FINDINGS = [
    ("subcomponents_sum_to_total_pudl__core_phmsagas__yearly_distribution_by_material_"
     "material__report_id__operator_id_phmsa__operating_state__commodity__EXTRACT_year_"
     "FROM_report_date_1984__1_0__total__mains_miles",
     MATERIAL, "Materials add up to the reported total (miles of main)", "1993-2008"),
    ("subcomponents_sum_to_total_pudl__core_phmsagas__yearly_distribution_by_material_"
     "material__report_id__operator_id_phmsa__operating_state__commodity__EXTRACT_year_"
     "FROM_report_date_1984__1_0__total__services",
     MATERIAL, "Materials add up to the reported total (services)", "1998-2009"),
    ("expect_no_duplicate_value_records_pudl__core_phmsagas__yearly_distribution_by_material",
     MATERIAL, "No report kept twice under two report_ids", "mostly 1978-1981 and 1997"),
    ("expect_no_single_period_spikes_pudl__core_phmsagas__yearly_distribution_by_material",
     MATERIAL, "No one-year spike in an operator's miles of main", "2007, 2012"),
    ("expect_grouped_sum_matches_reference_pudl_core_phmsagas__yearly_distribution_by_"
     "install_decade_1_0__report_id__operating_state__material_total___source_pudl__core_"
     "phmsagas__yearly_distribution_by_material___True__0_01__mains_miles",
     DECADE, "Miles of main by decade match the total by material (Part B4 vs B1)",
     "2004-2012"),
    ("expect_grouped_sum_matches_reference_pudl_core_phmsagas__yearly_distribution_by_"
     "install_decade_1_0__report_id__operating_state__material_total___source_pudl__core_"
     "phmsagas__yearly_distribution_by_material___True__0_01__services",
     DECADE, "Services by decade match the total by material (Part B4 vs B1)",
     "2004-2012, 2022-2025"),
    ("expect_grouped_sum_matches_reference_pudl__core_phmsagas__yearly_distribution_by_"
     "material_and_size",
     SIZE, "Miles of main by material and size match the total by material (Part B3 vs B1)",
     "1984-2006"),
    ("hazardous_leaks__all_leaks__mains",
     LEAKS, "Hazardous leaks do not exceed all leaks (mains)", "2011-2014"),
    ("hazardous_leaks__all_leaks__services",
     LEAKS, "Hazardous leaks do not exceed all leaks (services)", "2011-2014"),
    ("misc_unaccounted_for_gas_fraction_BETWEEN_1_AND_1",
     MISC, "Unaccounted-for gas fraction between -1 and 1", "1970-2012"),
    ("misc_services_efv_installed_services_efv_in_system",
     MISC, "Excess flow valves installed do not exceed those in the system", "2010-2014"),
    ("by_material_operating_state_TRIM", MATERIAL, PADDING, "1994-1997"),
    ("by_material_and_size_operating_state_TRIM", SIZE, PADDING, "1994-1997"),
    ("leaks_operating_state_TRIM", LEAKS, PADDING, "1994-1997"),
    ("misc_operating_state_TRIM", MISC, PADDING, "1994-1997"),
    ("excavation_damages_operating_state_TRIM", DAMAGES, PADDING, "none"),
]

LINE = re.compile(r"\b(PASS|WARN|FAIL|ERROR)(?: (\d+))? (\S+)")


def parse_log(path: Path) -> dict[str, tuple[str, int]]:
    """Map each test name in a dbt log to (status, number of failing rows)."""
    results = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if " of " not in line or "START" in line:
            continue
        m = LINE.search(line)
        if m:
            results[m.group(3)] = (m.group(1), int(m.group(2) or 0))
    return results


def lookup(results: dict[str, tuple[str, int]], needle: str) -> tuple[str, int]:
    """Find the one test whose name contains needle."""
    hits = [v for k, v in results.items() if needle in k]
    if len(hits) != 1:
        raise ValueError(f"{needle!r} matches {len(hits)} tests, expected 1")
    return hits[0]


def main() -> None:
    """Write one row per new test with its failing groups before and after the fix."""
    nightly = parse_log(ROOT / "out" / "dbt_run_parquet.log")
    fixed = parse_log(ROOT / "out" / "dbt_run_parquet_trimmed.log")
    branch_log = ROOT / "out" / "dbt_run_pudl_branch.log"
    branch = parse_log(branch_log) if branch_log.exists() else None
    thresholds = json.loads((ROOT / "scripts" / "phmsagas_known_failures.json").read_text())
    rows = []
    for needle, table, rule, years in FINDINGS:
        status_now, n_now = lookup(nightly, needle)
        status_fixed, n_fixed = lookup(fixed, needle)
        rows.append({
            "rule": rule,
            "table": table,
            "failing_groups_nightly": n_now,
            "failing_groups_after_fix": n_fixed,
            "failing_groups_branch_etl": lookup(branch, needle)[1] if branch else None,
            "result_nightly": status_now,
            "result_after_fix": status_fixed,
            "years": years,
        })
    # Every tolerated count must equal an error_if threshold written into the schemas.
    tolerated = sorted(r["failing_groups_after_fix"] for r in rows if r["failing_groups_after_fix"])
    if tolerated != sorted(v for v in thresholds.values() if v):
        raise ValueError("failing groups after the fix differ from the error_if thresholds")
    out = ROOT / "analysis" / "results" / "dbt_findings.csv"
    pd.DataFrame(rows).to_csv(out, index=False, lineterminator="\n")
    print(f"wrote {out} ({len(rows)} tests)")


if __name__ == "__main__":
    main()
