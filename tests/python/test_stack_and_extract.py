# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""stack_and_extract.py against answers worked out by hand, and stack_and_extract.R against the same answers
when Rscript with terra and sf is at hand (test-stack-and-extract.R covers the stops of the R version)."""
import functools
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

rasterio = pytest.importorskip("rasterio")
gpd = pytest.importorskip("geopandas")
from rasterio.transform import from_origin   # noqa: E402
from rasterio.warp import transform as warp  # noqa: E402
from shapely.geometry import LineString, Polygon, box  # noqa: E402

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/species-distribution-modeling/scripts"
BOTH = pytest.mark.parametrize("language", ["python", "R"])


@functools.lru_cache
def has_r():
    return bool(shutil.which("Rscript")) and subprocess.run(
        ["Rscript", "-e", "library(terra); library(sf)"], capture_output=True).returncode == 0


def run(d, language="python", area="area.gpkg", points="points.csv", out="out", extra=()):
    if language == "R" and not has_r():
        pytest.skip("Rscript with terra and sf not available")
    call = ["Rscript", SCRIPTS / "stack_and_extract.R"] if language == "R" else [sys.executable, SCRIPTS / "stack_and_extract.py"]
    r = subprocess.run([*map(str, call), "rasters", points, area, out, *extra], cwd=d, capture_output=True,
                       text=True, encoding="utf-8", env={**os.environ, "PYTHONUTF8": "1"})
    return r.returncode, r.stdout + r.stderr


def raster(d, name, a, transform=from_origin(-50, 0, .1, .1), crs="EPSG:4326", nodata=None, scale=None, bands=None):
    a = np.asarray(a)
    a = a if a.ndim == 3 else a[None]
    (d / "rasters").mkdir(exist_ok=True)
    with rasterio.open(d / "rasters" / name, "w", driver="GTiff", count=a.shape[0], height=a.shape[1], width=a.shape[2],
                       dtype=a.dtype, crs=crs, transform=transform, nodata=nodata) as dst:
        dst.write(a)
        if scale:
            dst.scales, dst.offsets = [scale[0]], [scale[1]]
        for i, b in enumerate(bands or [], start=1):
            dst.set_band_description(i, b)


def polygons(d, *geoms, name="area.gpkg", crs="EPSG:4326"):
    gpd.GeoDataFrame(geometry=list(geoms), crs=crs).to_file(d / name)


def points(d, lon, lat, **other):
    pd.DataFrame({**other, "decimalLongitude": lon, "decimalLatitude": lat}).to_csv(d / "points.csv", index=False)


def stack(d, out="out"):
    with rasterio.open(d / out / "predictors_stack.tif") as src:
        return dict(zip(src.descriptions, src.read(masked=True).astype(float).filled(np.nan))), src.transform


ROW, COL = np.mgrid[0:10, 0:10]
CODE = (10 * ROW + COL).astype("float32")           # 1 degree square, cells of 0.1: the value tells row and column


@pytest.fixture
def d(tmp_path):
    raster(tmp_path, "code.tif", CODE)
    polygons(tmp_path, box(-50, -1, -49, 0))
    points(tmp_path, [-49.61], [-.29])
    return tmp_path


@BOTH
def test_values_are_those_of_the_cell_in_physical_units_for_every_band(d, language):
    land = np.full((10, 10), 3, "uint8")
    land[2, 3] = 33                                 # one cell of another class: interpolation would give 18.6
    raster(d, "land.tif", land)
    raw = np.full((10, 10), 2982, "uint16")
    raw[5, 5] = 65535
    raster(d, "chelsa.tif", raw, nodata=65535, scale=(.1, -273.15))
    raster(d, "clima.tif", np.stack([CODE, CODE + 1000]), bands=["temp", "chuva"])
    raster(d, "plain.tiff", np.stack([CODE, CODE + 500]))
    #         row 2 col 3   row 5 col 5   no data  outside  on the corner of 4 cells
    points(d, ["-49.61", "-49.45", "", "-48", "-49.5"], ["-.29", "-.55", "-.5", "-.5", "-.5"],
           id=["007", "1e5", "T", "", "ação"])
    code, log = run(d, language)
    assert code == 0, log
    t = pd.read_csv(d / "out/points_with_env.csv", dtype=str, keep_default_na=False)
    assert list(t.id) == ["007", "1e5", "T", "", "ação"] and list(t.decimalLongitude) == ["-49.61", "-49.45", "", "-48", "-49.5"]
    env = pd.read_csv(d / "out/env_matrix.csv")
    nan = np.nan
    expected = {"chelsa": [25.05, nan, nan, nan, nan], "temp": [23, 55, nan, nan, 55], "chuva": [1023, 1055, nan, nan, 1055],
                "code": [23, 55, nan, nan, 55], "land": [33, 3, nan, nan, 3],
                "plain_1": [23, 55, nan, nan, 55], "plain_2": [523, 555, nan, nan, 555]}
    assert list(env.columns) == list(expected) == list(t.columns[3:])
    np.testing.assert_allclose(env.to_numpy(), np.array(list(expected.values())).T, rtol=1e-12)
    assert "1 point(s) kept with NA: without coordinates" in log
    assert "1 point(s) kept with NA: outside the study area" in log
    assert "2 point(s) kept with NA: on NoData of at least one layer" in log
    bands, _ = stack(d)
    np.testing.assert_allclose(bands["code"], CODE)
    assert np.isnan(bands["chelsa"]).sum() == 1 and np.nanmax(abs(bands["chelsa"] - 25.05)) < 1e-5


@BOTH
def test_points_inside_the_area_but_in_an_edge_cell_are_counted(d, language):
    # Columns 1-5 and rows 1-5 have their centre inside; the area also enters columns 0 and 6 and rows 0 and 6
    polygons(d, box(-49.93, -.63, -49.37, -.07))
    points(d, [-49.92, -49.38, -49.65, -49.65, -49.95], [-.35, -.35, -.08, -.35, -.35])
    code, log = run(d, language)
    assert code == 0, log
    np.testing.assert_array_equal(pd.read_csv(d / "out/env_matrix.csv").code, [np.nan] * 3 + [33, np.nan])
    assert "3 point(s) kept with NA: inside the study area, but in an edge cell" in log
    assert "1 point(s) kept with NA: outside the study area" in log
    bands, tr = stack(d)
    assert bands["code"].shape == (7, 7) and (round(tr.c, 9), round(tr.f, 9)) == (-50, 0)
    np.testing.assert_array_equal(bands["code"][1:6, 1:6], CODE[1:6, 1:6])
    assert np.isfinite(bands["code"]).sum() == 25


@BOTH
def test_layers_are_aligned_to_the_reference_grid(d, language):
    """A plane stays the same plane under bilinear resampling, finer or coarser; classes keep their codes."""
    def plane(x0, y0, res, n):
        x, y = np.meshgrid(x0 + (np.arange(n) + .5) * res, y0 - (np.arange(n) + .5) * res)
        return x, y, (2 * x + 3 * y).astype("float64")
    raster(d, "fine.tif", plane(-50.2, .2, .02, 70)[2], from_origin(-50.2, .2, .02, .02))
    raster(d, "coarse.tif", plane(-52, 2, .25, 16)[2], from_origin(-52, 2, .25, .25))
    half = np.kron(CODE.astype("uint8"), np.ones((2, 2), "uint8"))
    half[1::2, 1::2] += 100                         # lower right quarter: where the centre of a cell falls
    raster(d, "land.tif", half, from_origin(-50, 0, .05, .05))
    # Brazil Polyconic, 2 km cells, value = latitude of the cell
    gx, gy = np.meshgrid(5.3e6 + (np.arange(150) + .5) * 2000, 1.01e7 - (np.arange(120) + .5) * 2000)
    lat = np.array(warp("EPSG:5880", "EPSG:4326", gx.ravel(), gy.ravel())[1]).reshape(gx.shape)
    x0, y0 = warp("EPSG:4326", "EPSG:5880", [-49.5], [-.5])
    assert gx.min() < x0[0] < gx.max() and gy.min() < y0[0] < gy.max()
    raster(d, "lat.tif", lat, from_origin(5.3e6, 1.01e7, 2000, 2000), crs="EPSG:5880")
    points(d, [-49.61, -49.05], [-.29, -.95])

    code, log = run(d, language, extra=["code", "land"])
    assert code == 0, log
    assert "resampling = land: nearest cell" in log and "resampling = fine: bilinear" in log
    bands, _ = stack(d)
    x, y, truth = plane(-50, 0, .1, 10)
    np.testing.assert_allclose(bands["fine"], truth, atol=2e-5)
    np.testing.assert_allclose(bands["coarse"], truth, atol=2e-5)
    np.testing.assert_array_equal(bands["land"], CODE + 100)
    np.testing.assert_array_equal(bands["code"], CODE)
    np.testing.assert_allclose(bands["lat"], y, atol=1e-3)
    env = pd.read_csv(d / "out/env_matrix.csv")
    assert list(env.land) == [123, 199] and list(env.code) == [23, 99]


@BOTH
@pytest.mark.parametrize("west, left", [(-180, 7.3), (-73.99, 11.6), (-50.3, 4.2)])
def test_cells_of_half_the_size_give_the_mean_of_four(tmp_path, language, west, left):
    """2.5 to 5 arc-minutes: the last digit of the cell size once chose between two rules, by clip area and language.
    Infinite values (logarithm of zero) are no data."""
    d, size = tmp_path, 1 / 12
    fine = np.random.default_rng(1).normal(size=(80, 80)).astype("float32")
    raster(d, "fine.tif", fine, from_origin(west, 5.5, size / 2, size / 2))
    log = np.ones((40, 40), "float32")
    log[20, 20] = -np.inf
    raster(d, "log.tif", log, from_origin(west, 5.5, size, size))
    polygons(d, box(west + left * size, 5.5 - 33.7 * size, west + 29.4 * size, 5.5 - 6.1 * size))
    points(d, [west + 20.5 * size, west + 21.5 * size], [5.5 - 20.5 * size] * 2)
    code, out = run(d, language, extra=["log"])
    assert code == 0, out
    bands, tr = stack(d)
    row, col = round((5.5 - tr.f) / size), round((tr.c - west) / size)
    mean = fine.reshape(40, 2, 40, 2).mean(axis=(1, 3))[row:row + 28, col:col + bands["fine"].shape[1]]
    inside = np.isfinite(bands["fine"])
    assert inside.sum() > 300
    np.testing.assert_allclose(bands["fine"][inside], mean[inside], atol=1e-5)
    env = pd.read_csv(d / "out/env_matrix.csv")
    np.testing.assert_array_equal(env.log, [np.nan, 1])
    assert "1 point(s) kept with NA: on NoData of at least one layer" in out


def test_r_and_python_give_the_same_values_on_noise(tmp_path):
    """Noise, gaps, borders along cell centres and points on cell edges: any difference in the rules would show."""
    d, rng = tmp_path, np.random.default_rng(4)
    def noise(n):
        a = rng.normal(size=(n, n)).astype("float32")
        a[rng.random((n, n)) < .05] = np.nan
        return a
    raster(d, "ref.tif", noise(40))
    raster(d, "fine.tif", noise(300), from_origin(-50.1, .1, .0143, .0143))
    raster(d, "similar.tif", noise(70), from_origin(-50.1, .1, .063, .063))
    raster(d, "land.tif", rng.choice([3, 12, 33], (230, 260)).astype("uint8"),
           from_origin(5.38e6, 1.005e7, 2000, 2000), crs="EPSG:5880", nodata=12)
    polygons(d, Polygon([(-49.9, -.2), (-46.5, -.35), (-47.2, -3.3), (-48.5, -1.5), (-49.55, -3.9)]), box(-47, -1, -46.25, -.15))
    lon, lat = rng.uniform(-50, -46, 400).round(5), rng.uniform(-4, 0, 400).round(5)
    lon[:80], lat[40:120] = lon[:80].round(1), lat[40:120].round(1)
    points(d, lon, lat)
    for language in ("R", "python"):
        code, log = run(d, language, out=language, extra=["ref", "land"])
        assert code == 0, log
    (a, ta), (b, tb) = stack(d, "R"), stack(d, "python")
    assert list(a) == list(b) == ["fine", "land", "ref", "similar"] and ta.almost_equals(tb, 1e-9)
    for name in a:
        np.testing.assert_allclose(a[name], b[name], atol=2e-5, err_msg=name)
    x, y = (pd.read_csv(d / v / "points_with_env.csv") for v in ("R", "python"))
    np.testing.assert_allclose(x, y, atol=2e-5)
    assert x.ref.notna().sum() > 100


def test_unusable_input_stops_with_a_reason(d):
    def stops(reason, **kw):
        code, log = run(d, out="bad", **kw)
        assert code == 1 and reason in log and "Traceback" not in log, log
        assert not (d / "bad").exists()

    good = pd.read_csv(d / "points.csv")
    def table(name, t, **kw):
        t.to_csv(d / name, index=False, **kw)
        return name
    names = {"decimalLongitude": "lon", "decimalLatitude": "lat"}
    stops("Columns present: lon, lat", points=table("names.csv", good.rename(columns=names)))
    stops("separated by commas", points=table("semicolon.csv", good, sep=";"))
    stops("not decimal degrees, for example '665200", points=table("metres.csv", good.assign(decimalLongitude=665200.0)))
    stops("not decimal degrees, for example '49W'", points=table("text.csv", good.assign(decimalLongitude="49W")))
    stops("name of a layer: code", points=table("again.csv", good.assign(code=1)))
    stops("not swapped", points=table("swapped.csv", good.rename(columns=dict(zip(names, reversed(list(names)))))))
    stops("Input not found: nothing.csv", points="nothing.csv")
    for name, text in {"trailing.csv": "-49.61,-.29,", "short.csv": "-49.61"}.items():
        (d / name).write_text(f"decimalLongitude,decimalLatitude\n{text}\n")
        stops("same number of fields in every line", points=name)
    (d / "twice.csv").write_text("decimalLongitude,decimalLatitude,decimalLongitude\n-49.61,-.29,-49.1\n")
    stops("more than one column", points="twice.csv")
    (d / "latin1.csv").write_bytes("decimalLongitude,decimalLatitude,nota\n-49.61,-.29,ação\n".encode("latin-1"))
    stops("is not UTF-8", points="latin1.csv")

    gpd.GeoDataFrame(geometry=[box(-50, -1, -49, 0)]).to_file(d / "nocrs.shp")
    stops("Study area without CRS", area="nocrs.shp")
    polygons(d, LineString([(-50, -1), (-49, 0)]), name="line.gpkg")
    stops("polygons only", area="line.gpkg")
    polygons(d, box(10, 10, 11, 11), name="far.gpkg")
    stops("does not overlap", area="far.gpkg")
    polygons(d, box(-49.64, -.26, -49.61, -.21), name="tiny.gpkg")
    stops("No cell has its centre", area="tiny.gpkg")

    stops("Not a layer: cod. Layers: code", extra=["cod"])
    stops("Not a layer: soil", extra=["code", "soil"])
    raster(d, "b.tif", CODE, from_origin(-50, 0, .2, .2))
    stops("another CRS, extent or resolution than b: code. Give reference_layer")
    raster(d, "b.tif", CODE, from_origin(-49.95, 0, .1, .1))
    stops("another CRS, extent or resolution")
    raster(d, "b.tif", CODE, crs="EPSG:4674")
    stops("another CRS, extent or resolution")
    raster(d, "b.tif", np.full((10, 10), -1.0), nodata=-1)
    stops("Layer b has no value inside the study area")
    raster(d, "b.tif", CODE, from_origin(-50, -1, .1, -.1))
    stops("rotated or not north-up: b.tif")
    raster(d, "b.tif", CODE)
    with rasterio.Env(GDAL_TIFF_INTERNAL_MASK=True), rasterio.open(d / "rasters/b.tif", "r+") as src:
        src.write_mask(CODE > 50)
    stops("Raster with a mask band: b.tif")
    raster(d, "b.tif", CODE, crs=None)
    stops("Raster without CRS: b.tif")
    (d / "rasters/b.tif").unlink()
    (d / "rasters/code.tif").unlink()
    stops("No .tif file in rasters")


@BOTH
def test_coordinates_do_not_depend_on_the_internet_connection(tmp_path, monkeypatch, language):
    """conda turns PROJ_NETWORK on; North Carolina has a datum grid to download."""
    raster(tmp_path, "a.tif", CODE, from_origin(1398000, 554000, 1000, 1000), crs="EPSG:2264")
    polygons(tmp_path, box(-81.01, 35.23, -80.99, 35.25))
    points(tmp_path, [-81.0], [35.24])
    monkeypatch.setenv("PROJ_NETWORK", "ON")
    monkeypatch.setenv("PROJ_NETWORK_ENDPOINT", "http://127.0.0.1:9")
    code, log = run(tmp_path, language)
    assert code == 0, log
    assert pd.read_csv(tmp_path / "out/env_matrix.csv")["a"].notna().all()
