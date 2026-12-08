"""Run the age-by-material model of Weller et al. (2020): validate it, then apply it to PUDL.

Usage: python analysis/run_weller_model.py <parquet_dir> [output_dir]

1. With the paper's own 2017 inputs: calibrate the (alpha, beta) correlations, then compare
   the results with the paper's Table 2, its headline estimate, its uncertainty analysis
   (SI Table S5) and its sampled pipe table (SI Tables S3 and S4).
2. With PUDL's 2017 margins: the national estimate by material.
3. With PUDL's margins for every year from 2004: a national series in which pipe ages.
   The series orders unknown-age pipe by share of each material's miles, because the
   paper's ordering in miles has no solution from 2018 (see weller_model.TablePolytope).

Writes results/weller_model_*.csv. Takes a few minutes.
"""

import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import weller_model as wm

HERE = Path(__file__).parent
N_TABLES = 500
N_DRAWS = 100_000

# SI Table S4: standard deviation of the paper's sampled table, by cell.
PAPER_TABLE_S4 = pd.DataFrame(
    {
        "unknown_decade": [686, 722, 864, 1501],
        "pre_1940": [4942, 540, 4903, 0],
        "1940s": [4682, 174, 4695, 0],
        "1950s": [4650, 323, 4752, 0],
        "1960s": [4761, 0, 27901, 26765],
        "1970s": [284, 0, 11407, 11418],
        "1980s": [0, 0, 11440, 11440],
        "1990s": [0, 0, 14851, 14851],
        "2000s": [0, 0, 13193, 13193],
        "2010s": [0, 0, 5552, 5552],
    },
    index=wm.MATERIALS,
)
# SI Table S5: emissions (Tg/yr) with one input fixed at its mean.
PAPER_TABLE_S5 = {
    None: (0.692, 0.250, 1.233),
    "table": (0.690, 0.250, 1.229),
    "activity_factors": (0.658, 0.278, 1.117),
    "emission_factors": (0.692, 0.326, 1.116),
}


def pudl_margins(parquet_dir: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Material and decade margins by year from PUDL, via the reproduction's SQL."""
    con = duckdb.connect()
    con.execute("SET VARIABLE parquet_dir = ?", [Path(parquet_dir).resolve().as_posix()])
    con.execute((HERE / "weller_2020_reproduction.sql").read_text())
    con.execute((HERE / "weller_model_activity.sql").read_text())
    return (
        con.sql("SELECT * FROM activity_by_material").df(),
        con.sql("SELECT * FROM activity_by_decade").df(),
        con.sql("SELECT * FROM activity_margin_check").df(),
    )


def table_check(poly: wm.TablePolytope, tables: np.ndarray) -> pd.DataFrame:
    """Mean and standard deviation of each sampled cell against SI Tables S3 and S4."""
    frames = np.stack([poly.to_frame(x).to_numpy() for x in tables])
    mean = pd.DataFrame(frames.mean(0), index=wm.MATERIALS, columns=poly.decades)
    sd = pd.DataFrame(frames.std(0, ddof=1), index=wm.MATERIALS, columns=poly.decades)
    rows = []
    for m in wm.MATERIALS:
        for d in poly.decades:
            if wm.is_zero_cell(m, d):
                continue
            rows.append({
                "material": m,
                "install_decade": d,
                "mean_miles": round(mean.loc[m, d]),
                "paper_mean_miles": int(wm.PAPER_TABLE_S3.loc[m, d]),
                "sd_miles": round(sd.loc[m, d]),
                "paper_sd_miles": int(PAPER_TABLE_S4.loc[m, d]),
            })
    return pd.DataFrame(rows)


def validation(summary: pd.DataFrame) -> pd.DataFrame:
    """This implementation on the paper's inputs, next to the paper's published values."""
    s = summary.set_index("material")
    rows = []
    for m in [*wm.MATERIALS, "total"]:
        for quantity, col in [("leaks_thousands", "leaks"), ("leaks_per_mile", "per_mile")]:
            paper = wm.TABLE_2[m][col]
            rows.append({
                "material": m,
                "quantity": quantity,
                "this_model": round(s.loc[m, quantity], 3),
                "this_model_lo": round(s.loc[m, f"{quantity}_lo"], 3),
                "this_model_hi": round(s.loc[m, f"{quantity}_hi"], 3),
                "paper": paper[0],
                "paper_lo": paper[1],
                "paper_hi": paper[2],
            })
    rows.append({
        "material": "total",
        "quantity": "emissions_tg",
        "this_model": round(s.loc["total", "emissions_tg"], 3),
        "this_model_lo": round(s.loc["total", "emissions_tg_lo"], 3),
        "this_model_hi": round(s.loc["total", "emissions_tg_hi"], 3),
        "paper": wm.PAPER_EMISSIONS[0],
        "paper_lo": wm.PAPER_EMISSIONS[1],
        "paper_hi": wm.PAPER_EMISSIONS[2],
    })
    return pd.DataFrame(rows)


def margins_for(year: int, mat: pd.DataFrame, dec: pd.DataFrame) -> tuple[dict, dict]:
    """PUDL's two margins for one year, as dictionaries."""
    m = mat[mat.report_year == year].set_index("weller_class")["miles"].to_dict()
    d = dec[dec.report_year == year].set_index("install_decade")["miles"].to_dict()
    return m, d


def main() -> None:
    """Run every step and write the result tables."""
    parquet_dir = sys.argv[1]
    out = Path(sys.argv[2] if len(sys.argv) > 2 else HERE / "results")
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20200610)  # the paper's publication date

    # 1. The paper's own 2017 inputs.
    paper_poly = wm.TablePolytope.build(wm.PAPER_MATERIAL_TOTALS, wm.PAPER_DECADE_TOTALS)
    paper_tables = wm.sample_pipe_tables(paper_poly, N_TABLES, rng)
    table_check(paper_poly, paper_tables).to_csv(out / "weller_model_table_check.csv",
                                                 index=False)
    rho = wm.calibrate(paper_tables, paper_poly)
    (out / "weller_model_rho.json").write_text(json.dumps(rho, indent=1))
    print("calibrated alpha-beta correlations:", rho)

    paper_run = wm.summarize(wm.simulate(paper_tables, paper_poly, 2017, rho, n=N_DRAWS))
    validation(paper_run).to_csv(out / "weller_model_validation.csv", index=False)

    rows = []
    for fix, (p_mean, p_lo, p_hi) in PAPER_TABLE_S5.items():
        s = wm.summarize(
            wm.simulate(paper_tables, paper_poly, 2017, rho, n=N_DRAWS, fix=fix)
        ).set_index("material").loc["total"]
        rows.append({
            "fixed_input": fix or "none",
            "emissions_tg": round(s.emissions_tg, 3),
            "emissions_tg_lo": round(s.emissions_tg_lo, 3),
            "emissions_tg_hi": round(s.emissions_tg_hi, 3),
            "paper": p_mean,
            "paper_lo": p_lo,
            "paper_hi": p_hi,
        })
    pd.DataFrame(rows).to_csv(out / "weller_model_uncertainty.csv", index=False)

    # The reading of SI S3 that the paper's intervals rule out, for comparison.
    alt = wm.summarize(wm.simulate(paper_tables, paper_poly, 2017, rho, n=N_DRAWS,
                                   sigma_u=np.sqrt(0.24))).set_index("material").loc["total"]
    alt_row = pd.DataFrame([{
        "variant": "random intercept variance 0.24 (sd 0.49)",
        "leaks_thousands": round(alt.leaks_thousands, 1),
        "leaks_thousands_lo": round(alt.leaks_thousands_lo, 1),
        "leaks_thousands_hi": round(alt.leaks_thousands_hi, 1),
        "emissions_tg": round(alt.emissions_tg, 3),
        "emissions_tg_lo": round(alt.emissions_tg_lo, 3),
        "emissions_tg_hi": round(alt.emissions_tg_hi, 3),
    }])

    # 2. and 3. PUDL's margins, 2017 and every year with decade data.
    mat, dec, check = pudl_margins(parquet_dir)
    check.to_csv(out / "weller_model_margin_check.csv", index=False)
    m, d = margins_for(2017, mat, dec)
    poly = wm.TablePolytope.build(m, d, unknown_order="miles")
    tables = wm.sample_pipe_tables(poly, N_TABLES, rng)
    summary = wm.summarize(wm.simulate(tables, poly, 2017, rho, n=N_DRAWS))
    summary.round(4).to_csv(out / "weller_model_2017_pudl.csv", index=False)
    pudl_2017 = summary.set_index("material").loc["total"]

    series = []
    for year in sorted(dec.report_year.unique()):
        m, d = margins_for(year, mat, dec)
        poly = wm.TablePolytope.build(m, d, unknown_order="share")
        tables = wm.sample_pipe_tables(poly, N_TABLES, rng)
        summary = wm.summarize(wm.simulate(tables, poly, year, rho, n=N_DRAWS, seed=year))
        summary.insert(0, "report_year", year)
        series.append(summary)
        if year == 2017:
            share_2017 = summary.set_index("material").loc["total"]
        print(year, "done")
    pd.concat(series).round(4).to_csv(out / "weller_model_series.csv", index=False)

    def row(variant: str, s: pd.Series) -> pd.DataFrame:
        return pd.DataFrame([{
            "variant": variant,
            "leaks_thousands": round(s.leaks_thousands, 1),
            "leaks_thousands_lo": round(s.leaks_thousands_lo, 1),
            "leaks_thousands_hi": round(s.leaks_thousands_hi, 1),
            "emissions_tg": round(s.emissions_tg, 3),
            "emissions_tg_lo": round(s.emissions_tg_lo, 3),
            "emissions_tg_hi": round(s.emissions_tg_hi, 3),
        }])

    paper_total = paper_run.set_index("material").loc["total"]
    sensitivity = pd.concat([
        row("Paper's 2017 margins (validation)", paper_total),
        row("PUDL 2017 margins, unknown pipe ordered in miles (paper)", pudl_2017),
        row("PUDL 2017 margins, unknown pipe ordered by share (series)", share_2017),
        alt_row.assign(variant="Paper's 2017 margins, random intercept variance 0.24"),
    ])
    sensitivity.to_csv(out / "weller_model_sensitivity.csv", index=False)
    print("wrote", sorted(p.name for p in out.glob("weller_model_*")))


if __name__ == "__main__":
    main()
