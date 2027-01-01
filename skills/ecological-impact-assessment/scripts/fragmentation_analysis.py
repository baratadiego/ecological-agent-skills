#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
fragmentation_analysis.py
Compute landscape fragmentation metrics from a land cover raster.
Usage: python fragmentation_analysis.py <landcover_tif> <habitat_class> <output_dir>
Cells without data are not part of the landscape. In degrees, areas and edges use the true size of each cell.
Requires: rasterio, numpy, pandas, scipy
"""
import logging
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "ecological-impact-assessment"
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
import rasterio
from scipy import ndimage


EARTH_RADIUS_M = 6371007.2                             # sphere with the area of the Earth: cells within 0.6% of WGS84


def load_habitat_mask(tif_path: str, habitat_class: int) -> tuple:
    """Habitat and valid cells, area of each row's cells (ha), and their width and height (m)."""
    with rasterio.open(tif_path) as src:
        lc, valid = src.read(1), src.dataset_mask() > 0
        xres, yres = src.res
        rows = lc.shape[0]
        if src.crs and src.crs.is_geographic:
            top = np.radians(src.bounds.top - np.arange(rows) * yres)
            bottom = np.radians(src.bounds.top - (np.arange(rows) + 1) * yres)
            dx = np.radians(xres)
            area = EARTH_RADIUS_M ** 2 * dx * (np.sin(top) - np.sin(bottom))
            height = np.full(rows, EARTH_RADIUS_M * np.radians(yres))
            edge_below = EARTH_RADIUS_M * np.cos(bottom) * dx
        else:
            if not src.crs:
                logger.warning("The raster has no CRS: cell size taken as metres.")
            unit = src.crs.linear_units_factor[1] if src.crs else 1.0
            area = np.full(rows, xres * yres * unit ** 2)
            height, edge_below = np.full(rows, yres * unit), np.full(rows, xres * unit)
    return (lc == habitat_class) & valid, valid, area / 10000, height, edge_below


def label_patches(mask: np.ndarray):
    struct = ndimage.generate_binary_structure(2, 2)  # 8-connectivity
    return ndimage.label(mask, structure=struct)


def compute_metrics(mask, valid, labeled, n_patches, area_ha, height_m, edge_below_m) -> pd.Series:
    cells = np.broadcast_to(area_ha[:, None], mask.shape)
    landscape = float(cells[valid].sum())
    patches = np.asarray(ndimage.sum(cells, labeled, np.arange(1, n_patches + 1)), float) if n_patches else np.zeros(1)
    total = float(cells[mask].sum())
    # Edge: habitat beside another class. The limit of the data is not an edge.
    beside = (mask[:, 1:] != mask[:, :-1]) & valid[:, 1:] & valid[:, :-1]
    below = (mask[1:] != mask[:-1]) & valid[1:] & valid[:-1]
    edge = float((beside.sum(axis=1) * height_m).sum() + (below.sum(axis=1) * edge_below_m[:-1]).sum())
    return pd.Series({
        "total_habitat_ha":     round(total, 2),
        "landscape_area_ha":    round(landscape, 2),
        "habitat_cover_pct":    round(100 * total / landscape, 2),
        "n_patches":            int(n_patches),
        "mean_patch_size_ha":   round(float(patches.mean()), 2),
        "median_patch_size_ha": round(float(np.median(patches)), 2),
        "largest_patch_ha":     round(float(patches.max()), 2),
        "lpi_pct":              round(100 * float(patches.max()) / landscape, 3),
        "mesh_ha":              round(float((patches ** 2).sum()) / landscape, 2),  # sum(Ai^2) / A
        "total_edge_m":         round(edge, 1),
        "edge_density_m_ha":    round(edge / landscape, 3),
    })


def main():
    tif_file      = sys.argv[1] if len(sys.argv) > 1 else "data/landcover.tif"
    habitat_class = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    output_dir    = Path(sys.argv[3]) if len(sys.argv) > 3 else Path("outputs/fragmentation")
    output_dir.mkdir(parents=True, exist_ok=True)

    log_decision("tif_file", tif_file, "Input land cover raster path")
    log_decision("habitat_class", habitat_class, "Target habitat class code to extract")
    log_decision("output_dir", str(output_dir), "Directory for fragmentation metric outputs")

    if not Path(tif_file).exists():
        logger.error(
            "Input not found: %s\n"
            "  Probable cause: previous step did not complete.\n"
            "  Previous skill: geoprocessing-for-ecology",
            tif_file
        )
        sys.exit(1)

    try:
        log_step(1, "Loading habitat mask from raster")
        logger.info("Loading: %s | Habitat class: %s", tif_file, habitat_class)
        mask, valid, area_ha, height_m, edge_below_m = load_habitat_mask(tif_file, habitat_class)
        if not valid.any():
            raise ValueError("The raster has no cell with data.")
        log_decision("cell_area_ha", round(float(area_ha.mean()), 6), "Mean over rows; from the cell size and the CRS")

        log_step(2, "Labeling habitat patches with 8-connectivity")
        labeled, n_patches = label_patches(mask)
        logger.info("Patches found: %d", n_patches)
        if n_patches == 0:
            logger.warning("No patches found for habitat class %d. Check class code.", habitat_class)

        log_step(3, "Computing fragmentation metrics")
        metrics = compute_metrics(mask, valid, labeled, n_patches, area_ha, height_m, edge_below_m)
        logger.info("Fragmentation Metrics:\n%s", metrics.to_string())

        log_step(4, "Writing outputs")
        metrics_df = metrics.to_frame(name="value").reset_index().rename(columns={"index": "metric"})
        out_csv = output_dir / "fragmentation_metrics.csv"
        metrics_df.to_csv(out_csv, index=False)
        logger.info("Saved to: %s", out_csv)

    except FileNotFoundError as e:
        logger.error(
            "Input file not found: %s\n"
            "  Expected output from: geoprocessing-for-ecology\n"
            "  Check that previous step completed.",
            e
        )
        raise
    except Exception as e:
        logger.error("Unexpected error in fragmentation analysis: %s", e)
        raise

if __name__ == "__main__":
    main()
