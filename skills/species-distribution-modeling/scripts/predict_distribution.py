# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""predict_distribution.py — Project a fitted SDM onto a predictor stack.

Usage: python predict_distribution.py <model_pkl> <predictor_tif> <output_dir> [--threshold P10] [--scenario current]

model_pkl is the ensemble_models.pkl written by sdm_pipeline.py. By default the
threshold method chosen when fitting is used.

Outputs:
    suitability_{scenario}.tif   Continuous suitability [0,1]
    binary_{scenario}.tif        Binary presence/absence
    mess_{scenario}.tif          Multivariate environmental similarity
    prediction_summary.csv       Area statistics
"""

import logging
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "species-distribution-modeling"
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


import argparse
import csv
import pickle

import numpy as np

try:
    import rasterio
except ImportError:
    logger.error("rasterio not installed. Run: pip install rasterio")
    sys.exit(1)

from sdm_common import THRESHOLD_METHODS, cell_areas_km2, mess, predict_ensemble, suitable_area


def main() -> None:
    # ── Arguments ─────────────────────────────────────────────────────────────
    parser = argparse.ArgumentParser(description="SDM suitability prediction")
    parser.add_argument("model_pkl",      help="Path to trained model (.pkl or .joblib)")
    parser.add_argument("predictor_tif",  help="Multi-band GeoTIFF predictor stack")
    parser.add_argument("output_dir",     help="Directory for outputs")
    parser.add_argument("--threshold", default=None, choices=THRESHOLD_METHODS,
                        help="Threshold for the binary map (default: the one chosen when fitting)")
    parser.add_argument("--scenario", default="current",
                        help="Label appended to output filenames")
    args = parser.parse_args()

    log_decision("scenario", args.scenario, "Embedded in output filenames")

    # ── Precondition checks ───────────────────────────────────────────────────
    if not Path(args.model_pkl).exists():
        logger.error(
            "Model file not found: %s\n"
            "  Probable cause: sdm_pipeline.py nao foi executado ou falhou.\n"
            "  Previous skill que deveria ter produzido este input: species-distribution-modeling",
            args.model_pkl,
        )
        sys.exit(1)

    if not Path(args.predictor_tif).exists():
        logger.error(
            "Predictor stack not found: %s\n"
            "  Probable cause: stack nao preparado.\n"
            "  Previous skill que deveria ter produzido este input: species-distribution-modeling (stack_and_extract)",
            args.predictor_tif,
        )
        sys.exit(1)

    Path(args.output_dir).mkdir(parents=True, exist_ok=True)

    # ── Step 1: Load model ────────────────────────────────────────────────────
    log_step(1, "Loading model")
    try:
        if args.model_pkl.endswith(".joblib"):
            import joblib
            model_obj = joblib.load(args.model_pkl)
        else:
            with open(args.model_pkl, "rb") as f:
                model_obj = pickle.load(f)
        logger.info("Model loaded: %s", type(model_obj).__name__)
    except Exception as e:
        logger.error(
            "Failed to load modelo: %s\n"
            "  Probable cause: corrupted file ou versao incompativel do sklearn.\n"
            "  Check: o modelo foi salvo com a mesma versao do sklearn.",
            e,
        )
        raise

    # A dict with 'model' (one fitted model) is also accepted
    models = model_obj.get("models") or {"model": model_obj["model"]} if isinstance(model_obj, dict) else None
    thresholds = model_obj.get("threshold_values") if models else None
    feat_names = model_obj.get("feature_names") if models else None
    if not thresholds or not feat_names:
        logger.error("The model file lacks 'feature_names' or 'threshold_values', so it cannot be projected safely.\n"
                     "  Check: refit with sdm_pipeline.py and use its ensemble_models.pkl.")
        sys.exit(1)
    weights = model_obj.get("weights") or {a: 1 / len(models) for a in models}
    method = args.threshold or model_obj.get("threshold_method", "P10")
    thresh = float(thresholds[method])
    log_decision("threshold", f"{thresh:.4f}", f"{method} saved with the model")

    # ── Step 2: Load predictor stack ──────────────────────────────────────────
    log_step(2, "Loading predictor raster stack")
    with rasterio.open(args.predictor_tif) as src:
        names = [src.descriptions[i] or f"band{i + 1}" for i in range(src.count)]
        absent = [n for n in feat_names if n not in names]
        if absent:
            logger.error("Predictor stack lacks layers used by the model: %s (layers present: %s)", absent, names)
            sys.exit(1)
        # Read by name, so the order of the layers does not matter
        cube = src.read([names.index(n) + 1 for n in feat_names], masked=True).astype("float64").filled(np.nan)
        profile, transform, crs = src.profile, src.transform, src.crs
    try:
        cell_areas_km2(transform, crs, cube.shape[1:])
    except ValueError as e:
        logger.error("%s: %s", args.predictor_tif, e)
        sys.exit(1)
    X = cube.reshape(len(feat_names), -1).T
    shape = cube.shape[1:]
    valid = np.isfinite(X).all(axis=1)
    if not valid.any():
        logger.error("No cell has data in every predictor layer.")
        sys.exit(1)

    def write_raster(kind, values, dtype, nodata):
        path = Path(args.output_dir) / f"{kind}_{args.scenario}.tif"
        full = np.full(len(X), nodata, dtype=dtype)
        full[valid] = values
        with rasterio.open(path, "w", **{**profile, "count": 1, "dtype": dtype, "nodata": nodata, "driver": "GTiff"}) as dst:
            dst.write(full.reshape(shape), 1)
        logger.info("Written: %s", path)

    # ── Step 3: Predict suitability and binary map ────────────────────────────
    log_step(3, "Predicting suitability")
    suit, sd = predict_ensemble(models, weights, X[valid])
    write_raster("suitability", suit, "float32", -9999)
    if len(models) > 1:
        write_raster("uncertainty", sd, "float32", -9999)
    write_raster("binary", suit >= thresh, "uint8", 255)

    # ── Step 4: MESS (Elith et al. 2010) ──────────────────────────────────────
    log_step(4, "Computing MESS")
    pct_novel = None
    if model_obj.get("training_data") is not None:
        similarity = mess(X[valid], model_obj["training_data"])
        write_raster("mess", similarity, "float32", -9999)
        novel = np.zeros(len(X), bool)
        novel[valid] = similarity < 0
        pct_novel = round(suitable_area(novel.reshape(shape), valid.reshape(shape), transform, crs)["pct"], 2)
        (logger.warning if pct_novel > 20 else logger.info)(
            "%.1f%% of the area is outside the training conditions (MESS < 0).", pct_novel)
    else:
        logger.warning("No training_data in model file; MESS not computed.")

    # ── Step 5: Summary CSV ───────────────────────────────────────────────────
    log_step(5, "Computing summary statistics")
    binary = np.zeros(len(X), bool)
    binary[valid] = suit >= thresh
    area = suitable_area(binary.reshape(shape), valid.reshape(shape), transform, crs)
    summary = {
        "scenario": args.scenario, "threshold_method": method, "threshold_value": round(thresh, 4),
        "total_area_km2": round(area["total_km2"], 1), "suitable_area_km2": round(area["suitable_km2"], 1),
        "pct_suitable": round(area["pct"], 2), "mean_suitability": round(float(suit.mean()), 4),
        "pct_novel_climate": pct_novel,
    }
    with open(Path(args.output_dir) / "prediction_summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(summary))
        w.writeheader()
        w.writerow(summary)
    logger.info("Suitable area: %.1f km2 (%.1f%% of %.1f km2)", area["suitable_km2"], area["pct"], area["total_km2"])
    logger.info("All outputs in: %s", args.output_dir)


if __name__ == "__main__":
    main()
