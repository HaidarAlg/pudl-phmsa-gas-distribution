"""Insert the new PHMSA gas distribution dbt tests into PUDL's schema files.

PUDL generates dbt/models/.../schema.yml from RESOURCE_METADATA plus
dbt/schema_inputs/.../schema.human.yml (``dbt_helper update-tables --schema``). That
command needs the full pixi environment, so this script applies the identical text to
both files. Running ``dbt_helper update-tables --schema <table>`` afterwards in the pixi
environment should produce no further diff.

Usage: python add_phmsagas_tests.py <path to pudl repo> <thresholds.json or ->
The thresholds file maps placeholder names (e.g. "material_total_miles") to the number
of known failures to tolerate; "-" leaves every test strict (used to count failures).
"""

import json
import sys
from pathlib import Path

INDENT = " " * 10  # list items under data_tests: in both files

YEAR = "EXTRACT(year FROM report_date)"

TRIMMED_STATE = """
- dbt_utils.expression_is_true:
    arguments:
      expression: operating_state = TRIM(operating_state)
    description: |-
      operating_state must not carry padding. The raw 1994-1997 files pad every state
      code to 40 characters ("TX" followed by 38 spaces), which silently breaks joins and
      group-bys on state.
"""

TESTS: dict[str, str] = {
    "_core_phmsagas__yearly_distribution_by_material": f"""
- subcomponents_sum_to_total:
    arguments:
      group_by_columns: [report_id, operator_id_phmsa, operating_state, commodity]
      categorical_column: material
      value_column: mains_miles
      total_label: total
      tolerance: 1.0
      row_condition: {YEAR} >= 1984
    config:
      error_if: "{{material_total_miles}}"
    description: |-
      Miles of main by material must add up to the reported total. Only checked from 1984,
      because before then the form only broke out cathodically protected steel and the
      remaining materials were reported as part of the total alone.
- subcomponents_sum_to_total:
    arguments:
      group_by_columns: [report_id, operator_id_phmsa, operating_state, commodity]
      categorical_column: material
      value_column: services
      total_label: total
      tolerance: 1.0
      row_condition: {YEAR} >= 1984
    config:
      error_if: "{{material_total_services}}"
    description: |-
      Number of services by material must add up to the reported total (1984 onward).
- expect_no_duplicate_value_records:
    arguments:
      group_by_columns: [operator_id_phmsa, operating_state, report_date]
      value_columns: [mains_miles, services]
      id_column: report_id
      row_condition: material = 'total' AND mains_miles > 0
    config:
      error_if: "{{duplicate_reports}}"
    description: |-
      Two reports from the same operator, state and year with identical total miles of
      main and services are almost certainly the same filing kept twice (e.g. an initial
      and a supplemental report), and double-count the system when the table is summed.
      Known duplicates are concentrated in 1978-1981 and 1997.
- expect_no_single_period_spikes:
    arguments:
      entity_columns: [operator_id_phmsa, operating_state]
      period_expr: {YEAR}
      value_column: mains_miles
      max_ratio: 5
      min_magnitude: 100
      row_condition: material = 'total' AND operator_id_phmsa > 0 AND {YEAR} >= 2004
    config:
      error_if: "{{mileage_spikes}}"
    description: |-
      An operator's total miles of main in a state should not jump or drop by more than 5x
      for a single year and then return. Checked from 2004, when reports became one per
      state.
""" + TRIMMED_STATE,
    "core_phmsagas__yearly_distribution_by_install_decade": """
- expect_grouped_sum_matches_reference:
    arguments:
      join_columns: [report_id, operating_state]
      value_column: mains_miles
      reference_table_name: source('pudl', '_core_phmsagas__yearly_distribution_by_material')
      reference_row_condition: material = 'total'
      atol: 1.0
      rtol: 0.01
      require_reference_match: true
    config:
      error_if: "{decade_vs_material_miles}"
    description: |-
      Miles of main summed over decades of installation (Part B4) must match the total
      miles of main reported by material (Part B1) for the same report.
- expect_grouped_sum_matches_reference:
    arguments:
      join_columns: [report_id, operating_state]
      value_column: services
      reference_table_name: source('pudl', '_core_phmsagas__yearly_distribution_by_material')
      reference_row_condition: material = 'total'
      atol: 1.0
      rtol: 0.01
      require_reference_match: true
    config:
      error_if: "{decade_vs_material_services}"
    description: |-
      Number of services summed over decades of installation (Part B4) must match the
      total number of services reported by material (Part B1) for the same report.
""",
    "_core_phmsagas__yearly_distribution_by_material_and_size": f"""
- expect_grouped_sum_matches_reference:
    arguments:
      join_columns: [report_id, operating_state]
      value_column: mains_miles
      row_condition: material = 'all_materials' AND main_size = 'total' AND {YEAR} >= 1984
      reference_table_name: source('pudl', '_core_phmsagas__yearly_distribution_by_material')
      reference_row_condition: material = 'total'
      atol: 1.0
      rtol: 0.01
    config:
      error_if: "{{size_vs_material_miles}}"
    description: |-
      Total miles of main in the material-and-size breakdown (Part B3) must match the
      total miles of main reported by material (Part B1) for the same report. The two
      disagree often in 1984-2003 (by 70,000 net miles nationally in 1993) and almost
      never after 2006.
""" + TRIMMED_STATE,
    "_core_phmsagas__yearly_distribution_leaks": """
- expect_category_value_not_exceeding:
    arguments:
      group_by_columns: [report_id, operating_state, leak_source]
      category_column: leak_severity
      subset_label: hazardous_leaks
      superset_label: all_leaks
      value_column: mains
    config:
      error_if: "{hazardous_gt_all_mains}"
    description: |-
      Hazardous leaks on mains are a subset of all leaks on mains, so for any report and
      leak cause they cannot exceed them. Known violations are confined to 2011-2014.
- expect_category_value_not_exceeding:
    arguments:
      group_by_columns: [report_id, operating_state, leak_source]
      category_column: leak_severity
      subset_label: hazardous_leaks
      superset_label: all_leaks
      value_column: services
    config:
      error_if: "{hazardous_gt_all_services}"
    description: |-
      Hazardous leaks on services cannot exceed all leaks on services for the same
      report and leak cause.
""" + TRIMMED_STATE,
    "_core_phmsagas__yearly_distribution_misc": """
- dbt_utils.expression_is_true:
    arguments:
      expression: unaccounted_for_gas_fraction BETWEEN -1 AND 1
    config:
      error_if: "{ufg_fraction_range}"
    description: |-
      Unaccounted-for gas is a fraction of gas received, so values above 1 (more than
      100% lost) or below -1 are not physically meaningful; most look like a percentage
      entered as a fraction or another unit error.
- dbt_utils.expression_is_true:
    arguments:
      expression: services_efv_installed <= services_efv_in_system
    config:
      error_if: "{efv_installed_gt_in_system}"
    description: |-
      Excess flow valves installed during the year are also in the system at the end
      of the year, so the first cannot exceed the second.
""" + TRIMMED_STATE,
    "_core_phmsagas__yearly_distribution_excavation_damages": TRIMMED_STATE,
}


def render(block: str, thresholds: dict[str, int] | None) -> str:
    """Fill in error_if thresholds, or drop the config blocks to count failures."""
    lines = []
    skip_config = False
    for line in block.strip("\n").splitlines():
        stripped = line.strip()
        if not stripped:  # blocks are concatenated; keep the list contiguous
            continue
        if stripped == "config:":
            skip_config = thresholds is None
            if skip_config:
                continue
        elif skip_config and stripped.startswith("error_if:"):
            continue
        else:
            skip_config = False
        if thresholds is not None and "{" in line and "error_if" in line:
            key = line.split("{")[1].split("}")[0]
            n = thresholds[key]
            if n == 0:  # strict: drop the error_if line and the now-empty config
                lines.pop()
                continue
            line = line.replace("{" + key + "}", f">{n}")
        key_part, _, value = line.partition(": ")
        if value.startswith("[") and value.endswith("]"):
            # Expand flow lists to block lists, as the generated schema.yml files use.
            pad = " " * (len(key_part) - len(key_part.lstrip()) + 2)
            lines.append(INDENT + key_part + ":")
            lines.extend(
                INDENT + pad + "- " + item.strip() for item in value[1:-1].split(",")
            )
            continue
        lines.append(INDENT + line)
    return "\n".join(lines) + "\n"


def insert(path: Path, block: str) -> None:
    """Append the tests to the end of the table-level data_tests list."""
    text = path.read_text(encoding="utf-8")
    marker = "\n        columns:\n"
    if marker in text:
        head, tail = text.split(marker, 1)
        text = head.rstrip("\n") + "\n" + block.rstrip("\n") + marker + tail
    else:
        text = text.rstrip("\n") + "\n" + block
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    """Insert the tests into the human and generated schema files."""
    repo = Path(sys.argv[1])
    thresholds = None if sys.argv[2] == "-" else json.loads(Path(sys.argv[2]).read_text())
    for table, block in TESTS.items():
        rendered = render(block, thresholds)
        for path in [
            repo / f"dbt/schema_inputs/pudl/phmsagas/{table}/schema.human.yml",
            repo / f"dbt/models/pudl/phmsagas/{table}/schema.yml",
        ]:
            insert(path, rendered)
            print(f"updated {path.relative_to(repo)}")


if __name__ == "__main__":
    main()
