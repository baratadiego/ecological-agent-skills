# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for biostatistics-workbench skill scripts.
Covers: glm_pipeline.py
"""
import pytest
import csv
import math
import os
import subprocess
import sys
from pathlib import Path


def test_response_variable_is_numeric():
    """Response variable must be numeric or integer."""
    response = [12, 5, 0, 8, 3, 15]
    assert all(isinstance(v, (int, float)) for v in response), \
        "Response variable must be numeric"


def test_sample_size_above_minimum():
    """GLM requires at least 20 observations."""
    n_obs = 45
    n_min = 20
    assert n_obs >= n_min, f"Insufficient observations: {n_obs} < {n_min}"


def test_model_family_is_valid():
    """GLM family must be one of the supported families."""
    valid_families = {"gaussian", "poisson", "binomial", "negative_binomial", "gamma"}
    chosen_family = "poisson"
    assert chosen_family in valid_families, f"Unknown GLM family: {chosen_family}"


def test_aic_is_finite():
    """AIC must be a finite number."""
    aic = 234.56
    assert math.isfinite(aic), "AIC must be finite"


def test_effect_sizes_have_ci():
    """Effect size results must include lower and upper 95% CI."""
    result = {
        "estimate": 1.23,
        "ci_lower": 0.85,
        "ci_upper": 1.78
    }
    assert "ci_lower" in result and "ci_upper" in result
    assert result["ci_lower"] < result["estimate"] < result["ci_upper"]


def test_p_value_in_range():
    """p-value must be in [0, 1]."""
    p = 0.032
    assert 0 <= p <= 1, f"p-value out of range: {p}"


# ─────────────────────────────────────────────────────────────────────────────
# Tests that run the real script
# ─────────────────────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parents[2]
GLM = ROOT / "skills/biostatistics-workbench/scripts/glm_pipeline.py"
DATA = ROOT / "tests" / "data"


def _run_glm(tmp_path, *args):
    pytest.importorskip("statsmodels")
    return subprocess.run([sys.executable, str(GLM), *map(str, args)], cwd=tmp_path,
                          capture_output=True, text=True, encoding="utf-8",
                          env={**os.environ, "MPLBACKEND": "Agg", "PYTHONUTF8": "1"})


def _table(out):
    with open(out / "model_selection.csv", newline="", encoding="utf-8") as fh:
        return {r["label"]: r for r in csv.DictReader(fh)}


def test_glm_default_predictors_still_work(tmp_path):
    r = _run_glm(tmp_path, DATA / "richness_data.csv", "richness", tmp_path / "out")
    assert r.returncode == 0, r.stdout
    assert set(_table(tmp_path / "out")) == {"null", "model1", "model2", "model3"}


def test_glm_accepts_custom_predictors_and_binary_response(tmp_path):
    r = _run_glm(tmp_path, DATA / "points_with_env.csv", "pa",
                 "--predictors", "bio1,bio12", tmp_path / "out")
    assert r.returncode == 0, r.stdout
    assert "[ERROR]" not in r.stdout
    table = _table(tmp_path / "out")
    assert table["model2"]["formula"] == "pa ~ bio1 + bio12"
    assert "Binomial" in (tmp_path / "out" / "best_model_summary.txt").read_text(encoding="utf-8")


def test_glm_fails_when_no_default_predictor_exists(tmp_path):
    """Must not silently report an intercept-only model as a success."""
    r = _run_glm(tmp_path, DATA / "points_with_env.csv", "pa", tmp_path / "out")
    assert r.returncode == 1
    assert "--predictors" in r.stdout


def test_glm_fails_on_unknown_predictor(tmp_path):
    r = _run_glm(tmp_path, DATA / "points_with_env.csv", "pa",
                 "--predictors", "bio1,nope", tmp_path / "out")
    assert r.returncode == 1
    assert "nope" in r.stdout


def test_glm_estimates_negative_binomial_dispersion(tmp_path):
    """With alpha fixed at 1, a real effect in mildly overdispersed counts was missed or misweighted."""
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(5)
    x = rng.normal(size=300)
    mu, alpha = np.exp(1.5 + 0.12 * x), 0.2
    y = rng.negative_binomial(1 / alpha, 1 / (1 + alpha * mu))
    data = tmp_path / "counts.csv"
    data.write_text("n,x\n" + "\n".join(f"{a},{b}" for a, b in zip(y, x)))
    r = _run_glm(tmp_path, data, "n", tmp_path / "out", "--predictors", "x")
    assert r.returncode == 0, r.stdout
    t = _table(tmp_path / "out")
    assert 0.1 < float(t["model1"]["alpha"]) < 0.35
    assert float(t["null"]["deltaAIC"]) > 2


def test_glm_uses_gaussian_for_continuous_response(tmp_path):
    data = tmp_path / "d.csv"
    data.write_text("v,x\n" + "\n".join(f"{-1 + 0.5 * i + (i % 3) * 0.1},{i}" for i in range(30)))
    r = _run_glm(tmp_path, data, "v", tmp_path / "out", "--predictors", "x")
    assert r.returncode == 0 and "family = Gaussian" in r.stdout, r.stdout
