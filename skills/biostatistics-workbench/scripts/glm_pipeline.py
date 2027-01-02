#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
glm_pipeline.py
Fit candidate GLMs to the same rows, rank them by AICc, report effects with 95% CI, and check residuals.
Usage: python glm_pipeline.py <data_csv> <response_var> <output_dir> [--predictors a,b,c] [--candidates nested|all] [--family auto|gaussian]

Candidates: nested (default) = null, a, a + b, a + b + c, so the order of --predictors matters.
all = every combination of the predictors (at most 8); the order does not matter.
Without --predictors, whichever of group, elevation and forest_cover exist are used.
Family: Binomial for 0/1, Negative Binomial for counts, otherwise Gaussian.
--family gaussian is for measurements in whole numbers (such as mass in grams), which look like counts.
Parameters counted in AIC: coefficients, plus 1 for the NB or Gaussian dispersion (as in R).
glm_pipeline.R gives the same numbers, and adds a random intercept (--random).
Writes model_selection.csv, effect_sizes.csv, vif.csv, diagnostics.csv, best_model_summary.txt
and diagnostics_{model}.png
Requires: pandas, numpy, statsmodels, scipy, matplotlib
"""
import argparse
import itertools
import logging
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "biostatistics-workbench"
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

def log_step(n: int, desc: str) -> None:
    logger.info("-- STEP %d: %s", n, desc)

def log_decision(var: str, val, why: str) -> None:
    logger.info("DECISION | %s = %s | %s", var, val, why)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import optimize, stats

DEFAULT_PREDICTORS = ["group", "elevation", "forest_cover"]
MISSING = ["", "NA", "N/A", "NaN", "nan", "NULL", "null"]       # "None" is kept: it can be a real category
LOGICAL = {"TRUE": True, "True": True, "true": True, "FALSE": False, "False": False, "false": False}
ALPHA_RANGE = (1e-6, 1e3)


class InputError(Exception):
    """The data or the arguments cannot give a valid answer."""


def read_table(path) -> pd.DataFrame:
    """Every cell is read as text and trimmed; each column is then numeric, True/False, or text. Same rules in R."""
    try:
        data = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise InputError(f"{path} has characters that are not UTF-8. Save the file as CSV UTF-8.") from None
    except (pd.errors.EmptyDataError, pd.errors.ParserError) as e:
        raise InputError(f"{path} is empty or is not a regular table: {e}") from None
    if not isinstance(data.index, pd.RangeIndex):                # the first column became row names
        raise InputError(f"{path}: the rows have more values than the header. Correct the commas.")
    data.columns = data.columns.str.strip()
    data = data.loc[:, ~data.columns.duplicated()].apply(lambda x: x.str.strip())

    def convert(x):
        known = x[~x.isin(MISSING)]
        number = pd.to_numeric(known, errors="coerce")
        if number.notna().all():
            return number.astype(float).reindex(x.index)
        if known.isin(LOGICAL).all():
            return known.map(LOGICAL).astype("boolean").reindex(x.index)
        return known.reindex(x.index)
    return data.apply(convert)


def check_text(col: pd.Series) -> None:
    """Stop when a column mixes numbers and text: it would become a category with one level per value."""
    if pd.api.types.is_numeric_dtype(col):
        return
    known = col.dropna().astype(str)
    if pd.to_numeric(known.str.replace(",", "."), errors="coerce").notna().mean() > 0.5:
        bad = known[pd.to_numeric(known, errors="coerce").isna()].unique()[:5]
        raise InputError(f"Column '{col.name}' mixes numbers and text, such as {list(bad)}. "
                         "Correct those cells (decimals need a point) or leave them empty.")


def prepare(data: pd.DataFrame, response: str, predictors: list):
    """Complete rows only. Returns (y, {predictor: design columns})."""
    columns = [response, *predictors]
    unknown = [c for c in columns if c not in data.columns]
    if unknown or len(set(columns)) < len(columns):
        raise InputError(f"Columns not in the data: {unknown or 'none'}; each name can be used once. "
                         f"Available columns: {list(data.columns)}")
    for c in columns:
        check_text(data[c])
    missing = data[columns].isna()
    if missing.any().any():
        logger.warning("%d of %d rows have missing values and were dropped from all models. Missing per column: %s",
                       missing.any(axis=1).sum(), len(data), {c: int(k) for c, k in missing.sum().items() if k})
    data = data.loc[~missing.any(axis=1), columns].reset_index(drop=True)
    y = data[response]
    if not pd.api.types.is_numeric_dtype(y):
        raise InputError(f"The response '{response}' is text. Code it as numbers (0/1 for presence or absence).")
    y = y.astype(float)
    if not np.isfinite(y).all() or y.nunique() < 2:
        raise InputError(f"The response '{response}' has infinite values, or fewer than 2 different values.")

    blocks = {}
    for p in predictors:
        x = data[p]
        if pd.api.types.is_numeric_dtype(x) and not pd.api.types.is_bool_dtype(x):
            if not np.isfinite(x).all():
                raise InputError(f"Predictor '{p}' has infinite values. Correct them or leave them empty.")
            n_values, blocks[p] = x.nunique(), pd.DataFrame({p: x.astype(float)})
            logger.info("Predictor %s: numeric, linear effect (if it holds codes, turn them into text)", p)
        else:
            x = x.astype(str)
            levels = sorted(x.unique())
            n_values = len(levels)
            if n_values > max(2, len(x) / 3) and (x.value_counts() == 1).mean() > 0.5:       # most levels occur once
                raise InputError(f"Predictor '{p}' is text with {n_values} levels in {len(x)} rows. "
                                 "Is it an identifier, or a number that was read as text?")
            blocks[p] = pd.DataFrame({f"{p}[{v}]": (x == v).astype(float) for v in levels[1:]})
            logger.info("Predictor %s: categorical, %d levels, reference = %s", p, n_values, levels[0])
        if n_values < 2:
            raise InputError(f"Predictor '{p}' has the same value in all {len(x)} complete rows. Remove it from --predictors.")
    full = pd.concat(blocks.values(), axis=1)
    sv = np.linalg.svd(((full - full.mean()) / full.std()).to_numpy(), compute_uv=False)
    if len(y) <= full.shape[1] or sv[-1] < 1e-7 * sv[0]:
        raise InputError("Some predictors are an exact combination of the others, so their effects cannot be "
                         "separated (or there are more columns than rows). Remove one of them.")
    return y, blocks


def choose_family(y: pd.Series, choice: str = "auto"):
    """Return (family name, reason) for the response."""
    if choice == "gaussian":
        return "Gaussian", "given with --family"
    values = set(y.unique())
    if values <= {0, 1}:
        return "Binomial", "response is binary (0/1)"
    if len(values) == 2:
        raise InputError(f"The response has only the two values {sorted(values)}. Recode it to 0 and 1.")
    if (y < 0).any() or (y % 1 != 0).any():
        if y.between(0, 1).all():
            logger.warning("The response looks like a proportion. A Gaussian model can predict values outside 0-1 and "
                           "assumes equal variance. Use a binomial model of the counts, or beta regression.")
        return "Gaussian", "response is not a count (negative or decimal values)"
    return "NegativeBinomial", "count response (whole numbers; use --family gaussian if it is a measurement)"


def build_candidates(predictors: list, kind: str = "nested") -> dict:
    """Predictors of each candidate model, by label."""
    if kind == "nested":
        sets = [predictors[:i] for i in range(1, len(predictors) + 1)]
        if len(sets) > 1:
            logger.warning("Nested candidates follow the order of --predictors: %s is never tried without %s. "
                           "Use --candidates all if the order has no meaning.", predictors[-1], predictors[0])
    elif len(predictors) > 8:
        raise InputError("--candidates all allows at most 8 predictors. Choose them by hypothesis.")
    else:
        sets = [list(s) for i in range(1, len(predictors) + 1) for s in itertools.combinations(predictors, i)]
    return {"null": [], **{f"model{i}": s for i, s in enumerate(sets, 1)}}


def fit_nb(y: np.ndarray, Q: np.ndarray, alpha: float):
    """NB coefficients and log-likelihood for a fixed alpha. The likelihood has one maximum, and Newton steps that are
    halved until it increases always reach it. The usual GLM iterations can oscillate when alpha is large."""
    def loglik(g):
        with np.errstate(over="ignore"):                                  # a step that is too long is halved
            return stats.nbinom.logpmf(y, 1 / alpha, 1 / (1 + alpha * np.exp(Q @ g))).sum()

    g = Q.T @ np.full(len(y), np.log(y.mean()))
    ll, gain = loglik(g), np.inf
    while gain > 1e-9:
        mu = np.exp(Q @ g)
        weight = mu * (1 + alpha * y) / (1 + alpha * mu) ** 2
        step = np.linalg.solve(Q.T @ (weight[:, None] * Q), Q.T @ ((y - mu) / (1 + alpha * mu)))
        step = step * min(1, 5 / max(np.abs(Q @ step).max(), 1e-300))    # or a group of zeros gets a mean of exactly 0
        new = loglik(g + step)
        while not new >= ll and np.abs(step).max() > 1e-12:
            step = step / 2
            new = loglik(g + step)
        gain = new - ll if new >= ll else 0
        if gain > 0:
            g, ll = g + step, new
    return g, ll


def fit_model(y: pd.Series, X: pd.DataFrame, family: str):
    """Maximum-likelihood fit. Returns (model, table of coefficients, which of them are infinite, alpha)."""
    Q, R = np.linalg.qr(X.to_numpy())             # the fit uses Q, because x and x^2 are almost the same column in X
    alpha = None
    if family == "NegativeBinomial":
        yv = y.to_numpy()
        best = optimize.minimize_scalar(lambda a: -fit_nb(yv, Q, np.exp(a))[1], bounds=np.log(ALPHA_RANGE), method="bounded",
                                        options={"xatol": 1e-4})
        alpha = float(np.exp(best.x))
        m = sm.GLM(y, Q, family=sm.families.NegativeBinomial(alpha=alpha)).fit(start_params=fit_nb(yv, Q, alpha)[0])
    else:
        gaussian = family == "Gaussian"
        m = sm.GLM(y, Q, family=getattr(sm.families, family)()).fit(use_t=gaussian)
        if gaussian and m.deviance < 1e-12 * ((y - y.mean()) ** 2).sum():
            raise InputError("The predictors give the response exactly. Is one of them computed from it?")
        if not m.converged:
            raise InputError("A model did not converge. Rescale the predictors or remove some.")
    to_x = np.linalg.inv(R)
    return m, m.t_test(to_x), infinite_terms(Q, to_x, m.fittedvalues.to_numpy(), family), alpha


def infinite_terms(Q: np.ndarray, to_x: np.ndarray, mu: np.ndarray, family: str) -> np.ndarray:
    """Coefficients without a finite estimate (separation). Rows fitted as exactly 0 (or 1, for 0/1 data) only say
    "as far as possible"; a coefficient is finite when the other rows determine it."""
    inside = np.ones(len(mu), bool) if family == "Gaussian" else mu > 1e-6
    if family == "Binomial":
        inside &= mu < 1 - 1e-6
    if inside.all() or not inside.any():
        return np.full(Q.shape[1], not inside.any())
    _, s, V = np.linalg.svd(Q[inside])
    free = to_x @ V[(s > 1e-8).sum():].T                                  # directions that those rows leave open
    return (np.abs(free) > 1e-6 * np.abs(to_x).max(axis=1, keepdims=True)).any(axis=1)


def fit_candidates(y: pd.Series, blocks: dict, candidates: dict, family: str) -> list:
    n, results = len(y), []
    for label, names in candidates.items():
        X = pd.concat([pd.Series(1.0, index=y.index, name="Intercept"), *(blocks[p] for p in names)], axis=1)
        k = X.shape[1] + (family != "Binomial")
        if n - k - 1 < 1:
            raise InputError(f"{n} complete rows are too few for {k} parameters ({label}). Use fewer predictors.")
        m, coef, infinite, alpha = fit_model(y, X, family)
        aic = -2 * m.llf + 2 * k
        results.append({"label": label, "formula": f"{y.name} ~ {' + '.join(names) or '1'}", "AIC": aic,
                        "deviance": m.deviance, "df_resid": int(m.df_resid),
                        **({} if alpha is None else {"alpha": alpha}),
                        "n": n, "n_params": k, "logLik": m.llf, "AICc": aic + 2 * k * (k + 1) / (n - k - 1),
                        "model": m, "coef": coef, "infinite": infinite, "X": X})
        logger.info("  %s: AIC = %.2f, AICc = %.2f%s", label, aic, results[-1]["AICc"],
                    "" if alpha is None else f", alpha = {alpha:.3g}")
        if alpha is not None and alpha < 1e-5:
            logger.info("  %s: no overdispersion, so this is the same as a Poisson model", label)
    return results


def model_selection_table(results: list) -> pd.DataFrame:
    """Ranked by AICc, which is close to AIC in large samples. weight is the Akaike weight from AICc."""
    tbl = pd.DataFrame([{k: v for k, v in r.items() if k not in ("model", "coef", "infinite", "X")} for r in results])
    tbl = tbl.sort_values("AICc", kind="stable").reset_index(drop=True)
    tbl["deltaAIC"] = tbl["AIC"] - tbl["AIC"].min()
    tbl["deltaAICc"] = tbl["AICc"] - tbl["AICc"].min()
    tbl["weight"] = np.exp(-0.5 * tbl["deltaAICc"])
    tbl["weight"] /= tbl["weight"].sum()
    return tbl


def effect_table(results: list, family: str, best: str) -> pd.DataFrame:
    """Coefficients of every model on the link scale, with Wald 95% CI, and their effect sizes."""
    tables = []
    for r in results:
        m, coef, X, infinite = r["model"], r["coef"], r["X"], r["infinite"]
        t = pd.DataFrame({"label": r["label"], "best": r["label"] == best, "term": X.columns})
        t[["estimate", "std_error", "statistic", "p_value", "ci_low", "ci_high"]] = coef.summary_frame().to_numpy()
        # one SD for a numeric predictor; for a category the contrast with the reference stays as it is
        scale = np.array([1.0 if set(X[c].unique()) <= {0, 1} else X[c].std() for c in X])
        t["estimate_per_sd"] = np.where(X.columns == "Intercept", np.nan, t["estimate"] * scale)
        if family == "Gaussian":
            t["effect_type"] = "standardised_coefficient"
            effect = t[["estimate", "ci_low", "ci_high"]].mul(scale / m.model.endog.std(ddof=1), axis=0)
        else:
            t["effect_type"] = "odds_ratio" if family == "Binomial" else "rate_ratio"
            with np.errstate(over="ignore"):
                effect = np.exp(t[["estimate", "ci_low", "ci_high"]])
        t[["effect_size", "effect_low", "effect_high"]] = effect.to_numpy()
        intercept = t["term"] == "Intercept"
        t.loc[intercept, ["effect_type", "effect_size", "effect_low", "effect_high"]] = [None, np.nan, np.nan, np.nan]
        t["note"] = ""
        if infinite.any():
            t.loc[infinite, "note"] = np.where(t.loc[infinite, "estimate"] > 0, "separation: +infinity", "separation: -infinity")
            t.loc[infinite, [c for c in t.columns if c.startswith(("est", "std", "stat", "p_", "ci", "effect_s", "effect_l", "effect_h"))]] = np.nan
            logger.warning("%s: no finite estimate for %s: a predictor separates zeros from the rest exactly. Its AICc is "
                           "valid, its coefficients are not. Merge levels or use a penalised (Firth) model.",
                           r["label"], list(t.loc[infinite, "term"]))
        tables.append(t)
    return pd.concat(tables, ignore_index=True)


def vif_table(blocks: dict) -> pd.DataFrame:
    """VIF of each predictor; for a category, the generalised VIF to the power 1/df, on the same scale."""
    R = np.linalg.det
    full = pd.concat(blocks.values(), axis=1)
    rows = []
    for p, b in blocks.items():
        other = full.drop(columns=b.columns)
        gvif = 1.0 if other.empty else R(b.corr().to_numpy()) * R(other.corr().to_numpy()) / R(full.corr().to_numpy())
        rows.append({"predictor": p, "df": b.shape[1], "VIF": gvif ** (1 / b.shape[1])})
    return pd.DataFrame(rows)


def quantile_residuals(y, mu, family: str, alpha, scale, seed: int = 1) -> np.ndarray:
    """Randomised quantile residuals: standard normal when the model is right, for every family."""
    if family == "Gaussian":
        return (y - mu) / np.sqrt(scale)
    d = stats.binom(1, mu) if family == "Binomial" else stats.nbinom(1 / alpha, 1 / (1 + alpha * mu))
    low, high = d.cdf(y - 1), d.cdf(y)
    return stats.norm.ppf(np.clip(low + np.random.default_rng(seed).random(len(y)) * (high - low), 1e-12, 1 - 1e-12))


def diagnostics(result: dict, family: str, output_dir: Path) -> pd.DataFrame:
    m, label, alpha = result["model"], result["label"], result.get("alpha")
    y, mu, n, p = m.model.endog, np.asarray(m.fittedvalues), int(m.nobs), m.model.exog.shape[1]
    resid = quantile_residuals(y, mu, family, alpha, m.scale)
    out = {"n": n}
    if family == "NegativeBinomial":
        p0 = (1 + alpha * mu) ** (-1 / alpha)
        out["pearson_dispersion"] = (m.resid_pearson ** 2).sum() / m.df_resid
        out["observed_zeros"], out["expected_zeros"] = (y == 0).sum(), p0.sum()
        if abs(out["pearson_dispersion"] - 1) > max(0.3, 3 * np.sqrt(2 / m.df_resid)):
            logger.warning("Pearson dispersion is %.2f, not near 1: below 1 the intervals are too wide (underdispersion), "
                           "above 1 they are too narrow.", out["pearson_dispersion"])
        if out["observed_zeros"] - p0.sum() > 3 * np.sqrt((p0 * (1 - p0)).sum()):
            logger.warning("%d zeros observed, %.1f expected: consider a zero-inflated model.", out["observed_zeros"], p0.sum())
    h = m.get_hat_matrix_diag(observed=False)
    with np.errstate(divide="ignore", invalid="ignore"):
        cook = np.asarray(m.resid_pearson) ** 2 * h / (p * m.scale * (1 - h) ** 2)
    out["max_cooks_distance"] = np.nanmax(cook)
    out["normality_p"] = stats.shapiro(resid).pvalue if n <= 5000 else np.nan
    out["spread_vs_fitted_p"] = stats.spearmanr(np.abs(resid), mu).pvalue if np.ptp(mu) > 1e-8 else np.nan
    if out["max_cooks_distance"] > 1:
        logger.warning("Row %d of the complete rows drives the fit (Cook's distance %.1f). Check it.",
                       np.nanargmax(cook) + 1, out["max_cooks_distance"])
    for name, problem in (("normality_p", "do not follow the chosen distribution"), ("spread_vs_fitted_p", "change in spread with the fitted value")):
        if out[name] < 0.01:
            logger.warning("Residuals %s (p = %.2g). See diagnostics_%s.png.", problem, out[name], label)

    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    axes[0].scatter(mu, resid, alpha=0.5, s=20)
    axes[0].axhline(0, color="red", linestyle="--")
    axes[0].set(xlabel="Fitted values", ylabel="Quantile residuals", title="Residuals vs fitted")
    (theory, ordered), _ = stats.probplot(resid, dist="norm")
    axes[1].scatter(theory, ordered, alpha=0.5, s=20)
    axes[1].axline((0, 0), slope=1, color="red", linestyle="--")          # where a right model falls
    axes[1].set(xlabel="Normal quantiles", ylabel="Quantile residuals", title="Normal QQ plot")
    fig.suptitle(f"Diagnostics: {label}")
    fig.tight_layout()
    fig.savefig(output_dir / f"diagnostics_{label}.png", dpi=150)
    plt.close(fig)
    return pd.DataFrame({"metric": out.keys(), "value": out.values()})


def run(data_csv: str, response: str, output_dir: Path, predictors: str = None, kind: str = "nested",
        family: str = "auto") -> None:
    log_step(1, "Validate inputs and load data")
    if not Path(data_csv).exists():
        raise InputError(f"Input file not found: {data_csv}")
    data = read_table(data_csv)
    logger.info("Loaded %d rows. Response: %s", len(data), response)
    if predictors is None:
        names, why = [p for p in DEFAULT_PREDICTORS if p in data.columns and p != response], "default predictors found in the data"
    else:
        names, why = [p.strip() for p in predictors.split(",") if p.strip()], "given with --predictors"
    if not names:
        raise InputError(f"No predictors. Pass --predictors with names from: {list(data.columns)}")
    log_decision("predictors", names, why)
    y, blocks = prepare(data, response, names)

    log_step(2, "Define candidate models and family")
    family, why = choose_family(y, family)
    log_decision("family", family, why)
    candidates = build_candidates(names, kind)
    log_decision("n_candidates", len(candidates), f"null + {kind} models")
    if family == "Binomial":
        per_term = min(y.sum(), (1 - y).sum()) / sum(b.shape[1] for b in blocks.values())
        if per_term < 10:
            logger.warning("Only %.1f events per coefficient in the full model (10 or more advised).", per_term)
    vif = vif_table(blocks)
    for v in vif.itertuples():
        if v.VIF > 5:
            logger.warning("VIF of %s is %.1f: its effect cannot be told apart well from the other predictors. "
                           "For x and x^2, subtract the mean of x first.", v.predictor, v.VIF)

    log_step(3, "Fit candidate models")
    results = fit_candidates(y, blocks, candidates, family)

    log_step(4, "Build model selection table")
    tbl = model_selection_table(results)
    best = next(r for r in results if r["label"] == tbl["label"][0])
    logger.info("Model selection table:\n%s", tbl[["label", "AIC", "AICc", "deltaAICc", "weight"]].to_string(index=False))
    log_decision("best_model", best["label"], "lowest AICc")
    close = list(tbl.loc[tbl["deltaAICc"] < 2, "label"][1:])
    if close:
        logger.warning("Within 2 AICc units of the best model, so about equally supported: %s", close)
    effects = effect_table(results, family, best["label"])

    log_step(5, "Summarise best model and save diagnostics")
    output_dir.mkdir(parents=True, exist_ok=True)
    diag = diagnostics(best, family, output_dir)
    for name, table in (("model_selection", tbl), ("effect_sizes", effects), ("vif", vif), ("diagnostics", diag)):
        table.to_csv(output_dir / f"{name}.csv", index=False)
    summary = best["model"].summary()
    summary.tables[1] = best["coef"].summary(xname=list(best["X"].columns), title="Coefficients")      # coefficients of X, not of Q
    summary = str(summary)
    logger.info("Best model: %s\n%s", best["label"], summary)
    (output_dir / "best_model_summary.txt").write_text(summary, encoding="utf-8")
    logger.info("Outputs written to: %s", output_dir)


def main():
    parser = argparse.ArgumentParser(description="Fit and compare candidate GLMs")
    parser.add_argument("data_csv", nargs="?", default="data/processed/data.csv")
    parser.add_argument("response_var", nargs="?", default="richness")
    parser.add_argument("output_dir", nargs="?", default="outputs/stats")
    parser.add_argument("--predictors", default=None, help="Comma-separated predictor columns, in order of entry")
    parser.add_argument("--candidates", choices=["nested", "all"], default="nested")
    parser.add_argument("--family", choices=["auto", "gaussian"], default="auto")
    args = parser.parse_intermixed_args()
    try:
        run(args.data_csv, args.response_var, Path(args.output_dir), args.predictors, args.candidates, args.family)
    except InputError as e:
        logger.error("%s", e)
        sys.exit(1)
    except Exception as e:
        logger.error("Unexpected error: %s\nCheck: the format of the CSV file and the values of the columns used", e)
        raise


if __name__ == "__main__":
    main()
