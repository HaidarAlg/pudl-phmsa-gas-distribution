"""Copy the PHMSA Parquet files with operating_state trimmed.

This stands in for the transform fix (stripping the 1994-1997 padding) when the
dbt tests are run against published files instead of a fresh ETL build.

Usage: python scripts/make_trimmed_parquet.py [input_dir] [output_dir]
       (defaults: data/parquet and data/parquet_trimmed)
"""

import sys
from pathlib import Path

import duckdb


def main() -> None:
    """Write a trimmed copy of every Parquet file in input_dir."""
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "data/parquet")
    dst = Path(sys.argv[2] if len(sys.argv) > 2 else "data/parquet_trimmed")
    dst.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    for f in sorted(src.glob("*.parquet")):
        path = f.as_posix()
        cols = [r[0] for r in con.sql(f"DESCRIBE SELECT * FROM '{path}'").fetchall()]
        select = ", ".join(
            "TRIM(operating_state) AS operating_state" if c == "operating_state" else f'"{c}"'
            for c in cols
        )
        con.execute(
            f"COPY (SELECT {select} FROM '{path}') TO '{(dst / f.name).as_posix()}' "
            "(FORMAT parquet)"
        )
        print(dst / f.name)


if __name__ == "__main__":
    main()
