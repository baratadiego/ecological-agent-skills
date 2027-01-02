# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: python baci_analysis.py <data_csv> <response_var> <output_dir>
#
# Arguments:
#   data_csv     : CSV with columns site, period (before/after), treatment (control/impact) and the response.
#                  Optional column year (number): tests whether the trends before the impact were parallel.
#   response_var : Name of the response column (default: 'abundance')
#   output_dir   : Directory for outputs (created if absent)
#
# Outputs:
#   baci_results.csv         - BACI interaction: estimate, SE, 95% CI, p-value and, for counts, ratio of change
#   parallel_trends.csv      - Difference between the trends before the impact (only with year)
#   baci_plot.png            - Control vs Impact, Before vs After (means of the sites)
#   residual_diagnostics.png - Residual diagnostic plots (only if the model was fitted)
#
# Model: generalized estimating equations grouped by site. Surveys of one site are repeated measures, not
# replicates, so the standard errors come from the variation between sites (Mancl & DeRouen 2001) and the
# tests have (sites - 2) degrees of freedom. Counts: Poisson mean with a log link; other values: Gaussian.
# Counts with no individuals in a whole period x treatment group have no finite effect: the row is NA, with a note.
#
# Requires: numpy, pandas, scipy, statsmodels, matplotlib

import logging
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
from scipy import stats  # noqa: E402

SKILL_NAME = "ecological-impact-assessment"
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(SKILL_NAME)
LEVELS = {"period": ("before", "after"), "treatment": ("control", "impact")}


def log_decision(variable, value, reason):
    """Log a methodological decision."""
    logger.info("DECISION | %s = %s | %s", variable, value, reason)


def fail(message):
    logger.error("%s\nPrevious skill: ecological-sampling-design or field collection.", message)
    sys.exit(1)


def load(data_file, response):
    """Read and check the table. Anything that cannot be understood stops the script."""
    if not os.path.isfile(data_file):
        fail(f"Input not found: {data_file}")
    dat = pd.read_csv(data_file)
    missing = {"site", "period", "treatment", response} - set(dat.columns)
    if missing:
        fail(f"Required columns missing: {', '.join(sorted(missing))}")
    for column, levels in LEVELS.items():
        dat[column] = dat[column].astype(str).str.strip().str.lower()
        unknown = sorted(set(dat[column]) - set(levels))
        if unknown:
            fail(f"Unknown values in '{column}': {', '.join(unknown)}. Use {' or '.join(levels)}.")
    no_site = np.flatnonzero(dat["site"].isna() | (dat["site"].astype(str).str.strip() == "")) + 1
    if len(no_site):
        fail(f"Empty 'site' in data rows {', '.join(map(str, no_site))} (header not counted). "
             "Each row needs the name of its site.")
    if not pd.api.types.is_numeric_dtype(dat["site"]):
        dat["site"] = dat["site"].astype(str).str.strip()
    if not pd.api.types.is_numeric_dtype(dat[response]):
        fail(f"Column '{response}' is not numeric.")
    n_na = int(dat[response].isna().sum())
    if n_na:
        logger.warning("%d rows without '%s' were left out.", n_na, response)
        dat = dat[dat[response].notna()]
    both = dat.groupby("site")["treatment"].nunique()
    if (both > 1).any():
        fail(f"Sites in both treatments: {', '.join(map(str, both[both > 1].index))}. Give each site its own name.")
    if dat.groupby(["period", "treatment"]).ngroups < 4:
        fail("A BACI needs data before and after, in control and impact sites.")
    once = dat.groupby("site")["period"].nunique()
    if (once < 2).any():
        logger.warning("Sites without data in one of the periods: %s", ", ".join(map(str, once[once < 2].index)))
    return dat.sort_values("site", kind="stable").reset_index(drop=True)


def not_estimable(dat, note):
    """Row of results for an effect that has no finite estimate. The note says why."""
    sites = dat.groupby("treatment")["site"].nunique()
    row = dict.fromkeys(("estimate", "std_error", "statistic", "df", "p_value", "ci_low", "ci_high", "ratio", "ratio_low",
                         "ratio_high"), np.nan)
    row.update(df=int(sites.sum()) - 2, family="not fitted", n_sites_control=int(sites["control"]),
               n_sites_impact=int(sites["impact"]), note=note)
    return row


def groups_without_trend(before, response):
    """Treatments whose counts have no finite trend: no individuals, or all in the first or all in the last year."""
    found = []
    for treatment, group in before.groupby("treatment"):
        years = group.loc[group[response] > 0, "year"].unique()
        if len(years) == 0 or (len(years) == 1 and years[0] in (group["year"].min(), group["year"].max())):
            found.append(treatment)
    return found


def fit_interaction(dat, response, a, b, count):
    """Estimate of a:b in response ~ a * b, with errors from the variation between sites."""
    X = pd.DataFrame({"const": 1.0, "a": a, "b": b, "ab": a * b}, index=dat.index).astype(float)
    result = sm.GEE(dat[response].astype(float), X, groups=dat["site"],
                    family=sm.families.Poisson() if count else sm.families.Gaussian()).fit(cov_type="bias_reduced")
    sites = dat.groupby("treatment")["site"].nunique()
    df = int(sites.sum()) - 2
    est, se, note = float(result.params["ab"]), float(result.bse["ab"]), ""
    if sites.min() < 2:
        logger.warning("Only one site in a treatment: the effect cannot be told from a difference between "
                       "two sites. No standard error or p-value is given.")
        se, note = np.nan, "only one site in a treatment: no standard error or p-value"
    half = stats.t.ppf(0.975, df) * se if df > 0 else np.nan
    row = {"estimate": est, "std_error": se, "statistic": est / se, "df": df,
           "p_value": 2 * stats.t.sf(abs(est / se), df) if df > 0 else np.nan, "ci_low": est - half, "ci_high": est + half}
    for name, value in (("ratio", est), ("ratio_low", est - half), ("ratio_high", est + half)):
        row[name] = np.exp(value) if count else np.nan
    row.update(family="poisson (log)" if count else "gaussian", n_sites_control=int(sites["control"]),
               n_sites_impact=int(sites["impact"]), note=note)
    return row, result


def main():
    args = sys.argv[1:]
    data_file = args[0] if len(args) >= 1 else "data/baci_data.csv"
    response = args[1] if len(args) >= 2 else "abundance"
    output_dir = args[2] if len(args) >= 3 else "outputs/baci"
    os.makedirs(output_dir, exist_ok=True)

    logger.info("-- STEP 1: Load and validate BACI data")
    dat = load(data_file, response)
    y = dat[response]
    count = bool((y >= 0).all() and (y == y.round()).all())
    log_decision("family", "poisson, log link" if count else "gaussian",
                 "counts" if count else "values that are not counts")
    log_decision("errors", "between sites, df = sites - 2", "surveys of one site are not replicates")

    logger.info("-- STEP 2: Fit the BACI model")
    after, impact = (dat["period"] == "after").astype(float), (dat["treatment"] == "impact").astype(float)
    # A log link has no finite effect when a whole group is zero: the estimate would be where the iterations stopped
    totals = dat.groupby(["treatment", "period"])[response].sum()
    empty = ["/".join(group) for group in totals.index[totals == 0]] if count else []
    if empty:
        result = None
        row = not_estimable(dat, f"no individuals in {' and '.join(empty)}: effect not estimable on the log scale")
        logger.warning("No individuals in %s: the effect cannot be estimated on the log scale. This is complete absence, "
                       "not lack of effect. Report the counts: %s.", " and ".join(empty),
                       ", ".join(f"{'/'.join(group)} = {n:.0f}" for group, n in totals.items()))
    else:
        try:
            row, result = fit_interaction(dat, response, after, impact, count)
        except Exception as e:
            fail(f"The model could not be fitted: {e}")
    pd.DataFrame([{"term": "period:treatment (BACI interaction)", **row}]).to_csv(
        os.path.join(output_dir, "baci_results.csv"), index=False)
    if result is not None:
        logger.info("BACI interaction: %.4f (95%% CI %.4f to %.4f), p = %.4g", row["estimate"], row["ci_low"],
                    row["ci_high"], row["p_value"])
    if result is not None and count:
        logger.info("Change in impact sites relative to control: x %.3f (%.3f to %.3f)", row["ratio"],
                    row["ratio_low"], row["ratio_high"])

    logger.info("-- STEP 3: Trends before the impact")
    before = dat[dat["period"] == "before"]
    if "year" in dat.columns and pd.api.types.is_numeric_dtype(dat["year"]) and before["year"].nunique() > 1:
        before = before[before["year"].notna()]
        no_trend = groups_without_trend(before, response) if count else []
        if no_trend:
            trend = not_estimable(before, "no individuals, or only in the first or last year, in "
                                          f"{' and '.join(no_trend)}/before: trend not estimable")
        else:
            trend, _ = fit_interaction(before, response, before["year"] - before["year"].mean(),
                                       (before["treatment"] == "impact").astype(float), count)
        pd.DataFrame([{"term": "year:treatment before the impact", **trend}]).to_csv(
            os.path.join(output_dir, "parallel_trends.csv"), index=False)
        if np.isnan(trend["p_value"]):
            logger.warning("Parallel trends not tested: %s.", trend["note"])
        elif trend["p_value"] < 0.05:
            logger.warning("The trends already differed before the impact (p = %.3g). Do not read the BACI "
                           "interaction as the effect of the impact.", trend["p_value"])
        else:
            logger.info("No difference between the trends was detected (p = %.3g). With few sites or years this is "
                        "weak evidence that they were parallel.", trend["p_value"])
    else:
        logger.warning("No numeric column 'year' with two or more years before the impact: parallel trends not tested.")

    logger.info("-- STEP 4: Plots")
    means = dat.groupby(["period", "treatment", "site"])[response].mean().groupby(["period", "treatment"]).agg(["mean", "sem"])
    fig, ax = plt.subplots(figsize=(6, 5), dpi=150)
    for treatment, colour in (("control", "#2166ac"), ("impact", "#d6604d")):
        m = means.xs(treatment, level="treatment").loc[["before", "after"]]
        ax.errorbar(m.index, m["mean"], yerr=m["sem"], marker="o", markersize=8, linewidth=2, capsize=4, color=colour,
                    label=treatment)
    ax.set(ylabel=response, title="BACI: Control vs Impact (mean of sites, SE)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, "baci_plot.png"))
    plt.close(fig)

    if result is None:
        logger.info("BACI analysis completed without a model. Outputs in: %s", output_dir)
        return
    fitted = np.asarray(result.fittedvalues)
    residuals = (np.asarray(y) - fitted) / (np.sqrt(fitted) if count else 1)
    fig, axes = plt.subplots(1, 3, figsize=(15, 5), dpi=100)
    axes[0].scatter(fitted, residuals, alpha=0.5, s=20)
    axes[0].axhline(0, color="red", linestyle="--", linewidth=0.8)
    axes[0].set(xlabel="Fitted values", ylabel="Residuals (Pearson)", title="Residuals vs Fitted")
    axes[1].hist(residuals, bins=30, edgecolor="white")
    axes[1].set(xlabel="Residuals", title="Distribution of Residuals")
    stats.probplot(residuals, dist="norm", plot=axes[2])
    fig.tight_layout()
    fig.savefig(os.path.join(output_dir, "residual_diagnostics.png"))
    plt.close(fig)
    logger.info("BACI analysis completed. Outputs in: %s", output_dir)


if __name__ == "__main__":
    main()
