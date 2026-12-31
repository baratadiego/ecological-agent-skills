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


def write_map(folder, values):
    with rasterio.open(folder / "data/rasters/bio1.tif") as src:
        profile = src.profile
    with rasterio.open(folder / "results/suitability.tif", "w", **profile) as dst:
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


@pytest.mark.parametrize("name", list(tasks.TASKS))
def test_no_answer_or_a_broken_one_scores_zero(tmp_path, name):
    task = tasks.TASKS[name]
    truth = task["make"](tmp_path, 1)
    assert failed(task["score"](tmp_path, truth)) == set(task["score"](tmp_path, truth))
    (tmp_path / "results").mkdir()
    for content in ("not json", "[1, 2]", '{"auc": "high", "supported_covariates": 3}'):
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
    assert files and all(same) and not any(other)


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
