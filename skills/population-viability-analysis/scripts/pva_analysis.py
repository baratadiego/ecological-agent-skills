# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
Population viability analysis with a stage-structured matrix model (time step: one year).

Usage: python pva_analysis.py <vital_rates_csv> <output_dir> [--n_init N] [--t_max 100] [--n_sim 1000] [--quasi_ext 50] [--gen_time G] [--seed 42] [--fecundity a_1_2,a_1_3] [--method draws] [--demographic]

Input: CSV UTF-8 with commas, one row per year, columns a_i_j (rate from stage j to stage i), year, and optional N (or population_N).

Options:
    --n_init       start size (default: N of the latest year that has one)
    --quasi_ext    an event is the first year with N <= this value
    --gen_time     generation time in years (default: from the mean matrix)
    --fecundity    full list of the elements that are reproduction; all others are survival/growth
                   (default: row 1 without a_1_1, because a_1_1 is stasis in a stage model)
    --method       draws = independent Beta (survival) and lognormal (fecundity) draws;
                   years = resample whole observed years, which keeps the correlations
    --demographic  add chance in the fate of each individual (binomial, Poisson)

Outputs: lambda_summary.csv, stable_stage.csv, sensitivity_elasticity.csv, stochastic_pva_results.csv,
         extinction_curve.csv, iucn_criterion_e.csv, trajectory_plot.png
"""

import argparse
import csv
import io
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

SKILL_NAME = "population-viability-analysis"
_LOG_DIR   = Path("logs")
_LOG_DIR.mkdir(parents=True, exist_ok=True)
_log_file  = _LOG_DIR / f"skill_{SKILL_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [" + SKILL_NAME + "] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(_log_file, encoding="utf-8"),
    ],
)
logger = logging.getLogger(SKILL_NAME)

MISSING = ["", "NA", "N/A", "NaN", "nan", "NULL", "null"]


def log_step(n: int, desc: str) -> None:
    logger.info("-- STEP %d: %s", n, desc)

def log_decision(var: str, val, why: str) -> None:
    logger.info("DECISION | %s = %s | %s", var, val, why)


def parse_args():
    p = argparse.ArgumentParser(description="Population viability analysis")
    p.add_argument("vital_rates_csv")
    p.add_argument("output_dir")
    p.add_argument("--n_init", type=int)
    p.add_argument("--t_max", type=int, default=100)
    p.add_argument("--n_sim", type=int, default=1000)
    p.add_argument("--quasi_ext", type=float, default=50.0)
    p.add_argument("--gen_time", type=float)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--fecundity")
    p.add_argument("--method", choices=["draws", "years"], default="draws")
    p.add_argument("--demographic", action="store_true")
    return p.parse_args()


def read_table(path):
    """Read a comma-separated CSV as trimmed text, with the missing-value codes as NaN and without empty rows."""
    if not Path(path).exists():
        raise FileNotFoundError(f"Input not found: {path}. Give the path of the vital rates CSV.")
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError(f"{path} is not UTF-8. Save the file as CSV UTF-8.") from None
    if ";" in text.split("\n")[0]:
        raise ValueError(f"{path} uses ; between columns. Use commas between columns and a point for decimals.")
    rows = [[x.strip() for x in r] for r in csv.reader(io.StringIO(text, newline=""))]
    names, *rows = [r for r in rows if any(r)] or [[]]
    if not rows or any(len(r) != len(names) for r in rows):
        raise ValueError(f"{path} needs a header and rows of data, all with the same number of columns. Correct the file.")
    twice = [x for x in names if x and names.count(x) > 1]
    if twice:
        raise ValueError(f"Column {twice[0]} appears twice. Keep one.")
    vr = pd.DataFrame(rows, columns=names)
    return vr.mask(vr.isin(MISSING)).dropna(how="all")


def numbers(vr, name):
    """One column as numbers; text that is not a number stops the run."""
    x = pd.to_numeric(vr[name], errors="coerce").astype(float)
    bad = vr[name][vr[name].notna() & ~np.isfinite(x)]
    if len(bad):
        interval = "For an interval such as 2001-2002, write the year of the second census. " if name.lower() == "year" else ""
        raise ValueError(f"Column {name} is not numeric: '{bad.iloc[0]}'. {interval}Use a decimal point, no thousands separator, and no summary rows.")
    return x


def load_rates(path, fecundity):
    """Return table (in order of year), rates (years x elements), row index, column index, fecundity flag."""
    vr = read_table(path)
    cols = [c for c in vr.columns if re.fullmatch(r"a_[1-9][0-9]*_[1-9][0-9]*", c)]
    odd = [c for c in vr.columns if c not in cols and re.fullmatch(r"a[^a-z0-9]*[0-9]+[^a-z0-9]*[0-9]+[^a-z0-9]*", c, re.I)]
    if odd:
        raise ValueError(f"These columns look like rates but are not named a_i_j: {', '.join(odd)}. Rename them, for example a_2_1.")
    if not cols:
        raise ValueError("No a_i_j column found. Name the rate from stage j to stage i as a_i_j, for example a_2_1.")
    log_decision("elements", ", ".join(cols), "All other elements of the matrix are 0")
    year = [c for c in vr.columns if c.lower() == "year"]
    if year:
        y = numbers(vr, year[0])
        if len(year) > 1 or y.isna().any() or y.duplicated().any():
            raise ValueError("Give one column year, with a different year in every row.")
        vr = vr.set_axis([f"year {v:.15g}" for v in y]).iloc[y.argsort(kind="stable")]
    else:
        logger.warning("No column named year: each row counts as one year and the rows are taken in file order, the last one as the latest.")
        vr = vr.set_axis([f"row {i + 1}" for i in range(len(vr))])
    row, col = (np.array([int(c.split("_")[s]) - 1 for c in cols]) for s in (1, 2))
    k = max(row.max(), col.max()) + 1
    if set(row) | set(col) != set(range(k)):
        raise ValueError(f"Stages must be numbered 1 to {k} without gaps. Check the a_i_j column names.")
    X = pd.DataFrame({c: numbers(vr, c) for c in cols})
    gaps = X.isna().any(axis=1)
    if gaps.any():
        logger.warning("%d of %d years have a missing rate and are left out of the rates.", gaps.sum(), len(X))
    X = X[~gaps].to_numpy(float)
    if len(X) == 0 or (X < 0).any():
        raise ValueError("Rates must be >= 0, with at least one complete year. Correct the a_i_j columns.")
    first_row = (row == 0) & ((col > 0) | (k == 1))
    if fecundity:
        given = [f.strip() for f in fecundity.split(",")]
        if not set(given) <= set(cols):
            raise ValueError(f"--fecundity names columns that do not exist: {sorted(set(given) - set(cols))}")
        fec = np.isin(cols, given)
        left_out = [c for c, r, x in zip(cols, first_row & ~fec, X.T) if r and x.any()]
        if left_out:
            logger.warning("%s not in --fecundity, so taken as survival back to stage 1. --fecundity replaces the default list: "
                           "if they are reproduction, give the full list.", ", ".join(left_out))
    else:
        fec = first_row
        if k > 1 and X[:, (row == 0) & (col == 0)].any():
            logger.warning("a_1_1 is taken as stasis (survival). If it is reproduction, use --fecundity %s",
                           ",".join(["a_1_1"] + [c for c, f in zip(cols, fec) if f]))
    log_decision("fecundity", [c for c, f in zip(cols, fec) if f], "All other elements are survival or growth")
    for j in range(k):
        total = X[:, (col == j) & ~fec].sum(axis=1)
        if (total > 1 + 1e-6).any():
            raise ValueError(f"Survival out of stage {j + 1} sums to {total.max():.3f} in one year, above 1. Correct the "
                             "rates, or list all the elements that are reproduction in --fecundity.")
    return vr, X, row, col, fec


def last_count(vr):
    """Latest count in population_N or N; None when the table has none."""
    name = next((c for c in ("population_N", "N") if c in vr), None)
    x = numbers(vr, name).dropna() if name else []
    if len(x) == 0:
        return None
    logger.info("Latest count: column %s, %s", name, x.index[-1])
    if x.index[-1] != vr.index[-1]:
        logger.warning("The latest count is from %s, but the table ends in %s. Give --n_init if the size has changed.", x.index[-1], vr.index[-1])
    return float(x.iloc[-1])


def to_matrix(values, row, col):
    A = np.zeros((max(row.max(), col.max()) + 1,) * 2)
    A[row, col] = values
    return A


def growth_rate(A):
    return float(np.linalg.eigvals(A).real.max())


def eigen_analysis(A, F):
    """Growth rate, stable stage w, reproductive value v, sensitivity, elasticity, generation time."""
    def dominant(M):
        values, vectors = np.linalg.eig(M)
        x = np.abs(vectors[:, values.real.argmax()].real)
        return x / x.sum()
    lam, w, v = growth_rate(A), dominant(A), dominant(A.T)
    if lam < 1e-12 or v @ w < 1e-12:
        raise ValueError("The mean matrix has no single growth rate. Check that every stage leads to reproduction or survival.")
    apart = np.flatnonzero((v < 1e-12) | (w < 1e-12)) + 1
    if len(apart):
        logger.warning("The life cycle is not connected: stage %s has no reproductive value or no share in the stable stage distribution, "
                       "so lambda describes only a part of it. Leave out a post-reproductive stage.", ", ".join(map(str, apart)))
    S = np.outer(v, w) / (v @ w)
    births = v @ F @ w
    T = lam * (v @ w) / births if births > 1e-12 and len(A) > 1 else np.nan
    return lam, w, v / (v[0] if v[0] > 1e-12 else v.max()), S, S * A / lam, T


def draw_rates(rng, X, col, fec, method, n):
    """n random years (n x elements) and how many had survival rescaled to a sum of 1."""
    if method == "years":
        return X[rng.integers(len(X), size=n)], 0
    R = np.tile(X.mean(axis=0), (n, 1))
    for c, (mu, var) in enumerate(zip(X.mean(axis=0), X.var(axis=0, ddof=1))):
        if var < 1e-15:
            continue
        if fec[c]:
            s2 = np.log1p(var / mu**2)
            R[:, c] = rng.lognormal(np.log(mu) - s2 / 2, np.sqrt(s2), n)
        else:
            phi = mu * (1 - mu) / min(var, 0.95 * mu * (1 - mu)) - 1
            R[:, c] = rng.beta(mu * phi, (1 - mu) * phi, n)
    over = np.zeros(n, bool)
    for j in np.unique(col):
        cells = (col == j) & ~fec
        total = R[:, cells].sum(axis=1)
        over |= total > 1
        R[:, cells] /= np.maximum(total, 1)[:, None]
    return R, int(over.sum())


def advance(rng, n, R, row, col, fec, demographic):
    """One year for all runs (n: runs x stages)."""
    new = np.zeros_like(n)
    if not demographic:
        for c in range(len(row)):
            new[:, row[c]] += R[:, c] * n[:, col[c]]
        return new
    big = 1e6                                      # above this, chance among individuals is negligible
    left, p_left = n.copy(), np.ones_like(n)       # individuals, and probability, not yet given a fate
    for c, (i, j) in enumerate(zip(row, col)):
        if fec[c]:
            mean = R[:, c] * n[:, j]
            m = np.where(mean > big, np.round(mean), rng.poisson(np.minimum(mean, big)))
        else:
            p = np.clip(R[:, c] / np.maximum(p_left[:, j], 1e-12), 0, 1)
            m = np.where(left[:, j] > big, np.round(left[:, j] * p), rng.binomial(np.minimum(left[:, j], big).astype(int), p))
            left[:, j] -= m
            p_left[:, j] -= R[:, c]
        new[:, i] += m
    return new


def main():
    args = parse_args()
    out = Path(args.output_dir)
    try:
        if args.t_max < 1 or args.n_sim < 1 or args.quasi_ext < 0 or (args.gen_time is not None and args.gen_time <= 0):
            raise ValueError("t_max and n_sim must be >= 1, quasi_ext >= 0 and gen_time > 0.")
        if args.quasi_ext < 1 and not args.demographic:
            raise ValueError("Without --demographic N is not a whole number and never reaches 0. Use --quasi_ext 1 or add --demographic.")
        out.mkdir(parents=True, exist_ok=True)
        rng = np.random.default_rng(args.seed)
        log_decision("seed", args.seed, "Same seed and input give the same result")

        log_step(1, "Load vital rates")
        vr, X, row, col, fec = load_rates(args.vital_rates_csv, args.fecundity)
        logger.info("%d complete years, %d stages", len(X), max(row.max(), col.max()) + 1)

        log_step(2, "Deterministic analysis of the mean matrix")
        mean = X.mean(axis=0)
        lam, w, v, S, E, T = eigen_analysis(to_matrix(mean, row, col), to_matrix(mean * fec, row, col))
        boot = [growth_rate(to_matrix(X[rng.integers(len(X), size=len(X))].mean(axis=0), row, col))
                for _ in range(1000)] if len(X) > 1 else [np.nan]
        ci = np.quantile(boot, [0.025, 0.975])
        logger.info("lambda = %.4f (bootstrap of years, 95%% CI %.4f to %.4f)", lam, *ci)
        r = np.log(lam)
        pd.DataFrame({
            "metric": ["lambda", "log_lambda", "doubling_time_yr", "halving_time_yr", "sum_elasticity",
                       "lambda_CI_2.5", "lambda_CI_97.5", "generation_time_yr"],
            "value": np.round([lam, r, np.log(2) / r if r > 1e-9 else np.nan, -np.log(2) / r if r < -1e-9 else np.nan,
                               E.sum(), *ci, T], 6)}).to_csv(out / "lambda_summary.csv", index=False, na_rep="NA")
        stages = np.arange(1, len(w) + 1)
        pd.DataFrame({"stage": stages, "proportion": w.round(6), "repro_value": v.round(6)}).to_csv(out / "stable_stage.csv", index=False)
        pd.DataFrame({"row_stage": np.tile(stages, len(w)), "col_stage": np.repeat(stages, len(w)),
                      "sensitivity": S.T.ravel(), "elasticity": E.T.ravel()}).to_csv(out / "sensitivity_elasticity.csv", index=False)

        log_step(3, "Initial population size and generation time")
        n0 = last_count(vr) if args.n_init is None else args.n_init
        if n0 is None:
            raise ValueError("No initial population size. Give --n_init, or a column N or population_N in the table.")
        log_decision("n0", n0, "Given as --n_init" if args.n_init is not None else "Latest count in the table")
        if not np.isfinite(n0) or n0 <= args.quasi_ext:
            raise ValueError(f"The start size ({n0:g}) is not above the quasi-extinction threshold ({args.quasi_ext:g}): "
                             "the event has already happened. Use a lower --quasi_ext.")
        gen = args.gen_time or T
        if np.isnan(gen):
            raise ValueError("The generation time cannot be computed (one stage, no fecundity, or a stage without reproduction "
                             "that dominates lambda: leave it out). Give --gen_time in years.")
        log_decision("gen_time", round(gen, 3), "Given as --gen_time" if args.gen_time else
                     "Mean age of parents at the stable stage: lambda * v'w / (v'Fw); give --gen_time if it is known")
        if len(X) < 2:
            raise ValueError("Variation between years needs at least 2 complete years. Only the deterministic files were written.")
        if len(X) < 5:
            logger.warning("Only %d years: the variance between years is very uncertain.", len(X))
        var, limit = X.var(axis=0, ddof=1), 0.95 * mean * (1 - mean)
        if args.method == "draws" and (~fec & (var > limit) & (var > 1e-15)).any():
            logger.warning("Some survival rates vary more than a Beta distribution allows; their variance is reduced. Consider --method years.")

        log_step(4, "Stochastic simulation")
        horizon = max(args.t_max, 100)
        log_decision("method", args.method, f"{args.n_sim} runs of {horizon} years (Criterion E needs up to 100), demographic = {args.demographic}")
        n = rng.multinomial(round(n0), w, size=args.n_sim).astype(float) if args.demographic else np.tile(n0 * w, (args.n_sim, 1))
        N, rescaled = np.empty((args.n_sim, horizon + 1)), 0
        N[:, 0] = n.sum(axis=1)
        for t in range(1, horizon + 1):
            R, over = draw_rates(rng, X, col, fec, args.method, args.n_sim)
            n = advance(rng, n, R, row, col, fec, args.demographic)
            N[:, t], rescaled = n.sum(axis=1), rescaled + over
        if rescaled:
            logger.warning("In %.1f%% of the simulated years the survival out of a stage was above 1 and was rescaled to 1, which lowers "
                           "mean survival. --method years avoids this.", 100 * rescaled / (args.n_sim * horizon))
        below = N[:, 1:] <= args.quasi_ext
        first = np.where(below.any(axis=1), below.argmax(axis=1) + 1, np.inf)   # first year at or below the threshold
        curve = np.array([(first <= t).mean() for t in range(1, horizon + 1)])

        log_step(5, "Stochastic growth rate from a separate run without threshold")
        n, logs = np.tile(w, (1000, 1)), []
        for t in range(250):
            n = advance(rng, n, draw_rates(rng, X, col, fec, args.method, 1000)[0], row, col, fec, False)
            g = n.sum(axis=1)
            n /= np.where(g > 0, g, 1)[:, None]
            if t >= 50:
                with np.errstate(divide="ignore"):
                    logs.append(np.log(g).mean())
        lam_s = float(np.exp(np.mean(logs)))

        log_step(6, "Extinction curve and IUCN Criterion E")
        event = (f"quasi-extinction (N <= {args.quasi_ext:g}): upper limit of the extinction risk in this model"
                 if args.quasi_ext > 1 else f"extinction (N <= {args.quasi_ext:g})")
        if args.quasi_ext > 1:
            logger.warning("Criterion E is about extinction. Quasi-extinction at N <= %g is more likely than extinction, so the category "
                           "may be too high. Use --quasi_ext 1 --demographic for Criterion E.", args.quasi_ext)
        if args.quasi_ext < 20 and not args.demographic:
            logger.warning("Without chance among individuals the risk of very small populations is too low. Add --demographic.")
        pd.DataFrame({"time": range(1, args.t_max + 1), "p_extinction": curve[:args.t_max].round(4)}).to_csv(out / "extinction_curve.csv", index=False)
        years = np.round([min(100, max(10, 3 * gen)), min(100, max(20, 5 * gen)), 100]).astype(int)
        iucn = pd.DataFrame({"category": ["CR", "EN", "VU"], "threshold": [0.5, 0.2, 0.1], "time_horizon": years,
                             "p_extinction": curve[years - 1].round(4)})
        iucn["qualifies"] = iucn.p_extinction >= iucn.threshold
        iucn["p_se"] = np.sqrt(iucn.p_extinction * (1 - iucn.p_extinction) / args.n_sim).round(4)
        iucn["event"] = event
        iucn.to_csv(out / "iucn_criterion_e.csv", index=False)
        for x in iucn[(iucn.p_extinction - iucn.threshold).abs() < 2 * iucn.p_se].itertuples():
            logger.warning("P = %.3f is within simulation error of the %s limit. Increase --n_sim.", x.p_extinction, x.category)
        risk_cat = iucn.category[iucn.qualifies].iloc[0] if iucn.qualifies.any() else "Not met"

        log_step(7, "Write results")
        hit = first[first <= args.t_max]
        q = np.quantile(hit, [0.5, 0.025, 0.975]) if len(hit) >= 10 else [np.nan] * 3
        reached = np.flatnonzero(curve[:args.t_max] >= 0.5)
        results = {
            "n_simulations": args.n_sim, "n_init": int(n0) if n0 == int(n0) else n0, "quasi_ext_threshold": args.quasi_ext, "t_max": args.t_max,
            "p_extinction": round(curve[args.t_max - 1], 4),
            "mte_mean_yr": round(hit.mean(), 1) if len(hit) else np.nan,
            "mte_CI_2.5": round(q[1], 1), "mte_CI_97.5": round(q[2], 1),
            "lambda_s": round(lam_s, 4), "iucn_category": risk_cat,
            "mte_median_yr": round(q[0], 1), "mte_runs_used": len(hit),
            "median_time_all_runs_yr": reached[0] + 1 if len(reached) else np.nan,
            "generation_time_yr": round(gen, 2), "seed": args.seed, "method": args.method,
            "demographic": args.demographic, "event": event}
        pd.DataFrame({"metric": results.keys(), "value": results.values()}).to_csv(out / "stochastic_pva_results.csv", index=False, na_rep="NA")
        logger.info("P(N <= %g within %d years) = %.4f; lambda_s = %.4f; Criterion E: %s",
                    args.quasi_ext, args.t_max, curve[args.t_max - 1], lam_s, risk_cat)
        logger.info("Mean and median time use only the %d of %d runs that reached the threshold within %d years.", len(hit), args.n_sim, args.t_max)

        log_step(8, "Plot")
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(1, 2, figsize=(12, 5))
        shown = np.maximum(N[:, :args.t_max + 1], 0.1)
        ax[0].plot(shown[:200].T, alpha=0.1, color="steelblue", lw=0.5)
        ax[0].plot(np.median(shown, axis=0), color="darkblue", lw=2, label="Median of all runs")
        ax[0].axhline(max(args.quasi_ext, 0.1), color="red", ls="--", label=f"Threshold = {args.quasi_ext:g}")
        ax[0].set(xlabel="Time (years)", ylabel="N (log scale)", yscale="log", title=f"{args.n_sim} runs, N0 = {n0:g}")
        ax[1].plot(range(1, args.t_max + 1), curve[:args.t_max], color="darkred", lw=2)
        for x in iucn.itertuples():
            ax[1].plot(x.time_horizon, x.threshold, "o", label=f"{x.category}: {x.threshold:.0%} in {x.time_horizon} years")
        ax[1].set(xlabel="Time (years)", ylabel=f"P(N <= {args.quasi_ext:g})", ylim=(0, 1), title="Cumulative probability and Criterion E limits")
        for a in ax:
            a.legend()
        fig.suptitle(f"Criterion E: {risk_cat} | lambda = {lam:.4f} | lambda_s = {lam_s:.4f}")
        fig.tight_layout()
        fig.savefig(out / "trajectory_plot.png", dpi=150)
        plt.close(fig)
        logger.info("PVA complete: %s", out)
    except Exception as e:
        logger.error("PVA failed: %s", e)
        sys.exit(1)


if __name__ == "__main__":
    main()
