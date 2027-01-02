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
import rasterio.warp                         # noqa: E402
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
    # From the presences left out of each fold: the models memorise the ones they were fitted to
    cv = pd.read_csv(out / "cv_predictions.csv")
    assert s1["threshold_value"] == pytest.approx(cv.loc[cv["observed"] == 1, "predicted"].quantile(0.1), abs=1e-3)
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
    warm[:] = 0
    warm[0, :30] = 20                               # the northern half: half of the cells, more than half of the area
    write_stack(sim["dir"] / "half.tif", warm, NAMES)
    run("predict_distribution.py", out / "ensemble_models.pkl", "half.tif", "half", cwd=sim["dir"])
    north = np.sin(np.radians([7, 11, 15]))
    assert pd.read_csv(sim["dir"] / "half/prediction_summary.csv")["pct_novel_climate"][0] == \
        pytest.approx(100 * (north[1] - north[0]) / (north[2] - north[0]), abs=0.01)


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


@pytest.fixture(scope="module")
def two_species(sim):
    """The records of sim plus 40 of another species, in one file, as clean_occurrences may write it."""
    d = sim["dir"]
    a = pd.read_csv(d / "occ.csv").assign(species="Aa bb", scientificName="Aa bb (Author, 1900)")
    b = pd.read_csv(d / "bg.csv").head(40).assign(species="Cc dd", scientificName="Cc dd Author, 1900")
    pd.concat([a, b]).to_csv(d / "two.csv", index=False)
    pd.concat([a, b]).drop(columns="species").to_csv(d / "two_sci.csv", index=False)
    a.to_csv(d / "one.csv", index=False)
    t = pd.read_csv(d / "table.csv")
    pres = t[t["pa"] == 1].assign(species="Aa bb")
    pd.concat([pres, pres.head(40).assign(species="Cc dd"), t[t["pa"] == 0]]).to_csv(d / "two_table.csv", index=False)
    return d


def fit_species(sim, occurrences, species=None, **data):
    p = {**sim["params"], "data": data or {**sim["params"]["data"], "occurrences": occurrences},
         "modeling": {**sim["params"]["modeling"], "algorithms": ["random_forest"]}}
    p.pop("species", None)
    if species is not None:
        p["species"] = species
    (sim["dir"] / "sp.yaml").write_text(yaml.safe_dump(p))
    return run("sdm_pipeline.py", "sp.yaml", "sp", cwd=sim["dir"])


@pytest.mark.parametrize("occurrences,species", [("two.csv", "Aa bb"), ("two.csv", "aa_bb"), ("two_sci.csv", "Aa bb")])
def test_only_the_species_of_params_is_used(sim, two_species, occurrences, species):
    r = fit_species(sim, occurrences, species)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Presences: 150 |" in r.stdout and "150 rows used, 40 ignored" in r.stdout


def test_several_species_without_a_valid_choice_stop_the_script(sim, two_species):
    for species in (None, "Ee ff", ["Aa bb", "Cc dd"]):
        r = fit_species(sim, "two.csv", species)
        assert r.returncode == 1 and "Aa bb" in r.stdout and "Cc dd" in r.stdout, r.stdout


def test_one_species_needs_no_key_and_another_name_gives_a_warning(sim, two_species):
    r = fit_species(sim, "one.csv")
    assert r.returncode == 0 and "Presences: 150 |" in r.stdout, r.stdout
    r = fit_species(sim, "one.csv", "Ee ff")
    assert r.returncode == 0 and "Presences: 150 |" in r.stdout and "is not the species of the file" in r.stdout


def test_table_keeps_its_background_when_the_species_is_chosen(sim, two_species):
    r = fit_species(sim, None, "Aa bb", points_with_env="two_table.csv", selected_predictors="sel.txt")
    assert r.returncode == 0, r.stdout + r.stderr
    assert "Presences: 150 | Background: 600" in r.stdout
    assert fit_species(sim, None, points_with_env="two_table.csv", selected_predictors="sel.txt").returncode == 1


def test_species_choice_rules():
    def rows(names, wanted=None, column="species", presence=None):
        return sdm_common.select_species(pd.DataFrame({column: names}), wanted, presence)[0].tolist()

    # Authorship and subspecies do not make another species; unnamed taxa do
    sci = ["Aa bb (L., 1758)", "Aa bb cc Author, 1900", "Aa bb", None]
    assert rows(sci, column="scientificName") == [True] * 4
    assert rows(sci, "Aa bb cc", "scientificName") == [False, True, False, False]
    with pytest.raises(ValueError, match="Aa sp. A"):
        rows(["Aa sp. A", "Aa sp. B"], column="scientificName")
    assert rows(["Aa sp A", "Aa sp B"], "Aa sp A") == [True, False]
    assert rows(["Aa bb", "Aa bbc"], "Aa bb") == [True, False]
    # A genus alone would pool its species; a list of one name is one name
    with pytest.raises(ValueError, match="not found"):
        rows(["Aa bb", "Aa cc"], "Aa")
    assert rows(["Aa", "Aa bb"], "Aa") == [True, False]
    assert rows(["Aa bb", "Cc dd"], ["Aa bb"]) == [True, False]
    for column in ("Species", "scientific_name"):
        assert rows(["Aa bb", "Cc dd"], "Aa bb", column) == [True, False]
    # In a table of several species, the absences of the others are left out
    assert rows(["Aa bb", "Cc dd", "Cc dd", "Aa bb", None], "Aa bb", presence=[1, 1, 0, 0, 0]) == \
        [True, False, False, True, True]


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


def test_cell_areas_are_true_areas_in_any_projection():
    """Web Mercator, the projection of most web maps, makes areas at 55 degrees three times too large."""
    degrees = sdm_common.cell_areas_km2(from_origin(-5, 60, .1, .1), rasterio.CRS.from_epsg(4326), (100, 100)).sum()
    left, bottom, right, top = rasterio.warp.transform_bounds("EPSG:4326", "EPSG:3857", -5, 50, 5, 60)
    mercator = from_origin(left, top, (right - left) / 80, (top - bottom) / 90)
    assert sdm_common.cell_areas_km2(mercator, rasterio.CRS.from_epsg(3857), (90, 80)).sum() == pytest.approx(degrees, rel=.005)
    equal_area = from_origin(-5e6, 4e6, 5000, 5000)
    np.testing.assert_allclose(sdm_common.cell_areas_km2(equal_area, rasterio.CRS.from_epsg(6933), (120, 130)), 25, rtol=1e-3)
    with pytest.raises(ValueError, match="no CRS"):
        sdm_common.cell_areas_km2(equal_area, None, (120, 130))


def test_a_stack_without_crs_takes_the_one_of_the_points_or_stops(sim):
    with rasterio.open(sim["dir"] / "stack.tif") as src:
        profile, cube = {**src.profile, "crs": None}, src.read()
    with rasterio.open(sim["dir"] / "nocrs.tif", "w", **profile) as dst:
        dst.write(cube)
        for i, n in enumerate(NAMES):
            dst.set_band_description(i + 1, n)
    for f in ("occ", "bg"):
        pd.read_csv(sim["dir"] / f"{f}.csv").set_axis(["x", "y"], axis=1).to_csv(sim["dir"] / f"{f}_xy.csv", index=False)

    def with_data(name, **data):
        return fit({**sim, "params": {**sim["params"], "data": {**sim["params"]["data"], **data}}}, name, algorithms=["random_forest"])
    r, out = with_data("nocrs", predictors_stack="nocrs.tif")
    assert r.returncode == 0 and "has no CRS. Assuming the CRS of the points (EPSG:4326)" in r.stdout + r.stderr
    assert pd.read_csv(out / "prediction_summary.csv")["total_area_km2"][0] == pytest.approx(773_070, rel=.01)
    with rasterio.open(out / "suitability_current.tif") as src:
        assert src.crs.to_epsg() == 4326
    r, _ = with_data("nothing", predictors_stack="nocrs.tif", occurrences="occ_xy.csv", background="bg_xy.csv")
    assert r.returncode == 1 and "Neither the raster nor the points have a CRS" in r.stdout + r.stderr
