# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: python extrapolation_risk.py <training_stack_tif> <projection_stack_tif> <output_dir>
#
# Arguments:
#   training_raster_stack.tif   : Multi-band GeoTIFF used for model calibration
#   projection_raster_stack.tif : Multi-band GeoTIFF for the projection area/period
#   output_dir                  : Directory for outputs (created if absent)
#
# Outputs:
#   mop_layer.tif              - MOP raster (0 = strict extrapolation, 1 = closest to the calibration conditions)
#   mess_layer.tif             - MESS raster (negative = novel environment)
#   extrapolation_summary.csv  - Summary statistics (% area per threshold)
#   extrapolation_plots.png    - Side-by-side MOP and MESS maps

import sys
import os
import logging
import numpy as np
import pandas as pd
from scipy.spatial.distance import cdist
import rasterio
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.colors as mcolors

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



def mess(X, reference):
    """MESS (Elith et al. 2010), same as in the SDM scripts: below 0 = a predictor is outside the range."""
    out = np.full(len(X), np.inf)
    for j in range(reference.shape[1]):
        ref, p = np.sort(reference[:, j]), X[:, j]
        lo, hi = ref[0], ref[-1]
        span = max(hi - lo, np.finfo(float).eps)
        f = 100 * np.searchsorted(ref, p, side="left") / len(ref)
        sim = np.where(f == 0, 100 * (p - lo) / span,
                       np.where(f <= 50, 2 * f, np.where(f < 100, 2 * (100 - f), 100 * (hi - p) / span)))
        out = np.minimum(out, sim)
    return out


def relative_cell_areas(transform, crs, shape):
    """Relative true area of each cell, same rule as in the SDM scripts. Equal areas if the raster has no CRS."""
    rows, cols = shape
    if crs is None:
        return np.ones(shape)
    if crs.is_projected:
        return projected_cell_areas_km2(transform, crs, rows, cols)
    top = np.sin(np.radians(transform.f + np.arange(rows + 1) * transform.e))
    return np.repeat(np.abs(np.diff(top))[:, None], cols, axis=1)


def projected_cell_areas_km2(transform, crs, rows, cols):
    """Area on the WGS84 ellipsoid, at up to 50 x 50 cells and interpolated. Web Mercator, for one, inflates areas."""
    from rasterio.warp import transform as warp

    r = np.unique(np.linspace(0, rows - 1, min(rows, 50)).round()).astype(int)
    c = np.unique(np.linspace(0, cols - 1, min(cols, 50)).round()).astype(int)
    rr, cc = (g.ravel() for g in np.meshgrid(r, c, indexing="ij"))
    t = transform

    def lonlat(dx, dy):
        col, row = cc + dx, rr + dy
        return warp(crs, "EPSG:4326", t.a * col + t.b * row + t.c, t.d * col + t.e * row + t.f)
    lon, lat = zip(*(lonlat(*side) for side in ((0, .5), (1, .5), (.5, 0), (.5, 1))))      # middle of the four sides
    turn = lambda d: np.radians((d + 180) % 360 - 180)                          # noqa: E731  across the 180 meridian
    lon, lat = np.array(lon), np.array(lat)
    s2 = np.sin(np.radians(lat.mean(axis=0))) ** 2
    a, e2 = 6378.137, 0.00669437999014
    metre2 = a ** 2 * (1 - e2) / (1 - e2 * s2) ** 2 * np.sqrt(1 - s2)           # km2 per square radian
    area = metre2 * np.abs(turn(lon[1] - lon[0]) * np.radians(lat[3] - lat[2]) - turn(lon[3] - lon[2]) * np.radians(lat[1] - lat[0]))
    area = np.where(np.isfinite(area), area, np.nanmedian(area)).reshape(len(r), len(c))
    by_col = np.array([np.interp(np.arange(cols), c, row) for row in area])
    return np.array([np.interp(np.arange(rows), r, col) for col in by_col.T]).T


def mop(X, reference, near=0.1, max_reference=2000, chunk=5000):
    """MOP (Owens et al. 2013). See the comment in main()."""
    outside = ((X < reference.min(axis=0)) | (X > reference.max(axis=0))).any(axis=1)
    centre, sd = reference.mean(axis=0), reference.std(axis=0, ddof=1)
    sd = np.where(sd == 0, 1, sd)
    if len(reference) > max_reference:                 # the range above uses every cell; the distances, a sample
        reference = reference[np.random.default_rng(42).choice(len(reference), max_reference, replace=False)]
    ref, k = (reference - centre) / sd, max(1, int(np.ceil(near * len(reference))))
    distance = np.concatenate([np.partition(cdist((X[i:i + chunk] - centre) / sd, ref), k - 1, axis=1)[:, :k].mean(axis=1)
                               for i in range(0, len(X), chunk)])
    value = 1 - distance / max(distance.max(), np.finfo(float).eps)
    return np.where(outside, 0.0, np.maximum(value, 1e-6))


def main():
    # -- 1. Parse arguments -------------------------------------------------------
    logger.info("-- STEP 1: Parse arguments and validate inputs")
    if len(sys.argv) < 4:
        logger.warning("Fewer than 3 arguments provided. Using default paths for testing.")
        train_path = "data/predictors/env_train.tif"
        proj_path = "data/predictors/env_proj.tif"
        output_dir = "output/extrapolation"
    else:
        train_path = sys.argv[1]
        proj_path = sys.argv[2]
        output_dir = sys.argv[3]

    log_decision("train_path", train_path, "raster stack used for model calibration")
    log_decision("proj_path", proj_path, "raster stack for the projection area/period")

    if not os.path.isfile(train_path):
        logger.error(
            "Failed to validate inputs: training raster not found: %s\n"
            "Probable cause: incorrect path or GeoTIFF file not generated\n"
            "Check: the training_raster_stack.tif argument and the working directory\n"
            "Previous skill: species-distribution-modelling",
            train_path,
        )
        sys.exit(1)

    if not os.path.isfile(proj_path):
        logger.error(
            "Failed in validate inputs: projection raster not found: %s\n"
            "Probable cause: incorrect path or GeoTIFF file not yet generated\n"
            "Check: the projection_raster_stack.tif argument and working directory\n"
            "Previous skill: species-distribution-modelling",
            proj_path,
        )
        sys.exit(1)

    # -- 2. Create output directory ------------------------------------------------
    os.makedirs(output_dir, exist_ok=True)

    # -- 3. Load raster stacks ----------------------------------------------------
    logger.info("-- STEP 2: Load raster stacks")
    try:
        logger.info("Loading training stack: %s", train_path)
        train_ds = rasterio.open(train_path)
        train_bands = train_ds.read()  # shape: (n_bands, rows, cols)
        train_names = [
            train_ds.descriptions[i] if train_ds.descriptions[i] else f"band_{i+1}"
            for i in range(train_ds.count)
        ]

        logger.info("Loading projection stack: %s", proj_path)
        proj_ds = rasterio.open(proj_path)
        proj_bands = proj_ds.read()
        proj_names = [
            proj_ds.descriptions[i] if proj_ds.descriptions[i] else f"band_{i+1}"
            for i in range(proj_ds.count)
        ]
    except Exception as e:
        logger.error(
            "Failed in load rasters: %s\n"
            "Probable cause: corrupted GeoTIFF file or format not supported\n"
            "Check: TIF file integrity using gdalinfo\n"
            "Previous skill: species-distribution-modelling",
            e,
        )
        sys.exit(1)

    # Validate that both stacks have the same layers
    if set(train_names) != set(proj_names):
        missing = set(train_names) - set(proj_names)
        logger.error(
            "Failed in validate layers: layer names differ between training and projection stacks.\n"
            "Layers missing in projection: %s\n"
            "Probable cause: stacks generated with different variables\n"
            "Check: that both TIFs have the same named bands\n"
            "Previous skill: species-distribution-modelling",
            ", ".join(missing),
        )
        sys.exit(1)

    # Reorder projection layers to match training layer order
    proj_order = [proj_names.index(n) for n in train_names]
    proj_bands = proj_bands[proj_order]
    n_vars = train_ds.count
    logger.info("Variables (%d): %s", n_vars, ", ".join(train_names))

    # -- 4. Extract calibration reference values -----------------------------------
    logger.info("-- STEP 3: Extract calibration reference values")
    try:
        # Reshape to (n_pixels, n_bands) and remove NA rows
        train_flat = train_bands.reshape(n_vars, -1).T  # (n_pixels, n_vars)
        train_nodata = train_ds.nodata
        mask_train = np.all(np.isfinite(train_flat), axis=1)
        if train_nodata is not None:
            mask_train &= np.all(train_flat != train_nodata, axis=1)
        cal_vals = train_flat[mask_train].astype(float)
        logger.info("Calibration pixels extracted: %d", cal_vals.shape[0])

        if cal_vals.shape[0] < 100:
            logger.warning(
                "Only %d non-NA calibration pixels. MOP estimates may be unstable.",
                cal_vals.shape[0],
            )

    except Exception as e:
        logger.error(
            "Failed in extract calibration values: %s\n"
            "Probable cause: training raster with all NA pixels\n"
            "Check: training raster mask and extent\n"
            "Previous skill: species-distribution-modelling",
            e,
        )
        sys.exit(1)

    # -- 5. Compute MOP (Mobility-Oriented Parity) --------------------------------
    # Reference: Owens et al. 2013. Ecol. Model. 263:10-18.
    # DOI: 10.1016/j.ecolmodel.2013.04.011
    #
    # For each projection cell: mean distance (standardised Euclidean) to the nearest 10% of the calibration
    # cells, as 1 - distance / largest distance. Cells with a predictor outside the calibration range are
    # strict extrapolation: MOP = 0. In-range cells stay above 0. Because of the division by the largest
    # distance, values above 0 rank cells within one projection; they do not compare different projections.
    logger.info("-- STEP 4: Compute MOP layer (Owens et al. 2013)")
    log_decision("mop_reference", "nearest 10% of up to 2000 calibration cells", "Owens et al. 2013; sample with a fixed seed")
    try:
        proj_flat = proj_bands.reshape(n_vars, -1).T  # (n_pixels, n_vars)
        mask_proj = np.all(np.isfinite(proj_flat), axis=1)
        if proj_ds.nodata is not None:
            mask_proj &= np.all(proj_flat != proj_ds.nodata, axis=1)
        proj_valid = proj_flat[mask_proj].astype(float)
        mop_valid = mop(proj_valid, cal_vals)

        # Reconstruct full raster
        mop_full = np.full(proj_flat.shape[0], np.nan, dtype=np.float64)
        mop_full[mask_proj] = mop_valid
        mop_rast = mop_full.reshape(proj_bands.shape[1], proj_bands.shape[2])

        # Save MOP raster
        mop_path = os.path.join(output_dir, "mop_layer.tif")
        profile = proj_ds.profile.copy()
        profile.update(count=1, dtype="float64", nodata=np.nan)
        with rasterio.open(mop_path, "w", **profile) as dst:
            dst.write(mop_rast, 1)
            dst.set_band_description(1, "MOP")
        logger.info("Saved: %s", mop_path)

    except Exception as e:
        logger.error(
            "Failed in MOP computation: %s\n"
            "Probable cause: insufficient memory for large rasters or unexpected NA values\n"
            "Check: projection raster size and available memory\n"
            "Previous skill: model-validation-and-uncertainty (calibration extraction)",
            e,
        )
        sys.exit(1)

    # -- 6. Compute MESS (Multivariate Environmental Similarity Surfaces) ----------
    # Reference: Elith et al. 2010. Meth. Ecol. Evol. 1:330-342.
    # DOI: 10.1111/j.2041-210X.2010.00036.x
    #
    # MESS < 0 indicates novel environment relative to calibration reference set.

    logger.info("-- STEP 5: Compute MESS layer (Elith et al. 2010)")
    try:
        logger.info("Computing MESS layer...")

        mess_valid = mess(proj_valid, cal_vals)

        mess_full = np.full(proj_flat.shape[0], np.nan, dtype=np.float64)
        mess_full[mask_proj] = mess_valid
        mess_rast = mess_full.reshape(proj_bands.shape[1], proj_bands.shape[2])

        # Save MESS raster
        mess_path = os.path.join(output_dir, "mess_layer.tif")
        profile_mess = proj_ds.profile.copy()
        profile_mess.update(count=1, dtype="float64", nodata=np.nan)
        with rasterio.open(mess_path, "w", **profile_mess) as dst:
            dst.write(mess_rast, 1)
            dst.set_band_description(1, "MESS")
        logger.info("Saved: %s", mess_path)

    except Exception as e:
        logger.error(
            "Failed in MESS computation: %s\n"
            "Probable cause: incompatibility between rasterio or raster without CRS\n"
            "Check: rasterio version and that rasters have CRS defined\n"
            "Previous skill: model-validation-and-uncertainty (calibration extraction)",
            e,
        )
        sys.exit(1)

    # -- 7. Compute summary statistics --------------------------------------------
    logger.info("-- STEP 6: Compute extrapolation summary statistics")
    try:
        # Share of the true area, not of the cells: on a longitude/latitude grid the cells shrink towards the poles
        cell_area = relative_cell_areas(proj_ds.transform, proj_ds.crs, mop_rast.shape).ravel()[mask_proj]

        def pct_area(hit):
            return round(100.0 * float(cell_area[hit].sum() / cell_area.sum()), 2)

        pct_mop_zero = pct_area(mop_valid == 0)
        pct_mop_025 = pct_area(mop_valid < 0.25)
        pct_mop_050 = pct_area(mop_valid < 0.50)
        pct_mess_neg = pct_area(mess_valid < 0)

        summary_df = pd.DataFrame(
            {
                "metric": [
                    "pct_area_MOP_zero",
                    "pct_area_MOP_lt_0.25",
                    "pct_area_MOP_lt_0.50",
                    "pct_area_MESS_negative",
                ],
                "value": [pct_mop_zero, pct_mop_025, pct_mop_050, pct_mess_neg],
                "interpretation": [
                    "Strict extrapolation (MOP = 0)",
                    "Farthest from the calibration conditions, within this projection (MOP < 0.25)",
                    "Far from the calibration conditions, within this projection (MOP < 0.50)",
                    "Novel environment in MESS (MESS < 0)",
                ],
            }
        )

        csv_path = os.path.join(output_dir, "extrapolation_summary.csv")
        summary_df.to_csv(csv_path, index=False)
        logger.info("Saved: %s", csv_path)

    except Exception as e:
        logger.error(
            "Failed in summary statistics: %s\n"
            "Probable cause: invalid MOP or MESS rasters\n"
            "Check: previous steps for error messages\n"
            "Previous skill: model-validation-and-uncertainty (MOP/MESS computation)",
            e,
        )
        sys.exit(1)

    # -- 8. Automatic warning if extrapolation is severe ---------------------------
    if pct_mop_zero > 10:
        logger.warning(
            "STRICT EXTRAPOLATION WARNING: %.1f%% of the projection area has MOP = 0 "
            "(at least one predictor is outside the calibration range). These pixels MUST be "
            "masked in publication figures.",
            pct_mop_zero,
        )

    # -- 9. Side-by-side diagnostic plots -----------------------------------------
    logger.info("-- STEP 7: Generate extrapolation diagnostic plots")
    try:
        fig, axes = plt.subplots(1, 2, figsize=(16, 7), dpi=150)

        # MOP map
        cmap_mop = plt.cm.terrain_r
        im_mop = axes[0].imshow(mop_rast, cmap=cmap_mop, vmin=0, vmax=1)
        axes[0].set_title("MOP (0 = strict extrapolation)")
        axes[0].set_xlabel(f"MOP = 0: {pct_mop_zero}% | MOP < 0.25: {pct_mop_025}%")
        axes[0].set_xticks([])
        axes[0].set_yticks([])
        fig.colorbar(im_mop, ax=axes[0], fraction=0.046, pad=0.04)

        # MESS map (diverging palette: red = novel, blue = similar)
        cmap_mess = mcolors.LinearSegmentedColormap.from_list(
            "mess_diverge", ["red", "white", "steelblue"]
        )
        vabs = max(abs(np.nanmin(mess_rast)), abs(np.nanmax(mess_rast)))
        im_mess = axes[1].imshow(mess_rast, cmap=cmap_mess, vmin=-vabs, vmax=vabs)
        axes[1].set_title("MESS (negative = novel environment)")
        axes[1].set_xlabel(f"MESS < 0: {pct_mess_neg}%")
        axes[1].set_xticks([])
        axes[1].set_yticks([])
        fig.colorbar(im_mess, ax=axes[1], fraction=0.046, pad=0.04)

        plt.tight_layout()
        plot_path = os.path.join(output_dir, "extrapolation_plots.png")
        fig.savefig(plot_path)
        plt.close(fig)
        logger.info("Saved: %s", plot_path)

    except Exception as e:
        logger.error(
            "Failed in diagnostic plots: %s\n"
            "Probable cause: graphics backend not available or invalid rasters\n"
            "Check: matplotlib backend availability and raster integrity\n"
            "Previous skill: model-validation-and-uncertainty (MOP/MESS computation)",
            e,
        )
        sys.exit(1)

    # -- 10. Final summary --------------------------------------------------------
    logger.info("========== EXTRAPOLATION SUMMARY ==========")
    logger.info("%% area MOP = 0    (strict extrapolation): %.2f%%", pct_mop_zero)
    logger.info("%% area MOP < 0.25 (far, relative)       : %.2f%%", pct_mop_025)
    logger.info("%% area MOP < 0.50 (far, relative)       : %.2f%%", pct_mop_050)
    logger.info("%% area MESS < 0   (novel environment)   : %.2f%%", pct_mess_neg)
    logger.info("===========================================")

    # Clean up
    train_ds.close()
    proj_ds.close()


if __name__ == "__main__":
    main()
