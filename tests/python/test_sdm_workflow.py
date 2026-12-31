# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""workflows/run-sdm-study in Python: each step must be able to read what the previous one wrote."""
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

yaml = pytest.importorskip("yaml")
rasterio = pytest.importorskip("rasterio")
gpd = pytest.importorskip("geopandas")
pytest.importorskip("sklearn")
pytest.importorskip("rasterstats")
ROOT = Path(__file__).resolve().parents[2]


def step(cwd, script, *args):
    r = subprocess.run([sys.executable, str(ROOT / "skills" / script), *map(str, args)], cwd=cwd,
                       capture_output=True, text=True, encoding="utf-8",
                       env={**os.environ, "MPLBACKEND": "Agg", "PYTHONUTF8": "1"})
    assert r.returncode == 0, f"{script}\n{r.stdout}\n{r.stderr}"
    return r.stdout


@pytest.mark.parametrize("raster_crs", ["EPSG:4326", "EPSG:5880"])
def test_sdm_workflow_from_raw_records_to_validation(tmp_path, raster_crs):
    from rasterio.transform import from_bounds
    from rasterio.warp import transform as warp
    from shapely.geometry import box

    rng = np.random.default_rng(2)
    n, bounds = 60, (-55, -15, -47, -7)
    if raster_crs != "EPSG:4326":
        (x0, x1), (y0, y1) = warp("EPSG:4326", raster_crs, [-55, -47], [-15, -7])
        bounds = (x0, y0, x1, y1)
    tr = from_bounds(*bounds, n, n)
    rows, cols = np.mgrid[0:n, 0:n]
    driver = np.sin(cols / 9) + np.cos(rows / 7)
    layers = {"driver": driver, "copy": driver * 2 + rng.normal(0, .05, (n, n)),
              "noise": np.sin(rows / 4 + cols / 11)}
    (tmp_path / "rasters").mkdir()
    for name, a in layers.items():
        with rasterio.open(tmp_path / "rasters" / f"{name}.tif", "w", driver="GTiff", width=n, height=n, count=1,
                           dtype="float32", crs=raster_crs, transform=tr) as dst:       # no NoData declared
            dst.write(a.astype("float32"), 1)

    # Raw records: 200 real ones from the known distribution, plus duplicates and bad coordinates
    p = np.exp(2.5 * driver).ravel()
    k = rng.choice(n * n, 200, replace=False, p=p / p.sum())
    x, y = tr * (k % n + 0.5, k // n + 0.5)
    lon, lat = warp(raster_crs, "EPSG:4326", x, y)
    raw = pd.DataFrame({"species": "Aa bb", "decimalLongitude": lon, "decimalLatitude": lat, "year": 2001})
    raw = pd.concat([raw, raw.head(20), raw.head(3).assign(decimalLatitude=0.0, decimalLongitude=0.0)])
    raw.to_csv(tmp_path / "raw.csv", index=False)
    # Calibration area in longitude/latitude, smaller than the rasters
    gpd.GeoDataFrame(geometry=[box(-54, -14, -48, -8)], crs="EPSG:4326").to_file(tmp_path / "area.shp")

    step(tmp_path, "ecological-data-foundation/scripts/clean_occurrences.py", "raw.csv", "data", "--thin-km", 15)
    step(tmp_path, "geoprocessing-for-ecology/scripts/stack_and_extract.py",
         "rasters", "data/data_clean.csv", "area.shp", "data")
    with rasterio.open(tmp_path / "data/predictors_stack.tif") as src:
        assert src.descriptions == ("copy", "driver", "noise")
        inside = np.isfinite(src.read(1, masked=True).filled(np.nan)).mean()
    assert 0.4 < inside < 1                       # cells outside the calibration area are NoData

    step(tmp_path, "predictive-modeling-best-practices/scripts/collinearity_check.py", "data/env_matrix.csv", "outputs")
    chosen = (tmp_path / "outputs/selected_predictors.txt").read_text().split()
    assert "noise" in chosen and len({"driver", "copy"} & set(chosen)) == 1

    params = yaml.safe_load((ROOT / "skills/reproducible-ecology-pipeline/resources/params-yaml-template.yaml")
                            .read_text(encoding="utf-8"))
    params["data"].update(occurrences="data/data_clean.csv", predictors_stack="data/predictors_stack.tif")
    params["modeling"].update(background_n=800, algorithms=["random_forest", "brt"], cv_block_size_km=150)
    (tmp_path / "params.yaml").write_text(yaml.safe_dump(params))
    log = step(tmp_path, "species-distribution-modeling/scripts/sdm_pipeline.py", "params.yaml", "outputs/sdm")
    assert "random cells of the predictor stack" in log
    assert len(pd.read_csv(tmp_path / "outputs/sdm/background.csv")) == 800
    # The recorded settings are those used, not those asked for: the template lists three n_trees
    meta = json.loads((tmp_path / "outputs/sdm/run_metadata.json").read_text(encoding="utf-8"))
    assert meta["parameters"]["brt"]["n_trees"] == 500 and meta["parameters"]["background"] == 800
    assert meta["parameters"]["predictors"] == chosen and "rasterio" in meta["packages"]
    assert set(meta["inputs"]) == {"params", "occurrences", "predictors_stack", "selected_predictors"}
    with rasterio.open(tmp_path / "outputs/sdm/suitability_current.tif") as src:
        suit = src.read(1, masked=True).filled(np.nan)
        cc, rr = np.meshgrid(np.arange(src.width) + .5, np.arange(src.height) + .5)
        gx, gy = src.transform * (cc, rr)
    c0, r0 = ~tr * (gx, gy)
    truth = driver[np.floor(r0).astype(int), np.floor(c0).astype(int)]
    ok = np.isfinite(suit)
    assert pd.Series(suit[ok]).corr(pd.Series(truth[ok]), method="spearman") > 0.8

    step(tmp_path, "model-validation-and-uncertainty/scripts/validate_sdm.py",
         "outputs/sdm/cv_predictions.csv", "outputs/validation")
    assert (tmp_path / "outputs/validation/performance_metrics.csv").exists()
