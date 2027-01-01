# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Runs sdm_pipeline.py and predict_distribution.py on a simulated species whose
distribution depends only on the first predictor, so the right answer is known."""
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

rasterio = pytest.importorskip("rasterio")
yaml = pytest.importorskip("yaml")
pytest.importorskip("sklearn")
from rasterio.transform import from_origin  # noqa: E402
from scipy.ndimage import gaussian_filter   # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills/species-distribution-modeling/scripts"
sys.path.insert(0, str(SCRIPTS))
import sdm_common  # noqa: E402

NAMES = ["driver", "noise1", "noise2"]


def run(script, *args, cwd):
    return subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], cwd=cwd,
                          capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "PYTHONUTF8": "1"})


def write_stack(path, cube, names):
    with rasterio.open(path, "w", driver="GTiff", height=60, width=60, count=len(names), dtype="float64",
                       crs="EPSG:4326", transform=from_origin(-55, -7, 8 / 60, 8 / 60)) as dst:
        for i, n in enumerate(names):
            dst.write(cube[i], i + 1)
            dst.set_band_description(i + 1, n)


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    d = tmp_path_factory.mktemp("sdm")
    rng = np.random.default_rng(1)
    cube = np.stack([gaussian_filter(rng.normal(size=(60, 60)), 4) for _ in NAMES])
    cube = (cube - cube.mean((1, 2), keepdims=True)) / cube.std((1, 2), keepdims=True)
    truth = 1 / (1 + np.exp(-(3 * cube[0] - 1)))
    rows, cols = np.divmod(np.arange(3600), 60)
    xy = pd.DataFrame({"decimalLongitude": -55 + (cols + .5) * 8 / 60, "decimalLatitude": -7 - (rows + .5) * 8 / 60})
    occ = rng.choice(3600, 150, replace=False, p=truth.ravel() / truth.sum())
    bg = rng.choice(3600, 600, replace=False)
    xy.iloc[occ].to_csv(d / "occ.csv", index=False)
    xy.iloc[bg].to_csv(d / "bg.csv", index=False)
    write_stack(d / "stack.tif", cube, NAMES)
    table = pd.concat([xy.iloc[occ].assign(pa=1), xy.iloc[bg].assign(pa=0)])
    for i, n in enumerate(NAMES):
        table[n] = cube[i].ravel()[table.index]
    table.to_csv(d / "table.csv", index=False)
    (d / "sel.txt").write_text("\n".join(NAMES))
    p = yaml.safe_load((ROOT / "skills/species-distribution-modeling/resources/params-yaml-template.yaml")
                       .read_text(encoding="utf-8"))
    p["hyperparameters"]["random_forest"]["n_trees"] = 100
    p["data"].update(occurrences=str(d / "occ.csv"), background=str(d / "bg.csv"),
                     predictors_stack=str(d / "stack.tif"))
    return {"dir": d, "params": p, "truth": truth, "cube": cube}


def fit(sim, name, **modeling):
    p = {**sim["params"], "modeling": {**sim["params"]["modeling"], **modeling}}
    (sim["dir"] / f"{name}.yaml").write_text(yaml.safe_dump(p))
    out = sim["dir"] / name
    return run("sdm_pipeline.py", f"{name}.yaml", out, cwd=sim["dir"]), out


def test_pipeline_recovers_truth_and_projection_matches(sim):
    r, out = fit(sim, "fit")
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-2000:]
    with rasterio.open(out / "suitability_current.tif") as src:
        suit = src.read(1)
    assert pd.Series(suit.ravel()).corr(pd.Series(sim["truth"].ravel()), method="spearman") > 0.85
    imp = pd.read_csv(out / "variable_importance.csv")
    assert (imp.sort_values("importance").groupby("algorithm").tail(1)["variable"] == "driver").all()
    assert pd.read_csv(out / "cv_performance.csv")["auc_ensemble"].mean() > 0.6
    assert "spatial block CV" in (out / "sdm_report.md").read_text(encoding="utf-8")
    s1 = pd.read_csv(out / "prediction_summary.csv").iloc[0]
    # Sphere of equal area: R^2 * dlon * (sin lat1 - sin lat2), about 773,000 km2
    assert s1["total_area_km2"] == pytest.approx(773_070, rel=0.01)

    # Same layers in another order, plus an unused one: same map, same area
    write_stack(sim["dir"] / "again.tif", np.stack([sim["cube"][0] * 0, *sim["cube"][[2, 0, 1]]]),
                ["extra", "noise2", "driver", "noise1"])
    r = run("predict_distribution.py", out / "ensemble_models.pkl", "again.tif", "proj", cwd=sim["dir"])
    assert r.returncode == 0, r.stdout + r.stderr
    s2 = pd.read_csv(sim["dir"] / "proj/prediction_summary.csv").iloc[0]
    assert s2["suitable_area_km2"] == pytest.approx(s1["suitable_area_km2"], rel=1e-6)
    assert s2["threshold_value"] == s1["threshold_value"]

    warm = sim["cube"].copy()
    warm[0] += 20
    write_stack(sim["dir"] / "warm.tif", warm, NAMES)
    run("predict_distribution.py", out / "ensemble_models.pkl", "warm.tif", "warm", "--scenario", "ssp585",
        cwd=sim["dir"])
    assert pd.read_csv(sim["dir"] / "warm/prediction_summary.csv")["pct_novel_climate"][0] == 100


def test_table_input_uses_spatial_folds_and_cv_fold_column(sim):
    p = {**sim["params"], "data": {"points_with_env": "table.csv", "selected_predictors": "sel.txt"},
         "modeling": {**sim["params"]["modeling"], "algorithms": ["random_forest"]}}
    (sim["dir"] / "t.yaml").write_text(yaml.safe_dump(p))
    r = run("sdm_pipeline.py", "t.yaml", "t1", cwd=sim["dir"])
    assert r.returncode == 0, r.stdout + r.stderr
    assert "spatial block CV" in (sim["dir"] / "t1/sdm_report.md").read_text(encoding="utf-8")
    t = pd.read_csv(sim["dir"] / "table.csv")
    t.assign(cv_fold=np.where(t["decimalLongitude"] < -51, 1, 2)).to_csv(sim["dir"] / "folds.csv", index=False)
    p["data"]["points_with_env"] = "folds.csv"
    (sim["dir"] / "t.yaml").write_text(yaml.safe_dump(p))
    r = run("sdm_pipeline.py", "t.yaml", "t2", cwd=sim["dir"])
    assert r.returncode == 0, r.stdout + r.stderr
    cv = pd.read_csv(sim["dir"] / "t2/cv_performance.csv")
    assert cv["n_test"].tolist() == [(t["decimalLongitude"] < -51).sum(), (t["decimalLongitude"] >= -51).sum()]


def test_unknown_threshold_is_rejected(sim):
    r, _ = fit(sim, "bogus", threshold_method="bogus")
    assert r.returncode == 1 and "Unknown modeling.threshold_method" in r.stdout


def test_shared_helpers_follow_their_definitions():
    assert sdm_common.max_tss([3, 4], [1, 2]) == (1.0, 3.0)
    ref = np.arange(11.0)[:, None]
    np.testing.assert_allclose(sdm_common.mess(np.array([[0.], [10.], [12.], [-5.]]), ref)[[0, 2, 3]], [0, -20, -50])
    x, y = np.tile(np.arange(0, 1000, 100.), 10), np.repeat(np.arange(0, 1000, 100.), 10)
    pa = np.tile([1, 0, 0, 0], 25)
    f = sdm_common.spatial_blocks(x, y, pa, 5, 200)
    d = pd.DataFrame({"f": f, "b": (x // 200) * 10 + y // 200, "pa": pa})
    assert (d.groupby("b")["f"].nunique() == 1).all() and (d.groupby("f")["pa"].sum() > 0).all()


def test_background_is_shared_when_presences_sit_in_one_corner():
    """Blocks without presences used to go all to the same fold."""
    rng = np.random.default_rng(1)
    x, y = (np.r_[rng.uniform(0, 900, 100), rng.uniform(0, 3000, 1000)] for _ in range(2))
    pa = np.r_[np.ones(100), np.zeros(1000)]
    fold = sdm_common.spatial_blocks(x, y, pa, 5, 300)
    n = pd.crosstab(fold, pa)
    assert n[0].min() > 120 and n[0].max() < 280 and n[1].min() >= 10
