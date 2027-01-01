#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
spatial_cv.py
Spatial block folds for cross-validation. No R version: in R use blockCV::cv_spatial.
Usage: python spatial_cv.py <points_with_env_csv> <output_dir> [n_folds] [block_size_km]
Requires: pandas, numpy, matplotlib; predictive_common.py beside it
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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from predictive_common import LAT_NAMES, LON_NAMES, RESPONSES, not_predictor, number, read_table

KM_PER_DEG = np.radians(1) * 6371.0072


def find_coordinate(df, names, label):
    found = [c for c in df.columns if c.lower() in names]
    if len(found) != 1:
        raise ValueError(f"{len(found)} {label} columns found {found}. Keep exactly one, in degrees, named "
                         f"decimal{label.capitalize()} or {label}")
    if not pd.api.types.is_numeric_dtype(df[found[0]]):
        raise ValueError(f"'{found[0]}' has values that are not numbers. Use a decimal point, not a comma")
    return found[0]


def block_ids(lon, lat, block_size_km):
    """Square blocks. Each row of blocks gets its own degree width, because degrees shrink towards the poles.
    Columns start after the widest gap in longitude, so points on both sides of the 180 meridian stay together."""
    step = block_size_km / KM_PER_DEG
    row = ((lat - lat.min()) // step).astype(int)
    width = step / np.cos(np.radians(np.minimum(lat.min() + (row + 0.5) * step, 89.9)))
    east = np.sort(lon)
    start = np.roll(east, -1)[np.argmax(np.diff(east, append=east[0] + 360))]
    col = ((lon - start) % 360 // width).astype(int)
    return np.unique(np.column_stack([row, col]), axis=0, return_inverse=True)[1].ravel()


def allocate_blocks(counts, k):
    """Fold (1..k) of each block. counts: points per block (rows) and class (columns).
    First every fold gets each class, then each block goes where its classes are least represented."""
    share = counts / counts.sum(axis=0)
    order = list(np.argsort(-share.sum(axis=1), kind="stable"))
    start = [[b] for b in order if (counts[b] > 0).all()][:k]
    if len(start) < k:
        single = [[b for b in order if counts[b, c] > 0 and [b] not in start] for c in range(counts.shape[1])]
        start += [list(bs) for bs in zip(*single)][:k - len(start)]
    if len(start) < k:
        return None
    fold, load = np.zeros(len(counts), int), np.zeros((k, counts.shape[1]))
    for f, blocks in enumerate(start):
        fold[blocks] = f + 1
        load[f] = share[blocks].sum(axis=0)
    for b in order:
        if fold[b] == 0:
            f = int(np.argmin(load @ share[b]))
            fold[b] = f + 1
            load[f] += share[b]
    return fold


def assign_spatial_blocks(df, lon_col, lat_col, block_size_km, n_folds, response=None):
    """Returns the block and the fold of each point. Every fold holds presences and absences."""
    block = block_ids(df[lon_col].to_numpy(float), df[lat_col].to_numpy(float), block_size_km)
    y = np.ones(len(df), int) if response is None else df[response].to_numpy(int)
    counts = np.column_stack([np.bincount(block, weights=y == v) for v in np.unique(y)])
    fold = allocate_blocks(counts, n_folds)
    if fold is None:
        raise ValueError(f"{len(counts)} blocks of {block_size_km:g} km, with points of each class in "
                         f"{(counts > 0).sum(axis=0).tolist()} of them, cannot give {n_folds} folds with every class. "
                         "Use fewer folds, or smaller blocks that still exceed the autocorrelation range")
    return pd.Series(block + 1, df.index), pd.Series(fold[block], df.index)


def autocorrelation_range(lon, lat, y, n_perm=199):
    """Approximate distance (km) at which two points stop being alike in y (0/1), or None if they are not more alike
    than chance (permutation test, 5%). The second value is True if the range is longer than the distances compared.
    Uses the same number of points of each class, 100 to 400 where there are as many, and never the block size."""
    rng = np.random.default_rng(42)
    smaller = min((y == 0).sum(), (y == 1).sum())
    if smaller < 10:
        return None, False
    size = int(np.clip(smaller, 100, 400))
    pick = np.concatenate([rng.permutation(np.flatnonzero(y == v))[:size] for v in (0, 1)])
    lon, lat, z = np.radians(lon[pick]), np.radians(lat[pick]), (y[pick] - y[pick].mean()) / y[pick].std()
    i, j = np.triu_indices(len(z), 1)
    h = np.sin((lat[i] - lat[j]) / 2) ** 2 + np.cos(lat[i]) * np.cos(lat[j]) * np.sin((lon[i] - lon[j]) / 2) ** 2
    km = 2 * np.degrees(np.arcsin(np.sqrt(np.minimum(h, 1)))) * KM_PER_DEG
    order = np.argsort(km)
    order = order[km[order] <= km.max() / 2]
    i, j, km = i[order], j[order], km[order]
    if km[-1] == 0:
        return None, False

    # 14 distance classes: few pairs in the near ones, more in the far ones
    start = np.unique(np.geomspace(max(30, len(km) * 0.002), len(km), 15).astype(int))
    start = np.r_[0, start[start < len(km)]]
    n = np.diff(start, append=len(km))

    def class_mean(v):
        return np.add.reduceat(v, start) / n
    distance, alike = class_mean(km), class_mean(z[i] * z[j])
    shuffled = []
    for _ in range(n_perm):
        s = rng.permutation(z)
        shuffled.append(class_mean(s[i] * s[j]))
    shuffled = np.array(shuffled)

    # Test: highest standard score of all pairs up to each distance
    scores = np.cumsum((np.vstack([alike, shuffled]) - shuffled.mean(axis=0)) * n, axis=1)
    scores = (scores / np.sqrt(np.cumsum((n * shuffled.std(axis=0)) ** 2))).max(axis=1)
    if np.mean(scores >= scores[0]) > 0.05:
        return None, False

    # Range: the spherical model that best follows the similarity of the classes
    ranges, fit = np.geomspace(max(1.05 * distance[0], km[-1] / 500), km[-1], 60), []
    for r in ranges:
        d = np.minimum(distance / r, 1)
        c = np.cov(1 - 1.5 * d + 0.5 * d ** 3, alike, aweights=n)
        fit.append(c[0, 1] / np.sqrt(c[0, 0] * c[1, 1]))
    best = int(np.argmax(fit))
    return ranges[best], best == len(ranges) - 1


def collinearity_report(df: pd.DataFrame, predictors: list, r_thresh=0.7) -> pd.DataFrame:
    cor = df[predictors].corr(method="spearman").abs()
    pairs = []
    for i in range(len(predictors)):
        for j in range(i+1, len(predictors)):
            r = cor.iloc[i, j]
            if r > r_thresh:
                pairs.append({"var1": predictors[i], "var2": predictors[j], "spearman_r": round(r, 4)})
    out = pd.DataFrame(pairs, columns=["var1", "var2", "spearman_r"])
    return out.sort_values("spearman_r", ascending=False) if not out.empty else out


def main():
    data_file     = sys.argv[1] if len(sys.argv) > 1 else "data/processed/points_with_env.csv"
    output_dir    = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputs/cv")
    try:
        n_folds       = number(sys.argv[3], "n_folds") if len(sys.argv) > 3 else 5
        block_size_km = number(sys.argv[4], "block_size_km") if len(sys.argv) > 4 else 300.0
        if not 2 <= n_folds < np.inf or n_folds != int(n_folds) or not 0 < block_size_km < np.inf:
            raise ValueError("n_folds must be a whole number, 2 or more, and block_size_km must be above 0")
        n_folds = int(n_folds)
        if not Path(data_file).exists():
            raise FileNotFoundError(f"input not found: {data_file}. Create it with stack_and_extract "
                                    "(skill species-distribution-modeling)")
        log_decision("n_folds", n_folds, "Number of spatial folds")
        log_decision("block_size_km", block_size_km, "Side of the square blocks; must exceed the autocorrelation range")

        log_step(1, "Loading point data with environmental predictors")
        dat, n_unnamed = read_table(data_file)
        if n_unnamed:
            logger.warning("Left out, no column name: %d column(s), probably row numbers.", n_unnamed)
        lon_col, lat_col = find_coordinate(dat, LON_NAMES, "longitude"), find_coordinate(dat, LAT_NAMES, "latitude")
        logger.info("%d records; coordinates: '%s', '%s'", len(dat), lon_col, lat_col)
        if "cv_fold" in dat.columns:
            logger.warning("The cv_fold column of the input is replaced.")
        missing = dat[[lon_col, lat_col]].isna().any(axis=1)
        if missing.any():
            logger.warning("%d records without coordinates dropped: they cannot be placed in a block.", missing.sum())
            dat = dat[~missing].copy()
        if dat.empty:
            raise ValueError("no record has coordinates")
        if not (dat[lon_col].between(-180, 180) & dat[lat_col].between(-90, 90)).all():
            raise ValueError(f"'{lon_col}'/'{lat_col}' are not degrees. Convert them to longitude/latitude (WGS84)")
        response = next((c for r in RESPONSES for c in dat.columns if c.lower() == r), None)
        if response is None:
            logger.warning("No 'pa' or 'presence' column: folds are balanced by number of points only.")
        elif not dat[response].isin([0, 1]).all():
            raise ValueError(f"'{response}' must be 0 or 1 in every row. Correct or remove the other values")
        elif dat[response].nunique() == 1:
            logger.warning("'%s' has one value only: add absences or background points before fitting.", response)

        log_step(2, "Assigning spatial blocks and CV fold labels")
        dat["cv_block"], dat["cv_fold"] = assign_spatial_blocks(dat, lon_col, lat_col, block_size_km, n_folds, response)

        log_step(3, "Checking folds and block size")
        fold_summary = dat.groupby("cv_fold").agg(n_blocks=("cv_block", "nunique"), n=("cv_block", "size"))
        if response:
            fold_summary["n_presence"] = dat.groupby("cv_fold")[response].sum()
            if fold_summary["n_presence"].min() < 10:
                logger.warning("A fold has fewer than 10 presences: its performance estimate will be unstable.")
        if fold_summary["n"].max() > 3 * fold_summary["n"].min():
            logger.warning("Fold sizes are very different (min=%d, max=%d). Consider smaller blocks or fewer folds.",
                           fold_summary["n"].min(), fold_summary["n"].max())
        logger.info("Folds (blocks of %g km):\n%s", block_size_km, fold_summary.to_string())
        if response and dat[response].nunique() == 2:
            reach, longer = autocorrelation_range(dat[lon_col].to_numpy(float), dat[lat_col].to_numpy(float),
                                                  dat[response].to_numpy(float))
            if reach is None:
                logger.warning("Autocorrelation of '%s': not detected / low power. This does not show that the blocks are "
                               "large enough. Measure the range with blockCV::cv_spatial_autocor in R, or with a "
                               "variogram of model residuals.", response)
            else:
                logger.info("Autocorrelation range of '%s': %s %.0f km (may be wrong by a factor of 2)", response,
                            "at least" if longer else "about", reach)
                if reach > block_size_km:
                    logger.warning("Blocks of %g km are smaller than the autocorrelation range: folds are not independent "
                                   "and performance will look too good. Use larger blocks; confirm the range with "
                                   "blockCV::cv_spatial_autocor or a variogram of model residuals.", block_size_km)
        else:
            logger.warning("Block size not compared with the autocorrelation range: it needs a 0/1 response.")
        output_dir.mkdir(parents=True, exist_ok=True)
        dat.to_csv(output_dir / "data_with_cv_folds.csv", index=False)

        log_step(4, "Running collinearity screening on predictors")
        predictors = [c for c in dat.select_dtypes(include=np.number).columns if not not_predictor(c)]
        cor_pairs = collinearity_report(dat, predictors)
        cor_pairs.to_csv(output_dir / "high_correlation_pairs.csv", index=False)
        logger.info("Pairs with Spearman |r| > 0.7: %d\n%s", len(cor_pairs),
                    cor_pairs.to_string(index=False) if len(cor_pairs) else "")

        log_step(5, "Generating spatial CV fold map plot")
        fig, ax = plt.subplots(figsize=(8, 6))
        scatter = ax.scatter(dat[lon_col], dat[lat_col], c=dat["cv_fold"], cmap="tab10" if n_folds <= 10 else "viridis",
                             s=15, alpha=0.7)
        plt.colorbar(scatter, ax=ax, label="CV Fold", ticks=range(1, n_folds + 1))
        ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
        ax.set_title(f"Spatial CV: {n_folds} folds, blocks of {block_size_km:g} km")
        plt.tight_layout()
        plt.savefig(output_dir / "cv_fold_map.png", dpi=150)
        plt.close(fig)
        logger.info("Outputs written to: %s", output_dir)
    except Exception as e:
        logger.error("Spatial CV stopped: %s", e)
        sys.exit(1)

if __name__ == "__main__":
    main()
