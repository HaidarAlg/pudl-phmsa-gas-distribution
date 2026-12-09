"""National summaries of the PHMSA gas transmission and gathering tables.

Usage: python analysis/transmission_summary.py <parquet_dir> [output_dir]

parquet_dir holds the core_phmsagas__yearly_transmission_* tables built by the PUDL
contribution branch (they are not in PUDL's nightly build until the branch is merged).
Writes analysis/results/transmission_*.csv.
"""

import sys
from pathlib import Path

import duckdb

HERE = Path(__file__).parent

QUERIES = {
    # Miles of pipe by type of system, every year.
    "transmission_miles_by_system": """
        SELECT EXTRACT(year FROM report_date)::INTEGER AS report_year,
            pipeline_system_type, ROUND(SUM(miles)) AS miles
        FROM miles_by_install_decade
        WHERE install_decade = 'total_decades'
        GROUP BY ALL ORDER BY ALL
    """,
    # Transmission pipe by decade of installation, latest year.
    "transmission_miles_by_decade": """
        SELECT install_decade, ROUND(SUM(miles)) AS miles,
            ROUND(100 * SUM(miles) / SUM(SUM(miles)) OVER (), 1) AS pct
        FROM miles_by_install_decade
        WHERE pipeline_system_type = 'transmission' AND install_decade <> 'total_decades'
            AND report_date = (SELECT MAX(report_date) FROM miles_by_install_decade)
        GROUP BY install_decade
        ORDER BY CASE install_decade WHEN 'unknown_decade' THEN 0
            WHEN 'pre_1940' THEN 1 ELSE 2 END, install_decade
    """,
    # Transmission pipe by class location, latest year.
    "transmission_miles_by_class_location": """
        SELECT class_location, ROUND(SUM(miles)) AS miles,
            ROUND(100 * SUM(miles) / SUM(SUM(miles)) OVER (), 1) AS pct
        FROM miles_by_class_location
        WHERE pipeline_system_type = 'transmission' AND class_location <> 'total'
            AND report_date = (SELECT MAX(report_date) FROM miles_by_class_location)
        GROUP BY ALL ORDER BY ALL
    """,
    # Transmission leaks repaired by cause, last five years. Each cause is reported by
    # type of area, so the per-area rows are summed and the totals left out.
    "transmission_leaks_by_cause": """
        SELECT leak_cause, SUM(leaks) AS leaks,
            ROUND(100 * SUM(leaks) / SUM(SUM(leaks)) OVER (), 1) AS pct
        FROM leaks
        WHERE incident_type = 'leak' AND pipeline_system_type = 'transmission'
            AND leak_cause <> 'total' AND consequence_area <> 'total'
            AND EXTRACT(year FROM report_date) >= (
                SELECT EXTRACT(year FROM MAX(report_date)) - 4 FROM leaks)
        GROUP BY ALL ORDER BY leaks DESC
    """,
}


def main() -> None:
    """Run each query and write its result."""
    parquet = Path(sys.argv[1]).resolve().as_posix()
    out = Path(sys.argv[2] if len(sys.argv) > 2 else HERE / "results")
    con = duckdb.connect()
    for table in ["miles_by_install_decade", "miles_by_class_location", "leaks"]:
        con.execute(
            f"CREATE VIEW {table} AS SELECT * FROM "
            f"'{parquet}/core_phmsagas__yearly_transmission_{table}.parquet'"
        )
    for name, sql in QUERIES.items():
        df = con.sql(sql).df()
        df.to_csv(out / f"{name}.csv", index=False, lineterminator="\n")
        print(f"== {name}\n{df.head(12).to_string(index=False)}")


if __name__ == "__main__":
    main()
