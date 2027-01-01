#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
validate_model.py
Compute AUC, TSS, Boyce index and calibration for binary predictions, with the ROC curve.
Usage: python validate_model.py <predictions_csv> <output_dir>
Requires: pandas, numpy, sklearn, matplotlib
"""
import logging
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "model-validation-and-uncertainty"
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

import matplotlib.pyplot as plt
from sklearn.metrics import roc_curve

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validation_common import calibration_plot, compute_tss, evaluate, load_predictions  # noqa: E402,F401


def roc_plot(y_true, y_pred, auc_val, output_path):
    fpr, tpr, _ = roc_curve(y_true, y_pred)
    plt.figure(figsize=(5, 5))
    plt.plot(fpr, tpr, label=f"AUC = {auc_val:.3f}", color="steelblue")
    plt.plot([0, 1], [0, 1], "k--")
    plt.xlabel("False Positive Rate"); plt.ylabel("True Positive Rate")
    plt.title("ROC Curve"); plt.legend()
    plt.tight_layout()
    plt.savefig(output_path, dpi=150)
    plt.close()

def main():
    pred_file = sys.argv[1] if len(sys.argv) > 1 else "outputs/predictions.csv"
    output_dir = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("outputs/validation")

    log_step(1, "Load predictions")
    y, p = load_predictions(pred_file, logger)
    output_dir.mkdir(parents=True, exist_ok=True)

    log_step(2, "Compute metrics")
    log_decision("threshold_method", "MaxTSS", "maximises sensitivity + specificity")
    metrics = evaluate(y, p, logger)
    metrics.to_csv(output_dir / "performance_metrics.csv", index=False)

    log_step(3, "Generate diagnostic plots")
    calibration_plot(y, p, output_dir / "calibration_plot.png")
    roc_plot(y, p, float(metrics["value"][0]), output_dir / "roc_curve.png")
    logger.info("Outputs written to: %s", output_dir)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.error("Validation failed: %s\nCheck: the predictions table and write permission in the output folder.", e)
        sys.exit(1)
