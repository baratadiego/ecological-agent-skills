#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
collinearity_check.py
Correlated pairs (|r| > 0.7) and stepwise VIF. Same rules as collinearity_check.R.
Usage: python collinearity_check.py <env_matrix_csv> <output_dir> [vif_threshold]
Requires: pandas, numpy; predictive_common.py beside it
"""
import logging
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "predictive-modeling-best-practices"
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
from predictive_common import not_predictor, number, read_table

R_LIMIT = 0.7


def load_predictors(path):
    """Numeric predictor columns, rows complete. Everything left out is logged."""
    env, n_unnamed = read_table(path)
    if n_unnamed:
        logger.warning("Left out, no column name: %d column(s), probably row numbers.", n_unnamed)
    other = [c for c in env.columns if not_predictor(c)]
    if other:
        logger.warning("Left out, not predictors: %s. Rename a column if it is a predictor.", ", ".join(other))
    env = env.drop(columns=other)
    empty = [c for c in env.columns if env[c].isna().all()]
    if empty:
        raise ValueError(f"columns without any value: {', '.join(empty)}. Remove them or extract them again")
    text = [c for c in env.columns if not pd.api.types.is_numeric_dtype(env[c])]
    mixed = [c for c in text if pd.to_numeric(env[c], errors="coerce").notna().any()]
    if mixed:
        raise ValueError(f"columns that mix numbers and text: {', '.join(mixed)}. Correct the text values")
    if text:
        logger.warning("Left out, not numeric: %s", ", ".join(text))
    env = env.drop(columns=text)
    if np.isinf(env.to_numpy(float)).any():
        raise ValueError("infinite values in the table. Replace them with the true value or leave the cell empty")
    n_na, n_all = env.isna().sum(), len(env)
    env = env.dropna()
    if len(env) < n_all:
        logger.warning("%d of %d rows dropped for missing values (%s)", n_all - len(env), n_all,
                       ", ".join(f"{c}: {n}" for c, n in n_na[n_na > 0].items()))
    if env.shape[1] < 2:
        raise ValueError(f"{env.shape[1]} numeric predictor found; at least 2 are needed")
    if len(env) < env.shape[1] + 2:
        raise ValueError(f"{len(env)} complete rows for {env.shape[1]} predictors. Use more rows, or remove the "
                         "columns with most missing values")
    return env


def vif(cor):
    """VIF = diagonal of the inverse correlation matrix; infinite for predictors in an exact linear relation."""
    val, vec = np.linalg.eigh(cor)
    exact = val < 1e-10
    out = (vec[:, ~exact] ** 2 / val[~exact]).sum(axis=1)
    out[(vec[:, exact] ** 2 > 1e-12).any(axis=1)] = np.inf
    return out


def stepwise(cor, threshold):
    """Drop the highest VIF until all are <= threshold. On a tie the later column goes."""
    keep, dropped = list(range(len(cor))), {}
    while True:
        v = vif(cor[np.ix_(keep, keep)])
        if v.max() <= threshold:
            return keep, v, dropped
        worst = np.flatnonzero(v >= v.max() * (1 - 1e-8))[-1]
        dropped[keep[worst]] = (len(dropped) + 1, v[worst])
        del keep[worst]


def main():
    args = sys.argv[1:]
    env_file   = args[0] if len(args) >= 1 else "data/processed/env_matrix.csv"
    output_dir = Path(args[1] if len(args) >= 2 else "outputs")
    try:
        threshold = number(args[2], "vif_threshold") if len(args) >= 3 else 5.0
        if not 1 < threshold < np.inf:
            raise ValueError(f"vif_threshold must be a number above 1 (usual values: 5 or 10), not {threshold}")
        if not Path(env_file).exists():
            raise FileNotFoundError(f"input not found: {env_file}. Create it with stack_and_extract "
                                    "(skill species-distribution-modeling)")
        log_decision("vif_threshold", threshold, "A predictor is removed while its VIF is above this value")

        log_step(1, "Load environmental predictor matrix")
        env = load_predictors(env_file)
        constant = [c for c in env.columns if env[c].max() == env[c].min()]
        if constant:
            logger.warning("Removed, same value in every row: %s", ", ".join(constant))
        names = [c for c in env.columns if c not in constant]
        row_number = [c for c in names if (env[c].sort_values().diff().dropna() == 1).all()]
        if row_number:
            logger.warning("Looks like a row number, not a predictor: %s. Remove it from the table if so.",
                           ", ".join(row_number))
        if not names:
            raise ValueError("every predictor is constant")
        logger.info("Predictors: %d | Rows: %d", len(names), len(env))
        if len(env) < 30:
            logger.warning("Only %d rows: correlations and VIF are unstable below 30.", len(env))

        log_step(2, "Compute pairwise Pearson correlations")
        cor = np.atleast_2d(np.corrcoef(env[names].to_numpy(float), rowvar=False))
        pairs = pd.DataFrame([(names[i], names[j], round(cor[i, j], 4)) for i in range(len(names))
                              for j in range(i + 1, len(names)) if abs(cor[i, j]) > R_LIMIT],
                             columns=["var1", "var2", "r"])
        pairs = pairs.sort_values("r", key=abs, ascending=False, kind="stable")
        logger.info("Pairs with |r| > %g: %d\n%s", R_LIMIT, len(pairs),
                    pairs.to_string(index=False) if len(pairs) else "")

        log_step(3, "VIF stepwise predictor reduction")
        keep, v, dropped = stepwise(cor, threshold)
        selected = [names[i] for i in keep]
        for i, (step, value) in dropped.items():
            logger.info("Removed %d: '%s' (VIF = %.4g)", step, names[i], value)
        log_decision("selected_predictors", ", ".join(selected), f"all VIF <= {threshold:g}")
        if dropped:
            logger.warning("%d predictors removed by VIF. Check that none is ecologically important.", len(dropped))
        left = pairs[pairs["var1"].isin(selected) & pairs["var2"].isin(selected)]
        if len(left):
            logger.warning("Selected predictors that still have |r| > %g: %s. Keep one of each pair.", R_LIMIT,
                           "; ".join(left["var1"] + " ~ " + left["var2"]))

        log_step(4, "Write collinearity outputs")
        off = np.abs(cor - np.diag(np.diag(cor)))
        report = pd.DataFrame({
            "variable": names, "VIF": vif(cor).round(4), "max_abs_r": off.max(axis=1).round(4),
            "decision": ["remove" if i in dropped else "keep" for i in range(len(names))],
            "step": pd.array([dropped.get(i, (None,))[0] for i in range(len(names))], dtype="Int64"),
            "VIF_when_removed": [round(dropped[i][1], 4) if i in dropped else np.nan for i in range(len(names))]})
        report = pd.concat([report, pd.DataFrame({"variable": constant, "decision": "remove (constant)"})])
        output_dir.mkdir(parents=True, exist_ok=True)
        report.to_csv(output_dir / "collinearity_report.csv", index=False)
        pairs.to_csv(output_dir / "high_correlation_pairs.csv", index=False)
        pd.DataFrame({"variable": selected, "VIF": v.round(4)}).to_csv(output_dir / "vif_results.csv", index=False)
        (output_dir / "selected_predictors.txt").write_text("\n".join(selected) + "\n", encoding="utf-8")
        logger.info("Outputs written to: %s", output_dir)
    except Exception as exc:
        logger.error("Collinearity check stopped: %s", exc)
        sys.exit(1)


if __name__ == "__main__":
    main()
