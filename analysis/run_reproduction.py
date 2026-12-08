"""Run the Weller et al. (2020) reproduction SQL and export its result tables.

Usage: python run_reproduction.py <parquet_dir> [output_dir]

parquet_dir holds PUDL's PHMSA Parquet files (e.g. $PUDL_OUTPUT/parquet, or the
nightly files downloaded from https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/nightly/).
Each result table is written to <output_dir>/<table>.csv (default: ./results).
"""

import sys
from pathlib import Path

import duckdb
import pandas as pd

RESULT_TABLES = [
    "check_table1_material",
    "check_table1_decade",
    "weller_2017_by_material",
    "lamb_2017_by_material",
    "national_comparison",
    "national_series",
    "states_2017",
    "duplicate_impact",
]


def main() -> None:
    """Run the SQL script, then print and export the result tables."""
    parquet_dir = Path(sys.argv[1]).resolve().as_posix()
    out_dir = Path(sys.argv[2] if len(sys.argv) > 2 else Path(__file__).parent / "results")
    out_dir.mkdir(parents=True, exist_ok=True)

    con = duckdb.connect()
    con.execute("SET VARIABLE parquet_dir = ?", [parquet_dir])
    sql = (Path(__file__).parent / "weller_2020_reproduction.sql").read_text()
    con.execute(sql)

    pd.set_option("display.width", 200)
    pd.set_option("display.max_rows", 100)
    for table in RESULT_TABLES:
        df = con.sql(f"SELECT * FROM {table}").df()
        df.to_csv(out_dir / f"{table}.csv", index=False)
        print(f"\n== {table} ({len(df)} rows)")
        print(df.to_string(index=False))


if __name__ == "__main__":
    main()
