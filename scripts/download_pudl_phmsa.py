"""Download PUDL's PHMSA gas distribution tables from the nightly build.

Usage: python scripts/download_pudl_phmsa.py [output_dir]   (default: data/parquet)
The nightly build changes every day, so results can differ slightly from the
committed ones, which come from the build of 2026-12-08.
"""

import sys
import urllib.request
from pathlib import Path

BASE = "https://s3.us-west-2.amazonaws.com/pudl.catalyst.coop/nightly"
TABLES = [
    "core_phmsagas__yearly_distribution_operators",
    "core_phmsagas__yearly_distribution_by_install_decade",
    "_core_phmsagas__yearly_distribution_by_material",
    "_core_phmsagas__yearly_distribution_by_material_and_size",
    "_core_phmsagas__yearly_distribution_leaks",
    "_core_phmsagas__yearly_distribution_filings",
    "_core_phmsagas__yearly_distribution_misc",
    "_core_phmsagas__yearly_distribution_excavation_damages",
]


def main() -> None:
    """Download each table's Parquet file."""
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "data/parquet")
    out.mkdir(parents=True, exist_ok=True)
    for table in TABLES:
        target = out / f"{table}.parquet"
        urllib.request.urlretrieve(f"{BASE}/{table}.parquet", target)
        print(f"{target} ({target.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
