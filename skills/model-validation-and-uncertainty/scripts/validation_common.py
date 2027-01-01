# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Metrics shared by validate_model.py and validate_sdm.py. validate_sdm.R has the same formulas."""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import stats  # noqa: E402


def load_predictions(path, logger):
    """Columns observed (0/1) and predicted as arrays. Stops on anything else."""
    def fail(message):
        logger.error("%s\nPrevious skill: species-distribution-modeling", message)
        sys.exit(1)

    if not os.path.isfile(path):
        fail(f"Predictions file not found: {path}")
    dat = pd.read_csv(path)
    if not {"observed", "predicted"} <= set(dat.columns):
        fail(f"Required columns missing. Expected: observed, predicted. Found: {', '.join(dat.columns)}")
    complete = dat["observed"].notna() & dat["predicted"].notna()
    if not complete.all():
        logger.warning("%d rows with missing values were left out.", int((~complete).sum()))
        dat = dat[complete]
    if not set(dat["observed"]) <= {0, 1}:
        fail("Column 'observed' must hold only 0 and 1.")
    y, p = dat["observed"].to_numpy(int), dat["predicted"].to_numpy(float)
    n1, n0 = int((y == 1).sum()), int((y == 0).sum())
    if n1 == 0 or n0 == 0:
        fail("Both presences (1) and absences or background (0) are needed.")
    logger.info("Presences: %d | Absences or background: %d", n1, n0)
    if min(n1, n0) < 10:
        logger.warning("Fewer than 10 records in one class: the metrics are very uncertain.")
    return y, p


def auc_roc(y, p):
    """Chance that a presence gets a higher value than an absence; ties count half."""
    ranks = stats.rankdata(p)
    n1, n0 = (y == 1).sum(), (y == 0).sum()
    return float((ranks[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def compute_tss(y, p):
    """Highest TSS over all cut-offs, and the cut-off (value >= cut-off = presence)."""
    y, p = np.asarray(y), np.asarray(p, float)
    p1, p0, th = np.sort(p[y == 1]), np.sort(p[y == 0]), np.unique(p)
    tss = np.searchsorted(p0, th) / len(p0) - np.searchsorted(p1, th) / len(p1)
    best = int(np.argmax(tss))
    return float(tss[best]), float(th[best])


def boyce(y, p):
    """Continuous Boyce index (Hirzel et al. 2006): 101 windows, each a tenth of the range wide."""
    low, width = p.min(), np.ptp(p) / 10
    if width == 0:
        return float("nan")
    start = np.linspace(low, low + 9 * width, 101)
    share = [((v[:, None] >= start) & (v[:, None] <= start + width)).mean(axis=0) for v in (p[y == 1], p[y == 0])]
    ok = share[1] > 0
    ratio, middle = share[0][ok] / share[1][ok], start[ok]
    keep = np.r_[True, np.diff(ratio) != 0]
    if keep.sum() < 3:
        return float("nan")
    return float(stats.spearmanr(ratio[keep], middle[keep])[0])


def calibration_line(y, p):
    """Slope and intercept of logit(observed) on logit(predicted): 1 and 0 when the probabilities are right."""
    if (p < 0).any() or (p > 1).any() or np.ptp(p) == 0:
        return float("nan"), float("nan")
    x = np.clip(p, 1e-6, 1 - 1e-6)
    X, b = np.column_stack([np.ones(len(x)), np.log(x / (1 - x))]), np.zeros(2)
    for _ in range(100):
        mu = 1 / (1 + np.exp(-np.clip(X @ b, -500, 500)))
        info = X.T @ (X * (mu * (1 - mu))[:, None])
        if np.linalg.cond(info) > 1e12:                # classes fully separated: no finite answer
            return float("nan"), float("nan")
        step = np.linalg.solve(info, X.T @ (y - mu))
        b += step
        if np.abs(step).max() < 1e-9:
            return float(b[1]), float(b[0])
    return float("nan"), float("nan")


def evaluate(y, p, logger):
    """Table of metrics, with warnings about what the values mean."""
    auc, (tss, threshold), cbi = auc_roc(y, p), compute_tss(y, p), boyce(y, p)
    slope, intercept = calibration_line(y, p)
    logger.info("AUC %.4f | maximum TSS %.4f at %.4g | Boyce %.3f | calibration slope %.3f, intercept %.3f",
                auc, tss, threshold, cbi, slope, intercept)
    if auc < 0.7:
        logger.warning("AUC = %.3f is below 0.70: poor discrimination.", auc)
    if (p < 0).any() or (p > 1).any():
        logger.warning("Predictions outside [0, 1] are not probabilities: calibration was not computed.")
    logger.info("The maximum TSS was chosen on these same data, so it is optimistic. "
                "If the zeros are background points, calibration has no meaning: prefer the Boyce index.")
    return pd.DataFrame({"metric": ["AUC-ROC", "MaxTSS", "Threshold_MaxTSS", "Boyce", "Calibration_slope",
                                    "Calibration_intercept"],
                         "value": [round(auc, 4), round(tss, 4), float(f"{threshold:.6g}"), round(cbi, 4),
                                   round(slope, 4), round(intercept, 4)]})


def calibration_plot(y_true, y_pred, output_path, n_bins=10):
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred, float)
    inside = (y_pred >= 0) & (y_pred <= 1)
    y_true, y_pred = y_true[inside], y_pred[inside]
    bins = np.clip((y_pred * n_bins).astype(int), 0, n_bins - 1)
    used = np.unique(bins)
    counts = np.array([(bins == b).sum() for b in used])
    mean_pred = [y_pred[bins == b].mean() for b in used]
    observed = [y_true[bins == b].mean() for b in used]
    fig, ax = plt.subplots(figsize=(6, 5))
    ax.plot([0, 1], [0, 1], "k--", label="Perfect calibration")
    points = ax.scatter(mean_pred, observed, c=counts, cmap="Blues", s=80, edgecolor="navy", zorder=3)
    ax.plot(mean_pred, observed, color="steelblue")
    fig.colorbar(points, ax=ax, label="n per bin")
    ax.set(xlabel="Mean predicted probability", ylabel="Observed rate", title="Calibration Plot", xlim=(0, 1), ylim=(0, 1))
    ax.legend()
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
