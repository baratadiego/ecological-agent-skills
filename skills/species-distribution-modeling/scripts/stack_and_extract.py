#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
stack_and_extract.py
Clip the predictor rasters to the study area, stack them and read them at the points.
Usage: python stack_and_extract.py <raster_dir> <points_csv> <study_area_shp> <output_dir> [reference_layer] [categorical_layers]

reference_layer      layer whose grid the others are brought to. Without it, different grids stop the script
categorical_layers   layers with classes, separated by commas: aligned by nearest cell, not bilinear

Same rules and same values as stack_and_extract.R.
Requires: rasterio, geopandas, shapely (2.0 or later), numpy, pandas
"""
import csv
import logging
import os
import shutil
import sys
import tempfile
from datetime import datetime
from pathlib import Path

# No datum grids from the internet: the coordinates would depend on the connection
os.environ["PROJ_NETWORK"] = "OFF"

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


import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import shapely
from rasterio.enums import Resampling
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform as warp
from rasterio.windows import Window

LON, LAT = "decimalLongitude", "decimalLatitude"
NODATA = -9999.0


def fail(msg: str, *args) -> None:
    logger.error(msg, *args)
    sys.exit(1)


def read_points(path):
    """The table as text, so that no column changes, and the coordinates as numbers (NaN = missing).
    Not with read_csv: lines with one field more than the header would shift the coordinates."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = [r for r in csv.reader(f) if r]
    except UnicodeDecodeError:
        fail("%s is not UTF-8. Save it again as CSV UTF-8.", path)
    if len({len(r) for r in rows}) != 1:
        fail("%s is not a table with the same number of fields in every line", path)
    pts = pd.DataFrame(rows[1:], columns=rows[0], dtype=str)
    if not {LON, LAT} <= set(pts.columns):
        fail("%s needs the columns %s and %s, separated by commas. Columns present: %s", path, LON, LAT,
             ", ".join(pts.columns))
    if list(pts.columns).count(LON) > 1 or list(pts.columns).count(LAT) > 1:
        fail("%s has more than one column %s or %s", path, LON, LAT)
    xy = []
    for col, limit in ((LON, 180), (LAT, 90)):
        text = pts[col].str.strip()
        value = pd.to_numeric(text, errors="coerce").to_numpy(float)
        bad = np.isnan(value) & ~text.isin(["", "NA", "NaN"]) | (np.abs(value) > limit)
        if bad.any():
            fail("%s: %d value(s) are not decimal degrees, for example '%s'. Points must be WGS84 longitude/latitude.",
                 col, bad.sum(), text[bad].iloc[0])
        xy.append(value)
    return pts, *xy


def list_layers(raster_dir):
    """One entry per band. Name: band description or file name; the file name if descriptions repeat."""
    layers = []
    for path in sorted(p for p in Path(raster_dir).glob("*") if p.suffix.lower() in (".tif", ".tiff")):
        with rasterio.open(path) as src:
            t = src.transform
            if src.crs is None:
                fail("Raster without CRS: %s. Set it (gdal_edit.py -a_srs) from the documentation of the layer.", path.name)
            if t.b or t.d or t.a < 0 or t.e > 0:
                fail("Raster that is rotated or not north-up: %s. Warp it first (gdalwarp).", path.name)
            if any(rasterio.enums.MaskFlags.per_dataset in flags for flags in src.mask_flag_enums):
                fail("Raster with a mask band: %s. Turn the mask into NoData first (gdalwarp -dstnodata).", path.name)
            for i in src.indexes:
                stem = path.stem if src.count == 1 else f"{path.stem}_{i}"
                layers.append({"path": path, "band": i, "name": src.descriptions[i - 1] or stem, "stem": stem,
                               "crs": src.crs, "x0": t.c, "y0": t.f, "rx": t.a, "ry": -t.e,
                               "ncol": src.width, "nrow": src.height})
    names = [v["name"] for v in layers]
    for v in layers:
        if names.count(v["name"]) > 1:
            v["name"] = v["stem"]
    names = [v["name"] for v in layers]
    if not layers:
        fail("No .tif file in %s", raster_dir)
    if len(set(names)) < len(names):
        fail("Repeated layer names: %s", ", ".join(sorted({n for n in names if names.count(n) > 1})))
    return layers


def same_grid(a, b):
    """Same CRS and size, and edges within 1% of a cell."""
    def edges(g):
        return np.array([g["x0"], g["x0"] + g["ncol"] * g["rx"], g["y0"], g["y0"] - g["nrow"] * g["ry"]])
    return (a["crs"] == b["crs"] and (a["ncol"], a["nrow"]) == (b["ncol"], b["nrow"])
            and bool((np.abs(edges(a) - edges(b)) < 0.01 * np.array([b["rx"], b["rx"], b["ry"], b["ry"]])).all()))


def cell_of(grid, x, y):
    """Column and row (from 0) of the cell that holds each point; -1 outside. A point on an edge goes right/down."""
    out = []
    for f, n in (((np.asarray(x) - grid["x0"]) / grid["rx"], grid["ncol"]),
                 ((grid["y0"] - np.asarray(y)) / grid["ry"], grid["nrow"])):
        f = np.where(np.isfinite(f), np.round(f, 6), -1)
        out.append(np.where(f == n, n - 1, np.where((f < 0) | (f > n), -1, np.floor(f))).astype(int))
    outside = (out[0] < 0) | (out[1] < 0)
    return np.where(outside, -1, out[0]), np.where(outside, -1, out[1])


def clip_grid(ref, bounds):
    """The cells of the reference grid that touch the box of the study area."""
    if not np.isfinite(bounds).all():
        fail("The study area could not be brought to the CRS of the rasters.")
    x0, y0, x1, y1 = bounds
    col = np.round([(x0 - ref["x0"]) / ref["rx"], (x1 - ref["x0"]) / ref["rx"]], 6)
    row = np.round([(ref["y0"] - y1) / ref["ry"], (ref["y0"] - y0) / ref["ry"]], 6)
    c0, c1 = max(0, int(np.floor(col[0]))), min(ref["ncol"], int(np.ceil(col[1])))
    r0, r1 = max(0, int(np.floor(row[0]))), min(ref["nrow"], int(np.ceil(row[1])))
    if c1 <= c0 or r1 <= r0:
        fail("The study area does not overlap the rasters.")
    return {**ref, "x0": ref["x0"] + c0 * ref["rx"], "y0": ref["y0"] - r0 * ref["ry"],
            "ncol": c1 - c0, "nrow": r1 - r0, "col0": c0, "row0": r0}


def centre_inside(grid, polygons):
    """Cells whose centre is inside the area. In cell units, rounded, so that a border that runs exactly
    through the centres gives the same answer in R and Python."""
    def unit(xy):
        return np.round((xy - [grid["x0"], grid["y0"]]) / [grid["rx"], grid["ry"]], 6)
    return geometry_mask([shapely.transform(g, unit) for g in polygons], (grid["nrow"], grid["ncol"]),
                         from_origin(0, 0, 1, 1), invert=True)


def warp_scale(layer, grid):
    """Cell size of the layer / cell size of the grid, per axis, at the centre of the grid. Given to GDAL because
    versions estimate it differently. Below 0.5, bilinear averages the finer cells; from 0.5, it joins the 4 nearest (1).
    Rounded for the comparison: exactly 0.5 is common (2.5 and 5 arc-minutes) and must not depend on the last digit."""
    cx, cy = grid["x0"] + grid["ncol"] * grid["rx"] / 2, grid["y0"] - grid["nrow"] * grid["ry"] / 2
    x, y = warp(grid["crs"], layer["crs"], [cx - grid["rx"] / 2, cx + grid["rx"] / 2, cx, cx],
                [cy, cy, cy - grid["ry"] / 2, cy + grid["ry"] / 2])
    scale = layer["rx"] / np.ptp(x), layer["ry"] / np.ptp(y)
    return [1.0 if round(s, 6) >= 0.5 else float(s) for s in scale]


def read_on_grid(layer, grid, aligned, categorical):
    """Values of the layer on the clipped grid, in physical units (scale and offset applied), NaN = NoData."""
    with rasterio.open(layer["path"]) as src:
        b = layer["band"]
        shape = (grid["nrow"], grid["ncol"])
        if aligned:
            a = src.read(b, window=Window(grid["col0"], grid["row0"], grid["ncol"], grid["nrow"]), masked=True)
            a = a.astype(float).filled(np.nan)
        elif categorical:
            xs = grid["x0"] + (np.arange(grid["ncol"]) + 0.5) * grid["rx"]
            ys = grid["y0"] - (np.arange(grid["nrow"]) + 0.5) * grid["ry"]
            gx, gy = (v.ravel() for v in np.meshgrid(xs, ys))
            if layer["crs"] != grid["crs"]:
                gx, gy = warp(grid["crs"], layer["crs"], gx, gy)
            col, row = cell_of(layer, gx, gy)
            a, ok = np.full(col.size, np.nan), col >= 0
            if ok.any():
                c0, r0 = col[ok].min(), row[ok].min()
                part = src.read(b, window=Window(c0, r0, col.max() - c0 + 1, row.max() - r0 + 1), masked=True)
                a[ok] = part.astype(float).filled(np.nan)[row[ok] - r0, col[ok] - c0]
            a = a.reshape(shape)
        else:
            sx, sy = warp_scale(layer, grid)
            nodata = src.nodatavals[b - 1]
            if nodata is None and src.dtypes[b - 1].startswith("float"):
                nodata = np.nan
            fill = np.nan if nodata is None else nodata
            with WarpedVRT(src, crs=grid["crs"], transform=from_origin(grid["x0"], grid["y0"], grid["rx"], grid["ry"]),
                           width=grid["ncol"], height=grid["nrow"], resampling=Resampling.bilinear, dtype="float64",
                           src_nodata=nodata, nodata=fill, tolerance=1e-6, XSCALE=repr(sx), YSCALE=repr(sy),
                           UNIFIED_SRC_NODATA="NO") as vrt:
                a = vrt.read(b).astype(float)
                a[a == fill] = np.nan
        return a * src.scales[b - 1] + src.offsets[b - 1]


def main():
    args = sys.argv[1:]
    if len(args) < 4:
        fail("Four arguments are required: raster_dir, points_csv, study_area_shp, output_dir.")
    raster_dir, points_file, area_file, output_dir = args[:4]
    reference = args[4] if len(args) > 4 else None
    categorical = [v.strip() for v in args[5].split(",") if v.strip()] if len(args) > 5 else []
    for path in (raster_dir, points_file, area_file):
        if not Path(path).exists():
            fail("Input not found: %s", path)

    log_step(1, "Read points, layers and study area")
    pts, lon, lat = read_points(points_file)
    layers = list_layers(raster_dir)
    names = [v["name"] for v in layers]
    logger.info("Points: %d | layers: %s", len(pts), ", ".join(names))
    unknown = [v for v in [reference, *categorical] if v is not None and v not in names]
    if unknown:
        fail("Not a layer: %s. Layers: %s", ", ".join(unknown), ", ".join(names))
    clash = [n for n in names if n in pts.columns]
    if clash:
        fail("The points table already has column(s) with the name of a layer: %s. Rename or drop them.", ", ".join(clash))
    area = gpd.read_file(area_file)
    if area.crs is None:
        fail("Study area without CRS: %s. A shapefile needs its .prj file.", area_file)
    if not len(area) or not area.geom_type.isin(["Polygon", "MultiPolygon"]).all():
        fail("The study area must hold polygons only: %s", area_file)

    log_step(2, "Clip to the study area" + (f" on the grid of {reference}" if reference else ""))
    ref = layers[names.index(reference)] if reference else layers[0]
    for v in layers:
        v["aligned"] = same_grid(v, ref)
    other = [v["name"] for v in layers if not v["aligned"]]
    if other and not reference:
        fail("Layers with another CRS, extent or resolution than %s: %s. Give reference_layer to align them, "
             "and categorical_layers for classes.", ref["name"], ", ".join(other))
    for n in other:
        log_decision("resampling", f"{n}: {'nearest cell' if n in categorical else 'bilinear'}",
                     "declared categorical" if n in categorical else "continuous; declare it in categorical_layers if it holds classes")
    area = area.to_crs(ref["crs"])
    grid = clip_grid(ref, area.total_bounds)
    transform = from_origin(grid["x0"], grid["y0"], grid["rx"], grid["ry"])
    inside = centre_inside(grid, area.geometry)
    if not inside.any():
        fail("No cell has its centre inside the study area.")

    has_xy = np.isfinite(lon) & np.isfinite(lat)
    x, y = np.full(len(pts), np.nan), np.full(len(pts), np.nan)
    if has_xy.any():
        x[has_xy], y[has_xy] = warp("EPSG:4326", ref["crs"], lon[has_xy], lat[has_xy])
    col, row = cell_of(grid, x, y)
    used = (col >= 0) & inside[row, col]
    in_area = np.any([shapely.intersects_xy(g, x, y) for g in area.geometry], axis=0)
    if not used.any():
        fail("No point falls on a cell of the study area. Check the area and that longitude and latitude are not swapped.")

    log_step(3, "Write the stack and read it at the points")
    env = pd.DataFrame(index=pts.index)
    out = Path(output_dir)
    with tempfile.TemporaryDirectory() as tmp:          # nothing is left behind if a layer fails
        with rasterio.open(Path(tmp) / "stack.tif", "w", driver="GTiff", width=grid["ncol"], height=grid["nrow"],
                           count=len(layers), dtype="float32", crs=ref["crs"], transform=transform, nodata=NODATA,
                           compress="lzw", BIGTIFF="IF_SAFER") as dst:
            for i, v in enumerate(layers, start=1):
                a = np.where(inside, read_on_grid(v, grid, v["aligned"], v["name"] in categorical), np.nan)
                ok = np.isfinite(a)
                if not ok.any():
                    fail("Layer %s has no value inside the study area.", v["name"])
                logger.info("%s: %d cells with data of %d, from %.6g to %.6g", v["name"], ok.sum(), inside.sum(),
                            a[ok].min(), a[ok].max())
                dst.write(np.where(ok, a, NODATA).astype("float32"), i)
                dst.set_band_description(i, v["name"])
                env[v["name"]] = np.where(used & ok[row, col], a[row, col], np.nan)
        out.mkdir(parents=True, exist_ok=True)
        shutil.move(Path(tmp) / "stack.tif", out / "predictors_stack.tif")

    save = {"index": False, "na_rep": "NA", "float_format": "%.15g", "encoding": "utf-8"}
    env.to_csv(out / "env_matrix.csv", **save)       # input of collinearity_check
    pd.concat([pts, env], axis=1).to_csv(out / "points_with_env.csv", **save)
    full = env.notna().all(axis=1).to_numpy()
    logger.info("Points with a value in every layer: %d of %d", full.sum(), len(pts))
    for n, why in (((~has_xy).sum(), "without coordinates"),
                   ((has_xy & ~used & ~in_area).sum(), "outside the study area"),
                   ((has_xy & ~used & in_area).sum(), "inside the study area, but in an edge cell whose centre is outside it"),
                   ((used & ~full).sum(), "on NoData of at least one layer")):
        if n:
            logger.warning("%d point(s) kept with NA: %s", n, why)
    logger.info("Written in %s: predictors_stack.tif, points_with_env.csv, env_matrix.csv", out)


if __name__ == "__main__":
    main()
