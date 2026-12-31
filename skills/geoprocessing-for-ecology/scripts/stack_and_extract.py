#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
stack_and_extract.py
Clip rasters to study area and extract values at points.
Usage: python stack_and_extract.py <raster_dir> <points_csv> <study_area_shp> <output_dir>
Requires: rasterio, geopandas, rasterstats, numpy, pandas
"""
import logging
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "geoprocessing-for-ecology"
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

import os
import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from rasterio.mask import mask as rio_mask
from rasterio.warp import reproject, Resampling, calculate_default_transform
from shapely.geometry import mapping


def reproject_raster(src_path, dst_path, dst_crs):
    with rasterio.open(src_path) as src:
        transform, width, height = calculate_default_transform(
            src.crs, dst_crs, src.width, src.height, *src.bounds)
        kwargs = src.meta.copy()
        kwargs.update({"crs": dst_crs, "transform": transform, "width": width, "height": height})
        with rasterio.open(dst_path, "w", **kwargs) as dst:
            for i in range(1, src.count + 1):
                reproject(source=rasterio.band(src, i), destination=rasterio.band(dst, i),
                          src_transform=src.transform, src_crs=src.crs,
                          dst_transform=transform, dst_crs=dst_crs,
                          resampling=Resampling.bilinear)

def clip_to_area(raster_path, area, out_path):
    """Clip to the study area (reprojected to the raster CRS). Cells outside become NoData."""
    with rasterio.open(raster_path) as src:
        geoms = area.to_crs(src.crs).geometry if src.crs and area.crs else area.geometry
        nodata = -9999.0 if src.nodata is None else src.nodata
        meta = src.meta.copy()
        if src.nodata is None:
            meta["dtype"] = "float32"          # integer types may not hold -9999
        image, transform = rio_mask(src, [mapping(g) for g in geoms], crop=True, filled=False)
        meta.update(transform=transform, width=image.shape[2], height=image.shape[1], nodata=nodata)
        with rasterio.open(out_path, "w", **meta) as dst:
            dst.write(image.astype(meta["dtype"]).filled(nodata))


def write_stack(raster_paths, out_path):
    """One GeoTIFF with one named band per predictor, as the SDM scripts expect."""
    with rasterio.open(raster_paths[0]) as ref:
        meta = {**ref.meta, "count": len(raster_paths), "dtype": "float32", "nodata": -9999.0}
    with rasterio.open(out_path, "w", **meta) as dst:
        for band, path in enumerate(raster_paths, start=1):
            with rasterio.open(path) as src:
                same = (src.crs == meta["crs"] and src.shape == (meta["height"], meta["width"])
                        and src.transform.almost_equals(meta["transform"], 1e-6))
                if not same:
                    raise ValueError(f"{path} has another CRS, extent or resolution than {raster_paths[0]}. "
                                     "Resample the rasters to one grid first.")
                dst.write(src.read(1, masked=True).astype("float32").filled(-9999.0), band)
                dst.set_band_description(band, Path(path).stem)


def extract_values(raster_paths, points_df, lon_col="decimalLongitude", lat_col="decimalLatitude"):
    """Raster values at longitude/latitude (WGS84) points."""
    from rasterio.warp import transform as warp
    from rasterstats import point_query

    env = pd.DataFrame(index=points_df.index)
    lon, lat = points_df[lon_col].tolist(), points_df[lat_col].tolist()
    for rpath in raster_paths:
        with rasterio.open(rpath) as src:
            x, y = warp("EPSG:4326", src.crs, lon, lat) if src.crs else (lon, lat)
        env[Path(rpath).stem] = point_query([{"type": "Point", "coordinates": xy} for xy in zip(x, y)],
                                            rpath, interpolate="bilinear")
    return env


def main():
    raster_dir  = sys.argv[1] if len(sys.argv) > 1 else "data/predictors/raw"
    points_file = sys.argv[2] if len(sys.argv) > 2 else "data/processed/data_clean.csv"
    area_file   = sys.argv[3] if len(sys.argv) > 3 else "data/spatial/study_area.shp"
    output_dir  = Path(sys.argv[4]) if len(sys.argv) > 4 else Path("data/processed")
    output_dir.mkdir(parents=True, exist_ok=True)

    log_decision("raster_dir", raster_dir, "Directory containing raw predictor GeoTIFFs")
    log_decision("points_file", points_file, "CSV of occurrence/sample points with coordinates")
    log_decision("area_file", area_file, "Shapefile defining the study area extent for clipping")
    log_decision("output_dir", str(output_dir), "Directory for clipped rasters and extracted values")

    if not Path(raster_dir).exists():
        logger.error(
            "Input not found: %s\n"
            "  Probable cause: previous step did not complete.\n"
            "  Previous skill expected to have produced this input: reproducible-ecology-pipeline",
            raster_dir
        )
        sys.exit(1)

    if not Path(points_file).exists():
        logger.error(
            "Input not found: %s\n"
            "  Probable cause: previous step did not complete.\n"
            "  Previous skill expected to have produced this input: reproducible-ecology-pipeline",
            points_file
        )
        sys.exit(1)

    if not Path(area_file).exists():
        logger.error(
            "Input not found: %s\n"
            "  Probable cause: previous step did not complete.\n"
            "  Previous skill expected to have produced this input: reproducible-ecology-pipeline",
            area_file
        )
        sys.exit(1)

    try:
        log_step(1, "Discovering raster files in raster directory")
        tif_files = sorted(Path(raster_dir).glob("*.tif"))
        logger.info("Rasters found: %d", len(tif_files))
        if len(tif_files) == 0:
            logger.error("No .tif files found in %s. Check raster_dir path or file extension.", raster_dir)
            sys.exit(1)

        log_step(2, "Loading study area geometry")
        area = gpd.read_file(area_file)

        log_step(3, "Clipping rasters to study area extent")
        clipped_dir = output_dir / "predictors_clipped"
        clipped_dir.mkdir(exist_ok=True)
        clipped_paths = []
        for tif in tif_files:
            out_path = clipped_dir / tif.name
            clip_to_area(str(tif), area, str(out_path))
            clipped_paths.append(str(out_path))
            logger.info("  Clipped: %s", tif.name)

        write_stack(clipped_paths, output_dir / "predictors_stack.tif")
        logger.info("Written: %s", output_dir / "predictors_stack.tif")

        log_step(4, "Loading point data and extracting raster values")
        pts = pd.read_csv(points_file)
        logger.info("Points loaded: %d", len(pts))
        env = extract_values(clipped_paths, pts)
        env.to_csv(output_dir / "env_matrix.csv", index=False)     # input of collinearity_check
        pts_env = pd.concat([pts, env], axis=1)
        pts_env.to_csv(output_dir / "points_with_env.csv", index=False)

        complete = pts_env.dropna().shape[0]
        incomplete = len(pts) - complete
        logger.info(
            "Points with complete env data: %d/%d", complete, len(pts)
        )
        if incomplete > 0:
            logger.warning(
                "%d points have missing values after extraction — likely fall outside raster extent.",
                incomplete
            )
        logger.info("Output written to: %s", output_dir / "points_with_env.csv")

    except FileNotFoundError as e:
        logger.error(
            "Input file not found: %s\n"
            "  Expected output from: reproducible-ecology-pipeline\n"
            "  Check that previous step completed.",
            e
        )
        raise
    except Exception as e:
        logger.error("Unexpected error in stack and extract: %s", e)
        raise

if __name__ == "__main__":
    main()
