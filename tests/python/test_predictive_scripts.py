# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Runs the scripts of predictive-modeling-best-practices on data with a known answer."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).parents[2]
SCRIPTS = ROOT / "skills/predictive-modeling-best-practices/scripts"
POINTS = ROOT / "tests/data/points_with_env.csv"


def run(cwd, script, table, *args):
    if isinstance(table, pd.DataFrame):
        table.to_csv(cwd / "in.csv", index=False)
        table = "in.csv"
    runner = [shutil.which("Rscript") or "Rscript", "--vanilla"] if script.endswith(".R") else [sys.executable]
    return subprocess.run([*runner, str(SCRIPTS / script), str(table), "out", *map(str, args)], cwd=cwd,
                          capture_output=True, text=True, env={**os.environ, "MPLBACKEND": "Agg"})


def collinearity(cwd, script, table, *args):
    done = run(cwd, script, table, *args)
    assert done.returncode == 0, done.stdout + done.stderr
    out = {f.stem: pd.read_csv(f) for f in (cwd / "out").glob("*.csv")}
    return (cwd / "out/selected_predictors.txt").read_text().split(), out, done.stdout + done.stderr


both = pytest.mark.parametrize("script", ["collinearity_check.py", pytest.param("collinearity_check.R", marks=pytest.mark.skipif(
    shutil.which("Rscript") is None, reason="Rscript not installed"))])


def normal(n=400, k=4, seed=1):
    """k columns with mean 0, variance 1 and correlation exactly 0."""
    x = np.random.default_rng(seed).normal(size=(n, k))
    q = np.linalg.qr(x - x.mean(0))[0]
    return q * np.sqrt(n - 1)


@both
def test_independent_predictors_with_large_means_are_kept(tmp_path, script):
    x = normal()
    table = pd.DataFrame({"temp_k": 300 + x[:, 0], "rain": 2000 + 20 * x[:, 1], "elev": 900 + 10 * x[:, 2]})
    selected, out, _ = collinearity(tmp_path, script, table)
    assert selected == ["temp_k", "rain", "elev"]
    assert out["vif_results"]["VIF"].tolist() == pytest.approx([1, 1, 1], abs=1e-3)
    assert list(out["high_correlation_pairs"].columns) == ["var1", "var2", "r"] and out["high_correlation_pairs"].empty


@both
def test_duplicated_column(tmp_path, script):
    x = normal()
    selected, out, _ = collinearity(tmp_path, script, pd.DataFrame({"a": x[:, 0], "b": x[:, 1], "copy": x[:, 0], "c": x[:, 2]}))
    assert out["high_correlation_pairs"].values.tolist() == [["a", "copy", 1]]
    assert selected == ["a", "b", "c"]                       # the later copy goes
    report = out["collinearity_report"].set_index("variable")
    assert np.isinf(report.loc[["a", "copy"], "VIF"]).all() and report.loc["copy", "decision"] == "remove"
    assert report.loc["b", "VIF"] == pytest.approx(1, abs=1e-3)


@both
def test_known_vif_and_threshold(tmp_path, script):
    x = normal()
    y = x[:, 0] + x[:, 1] + 0.5 * x[:, 2]                    # R2 on a and b = 2 / 2.25, so VIF = 9
    table = pd.DataFrame({"a": x[:, 0], "b": x[:, 1], "sum": 50 + y})
    selected, out, _ = collinearity(tmp_path, script, table, 9.1)
    assert selected == ["a", "b", "sum"]
    assert out["vif_results"].set_index("variable")["VIF"].to_dict() == pytest.approx({"a": 5, "b": 5, "sum": 9}, abs=1e-3)
    selected, out, _ = collinearity(tmp_path, script, table, 8.9)
    assert selected == ["a", "b"] and out["vif_results"]["VIF"].tolist() == pytest.approx([1, 1], abs=1e-3)


@both
def test_exact_sum_is_infinite_but_only_for_its_members(tmp_path, script):
    x = normal()
    table = pd.DataFrame({"bio5": x[:, 0], "bio6": x[:, 1], "other": x[:, 2], "bio7": x[:, 0] - x[:, 1]})
    selected, out, _ = collinearity(tmp_path, script, table)
    assert selected == ["bio5", "bio6", "other"]
    assert np.isinf(out["collinearity_report"]["VIF"]).tolist() == [True, True, False, True]


@both
def test_what_is_left_out_is_reported(tmp_path, script):
    x = normal()
    table = pd.DataFrame({"decimalLongitude": x[:, 3], "pa": [0, 1] * 200, "cv_fold": [1, 2, 3, 4] * 100, "a": x[:, 0],
                          "species": "x", "flat": 7.0, "b": x[:, 1]})
    table.loc[:4, "b"] = np.nan
    selected, out, log = collinearity(tmp_path, script, table)
    assert selected == ["a", "b"]
    for text in ("decimalLongitude, pa, cv_fold", "species", "5 of 400 rows dropped", "every row: flat"):
        assert text in log
    assert out["collinearity_report"].set_index("variable").loc["flat", "decision"] == "remove (constant)"


@both
def test_pair_that_passes_vif_is_warned(tmp_path, script):
    x = normal()
    selected, _, log = collinearity(tmp_path, script, pd.DataFrame({"a": x[:, 0], "b": 0.85 * x[:, 0] + np.sqrt(1 - 0.85 ** 2) * x[:, 1]}))
    assert selected == ["a", "b"] and "a ~ b" in log          # VIF = 1 / (1 - 0.85^2) = 3.6


@both
@pytest.mark.parametrize("case", ["text in numbers", "empty column", "one predictor", "few rows", "infinite", "threshold", "no file"])
def test_bad_predictor_tables_stop(tmp_path, script, case):
    x = normal(40)
    table, args = pd.DataFrame({"a": x[:, 0], "b": x[:, 1], "c": x[:, 2]}), []
    if case == "text in numbers":
        table = table.astype({"b": object}); table.loc[3, "b"] = "1,5"
    elif case == "empty column":
        table["b"] = np.nan
    elif case == "one predictor":
        table = table[["a"]]
    elif case == "few rows":
        table = table.head(4)
    elif case == "infinite":
        table.loc[0, "a"] = np.inf
    elif case == "threshold":
        args = [1]
    done = run(tmp_path, script, "missing.csv" if case == "no file" else table, *args)
    assert done.returncode != 0 and "Collinearity check stopped" in done.stdout + done.stderr
    assert not (tmp_path / "out/selected_predictors.txt").exists()


@both
def test_row_numbers_and_identifiers_are_left_out(tmp_path, script):
    x = normal()
    table = pd.DataFrame({"site_id": range(400), "siteID": range(400), "humid": x[:, 2], "a": x[:, 0], "order": range(1, 401)})
    table.to_csv(tmp_path / "rn.csv")                          # first header empty, as with write.csv of R
    selected, _, log = collinearity(tmp_path, script, "rn.csv")
    assert selected == ["humid", "a", "order"]                 # a word that ends in 'id' is not an identifier
    assert "no column name: 1" in log and "site_id, siteID" in log and "row number, not a predictor: order" in log


@both
def test_repeated_column_names_stop(tmp_path, script):
    x = normal()
    (tmp_path / "rep.csv").write_text("a,b, a\n" + "\n".join(f"{r[0]},{r[1]},{r[0]}" for r in x))
    done = run(tmp_path, script, "rep.csv")
    assert done.returncode != 0 and "repeated column names: a." in done.stdout + done.stderr


@both
def test_missing_codes_spaces_and_encoding(tmp_path, script):
    x = normal(40).round(5).astype(str)
    x[:5, 0] = ["NA", "n/a", "NaN", "null", " "]
    text = "água, b \n" + "\n".join(f"{r[0]} , {r[1]}" for r in x)
    (tmp_path / "t.csv").write_bytes(text.encode("utf-8-sig"))
    done = run(tmp_path, script, "t.csv")
    assert done.returncode == 0 and "5 of 40 rows dropped" in done.stdout + done.stderr
    assert (tmp_path / "out/selected_predictors.txt").read_text(encoding="utf-8").split() == ["água", "b"]
    (tmp_path / "t.csv").write_bytes(text.encode("latin-1"))
    done = run(tmp_path, script, "t.csv")
    assert done.returncode != 0 and "Save the file as CSV UTF-8" in done.stdout + done.stderr


@pytest.mark.skipif(shutil.which("Rscript") is None, reason="Rscript not installed")
def test_r_and_python_agree(tmp_path):
    rng = np.random.default_rng(5)
    base = rng.normal(size=(150, 4))
    x = 100 + np.column_stack([base @ rng.normal(size=4) + s * rng.normal(size=150) for s in (.1, .2, .3, .5, 1, 2, 3)])
    table = pd.DataFrame(x, columns=[f"v{i}" for i in range(7)]).assign(v7=x[:, 0], v8=x[:, 1] - x[:, 2])
    table.loc[5, "v4"] = np.nan
    res = {}
    for script in ("collinearity_check.py", "collinearity_check.R"):
        (tmp_path / script).mkdir()
        res[script] = collinearity(tmp_path / script, script, table)
    (sel_p, py, _), (sel_r, r, _) = res.values()
    assert sel_p == sel_r and 1 < len(sel_p) < 7
    for name in py:
        pd.testing.assert_frame_equal(py[name], r[name][py[name].columns], check_dtype=False, atol=2e-4, rtol=1e-6)


def folds(cwd, table, *args):
    done = run(cwd, "spatial_cv.py", table, *args)
    assert done.returncode == 0, done.stdout + done.stderr
    return pd.read_csv(cwd / "out/data_with_cv_folds.csv"), done.stdout


def points(n, lon, lat, seed=3, p=0.3):
    rng = np.random.default_rng(seed)
    return pd.DataFrame({"pa": (rng.random(n) < p).astype(int), "population": rng.integers(1, 10000, n),
                         "decimalLatitude": rng.uniform(*lat, n), "decimalLongitude": rng.uniform(*lon, n)})


def test_coordinates_need_exact_names(tmp_path):
    table = points(300, (-60, -45), (-15, 0))
    dat, log = folds(tmp_path, table, 5, 300)
    assert dat["cv_block"].nunique() > 20 and "'decimalLatitude'" in log
    same = folds(tmp_path, table.drop(columns="population"), 5, 300)[0]
    assert dat["cv_fold"].tolist() == same["cv_fold"].tolist()
    for bad in (table.assign(lat=0.0), table.drop(columns="decimalLatitude"), table.assign(decimalLongitude=5e5)):
        assert run(tmp_path, "spatial_cv.py", bad, 5, 300).returncode != 0


@pytest.mark.parametrize("lat", [0, 60])
def test_blocks_have_the_requested_width(tmp_path, lat):
    km = np.radians(1) * 6371.0072 * np.cos(np.radians(lat))       # of 1 degree of longitude
    lon = np.arange(0, 3000, 5) / km                               # one point each 5 km along a parallel
    table = pd.DataFrame({"decimalLongitude": lon, "decimalLatitude": float(lat), "pa": 1})
    dat, _ = folds(tmp_path, pd.concat([table, table.assign(pa=0)]), 5, 300)
    fold_of = dat.groupby("decimalLongitude")["cv_fold"].first().to_numpy()
    runs = np.diff(np.flatnonzero(np.diff(fold_of, prepend=0) != 0)) * 5        # without the last block, cut by the edge
    blocks = np.round(runs / 300)                                               # neighbour blocks may share a fold
    assert blocks.min() == 1 and runs / blocks == pytest.approx(300, abs=20)


def test_folds_are_balanced_and_share_no_block(tmp_path):
    table = points(600, (10, 35), (50, 68), p=0.05)
    table["pa"] = ((table["decimalLatitude"] > 63) & (table["decimalLongitude"] > 15)).astype(int)     # presences in the north only
    dat, _ = folds(tmp_path, table, 5, 200)
    assert len(dat) == 600 and sorted(dat["cv_fold"].unique()) == [1, 2, 3, 4, 5]
    assert (dat.groupby("cv_block")["cv_fold"].nunique() == 1).all()
    by_fold = dat.groupby("cv_fold")["pa"]
    assert by_fold.sum().max() <= 1.3 * by_fold.sum().min()
    absences = by_fold.size() - by_fold.sum()
    assert absences.max() <= 1.3 * absences.min()


def test_every_fold_gets_both_classes_or_the_script_stops(tmp_path):
    # Five groups of presences and five of absences, 1000 km apart: one of each per fold is the only solution
    table = pd.DataFrame({"decimalLongitude": np.repeat(np.arange(10) * 9.0, [30, 1, 20, 1, 10, 1, 5, 1, 3, 40]),
                          "decimalLatitude": 0.0, "pa": np.repeat([1, 0] * 5, [30, 1, 20, 1, 10, 1, 5, 1, 3, 40])})
    dat, _ = folds(tmp_path, table, 5, 300)
    assert (dat.groupby("cv_fold")["pa"].nunique() == 2).all()
    for args in ((6, 300), (5, 5000), (1, 300)):
        shutil.rmtree(tmp_path / "out", ignore_errors=True)
        done = run(tmp_path, "spatial_cv.py", table, *args)
        assert done.returncode != 0 and not (tmp_path / "out/data_with_cv_folds.csv").exists()
    assert run(tmp_path, "spatial_cv.py", table.assign(pa=table["pa"] + 1), 5, 300).returncode != 0


def test_records_without_coordinates_are_counted(tmp_path):
    table = points(300, (-60, -45), (-15, 0))
    table.loc[[2, 9], "decimalLatitude"] = np.nan
    dat, log = folds(tmp_path, table, 5, 300)
    assert len(dat) == 298 and dat["cv_fold"].notna().all() and "2 records without coordinates" in log


def test_blocks_smaller_than_the_autocorrelation_range_are_warned(tmp_path):
    table = points(800, (0, 15), (-7, 7))
    patch = np.random.default_rng(4).permutation(np.arange(100) % 2).reshape(10, 10)          # patches of 200 km
    step = 200 / 111.195
    table["pa"] = patch[((table["decimalLatitude"] + 7) // step).astype(int), (table["decimalLongitude"] // step).astype(int)]
    assert "smaller than the autocorrelation range" in folds(tmp_path, table, 5, 80)[1]
    assert "smaller than the autocorrelation range" not in folds(tmp_path, table, 5, 300)[1]
    table["pa"] = np.random.default_rng(6).permutation(table["pa"])
    log = folds(tmp_path, table, 5, 80)[1]
    assert "smaller than the autocorrelation range" not in log and "not detected / low power" in log


def reported_range(cwd, table, size):
    log = folds(cwd, table, 5, size)[1]
    return [line.split("] ")[-1] for line in log.splitlines() if "Autocorrelation" in line], log


def test_range_does_not_depend_on_the_block_size(tmp_path):
    reports = [reported_range(tmp_path, POINTS, size) for size in (80, 100, 200, 300)]
    assert all(r[0] == reports[0][0] and "km" in r[0][0] and "smaller than the auto" in r[1] for r in reports)


def test_range_is_found_with_few_presences_in_a_large_background(tmp_path):
    """Presences fill a square of 1000 km. Background points over 4400 km."""
    table = pd.concat([points(100, (-4.5, 4.5), (-4.5, 4.5), p=2), points(10000, (-20, 20), (-20, 20), p=-1)])
    for size in (100, 300):
        assert "smaller than the autocorrelation range" in reported_range(tmp_path, table, size)[1]


def test_range_of_simulated_fields(tmp_path):
    """Gaussian fields with a spherical range of 400 km cut at 0. Random points give no range."""
    good, alarms = 0, 0
    for seed in range(5):
        table = points(300, (0, 15), (-7, 8), seed=seed)
        lon, lat = table["decimalLongitude"].to_numpy(), table["decimalLatitude"].to_numpy()
        d = np.minimum(np.hypot(lon[:, None] - lon, lat[:, None] - lat) * 111.195 / 400, 1)
        noise = np.random.default_rng(seed + 100).normal(size=300)
        alarms += "not detected / low power" not in reported_range(tmp_path, table.assign(pa=(noise > 0).astype(int)), 200)[1]
        table["pa"] = (np.linalg.cholesky(1 - 1.5 * d + 0.5 * d ** 3 + 1e-8 * np.eye(300)) @ noise > 0).astype(int)
        line = reported_range(tmp_path, table, 200)[0][0]
        good += "range" in line and 200 <= float(line.split(" km")[0].split()[-1]) <= 800
    assert good >= 4 and alarms <= 1


def test_few_presences_are_reported_as_low_power(tmp_path):
    table = points(300, (0, 15), (-7, 8)).assign(pa=lambda t: (t.index < 8).astype(int))
    assert "not detected / low power" in reported_range(tmp_path, table, 300)[1]


def test_blocks_cross_the_180_meridian(tmp_path):
    table = points(200, (-3, 3), (-20, -14))
    moved = table.assign(decimalLongitude=(table["decimalLongitude"] + 360) % 360 - 180)
    assert folds(tmp_path, table, 5, 200)[0]["cv_block"].tolist() == folds(tmp_path, moved, 5, 200)[0]["cv_block"].tolist()


def test_response_in_any_letter_case_and_row_numbers(tmp_path):
    table = points(300, (-60, -45), (-15, 0))
    dat, _ = folds(tmp_path, table, 5, 300)
    table.rename(columns={"pa": "PA"}).to_csv(tmp_path / "rn.csv")
    upper, log = folds(tmp_path, "rn.csv", "5.0", 300)
    assert upper["cv_fold"].tolist() == dat["cv_fold"].tolist() and "no column name: 1" in log
    assert list(upper.columns) == ["PA", "population", "decimalLatitude", "decimalLongitude", "cv_block", "cv_fold"]


def test_messages_name_the_wrong_input(tmp_path):
    table = points(300, (-60, -45), (-15, 0))
    comma = table.assign(decimalLongitude=table["decimalLongitude"].astype(str).str.replace(".", ","))
    for bad, n, text in ((comma, 5, "'decimalLongitude' has values that are not numbers"), (table, "five", "n_folds must be"),
                         (table, 2.5, "n_folds must be")):
        done = run(tmp_path, "spatial_cv.py", bad, n, 300)
        assert done.returncode != 0 and text in done.stdout


def test_regression_input_still_runs(tmp_path):
    dat, _ = folds(tmp_path, POINTS)
    assert len(dat) == 280 and dat["cv_fold"].nunique() == 5
    assert dat.groupby("cv_fold")["pa"].sum().between(14, 18).all()
    assert (tmp_path / "out/cv_fold_map.png").exists() and (tmp_path / "out/high_correlation_pairs.csv").exists()
