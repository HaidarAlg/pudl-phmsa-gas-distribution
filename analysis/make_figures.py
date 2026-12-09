"""Draw the report figures from the reproduction results.

Usage: python analysis/make_figures.py
Reads analysis/results/*.csv (from run_reproduction.py), writes figures/*.png.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).parent
RESULTS = HERE / "results"
FIGURES = HERE.parent / "figures"

BLUE = "#257de0"
ORANGE = "#f47230"
INK = "#1f1f1f"
MUTED = "#6b6b6b"
GRID = "#e6e6e6"


def style(ax) -> None:
    """Recessive axes: no top/right spines, light grid, muted ticks."""
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    for side in ["left", "bottom"]:
        ax.spines[side].set_color("#bdbdbd")
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.set_axisbelow(True)


def national_estimates() -> None:
    """Horizontal bars of the 2017 national estimates, with Weller's interval."""
    df = pd.read_csv(RESULTS / "national_comparison.csv")
    df = df[df["emissions_tg_per_year"].notna()].sort_values("sort", ascending=False)
    labels = {
        1: "This reproduction\n(Weller factors x PUDL 2017 miles)",
        3: "Weller et al. 2020\n(mean, 95% credible interval)",
        4: "Lamb 2015 factors x PUDL 2017 miles",
        5: "EPA inventory 2017, mains\n(as cited by Weller et al.)",
    }
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    y = range(len(df))
    ax.barh(y, df["emissions_tg_per_year"], color=BLUE, height=0.5)
    for i, (_, r) in enumerate(df.iterrows()):
        end = r["emissions_tg_per_year"]
        if pd.notna(r["low_tg"]):
            ax.plot([r["low_tg"], r["high_tg"]], [i, i], color=INK, linewidth=1.5)
            end = r["high_tg"]
        ax.text(end + 0.015, i, f"{r['emissions_tg_per_year']:.3f}", va="center",
                fontsize=9, color=INK)
    ax.set_yticks(list(y), [labels[s] for s in df["sort"]], fontsize=9, color=INK)
    ax.set_xlabel("Tg CH4 per year", fontsize=9, color=MUTED)
    ax.set_xlim(0, 1.4)
    ax.grid(axis="x", color=GRID)
    style(ax)
    ax.set_title("Methane from US gas distribution mains, 2017", loc="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(FIGURES / "national_estimates_2017.png")
    plt.close(fig)


def leaks_series() -> None:
    """Estimated leaks (2017 factors held fixed) and leaks reported repaired."""
    df = pd.read_csv(RESULTS / "national_series.csv")
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    ax.plot(df["report_year"], df["est_leaks_thousands"], color=BLUE, linewidth=2,
            label="Estimated leaks on mains (Weller 2017 factors x that year's miles)")
    ax.plot(df["report_year"], df["reported_main_leaks_repaired_thousands"], color=ORANGE,
            linewidth=2, label="Leaks on mains repaired, reported to PHMSA")
    last = df.iloc[-1]
    ax.text(last["report_year"] + 0.5, last["est_leaks_thousands"],
            f"{last['est_leaks_thousands']:.0f}k", va="center", fontsize=9, color=INK)
    ax.text(last["report_year"] + 0.5, last["reported_main_leaks_repaired_thousands"],
            f"{last['reported_main_leaks_repaired_thousands']:.0f}k", va="center",
            fontsize=9, color=INK)
    ax.set_ylim(0, 800)
    ax.set_xlim(df["report_year"].min(), df["report_year"].max() + 3)
    ax.set_ylabel("Thousands of leaks", fontsize=9, color=MUTED)
    ax.grid(axis="y", color=GRID)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left", labelcolor=INK)
    style(ax)
    ax.set_title("Leaks on distribution mains, 1984-2025", loc="left", fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(FIGURES / "leaks_series.png")
    plt.close(fig)


def model_validation() -> None:
    """Leaks by material: the age-by-material model on the paper's inputs vs Table 2."""
    df = pd.read_csv(RESULTS / "weller_model_validation.csv")
    df = df[df["quantity"] == "leaks_thousands"].reset_index(drop=True)
    labels = {"bare_steel": "Bare steel", "cast_iron": "Cast iron",
              "coated_steel": "Coated steel", "plastic": "Plastic", "total": "Total"}
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    for i, r in df.iterrows():
        for offset, (prefix, color, name) in zip(
            (-0.15, 0.15),
            [("paper", ORANGE, "Weller et al. (2020), Table 2"),
             ("this_model", BLUE, "This implementation, paper's inputs")],
            strict=True,
        ):
            ax.plot([r[f"{prefix}_lo"], r[f"{prefix}_hi"]], [i + offset] * 2, color=color,
                    linewidth=2, label=name if i == 0 else None)
            ax.plot(r[prefix], i + offset, "o", color=color, markersize=6)
    ax.set_yticks(range(len(df)), [labels[m] for m in df["material"]], fontsize=9, color=INK)
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xticks([5, 10, 20, 50, 100, 200, 500, 1000], ["5", "10", "20", "50", "100", "200",
                                                         "500", "1,000"])
    ax.set_xlabel("Leaks on mains, thousands (mean and 95% HPD interval, log scale)",
                  fontsize=9, color=MUTED)
    ax.grid(axis="x", color=GRID)
    ax.legend(frameon=False, fontsize=8.5, loc="upper right", labelcolor=INK)
    style(ax)
    ax.set_title("Reproducing the paper's age-by-material model, 2017", loc="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(FIGURES / "model_validation_2017.png")
    plt.close(fig)


def model_series() -> None:
    """National emissions 2004-2025 from the age-by-material model, with its interval."""
    df = pd.read_csv(RESULTS / "weller_model_series.csv")
    df = df[df["material"] == "total"]
    flat = pd.read_csv(RESULTS / "national_series.csv")
    flat = flat[flat["report_year"] >= 2004]
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    ax.fill_between(df["report_year"], df["emissions_tg_lo"], df["emissions_tg_hi"],
                    color=BLUE, alpha=0.15, linewidth=0, label="95% HPD interval")
    ax.plot(df["report_year"], df["emissions_tg"], color=BLUE, linewidth=2,
            label="Age-by-material model (pipe ages each year)")
    ax.plot(flat["report_year"], flat["emissions_tg_per_year"], color=ORANGE, linewidth=2,
            label="Material-only 2017 factors")
    last = df.iloc[-1]
    ax.text(last["report_year"] + 0.3, last["emissions_tg"], f"{last['emissions_tg']:.2f}",
            va="center", fontsize=9, color=INK)
    ax.set_ylim(0, 1.6)
    ax.set_xlim(df["report_year"].min(), df["report_year"].max() + 2)
    ax.set_ylabel("Tg CH4 per year", fontsize=9, color=MUTED)
    ax.grid(axis="y", color=GRID)
    ax.legend(frameon=False, fontsize=8.5, loc="upper left", labelcolor=INK)
    style(ax)
    ax.set_title("Methane from US distribution mains, 2004-2025", loc="left", fontsize=11,
                 color=INK)
    fig.tight_layout()
    fig.savefig(FIGURES / "model_series.png")
    plt.close(fig)


def transmission_by_decade() -> None:
    """Transmission pipe in service by decade of installation, latest year."""
    path = RESULTS / "transmission_miles_by_decade.csv"
    if not path.exists():  # needs analysis/transmission_summary.py
        return
    df = pd.read_csv(path)
    labels = {"unknown_decade": "Unknown", "pre_1940": "Pre-1940"}
    names = [labels.get(d, d) for d in df["install_decade"]]
    fig, ax = plt.subplots(figsize=(8, 3.6), dpi=150)
    ax.bar(names, df["miles"] / 1000, color=BLUE, width=0.7)
    for i, v in enumerate(df["miles"] / 1000):
        ax.text(i, v + 1, f"{v:.0f}", ha="center", fontsize=8.5, color=INK)
    ax.set_ylabel("Thousand miles", fontsize=9, color=MUTED)
    ax.grid(axis="y", color=GRID)
    style(ax)
    ax.tick_params(axis="x", labelsize=8.5)
    ax.set_title("US gas transmission pipe in 2025, by decade installed", loc="left",
                 fontsize=11, color=INK)
    fig.tight_layout()
    fig.savefig(FIGURES / "transmission_by_decade.png")
    plt.close(fig)


def main() -> None:
    """Draw every figure."""
    FIGURES.mkdir(exist_ok=True)
    national_estimates()
    leaks_series()
    model_validation()
    model_series()
    transmission_by_decade()
    print("wrote", sorted(p.name for p in FIGURES.glob("*.png")))


if __name__ == "__main__":
    main()
