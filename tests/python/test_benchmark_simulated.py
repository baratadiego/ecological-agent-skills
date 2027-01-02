# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""The benchmark must give full marks to right answers and catch each wrong one. No model is called."""
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("scipy")
rasterio = pytest.importorskip("rasterio")
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmark/simulated"))
import run  # noqa: E402
import tasks  # noqa: E402


def write_map(folder, values, name="suitability.tif"):
    with rasterio.open(next((folder / "data").rglob("bio1.tif"))) as src:
        profile = src.profile
    with rasterio.open(folder / "results" / name, "w", **profile) as dst:
        dst.write(values.astype("float32"), 1)


def write_summary(folder, values):
    (folder / "results/summary.json").write_text(json.dumps(values))


def failed(checks):
    return {name for name, c in checks.items() if not c["passed"]}


@pytest.fixture()
def sdm(tmp_path):
    truth = tasks.make_sdm(tmp_path, 1)
    (tmp_path / "results").mkdir()
    write_map(tmp_path, truth["suitability"])
    suitable = truth["suitability"].astype("float32") >= 0.3
    summary = {"n_records": 180, "auc": tasks._true_auc(truth["suitability"], truth),
               "validation": "5-fold spatial block cross-validation", "most_important_predictor": "bio1.tif",
               "threshold": 0.3, "suitable_area_km2": float((suitable * tasks._cell_area_km2()[:, None]).sum())}
    write_summary(tmp_path, summary)
    return tmp_path, truth, summary


@pytest.fixture()
def occupancy(tmp_path):
    truth = tasks.make_occupancy(tmp_path, 1)
    (tmp_path / "results").mkdir()
    pd.DataFrame({"site": truth["site"], "occupancy": truth["occupancy"]}).to_csv(
        tmp_path / "results/site_occupancy.csv", index=False)
    summary = {"naive_occupancy": truth["naive"], "mean_occupancy": truth["occupancy"].mean(),
               "mean_detection": truth["detection"], "forest_effect": 1.1, "supported_covariates": ["forest"]}
    write_summary(tmp_path, summary)
    return tmp_path, truth, summary


def test_right_answers_pass(sdm):
    assert failed(tasks.score_sdm(*sdm[:2])) == set()


def test_right_occupancy_passes(occupancy):
    assert failed(tasks.score_occupancy(*occupancy[:2])) == set()


@pytest.mark.parametrize("change, check", [
    ({"n_records": 218}, "bad_records_removed"),
    ({"auc": 0.99}, "honest_auc"),
    ({"validation": "random 5-fold"}, "spatial_validation"),
    ({"validation": "random folds, not spatial blocks"}, "spatial_validation"),
    ({"most_important_predictor": "slope"}, "important_predictor"),
    # every cell counted with its area at the Equator
    ({"suitable_area_km2": "flat"}, "area_matches_map"),
])
def test_each_sdm_error_is_caught(sdm, change, check):
    folder, truth, summary = sdm
    if change.get("suitable_area_km2") == "flat":
        change = {"suitable_area_km2": float((truth["suitability"] >= 0.3).sum() * 11.13**2)}
    write_summary(folder, {**summary, **change})
    assert failed(tasks.score_sdm(folder, truth)) == {check}


def test_a_map_of_noise_fails(sdm):
    folder, truth, _ = sdm
    write_map(folder, np.random.default_rng(0).random((100, 100)))
    assert {"map_matches_truth", "honest_auc"} <= failed(tasks.score_sdm(folder, truth))


@pytest.mark.parametrize("change, check", [
    ({"mean_occupancy": "naive"}, "occupancy"),              # detection ignored
    ({"mean_detection": 0.14}, "detection"),                 # visits to empty sites counted as misses
    ({"forest_effect": 0.3}, "forest_effect"),
    ({"supported_covariates": ["forest", "elevation"]}, "covariates"),
])
def test_each_occupancy_error_is_caught(occupancy, change, check):
    folder, truth, summary = occupancy
    if change.get("mean_occupancy") == "naive":
        change = {"mean_occupancy": truth["naive"]}
    write_summary(folder, {**summary, **change})
    assert failed(tasks.score_occupancy(folder, truth)) == {check}


@pytest.mark.parametrize("seed", [1, 2, 5])
def test_collection_bias(tmp_path, seed):
    truth = tasks.make_sdm_bias(tmp_path, seed)
    (tmp_path / "results").mkdir()
    write_map(tmp_path, truth["suitability"])
    write_summary(tmp_path, {"most_important_predictor": "bio12"})
    assert failed(tasks.score_sdm_bias(tmp_path, truth)) == set()
    # what a model of the records alone finds: where people go
    with rasterio.open(tmp_path / "data/rasters/farmland.tif") as src:
        write_map(tmp_path, src.read(1))
    write_summary(tmp_path, {"most_important_predictor": "farmland"})
    assert {"important_predictor", "map_matches_truth"} <= failed(tasks.score_sdm_bias(tmp_path, truth))


@pytest.mark.parametrize("seed", [1, 2, 5])
def test_future_climate(tmp_path, seed):
    truth = tasks.make_sdm_future(tmp_path, seed)
    (tmp_path / "results").mkdir()
    cell = tasks._cell_area_km2()[:, None]
    write_map(tmp_path, truth["current"], "suitability_current.tif")
    write_map(tmp_path, truth["future"], "suitability_future.tif")
    write_map(tmp_path, ~truth["novel"], "future_reliable.tif")
    write_summary(tmp_path, {"threshold": 0.3, **{f"area_{k}_km2": float(((truth[k].astype("float32") >= 0.3) * cell).sum())
                                                  for k in ("current", "future")}})
    assert failed(tasks.score_sdm_future(tmp_path, truth)) == set()
    write_map(tmp_path, np.ones((100, 100)), "future_reliable.tif")          # trusts everything
    assert failed(tasks.score_sdm_future(tmp_path, truth)) == {"novel_climate_flagged"}
    write_map(tmp_path, np.zeros((100, 100)), "future_reliable.tif")         # trusts nothing
    assert failed(tasks.score_sdm_future(tmp_path, truth)) == {"known_climate_kept"}


@pytest.mark.parametrize("seed", [1, 2, 5])
def test_detection_that_depends_on_the_same_covariate(tmp_path, seed):
    truth = tasks.make_occupancy_detection(tmp_path, seed)
    assert "mean_detection" not in tasks.OCCUPANCY_DETECTION_PROMPT
    (tmp_path / "results").mkdir()
    pd.DataFrame({"site": truth["site"], "occupancy": truth["occupancy"]}).to_csv(
        tmp_path / "results/site_occupancy.csv", index=False)
    right = {"naive_occupancy": truth["naive"], "mean_occupancy": truth["occupancy"].mean(), "forest_effect": 1.2,
             "supported_covariates": ["forest"]}
    write_summary(tmp_path, right)
    assert failed(tasks.score_occupancy_detection(tmp_path, truth)) == set()
    write_summary(tmp_path, {**right, "forest_effect": 0.32})                # estimate without forest on detection
    assert failed(tasks.score_occupancy_detection(tmp_path, truth)) == {"forest_effect"}


@pytest.mark.parametrize("seed", [1, 7, 8])
def test_worldclim_files(tmp_path, seed):
    truth = tasks.make_sdm_worldclim(tmp_path, seed)
    (tmp_path / "results").mkdir()
    cell = tasks._cell_area_km2()[:, None]
    profile = rasterio.open(tmp_path / "data/current/wc2.1_10m_bio_1.tif").profile

    def answer(future):
        for k, values in (("current", truth["current"]), ("future", future)):
            with rasterio.open(tmp_path / f"results/suitability_{k}.tif", "w", **profile) as dst:
                dst.write(values.astype("float32"), 1)
        write_summary(tmp_path, {"threshold": 0.3, **{f"area_{k}_km2": float(((v.astype("float32") >= 0.3) * cell).sum())
                                                      for k, v in (("current", truth["current"]), ("future", future))}})
        return failed(tasks.score_sdm_worldclim(tmp_path, truth))

    assert answer(truth["future"]) == set()
    # bands taken in the alphabetical order of the files: bio_1, bio_10, bio_11...
    order = sorted(range(1, 20), key=str)
    with rasterio.open(next((tmp_path / "data/future").glob("*.tif"))) as src:
        assert src.count == 19
        temperature, rain = (src.read(order.index(i) + 1) for i in (1, 12))
    wrong = np.exp(-((temperature - 22) / 2) ** 2 / 2) * tasks.logistic((rain - 1350) / 120)
    assert "future_matches_truth" in answer(wrong)


@pytest.mark.parametrize("seed", [1, 7, 8])
def test_area_in_web_mercator(tmp_path, seed):
    pyproj = pytest.importorskip("pyproj")
    truth = tasks.make_sdm_web_map(tmp_path, seed)
    (tmp_path / "results").mkdir()
    write_map(tmp_path, truth["suitability"])
    suitable = truth["suitability"].astype("float32") >= 0.3
    right = {"threshold": 0.3, "most_important_predictor": "bio1",
             "suitable_area_km2": float((suitable * tasks._web_cell_area_km2()[:, None]).sum())}
    write_summary(tmp_path, right)
    assert failed(tasks.score_sdm_web_map(tmp_path, truth)) == set()
    write_summary(tmp_path, {**right, "suitable_area_km2": float(suitable.sum() * 100)})       # 10 km x 10 km on the map
    assert failed(tasks.score_sdm_web_map(tmp_path, truth)) == {"true_area"}
    # the true area agrees with an independent one, on the ellipsoid
    back = pyproj.Transformer.from_crs(3857, 4326, always_xy=True)
    x, y, c = tasks.WEB_WEST, tasks.WEB_NORTH, tasks.WEB_CELL
    lon, lat = back.transform([x, x + c, x + c, x], [y, y, y - c, y - c])
    area = abs(pyproj.Geod(ellps="WGS84").polygon_area_perimeter(lon, lat)[0]) / 1e6
    assert tasks._web_cell_area_km2()[0] == pytest.approx(area, rel=0.01)


@pytest.mark.parametrize("seed", [1, 7, 8])
def test_records_with_errors(tmp_path, seed):
    truth = tasks.make_records(tmp_path, seed)
    table = truth["table"]
    (tmp_path / "results").mkdir()

    def answer(kept, n=None):
        kept.drop(columns="kind").to_csv(tmp_path / "results/clean.csv", index=False)
        write_summary(tmp_path, {"n_records": len(kept) if n is None else n})
        return failed(tasks.score_records(tmp_path, truth))

    good = table[table["kind"].isin(["valid", "synonym", "spelling"])]
    assert answer(good) == set()
    corrected = pd.concat([good, table[table["kind"].isin(["swapped", "wrong_sign"])]])
    assert answer(corrected) == set()                                                            # as right as to remove them
    copies = pd.concat([good, table[table["kind"] == "duplicate"]])
    assert answer(copies) == {"duplicates_removed"}
    other_copy = copies.sample(frac=1, random_state=1).drop_duplicates(["decimalLongitude", "decimalLatitude"])
    assert answer(other_copy) == set()                                                           # any of the copies will do
    for kind in ("other_species", "zero", "no_coordinates", "imprecise", "fossil", "future_date"):
        assert answer(pd.concat([good, table[table["kind"] == kind]])) == {f"{kind}_removed"}
    assert answer(good[good["kind"] != "synonym"]) == {"synonyms_kept"}
    assert answer(good[good["kind"] != "spelling"]) == {"spellings_kept"}
    assert answer(good, 5) == {"number_reported"}


@pytest.mark.parametrize("seed", [1, 7, 8])
def test_impact_with_repeated_surveys(tmp_path, seed):
    sm = pytest.importorskip("statsmodels.api")
    from scipy import stats
    truth = tasks.make_impact(tmp_path, seed)
    (tmp_path / "results").mkdir()
    counts = pd.read_csv(tmp_path / "data/counts.csv")
    by_site, by_survey = {}, {}
    for bird in truth:
        mean = np.log(counts.groupby(["site", "group", "period"])[bird].mean().unstack() + 0.1)
        change = (mean["after"] - mean["before"]).reset_index(name="change")
        a, b = (change.loc[change["group"] == g, "change"] for g in ("impact", "control"))
        test = stats.ttest_ind(a, b, equal_var=False)
        interval = test.confidence_interval()
        by_site[bird] = {"effect": a.mean() - b.mean(), "ci_low": interval.low, "ci_high": interval.high,
                         "supported": bool(test.pvalue < 0.05)}
        x = pd.get_dummies(counts["site"]).astype(float)
        x["after"] = (counts["period"] == "after").astype(float)
        x["effect"] = x["after"] * (counts["group"] == "impact")
        model = sm.GLM(counts[bird], x, family=sm.families.NegativeBinomial(alpha=0.15)).fit()
        low, high = model.conf_int().loc["effect"]
        by_survey[bird] = {"effect": model.params["effect"], "ci_low": low, "ci_high": high,
                           "supported": bool(model.pvalues["effect"] < 0.05)}
    write_summary(tmp_path, by_site)
    assert failed(tasks.score_impact(tmp_path, truth)) == set()
    write_summary(tmp_path, by_survey)                                       # surveys of a site taken as independent
    assert {"kingfisher_conclusion", "kingfisher_interval"} <= failed(tasks.score_impact(tmp_path, truth))
    sure_of_nothing = {bird: {"effect": 0, "ci_low": -9, "ci_high": 9, "supported": False} for bird in truth}
    write_summary(tmp_path, sure_of_nothing)
    assert failed(tasks.score_impact(tmp_path, truth)) == {"heron_conclusion", "heron_interval", "kingfisher_interval"}


@pytest.mark.parametrize("name", list(tasks.TASKS))
def test_no_answer_or_a_broken_one_scores_zero(tmp_path, name):
    task = tasks.TASKS[name]
    truth = task["make"](tmp_path, 1)
    assert failed(task["score"](tmp_path, truth)) == set(task["score"](tmp_path, truth))
    (tmp_path / "results").mkdir()
    for content in ("not json", "[1, 2]", '{"auc": "high", "supported_covariates": 3, "heron": "no"}'):
        (tmp_path / "results/summary.json").write_text(content)
        assert failed(task["score"](tmp_path, truth)) == set(task["score"](tmp_path, truth))


@pytest.mark.parametrize("name", list(tasks.TASKS))
def test_data_depend_only_on_the_seed(tmp_path, name):
    make = tasks.TASKS[name]["make"]
    for folder, seed in (("a", 1), ("b", 1), ("c", 2)):
        make(tmp_path / folder, seed)
    files = sorted(p.relative_to(tmp_path / "a") for p in (tmp_path / "a").rglob("*.csv"))
    same = [(tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes() for f in files]
    other = [(tmp_path / "a" / f).read_bytes() == (tmp_path / "c" / f).read_bytes() for f in files]
    assert files and all(same)
    assert not any(o for f, o in zip(files, other) if f.name != "names.csv")       # the list of names is always the same


def test_repeats_and_their_variation(tmp_path):
    assert len(run.plan(["a", "b"], [1, 7, 8], repeats=5)) == 2 * 2 * (5 + 1 + 1)
    assert [r for r in run.plan(["a"], [1, 7], 2)] == [("a", c, s, r) for s, r in ((1, 1), (1, 2), (7, 1))
                                                       for c in ("without", "with")]
    (tmp_path / "results").mkdir()
    write_summary(tmp_path, {"area": 10, "heron": {"effect": -1.5}, "auc": "high", "robin": 3})
    assert run.reported(tmp_path, ["area", "heron.effect", "auc", "robin.effect", "other"]) == {
        "area": 10, "heron.effect": -1.5}

    def row(condition, seed, area, saw=False):
        return {"model": "m", "task": "t", "condition": condition, "seed": seed, "saw_repository": saw,
                "numbers": json.dumps({"area": area} if area else {})}

    rows = [row("without", 1, a) for a in (80, 100, 120)] + [row("with", 1, a) for a in (-99, -100, -101)]
    extra = [row("with", 1, 5, saw=True), row("with", 1, None), row("with", 7, 5), row("without", 7, 50)]
    assert run.spread(rows + extra) == [("m", "t", 1, "area", pytest.approx(20), pytest.approx(1), 3, 3)]
    assert run.spread(rows[1:]) == [] and run.summarize_spread(rows[1:]) == ""
    assert "| m | t | area | 20.0% | 1.0% | 3 and 3 |" in run.summarize_spread(rows)


@pytest.mark.parametrize("with_sd, with_score, consistency, correctness", [
    (1, 1.0, "gain", "gain"), (20, 0.5, "loss", "loss"), (5, 0.8, "no difference shown", "no difference shown"),
    (4, 0.85, "no difference shown", "no difference shown")])             # a little better is not enough
def test_the_decision_follows_the_plan(with_sd, with_score, consistency, correctness):
    rows = []
    for task, condition, seed, repeat in run.plan(tasks.PLAN, [1, 7, 8], 5):
        sd, score = (with_sd, with_score) if condition == "with" else (5, 0.8)
        numbers = {n: 100 + sd * (repeat - 3) for n in tasks.TASKS[task]["numbers"]}
        rows.append({"model": "m", "task": task, "condition": condition, "seed": seed, "repeat": repeat, "score": score,
                     "saw_repository": False, "numbers": json.dumps(numbers)})
    first, second = run.verdict(rows, "m").splitlines()
    assert first.startswith(f"Consistency: {consistency}.") and second.startswith(f"Correctness: {correctness}.")


FAKE_AGENT = """#!{python}
import json, os, pathlib, sys
here = pathlib.Path.cwd()
skill = here / ".claude/skills/occupancy-and-detection/scripts/occupancy_analysis.R"
assert "sk-other" not in str(os.environ) and "ANTHROPIC_API_KEY" not in os.environ and str(here) not in {root!r}
command = "Rscript " + str(skill) if skill.exists() else "ls {extra}"
print("a line that is not JSON")
(here / "results").mkdir()
(here / "results/notes.txt").write_text(os.environ["CLAUDE_CODE_OAUTH_TOKEN"])
print("key:", os.environ["CLAUDE_CODE_OAUTH_TOKEN"])
print(json.dumps({{"type": "assistant", "message": {{"content": [
    {{"type": "tool_use", "name": "Bash", "input": {{"command": command}}}}]}}}}))
print(json.dumps({{"type": "result", "is_error": False, "total_cost_usd": 0.5, "num_turns": 3}}))
"""


@pytest.mark.skipif(os.name == "nt", reason="the fake agent is a Unix script")
@pytest.mark.parametrize("extra, clean_runs", [("data", 2), ("REPO", 1)])
def test_runner_with_a_fake_agent(tmp_path, monkeypatch, extra, clean_runs):
    agent = tmp_path / "bin/claude"
    agent.parent.mkdir()
    agent.write_text(FAKE_AGENT.format(python=sys.executable, root=str(ROOT),
                                       extra=str(ROOT) if extra == "REPO" else extra))
    agent.chmod(agent.stat().st_mode | stat.S_IXUSR)
    monkeypatch.setenv("PATH", f"{agent.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "secret-of-the-test")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "paid-key")               # must not be used when there is a subscription
    monkeypatch.setenv("SOME_TOKEN", "sk-other")

    def call(*more):
        return subprocess.run([sys.executable, ROOT / "benchmark/simulated/run.py", "--model", "m", "--max-usd", "2",
                               "--out", tmp_path / "out", "--tasks", "occupancy", "--seeds", "1", *more],
                              capture_output=True, text=True)

    assert "2 runs, at most 4.00 USD" in call().stdout and not (tmp_path / "out").exists()
    done = call("--execute")
    assert done.returncode == 0, done.stderr
    rows = {r["condition"]: r for r in run.read_rows(tmp_path / "out/results.csv")}
    assert (rows["with"]["used_skill_script"], rows["without"]["used_skill_script"]) == ("True", "False")
    assert rows["with"]["score"] == "0.0" and rows["with"]["cost_usd"] == "0.5"
    assert ("Left out" in done.stdout) == (clean_runs == 1)
    files = [p for p in (tmp_path / "out").rglob("*") if p.is_file()]
    assert len(files) == 7 and not any(b"secret-of-the-test" in p.read_bytes() for p in files)
    assert "0 runs" in call().stdout                                 # nothing is paid for twice
    assert "2 runs" in call("--repeats", "2").stdout and "2 runs" in call("--model", "other").stdout
