#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
glm_pipeline.py
Fit candidate GLMs, check assumptions, model selection.
Usage: python glm_pipeline.py <data_csv> <response_var> <output_dir> [--predictors a,b,c]

Candidate models are nested in the order given: null, a, a + b, a + b + c.
Without --predictors, whichever of group, elevation and forest_cover exist are used.
Family: Binomial for a 0/1 response, otherwise Negative Binomial.
Requires: pandas, numpy, statsmodels, scipy, matplotlib, seaborn
"""
import argparse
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

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
import statsmodels.api as sm
import matplotlib.pyplot as plt
import scipy.stats as stats
from scipy import optimize


def vif_check(df: pd.DataFrame, predictors: list) -> pd.DataFrame:
    """Compute VIF for each predictor via auxiliary regressions."""
    from statsmodels.stats.outliers_influence import variance_inflation_factor
    X = sm.add_constant(df[predictors].dropna())
    vif_data = pd.DataFrame({
        "predictor": predictors,
        "VIF": [variance_inflation_factor(X.values, i+1) for i in range(len(predictors))]
    }).sort_values("VIF", ascending=False)
    return vif_data

DEFAULT_PREDICTORS = ["group", "elevation", "forest_cover"]


def build_candidates(data: pd.DataFrame, response: str, predictors: list) -> dict:
    """Nested candidate formulas: null, then one more predictor each time."""
    def term(col):
        name = col if col.isidentifier() else f"Q({col!r})"
        return name if pd.api.types.is_numeric_dtype(data[col]) else f"C({name})"

    lhs = response if response.isidentifier() else f"Q({response!r})"
    terms = [term(p) for p in predictors]
    candidates = {"null": f"{lhs} ~ 1"}
    for i in range(1, len(terms) + 1):
        candidates[f"model{i}"] = f"{lhs} ~ " + " + ".join(terms[:i])
    return candidates


def choose_family(response: pd.Series):
    """Return (family name, reason) for the response."""
    y = response.dropna()
    if set(y.unique()) <= {0, 1}:
        return "Binomial", "response is binary (0/1)"
    if (y < 0).any() or (y % 1 != 0).any():
        return "Gaussian", "response is not a count (negative or decimal values)"
    return "NegativeBinomial", "count response; dispersion is estimated for each model"


def fit_negative_binomial(formula: str, data: pd.DataFrame):
    """GLM with the maximum-likelihood dispersion (alpha). Returns (model, alpha)."""
    def fit(log_alpha):
        return smf.glm(formula, data=data,
                       family=sm.families.NegativeBinomial(alpha=float(np.exp(log_alpha)))).fit(disp=0)

    best = optimize.minimize_scalar(lambda a: -fit(a).llf, bounds=(np.log(1e-6), np.log(1e3)),
                                    method="bounded", options={"xatol": 1e-4})
    return fit(best.x), float(np.exp(best.x))


def fit_candidates(data: pd.DataFrame, response: str, candidates: dict, family: str) -> list:
    results = []
    for label, formula_str in candidates.items():
        try:
            if family == "NegativeBinomial":
                m, alpha = fit_negative_binomial(formula_str, data)
                extra = 1                       # alpha is an estimated parameter too
            else:
                m, alpha = smf.glm(formula_str, data=data, family=getattr(sm.families, family)()).fit(disp=0), None
                extra = 1 if family == "Gaussian" else 0
            aic = -2 * m.llf + 2 * (m.df_model + 1 + extra)
            row = {"label": label, "formula": formula_str, "AIC": aic,
                   "deviance": m.deviance, "df_resid": m.df_resid, "model": m}
            if alpha is not None:
                row["alpha"] = alpha
            results.append(row)
            logger.info("  %s: AIC = %.2f%s", label, aic, "" if alpha is None else f", alpha = {alpha:.3g}")
        except Exception as e:
            logger.error(
                "Unexpected error in fit_candidates [%s]: %s\n"
                "Probable cause: invalid formula, missing columns, or incompatible family\n"
                "Check: column names in the CSV and defined formula\n"
                "Previous skill: data-cleaning",
                label, e
            )
    return results

def model_selection_table(results: list) -> pd.DataFrame:
    tbl = pd.DataFrame([{k: v for k, v in r.items() if k != "model"} for r in results])
    tbl = tbl.sort_values("AIC").reset_index(drop=True)
    tbl["deltaAIC"] = tbl["AIC"] - tbl["AIC"].min()
    tbl["weight"]   = np.exp(-0.5 * tbl["deltaAIC"])
    tbl["weight"]  /= tbl["weight"].sum()
    return tbl

def diagnostic_plots(model, label: str, output_dir: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4))
    # Residuals vs fitted
    fitted = model.fittedvalues
    resid  = model.resid_pearson
    axes[0].scatter(fitted, resid, alpha=0.5, s=20)
    axes[0].axhline(0, color="red", linestyle="--")
    axes[0].set_xlabel("Fitted values"); axes[0].set_ylabel("Pearson residuals")
    axes[0].set_title("Residuals vs Fitted")
    # QQ plot
    stats.probplot(resid, dist="norm", plot=axes[1])
    axes[1].set_title("QQ Plot of Pearson Residuals")
    fig.suptitle(f"Diagnostics: {label}")
    plt.tight_layout()
    plt.savefig(output_dir / f"diagnostics_{label}.png", dpi=150)
    plt.close()

def main():
    parser = argparse.ArgumentParser(description="Fit and compare candidate GLMs")
    parser.add_argument("data_csv", nargs="?", default="data/processed/data.csv")
    parser.add_argument("response_var", nargs="?", default="richness")
    parser.add_argument("output_dir", nargs="?", default="outputs/stats")
    parser.add_argument("--predictors", default=None,
                        help="Comma-separated predictor columns, in order of entry")
    args = parser.parse_intermixed_args()
    data_file, response_var, output_dir = args.data_csv, args.response_var, Path(args.output_dir)

    log_step(1, "Validate inputs and load data")
    if not Path(data_file).exists():
        logger.error(
            "Input file not found: %s\n"
            "Probable cause: incorrect path or file not yet generated\n"
            "Check: the data_csv argument and working directory\n"
            "Previous skill: data-cleaning",
            data_file
        )
        sys.exit(1)

    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        dat = pd.read_csv(data_file)
    except Exception as e:
        logger.error(
            "Unexpected error in load data: %s\n"
            "Probable cause: malformed CSV file or insufficient permissions\n"
            "Check: encoding and structure of the CSV file\n"
            "Previous skill: data-cleaning",
            e
        )
        raise

    logger.info("Loaded %d rows. Response: %s", len(dat), response_var)

    if response_var not in dat.columns:
        logger.error(
            "Response variable '%s' not found in columns: %s\n"
            "Probable cause: incorrect response variable name\n"
            "Check: CSV header and the response_var argument\n"
            "Previous skill: data-cleaning",
            response_var, list(dat.columns)
        )
        sys.exit(1)

    n_missing = dat[response_var].isna().sum()
    if n_missing > 0:
        log_warn_msg = (
            "Response variable '%s' has %d missing values (%.1f%%). "
            "Those rows will be dropped."
        )
        logger.warning(log_warn_msg, response_var, n_missing, 100 * n_missing / len(dat))

    log_step(2, "Define candidate models and family")
    if args.predictors is None:
        predictors = [p for p in DEFAULT_PREDICTORS if p in dat.columns and p != response_var]
        why = "default predictors found in the data"
    else:
        predictors = [p.strip() for p in args.predictors.split(",") if p.strip()]
        why = "given with --predictors"
    unknown = [p for p in predictors if p not in dat.columns]
    if unknown or not predictors:
        logger.error(
            "No usable predictors. Not found in the data: %s\n"
            "Probable cause: the data has none of the default columns %s, or a name is misspelled\n"
            "Check: pass --predictors with names from: %s\n"
            "Previous skill: data-cleaning",
            unknown or "none given", DEFAULT_PREDICTORS, list(dat.columns)
        )
        sys.exit(1)
    log_decision("predictors", predictors, why)

    candidates = build_candidates(dat, response_var, predictors)
    # AIC compares models only on the same rows, so incomplete rows leave every model
    n_before = len(dat)
    dat = dat.dropna(subset=[response_var, *predictors])
    if len(dat) < n_before:
        logger.warning("%d rows with missing response or predictors were dropped from all models.", n_before - len(dat))
    family, family_why = choose_family(dat[response_var])
    log_decision("family", family, family_why)
    log_decision("n_candidates", len(candidates), "null + nested models of increasing complexity for AIC comparison")

    log_step(3, "Fit candidate models")
    logger.info("Fitting candidate models:")
    results = fit_candidates(dat, response_var, candidates, family)

    if not any(r["label"] != "null" for r in results):
        logger.error(
            "No model with predictors could be fitted.\n"
            "Probable cause: insufficient data or predictors with NA in all rows\n"
            "Check: data completeness and candidate formulas\n"
            "Previous skill: data-cleaning"
        )
        sys.exit(1)

    log_step(4, "Build model selection table")
    try:
        tbl = model_selection_table(results)
        logger.info("Model selection table:\n%s", tbl[['label','AIC','deltaAIC','weight']].to_string(index=False))
        tbl.drop(columns=["model"], errors="ignore").to_csv(output_dir / "model_selection.csv", index=False)
    except Exception as e:
        logger.error(
            "Unexpected error in model selection table: %s\n"
            "Probable cause: no model fitted successfully\n"
            "Check: fitting step for previous error messages\n"
            "Previous skill: biostatistics-workbench (fitting)",
            e
        )
        raise

    log_step(5, "Summarise best model and save diagnostics")
    try:
        best_result = min(results, key=lambda x: x["AIC"])
        best_model  = best_result["model"]
        log_decision("best_model", best_result["label"], "lowest AIC among converged candidates")
        logger.info("Best model: %s (AIC = %.2f)", best_result["label"], best_result["AIC"])
        logger.info(str(best_model.summary()))
        (output_dir / "best_model_summary.txt").write_text(str(best_model.summary()))

        diagnostic_plots(best_model, best_result["label"], output_dir)
        logger.info("Outputs written to: %s", output_dir)
    except Exception as e:
        logger.error(
            "Unexpected error in best model summary/diagnostics: %s\n"
            "Probable cause: invalid model object or directory without write permission\n"
            "Check: output_dir and the selected model\n"
            "Previous skill: biostatistics-workbench (fitting)",
            e
        )
        raise

if __name__ == "__main__":
    main()
