# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Runs the scripts of model-validation-and-uncertainty on data with a known answer."""
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

rasterio = pytest.importorskip("rasterio")
metrics = pytest.importorskip("sklearn.metrics")
from scipy.spatial.distance import cdist  # noqa: E402

SCRIPTS = Path(__file__).parents[2] / "skills/model-validation-and-uncertainty/scripts"


def run(cwd, name, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / name), *map(str, args)], cwd=cwd, capture_output=True, text=True)


def validate(tmp_path, script, observed, predicted):
    pd.DataFrame({"observed": observed, "predicted": predicted}).to_csv(tmp_path / "p.csv", index=False)
    done = run(tmp_path, script, "p.csv", "out")
    assert done.returncode == 0, done.stdout + done.stderr
    return pd.read_csv(tmp_path / "out/performance_metrics.csv").set_index("metric")["value"]


both = pytest.mark.parametrize("script", ["validate_sdm.py", "validate_model.py"])


@both
def test_constant_predictions_are_worth_nothing(tmp_path, script):
    m = validate(tmp_path, script, [1] * 20 + [0] * 20, [0.5] * 40)
    assert m["AUC-ROC"] == 0.5 and m["MaxTSS"] == 0


@both
def test_scale_of_the_predictions_does_not_matter(tmp_path, script):
    m = validate(tmp_path, script, [0] * 20 + [1] * 20, np.r_[np.linspace(1e-4, 2e-4, 20), np.linspace(3e-4, 4e-4, 20)])
    assert m["AUC-ROC"] == 1 and m["MaxTSS"] == 1
    assert m["Threshold_MaxTSS"] == pytest.approx(3e-4)


@both
def test_metrics_of_a_known_model(tmp_path, script):
    rng = np.random.default_rng(8)
    x = rng.normal(-0.5, 1.2, 6000)
    y = rng.random(6000) < 1 / (1 + np.exp(-x))
    p = np.round(1 / (1 + np.exp(-x)), 2)              # rounding makes ties
    m = validate(tmp_path, script, y.astype(int), p)
    fpr, tpr, _ = metrics.roc_curve(y, p)
    assert m["AUC-ROC"] == pytest.approx(metrics.roc_auc_score(y, p), abs=1e-4)
    assert m["MaxTSS"] == pytest.approx((tpr - fpr).max(), abs=1e-4)
    assert m["Calibration_slope"] == pytest.approx(1, abs=0.1)
    assert m["Calibration_intercept"] == pytest.approx(0, abs=0.1)
    assert m["Boyce"] > 0.95
    # Too confident by a factor of 2 on the logit scale, and shifted
    m = validate(tmp_path, script, y.astype(int), 1 / (1 + np.exp(-(2 * x + 1))))
    assert m["Calibration_slope"] == pytest.approx(0.5, abs=0.05)
    assert m["Calibration_intercept"] == pytest.approx(-0.5, abs=0.1)


@both
def test_bad_input_stops(tmp_path, script):
    for observed in ([1, 2] * 10, [1] * 20):
        pd.DataFrame({"observed": observed, "predicted": 0.5}).to_csv(tmp_path / "p.csv", index=False)
        assert run(tmp_path, script, "p.csv", "bad").returncode != 0
    assert not (tmp_path / "bad/performance_metrics.csv").exists()


def write(path, arrays):
    with rasterio.open(path, "w", driver="GTiff", height=arrays[0].shape[0], width=arrays[0].shape[1], count=len(arrays),
                       dtype="float32", crs="EPSG:31982", transform=rasterio.transform.from_origin(5e5, 9e6, 1000, 1000),
                       nodata=-9999) as dst:
        for i, a in enumerate(arrays, 1):
            dst.write(a.astype("float32"), i)
            dst.set_band_description(i, f"v{i}")


def test_extrapolation(tmp_path):
    rng = np.random.default_rng(9)
    cal = [rng.uniform(0, 1, (30, 30)), rng.uniform(10, 20, (30, 30))]
    new = [rng.uniform(0.2, 0.8, (20, 20)), rng.uniform(12, 18, (20, 20))]
    new[0][:3], new[1][-3:] = 2.0, 5.0                 # 120 of 400 cells out of range
    new[0][:, 0] = -9999                               # no data: 6 of them
    write(tmp_path / "cal.tif", cal)
    write(tmp_path / "new.tif", new)
    done = run(tmp_path, "extrapolation_risk.py", "cal.tif", "new.tif", "out")
    assert done.returncode == 0, done.stdout + done.stderr
    share = pd.read_csv(tmp_path / "out/extrapolation_summary.csv")["value"]
    assert share[0] == pytest.approx(100 * 114 / 380, abs=0.01) and share[3] == share[0]

    with rasterio.open(tmp_path / "out/mop_layer.tif") as m, rasterio.open(tmp_path / "out/mess_layer.tif") as s:
        mop, mess = m.read(1, masked=True).filled(np.nan), s.read(1, masked=True).filled(np.nan)
    data = np.arange(20) > 0
    assert np.isnan(mop[:, 0]).all() and np.isfinite(mop[:, data]).all()
    outside = np.zeros((20, 20), bool)
    outside[:3], outside[-3:] = True, True
    assert np.array_equal((mop == 0)[:, data], outside[:, data]) and np.array_equal((mess < 0)[:, data], outside[:, data])

    # By hand: mean distance to the nearest 10% of the calibration cells
    ref = np.column_stack([np.float32(a).ravel() for a in cal]).astype(float)
    x = np.column_stack([np.float32(a)[:, data].ravel() for a in new]).astype(float)
    sd = ref.std(axis=0, ddof=1)
    d = np.sort(cdist(x / sd, ref / sd), axis=1)[:, :90].mean(axis=1)
    inside = ~outside[:, data].ravel()
    assert mop[:, data].ravel()[inside] == pytest.approx((1 - d / d.max())[inside], abs=1e-5)
    # MESS of Elith et al. (2010): 100 at the median, and minus the distance to the range, in % of the range
    assert mess[:, data].max() > 80
    assert mess[0, 5] == pytest.approx(100 * (ref[:, 0].max() - 2) / np.ptp(ref[:, 0]), rel=1e-4)


def test_extrapolation_share_is_of_the_area(tmp_path):
    rng = np.random.default_rng(1)
    for name, values in (("cal", rng.uniform(size=(20, 20))), ("new", np.repeat([5., .5], 200).reshape(20, 20))):
        with rasterio.open(tmp_path / f"{name}.tif", "w", driver="GTiff", height=20, width=20, count=1, dtype="float64",
                           crs="EPSG:4326", transform=rasterio.Affine(1, 0, 0, 0, -4, 80)) as dst:    # 0 to 80 degrees north
            dst.write(values, 1)
            dst.set_band_description(1, "v1")
    done = run(tmp_path, "extrapolation_risk.py", "cal.tif", "new.tif", "out")
    assert done.returncode == 0, done.stdout + done.stderr
    share = pd.read_csv(tmp_path / "out/extrapolation_summary.csv")["value"]
    s40, s80 = np.sin(np.radians([40, 80]))
    assert share[0] == pytest.approx(100 * (s80 - s40) / s80, abs=0.1) and share[3] == share[0]
