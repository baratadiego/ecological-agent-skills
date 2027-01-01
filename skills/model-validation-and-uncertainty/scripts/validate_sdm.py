# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: python validate_sdm.py <predictions_csv> <output_dir>
#
# Arguments:
#   predictions_csv : CSV with columns 'observed' (0/1) and 'predicted' (any scale; probability for calibration)
#   output_dir      : Directory for outputs (created if absent)
#
# Outputs:
#   performance_metrics.csv  - AUC-ROC, MaxTSS and its threshold, Boyce index, calibration slope and intercept
#   calibration_plot.png     - Calibration plot (predicted vs observed rate)
#
# Requires: numpy, pandas, scipy, matplotlib

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validation_common import calibration_plot, evaluate, load_predictions  # noqa: E402

# -- Inline logger ------------------------------------------------------------
SKILL_NAME = "model-validation-and-uncertainty"
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(SKILL_NAME)


def log_decision(variable: str, value: str, reason: str) -> None:
    """Log a methodological decision."""
    logger.info("DECISION | %s = %s | %s", variable, value, reason)


def main():
    args = sys.argv[1:]
    pred_file = args[0] if len(args) >= 1 else "outputs/predictions.csv"
    output_dir = args[1] if len(args) >= 2 else "outputs/validation"

    logger.info("-- STEP 1: Load predictions")
    y, p = load_predictions(pred_file, logger)
    os.makedirs(output_dir, exist_ok=True)

    logger.info("-- STEP 2: Compute metrics")
    log_decision("threshold_method", "MaxTSS", "maximises sensitivity + specificity")
    evaluate(y, p, logger).to_csv(os.path.join(output_dir, "performance_metrics.csv"), index=False)

    logger.info("-- STEP 3: Calibration plot")
    calibration_plot(y, p, os.path.join(output_dir, "calibration_plot.png"))
    logger.info("Validation complete. Outputs in: %s", output_dir)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.error("Validation failed: %s\nCheck: the predictions table and write permission in the output folder.", e)
        sys.exit(1)
