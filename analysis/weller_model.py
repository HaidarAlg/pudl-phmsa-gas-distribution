"""The age-by-material model of Weller, Hamburg & von Fischer (2020), on PUDL data.

Weller et al. estimate leaks on US distribution mains with a Bayesian Poisson regression of
leak indications per mile on pipe age and material (their Supporting Information, S3):

    log(leaks per mile) = u + alpha_j + beta_j * age,      u ~ Normal(0, sigma_u^2)

fitted with rstanarm to mobile surveys of four cities. Because PHMSA reports miles by
material and by decade of installation, but not both together, they sample the joint
age-by-material table uniformly from the tables consistent with both margins and a few
constraints (main text section 4; SI S4), then propagate the posterior of the model, the
table and the emission factors to a distribution of national emissions (SI S5-S7).

This module implements that procedure:

* sample_pipe_tables: uniform (hit-and-run) sampling of the joint table under the paper's
  constraints, as the R package limSolve's xsample does.
* simulate: Monte Carlo over pipe tables, regression parameters, the random intercept,
  Poisson leak counts and emission factors.

What is approximated, because only summaries are published:

* The posterior of (alpha_j, beta_j) is taken as bivariate normal with the means and 95%
  intervals of SI Table S2. Their correlation is not published; it is calibrated so that the
  model reproduces the per-material 95% intervals of the paper's Table 2 (see calibrate).
* The random intercept. SI S3 reports its variance as 0.24, and SI S5 draws one random
  intercept per posterior draw. The paper's published intervals (Table 2, the 0.25-1.23
  Tg/yr interval) are only reproduced with 0.24 as the standard deviation and one intercept
  shared by the four materials; with 0.24 as the variance every interval is 1.5-2.3 times
  too wide and the means are 7% too high. So SIGMA_U = 0.24 is used as a standard
  deviation, an inference documented in REPORT.md.
* Intervals are highest posterior density (HPD) intervals, as in the paper.
* Each material's emission factor is lognormal with the mean and 95% interval of the paper's
  Table 3. The four are perfectly correlated, since one posterior draw of the bias-correction
  model drives every material's mean emission rate (SI S6).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.linalg import null_space
from scipy.optimize import linprog

MATERIALS = ["bare_steel", "cast_iron", "coated_steel", "plastic"]

# SI Table S2: posterior mean and 95% interval of the intercept and the age slope.
TABLE_S2 = {
    "bare_steel": {"alpha": (-2.05, -2.75, -1.35), "beta": (0.024, 0.018, 0.029)},
    "cast_iron": {"alpha": (-0.68, -1.27, -0.07), "beta": (0.009, 0.006, 0.013)},
    "coated_steel": {"alpha": (-1.03, -1.65, -0.46), "beta": (0.009, 0.003, 0.015)},
    "plastic": {"alpha": (-1.19, -1.70, -0.62), "beta": (0.011, 0.005, 0.017)},
}
# SI S3: spread of the city-by-material random intercept. Reported as a variance, but the
# paper's intervals are reproduced only when it is used as a standard deviation (see above).
SIGMA_U = 0.24

# Correlation of each material's (alpha, beta) posterior, from calibrate() on the paper's
# own 2017 inputs (run_weller_model.py recomputes and saves it).
RHO = {"bare_steel": -0.36, "cast_iron": -0.57, "coated_steel": -0.42, "plastic": -0.30}

# Main text Table 3: emission factors, g CH4/min per leak, mean and 95% interval.
TABLE_3_EF = {
    "bare_steel": (2.24, 1.22, 3.40),
    "cast_iron": (1.72, 0.94, 2.64),
    "coated_steel": (2.00, 1.10, 3.05),
    "plastic": (2.03, 1.10, 3.12),
}

# Main text Table 2: leaks (thousands) and leaks per mile by material, mean and 95% interval.
TABLE_2 = {
    "bare_steel": {"leaks": (23.7, 7.9, 43.0), "per_mile": (0.51, 0.17, 0.93)},
    "cast_iron": {"leaks": (25.2, 9.9, 43.5), "per_mile": (1.00, 0.40, 1.74)},
    "coated_steel": {"leaks": (296.0, 111.0, 513.5), "per_mile": (0.61, 0.23, 1.06)},
    "plastic": {"leaks": (314.1, 122.8, 547.0), "per_mile": (0.43, 0.17, 0.74)},
    "total": {"leaks": (659.1, 310.0, 1061.1), "per_mile": (0.51, 0.24, 0.82)},
}
PAPER_EMISSIONS = (0.69, 0.25, 1.23)  # Tg/yr, mean and 95% interval (main text, SI Table S5)

# SI Table S3: the paper's marginal totals for 2017 (sums of its sampled table).
PAPER_MATERIAL_TOTALS = {
    "bare_steel": 46584, "cast_iron": 25056, "coated_steel": 486305, "plastic": 738068,
}
PAPER_DECADE_TOTALS = {
    "unknown_decade": 84975, "pre_1940": 53743, "1940s": 22031, "1950s": 99281,
    "1960s": 187096, "1970s": 130499, "1980s": 155996, "1990s": 234908, "2000s": 205694,
    "2010s": 121790,
}
# SI Table S3: mean of the paper's sampled 2017 table (for validating the sampler).
PAPER_TABLE_S3 = pd.DataFrame(
    {
        "unknown_decade": [22216, 23159, 20951, 18649],
        "pre_1940": [6312, 1304, 46127, 0],
        "1940s": [6190, 280, 15561, 0],
        "1950s": [6058, 313, 92910, 0],
        "1960s": [5316, 0, 121166, 60614],
        "1970s": [492, 0, 55023, 74984],
        "1980s": [0, 0, 50161, 105835],
        "1990s": [0, 0, 49671, 185237],
        "2000s": [0, 0, 27552, 178142],
        "2010s": [0, 0, 7183, 114607],
    },
    index=MATERIALS,
)

# Main text section 4: assumed age of pipe of unknown install decade, and of pre-1940 pipe,
# in 2017.
UNKNOWN_AGE_2017 = {"bare_steel": 45, "cast_iron": 65, "coated_steel": 35, "plastic": 5}
PRE_1940_AGE_2017 = 80
MINUTES_PER_YEAR = 525_600


def decade_start(decade: str) -> int | None:
    """First install year of a decade column such as '1960s'; None for the others."""
    return int(decade[:4]) if decade[:4].isdigit() else None


def ordered_decades(decades) -> list[str]:
    """Unknown first, then pre-1940, then decades in time order."""
    dated = sorted((d for d in decades if decade_start(d) is not None), key=decade_start)
    return [d for d in ["unknown_decade", "pre_1940"] if d in decades] + dated


def is_zero_cell(material: str, decade: str) -> bool:
    """Cells the paper fixes at zero: no bare steel after 1979, no cast iron after 1959,
    no plastic before 1960."""
    start = decade_start(decade)
    if material == "bare_steel":
        return start is not None and start >= 1980
    if material == "cast_iron":
        return start is not None and start >= 1960
    if material == "plastic":
        return decade == "pre_1940" or (start is not None and start < 1960)
    return False


def pipe_age(material: str, decade: str, year: int) -> float:
    """Age assigned to a cell, following the paper's 2017 conventions.

    In 2017 the paper gives each decade the midpoint of its age bin, counted from 2020
    (2010s -> 5, 1960s -> 55), pre-1940 pipe 80 years and unknown pipe a fixed age by
    material. Other years shift every age by the years elapsed since 2017, with a floor of
    half a year for a decade that has only just begun (the 2020s in 2020-2022).
    """
    shift = year - 2017
    if decade == "unknown_decade":
        return UNKNOWN_AGE_2017[material] + shift
    if decade == "pre_1940":
        return PRE_1940_AGE_2017 + shift
    return max(0.5, (year + 3) - (decade_start(decade) + 5))


@dataclass
class TablePolytope:
    """The set of joint tables consistent with the margins and the paper's constraints."""

    decades: list[str]
    cells: list[tuple[str, str]]  # free (material, decade) cells, in variable order
    a_eq: np.ndarray
    b_eq: np.ndarray
    g: np.ndarray  # inequalities g @ x <= h
    h: np.ndarray
    scale: float

    @classmethod
    def build(
        cls, material_totals: dict, decade_totals: dict, unknown_order: str = "miles"
    ) -> TablePolytope:
        """Set up the margins, the zero cells and the paper's ordering constraints.

        unknown_order sets how pipe of unknown install decade is split between materials:
        "miles" (the paper's constraint, validated against SI Table S4) orders the miles
        plastic <= coated steel <= bare steel <= cast iron; "share" orders each material's
        unknown share of its own miles the same way. "miles" caps unknown pipe at four times
        the cast iron total, which PUDL's data exceeds from 2018, so the series uses "share".
        """
        # A decade with no miles (the 2020s column in 2010-2019 reports) has no free cells.
        decade_totals = {d: v for d, v in decade_totals.items() if v > 0}
        decades = ordered_decades(decade_totals)
        m_tot = np.array([material_totals[m] for m in MATERIALS], dtype=float)
        d_tot = np.array([decade_totals[d] for d in decades], dtype=float)
        # The two margins come from different parts of the form and can differ by a few
        # miles; rescale the decade margin to the material total so a table exists.
        d_tot *= m_tot.sum() / d_tot.sum()
        scale = m_tot.sum()
        m_tot, d_tot = m_tot / scale, d_tot / scale

        cells = [(m, d) for m in MATERIALS for d in decades if not is_zero_cell(m, d)]
        idx = {c: i for i, c in enumerate(cells)}
        n = len(cells)

        rows, rhs = [], []
        for m, total in zip(MATERIALS, m_tot, strict=True):
            r = np.zeros(n)
            for d in decades:
                if (m, d) in idx:
                    r[idx[(m, d)]] = 1
            rows.append(r)
            rhs.append(total)
        for d, total in zip(decades, d_tot, strict=True):
            r = np.zeros(n)
            for m in MATERIALS:
                if (m, d) in idx:
                    r[idx[(m, d)]] = 1
            rows.append(r)
            rhs.append(total)
        a_eq, b_eq = np.array(rows), np.array(rhs)

        ineq = [-np.eye(n)]  # every cell is non-negative
        total_of = dict(zip(decades, d_tot, strict=True))
        dated = [d for d in decades if decade_start(d) is not None]

        def share_le(m: str, d1: str, d2: str) -> np.ndarray:
            """Row for share(m, d1) <= share(m, d2), i.e. x1 * T2 - x2 * T1 <= 0."""
            r = np.zeros(n)
            r[idx[(m, d1)]] = total_of[d2]
            r[idx[(m, d2)]] = -total_of[d1]
            return r

        # Plastic's share of each decade's miles rises over time (1960s on).
        pl = [d for d in dated if ("plastic", d) in idx]
        ineq += [share_le("plastic", a, b)[None] for a, b in zip(pl, pl[1:], strict=False)]
        # Cast iron's share falls over time (pre-1940, 1940s, 1950s).
        ci = [d for d in ["pre_1940", *dated] if ("cast_iron", d) in idx]
        ineq += [share_le("cast_iron", b, a)[None] for a, b in zip(ci, ci[1:], strict=False)]
        # Unknown-age pipe ordered plastic <= coated steel <= bare steel <= cast iron,
        # in miles or as a share of each material's miles.
        order = ["plastic", "coated_steel", "bare_steel", "cast_iron"]
        weight = dict(zip(MATERIALS, m_tot, strict=True))
        for lo, hi in zip(order, order[1:], strict=False):
            r = np.zeros(n)
            if unknown_order == "miles":
                r[idx[(lo, "unknown_decade")]] = 1
                r[idx[(hi, "unknown_decade")]] = -1
            else:  # x_lo / M_lo <= x_hi / M_hi
                r[idx[(lo, "unknown_decade")]] = weight[hi]
                r[idx[(hi, "unknown_decade")]] = -weight[lo]
            ineq.append(r[None])
        g = np.vstack(ineq)
        return cls(decades, cells, a_eq, b_eq, g, np.zeros(len(g)), scale)

    def to_frame(self, x: np.ndarray) -> pd.DataFrame:
        """One sampled table as materials x decades, in miles."""
        out = pd.DataFrame(0.0, index=MATERIALS, columns=self.decades)
        for (m, d), v in zip(self.cells, x, strict=True):
            out.loc[m, d] = v * self.scale
        return out


def _hit_and_run(
    gz: np.ndarray,
    slack0: np.ndarray,
    z: np.ndarray,
    chol: np.ndarray,
    steps: int,
    thin: int,
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray]:
    """Hit-and-run in the null-space coordinates z, keeping every thin-th point.

    Directions are chol @ (standard normal). That is plain hit-and-run in the coordinates
    chol^-1 z, a linear map, so the uniform distribution is still the stationary one; a
    chol fitted to the polytope's shape just makes the chain mix much faster.
    """
    kept = []
    for step in range(steps):
        direction = chol @ rng.standard_normal(len(z))
        s = gz @ direction
        slack = slack0 - gz @ z
        with np.errstate(divide="ignore", invalid="ignore"):
            ratios = slack / s
        upper = np.min(ratios[s > 1e-15], initial=np.inf)
        lower = np.max(ratios[s < -1e-15], initial=-np.inf)
        z = z + rng.uniform(lower, upper) * direction
        if (step + 1) % thin == 0:
            kept.append(z.copy())
    return np.array(kept), z


def sample_pipe_tables(
    poly: TablePolytope, n: int, rng: np.random.Generator, burn: int = 20_000, thin: int = 200
) -> np.ndarray:
    """Uniform samples from the polytope by hit-and-run, started at its Chebyshev center.

    A pilot run estimates the polytope's covariance, which then shapes the directions of
    the main run. Returns an (n, cells) array of tables in units of the national total.
    """
    basis = null_space(poly.a_eq)  # directions that keep both margins
    gz = poly.g @ basis
    norms = np.linalg.norm(gz, axis=1)
    # Chebyshev center: the point of the feasible set farthest from every inequality.
    k = poly.a_eq.shape[1]
    c = np.zeros(k + 1)
    c[-1] = -1
    res = linprog(
        c,
        A_ub=np.hstack([poly.g, norms[:, None]]),
        b_ub=poly.h,
        A_eq=np.hstack([poly.a_eq, np.zeros((len(poly.a_eq), 1))]),
        b_eq=poly.b_eq,
        bounds=[(None, None)] * (k + 1),
        method="highs",
    )
    if res.status != 0 or res.x[-1] <= 0:
        raise ValueError("no table satisfies the margins and constraints")
    x0 = res.x[:-1]
    slack0 = poly.h - poly.g @ x0
    dim = basis.shape[1]
    # Pilot runs, each reshaping the directions with the covariance of the previous one.
    z = np.zeros(dim)
    chol = np.eye(dim)
    for _ in range(3):
        pilot, z = _hit_and_run(gz, slack0, z, chol, burn, 20, rng)
        cov = np.cov(pilot.T) + 1e-12 * np.eye(dim)
        chol = np.linalg.cholesky(cov)
    kept, _ = _hit_and_run(gz, slack0, z, chol, n * thin, thin, rng)
    return np.clip(x0 + kept @ basis.T, 0, None)


def lognormal_from_mean_interval(mean: float, lo: float, hi: float) -> tuple[float, float]:
    """(mu, sigma) of a lognormal with the given mean and 95% interval width."""
    sigma = (np.log(hi) - np.log(lo)) / (2 * 1.959964)
    return np.log(mean) - sigma**2 / 2, sigma


def draw_regression(
    rng: np.random.Generator, n: int, rho: dict[str, float]
) -> dict[str, np.ndarray]:
    """(n, 2) draws of (alpha, beta) per material from the Table S2 approximation."""
    draws = {}
    for m in MATERIALS:
        (am, alo, ahi), (bm, blo, bhi) = TABLE_S2[m]["alpha"], TABLE_S2[m]["beta"]
        sa, sb = (ahi - alo) / 3.919928, (bhi - blo) / 3.919928
        cov = [[sa**2, rho[m] * sa * sb], [rho[m] * sa * sb, sb**2]]
        draws[m] = rng.multivariate_normal([am, bm], cov, size=n)
    return draws


def simulate(
    tables: np.ndarray,
    poly: TablePolytope,
    year: int,
    rho: dict[str, float] = RHO,
    n: int = 50_000,
    seed: int = 1,
    shared_intercept: bool = True,
    sigma_u: float = SIGMA_U,
    fix: str | None = None,
) -> pd.DataFrame:
    """Monte Carlo draws of leaks by material and total emissions for one year.

    Each draw takes a random sampled table, a draw of (alpha, beta) for each material, a
    random intercept (one for all materials if shared_intercept, else one per material),
    Poisson leak counts per cell and one comonotone draw of the four emission factors.

    fix holds one input at its mean, as in the paper's uncertainty analysis (SI Table S5):
    "table" (the mean sampled table), "activity_factors" (alpha and beta at their means,
    no random intercept) or "emission_factors" (Table 3 means).
    """
    rng = np.random.default_rng(seed)
    if fix == "table":
        miles = np.repeat(tables.mean(axis=0, keepdims=True), n, axis=0) * poly.scale
    else:
        miles = tables[rng.integers(len(tables), size=n)] * poly.scale  # (n, cells)
    reg = draw_regression(rng, n, rho)
    if fix == "activity_factors":
        for m in MATERIALS:
            reg[m][:] = [TABLE_S2[m]["alpha"][0], TABLE_S2[m]["beta"][0]]
        sigma_u = 0.0
    shared = rng.normal(0, sigma_u, n)
    u = {m: shared if shared_intercept else rng.normal(0, sigma_u, n) for m in MATERIALS}
    z_ef = rng.standard_normal(n)

    out = {}
    emissions = np.zeros(n)
    for m in MATERIALS:
        cols = [i for i, (cm, _) in enumerate(poly.cells) if cm == m]
        ages = np.array([pipe_age(m, poly.cells[i][1], year) for i in cols])
        log_rate = u[m][:, None] + reg[m][:, :1] + reg[m][:, 1:] * ages[None, :]
        leaks = rng.poisson(miles[:, cols] * np.exp(log_rate)).sum(axis=1)
        if fix == "emission_factors":
            ef = np.full(n, TABLE_3_EF[m][0])
        else:
            mu, sigma = lognormal_from_mean_interval(*TABLE_3_EF[m])
            ef = np.exp(mu + sigma * z_ef)
        out[f"leaks_{m}"] = leaks
        out[f"miles_{m}"] = miles[:, cols].sum(axis=1)
        out[f"emissions_tg_{m}"] = leaks * ef * MINUTES_PER_YEAR / 1e12
        emissions += out[f"emissions_tg_{m}"]
    frame = pd.DataFrame(out)
    frame["leaks_total"] = frame[[f"leaks_{m}" for m in MATERIALS]].sum(axis=1)
    frame["miles_total"] = frame[[f"miles_{m}" for m in MATERIALS]].sum(axis=1)
    frame["emissions_tg_total"] = emissions
    return frame


def hpd(values, mass: float = 0.95) -> tuple[float, float]:
    """Shortest interval holding `mass` of the draws (highest posterior density, unimodal)."""
    v = np.sort(np.asarray(values, dtype=float))
    k = int(np.ceil(mass * len(v)))
    widths = v[k - 1:] - v[: len(v) - k + 1]
    i = int(np.argmin(widths))
    return float(v[i]), float(v[i + k - 1])


def summarize(draws: pd.DataFrame) -> pd.DataFrame:
    """Mean and 95% HPD interval of leaks, leaks per mile and emissions, by material."""
    rows = []
    for m in [*MATERIALS, "total"]:
        leaks, miles = draws[f"leaks_{m}"], draws[f"miles_{m}"]
        em = draws[f"emissions_tg_{m}"]
        (l_lo, l_hi), (p_lo, p_hi), (e_lo, e_hi) = hpd(leaks), hpd(leaks / miles), hpd(em)
        rows.append({
            "material": m,
            "miles": miles.mean(),
            "leaks_thousands": leaks.mean() / 1e3,
            "leaks_thousands_lo": l_lo / 1e3,
            "leaks_thousands_hi": l_hi / 1e3,
            "leaks_per_mile": (leaks / miles).mean(),
            "leaks_per_mile_lo": p_lo,
            "leaks_per_mile_hi": p_hi,
            "emissions_tg": em.mean(),
            "emissions_tg_lo": e_lo,
            "emissions_tg_hi": e_hi,
        })
    return pd.DataFrame(rows)


def calibrate(
    tables: np.ndarray, poly: TablePolytope, grid=None, n: int = 20_000, **kwargs
) -> dict[str, float]:
    """Pick each material's alpha-beta correlation to match the Table 2 per-mile interval.

    For each candidate correlation, simulate with the paper's own 2017 inputs and score the
    log distance between the simulated and published 95% interval of leaks per mile.
    """
    grid = np.round(np.arange(-0.99, 0.01, 0.03), 2) if grid is None else grid
    best = {}
    for m in MATERIALS:
        _, lo, hi = TABLE_2[m]["per_mile"]
        scores = []
        for r in grid:
            rho = {k: (r if k == m else RHO[k]) for k in MATERIALS}
            s = summarize(simulate(tables, poly, 2017, rho, n=n, **kwargs)).set_index("material")
            sim_lo, sim_hi = s.loc[m, "leaks_per_mile_lo"], s.loc[m, "leaks_per_mile_hi"]
            scores.append(np.log(sim_lo / lo) ** 2 + np.log(sim_hi / hi) ** 2)
        best[m] = float(grid[int(np.argmin(scores))])
    return best
