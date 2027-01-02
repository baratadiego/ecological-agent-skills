# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for biostatistics-workbench skill scripts.
Covers: glm_pipeline.py
"""
import csv
import importlib.util
import io
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
GLM = ROOT / "skills/biostatistics-workbench/scripts/glm_pipeline.py"
GLM_R = GLM.with_suffix(".R")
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


# ─────────────────────────────────────────────────────────────────────────────
# Bad or difficult data
# ─────────────────────────────────────────────────────────────────────────────

def _effects(out, label):
    with open(out / "effect_sizes.csv", newline="", encoding="utf-8") as fh:
        return {r["term"]: r for r in csv.DictReader(fh) if r["label"] == label}


def _frame(n=60, seed=1):
    np, pd = pytest.importorskip("numpy"), pytest.importorskip("pandas")
    rng = np.random.default_rng(seed)
    d = pd.DataFrame({"x": rng.normal(size=n), "z": rng.normal(size=n), "g": rng.choice(list("abc"), n)})
    return d, rng


@pytest.fixture(scope="module")
def glm(tmp_path_factory):
    """The script as a module: saves the start-up time of a process in repeated calls."""
    pytest.importorskip("statsmodels")
    old = os.getcwd()
    os.chdir(tmp_path_factory.mktemp("glm"))          # the script creates logs/
    try:
        spec = importlib.util.spec_from_file_location("glm_pipeline", GLM)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        os.chdir(old)
    module.logger.setLevel(logging.CRITICAL)
    return module


def _fit(tmp_path, glm, d, *args):
    """The command, without starting a process. Returns the log."""
    d.to_csv(tmp_path / "d.csv", index=False)
    log = io.StringIO()
    handler = logging.StreamHandler(log)
    glm.logger.addHandler(handler)
    glm.logger.setLevel(logging.INFO)
    try:
        with mock.patch.object(sys, "argv", ["glm_pipeline.py", str(tmp_path / "d.csv"), "y", str(tmp_path / "out"), *args]):
            glm.main()
    finally:
        glm.logger.removeHandler(handler)
        glm.logger.setLevel(logging.CRITICAL)
    return log.getvalue()


@pytest.mark.parametrize("change, predictors, message", [
    (lambda d: d, "x,nope", "not in the data: \\['nope'\\]"),
    (lambda d: d.assign(k=1.0), "x,k", "same value"),
    (lambda d: d.assign(x2=2 * d.x + 1), "x,x2", "exact combination"),
    (lambda d: d.assign(x=d.x.round(3).astype(str).where(d.index != 3, "n/d")), "x", "mixes numbers and text"),
    (lambda d: d.assign(x=d.x.where(d.index != 3, float("inf"))), "x", "infinite"),
    (lambda d: d.assign(y=(d.x > 0) + 1), "z", "Recode it to 0 and 1"),
    (lambda d: d.assign(y=d.g), "x", "is text"),
    (lambda d: d.assign(y=0.5 * d.x + 2), "x", "exactly"),
    (lambda d: d.assign(y=d.x + d.z ** 2, x2=d.x ** 2, x3=d.x ** 3).head(6), "x,z,x2,x3", "too few"),
])
def test_bad_input_stops_with_a_reason(tmp_path, glm, change, predictors, message):
    d, rng = _frame()
    d["y"] = rng.poisson(3, len(d))
    change(d).to_csv(tmp_path / "d.csv", index=False)
    with pytest.raises(glm.InputError, match=message):
        glm.run(tmp_path / "d.csv", "y", tmp_path / "out", predictors, "nested")
    assert not (tmp_path / "out/model_selection.csv").exists()


@pytest.mark.parametrize("text, reason", [
    ("y,x,z\n" + "".join(f"{i % 5},{i},{i % 3},\n" for i in range(30)), "more values than the header"),
    ("y,x,z\n" + "".join(f"{i % 5},{i},{i % 3}\n" for i in range(30)) + "2,1,84,1\n", "not a regular table"),
    ("", "not a regular table")], ids=["comma at the end of each row", "decimal comma in one row", "empty"])
def test_rows_longer_than_the_header_stop(tmp_path, glm, text, reason):
    """The names moved one column: the model used the wrong variables without a warning."""
    (tmp_path / "d.csv").write_text(text)
    with pytest.raises(glm.InputError, match=reason):
        glm.run(tmp_path / "d.csv", "y", tmp_path / "out", "x", "nested")


def test_category_named_none_is_not_missing(tmp_path, glm):
    """"None" (no management) was read as missing, and half of the rows left the analysis."""
    d, rng = _frame(120)
    d["management"] = rng.choice(["None", "burnt"], 120)
    d["y"] = rng.poisson(6 - 4 * (d.management == "burnt"))
    d.loc[[2, 5], "x"] = float("nan")
    log = _fit(tmp_path, glm, d, "--predictors", "management,x")
    assert "2 of 120 rows have missing values" in log
    t = _table(tmp_path / "out")
    assert {row["n"] for row in t.values()} == {"118"} and float(t["null"]["deltaAIC"]) > 20
    effect = _effects(tmp_path / "out", "model1")["management[burnt]"]
    assert float(effect["effect_low"]) < 1 / 3 < float(effect["effect_high"])


def test_separation_gives_no_coefficient(tmp_path, glm):
    """A group without presences has an infinite log odds: no standard error or CI can be reported."""
    d, rng = _frame()
    d["y"] = ((d.g != "c") & (rng.random(60) < 0.5)).astype(int)
    log = _fit(tmp_path, glm, d, "--predictors", "g")
    assert "no finite estimate" in log
    e = _effects(tmp_path / "out", "model1")
    assert e["g[c]"]["estimate"] == e["g[c]"]["ci_low"] == "" and e["g[c]"]["note"] == "separation: -infinity"
    p = d.y[d.g == "b"].mean() / d.y[d.g == "b"].eq(0).mean() / (d.y[d.g == "a"].mean() / d.y[d.g == "a"].eq(0).mean())
    assert float(e["g[b]"]["effect_size"]) == pytest.approx(p, rel=1e-3)


def test_negative_binomial_dispersion_is_estimated(tmp_path, glm):
    """With alpha fixed at 1, a real effect in mildly overdispersed counts was missed or misweighted."""
    d, rng = _frame(300, 5)
    mu = pytest.importorskip("numpy").exp(1.5 + 0.12 * d.x)
    d["y"] = rng.negative_binomial(5, 5 / (5 + mu))                  # alpha = 0.2
    _fit(tmp_path, glm, d, "--predictors", "x")
    t = _table(tmp_path / "out")
    assert 0.1 < float(t["model1"]["alpha"]) < 0.35
    assert float(t["null"]["deltaAIC"]) > 2


def test_whole_number_measurement_can_be_gaussian(tmp_path, glm):
    d, rng = _frame()
    d["y"] = (500 + 40 * d.x + rng.normal(0, 20, 60)).round().astype(int)
    log = _fit(tmp_path, glm, d, "--predictors", "x", "--family", "gaussian")
    assert "family = Gaussian" in log
    assert float(_effects(tmp_path / "out", "model1")["x"]["estimate"]) == pytest.approx(40, abs=10)


def test_proportions_warn(tmp_path, glm):
    d, rng = _frame()
    d["y"] = rng.beta(2, 3, 60)
    assert "looks like a proportion" in _fit(tmp_path, glm, d, "--predictors", "x")


def test_predictor_order_does_not_matter_with_all_candidates(tmp_path, glm):
    """Nested candidates never try the second predictor alone; --candidates all does."""
    d, rng = _frame(100)
    d["y"] = 1 + d.x + rng.normal(size=100)
    d.to_csv(tmp_path / "d.csv", index=False)
    found = {}
    for order in ("x,z", "z,x"):
        for kind in ("nested", "all"):
            glm.run(tmp_path / "d.csv", "y", tmp_path / "out", order, kind)
            found[order, kind] = next(iter(_table(tmp_path / "out").values()))["formula"]
    assert found["x,z", "nested"] == "y ~ x" and found["z,x", "nested"] == "y ~ z + x"
    assert found["x,z", "all"] == found["z,x", "all"] == "y ~ x"


def test_gaussian_matches_textbook_least_squares(tmp_path, glm):
    """Small sample: the interval needs Student t, and AICc its correction."""
    np, stats = pytest.importorskip("numpy"), pytest.importorskip("scipy.stats")
    d, rng = _frame(10)
    d["y"] = 2 + d.x + rng.normal(size=10)
    assert "family = Gaussian" in _fit(tmp_path, glm, d, "--predictors", "x")
    fit, e, row = stats.linregress(d.x, d.y), _effects(tmp_path / "out", "model1")["x"], _table(tmp_path / "out")["model1"]
    half = stats.t.ppf(0.975, 8) * fit.stderr
    assert [float(e[c]) for c in ("estimate", "ci_low", "ci_high", "p_value", "effect_size")] == pytest.approx(
        [fit.slope, fit.slope - half, fit.slope + half, fit.pvalue, fit.rvalue], rel=1e-6)
    rss = ((d.y - fit.intercept - fit.slope * d.x) ** 2).sum()
    aic = 10 * (np.log(2 * np.pi * rss / 10) + 1) + 2 * 3
    assert float(row["AIC"]) == pytest.approx(aic) and float(row["AICc"]) == pytest.approx(aic + 2 * 3 * 4 / (10 - 3 - 1))


# ─────────────────────────────────────────────────────────────────────────────
# Simulations with the functions of the script
# ─────────────────────────────────────────────────────────────────────────────

def _simulate(family, rng, x, z, b, c):
    np = pytest.importorskip("numpy")
    eta = 0.5 + b * x + c * z
    if family == "Gaussian":
        return eta + rng.normal(size=len(x))
    if family == "Binomial":
        return (rng.random(len(x)) < 1 / (1 + np.exp(-eta))).astype(int)
    return rng.negative_binomial(1 / 0.5, 1 / (1 + 0.5 * np.exp(eta)))


@pytest.mark.parametrize("family, n, times, low", [("Gaussian", 10, 150, 0.92), ("Binomial", 200, 100, 0.91), ("NegativeBinomial", 100, 60, 0.88)])
def test_intervals_cover_the_true_coefficients(glm, family, n, times, low):
    np, pd = pytest.importorskip("numpy"), pytest.importorskip("pandas")
    rng, hits = np.random.default_rng(12), []
    for _ in range(times):
        x, z = rng.normal(size=n), rng.normal(size=n)
        d = pd.DataFrame({"y": _simulate(family, rng, x, z, 0.6, -0.4), "x": x, "z": z})
        y, blocks = glm.prepare(d, "y", ["x", "z"])
        e = glm.effect_table(glm.fit_candidates(y, blocks, {"full": ["x", "z"]}, glm.choose_family(y)[0]), family, "full").set_index("term")
        hits += [e.ci_low["x"] < 0.6 < e.ci_high["x"], e.ci_low["z"] < -0.4 < e.ci_high["z"]]
    assert low <= np.mean(hits) <= 0.99


@pytest.mark.parametrize("family, times", [("Gaussian", 100), ("Binomial", 100), ("NegativeBinomial", 60)])
def test_no_effect_is_rarely_selected(glm, family, times):
    """One useless predictor wins by AIC in about 16% of large samples (chi-square above 2)."""
    np, pd = pytest.importorskip("numpy"), pytest.importorskip("pandas")
    rng, wins = np.random.default_rng(3), 0
    for _ in range(times):
        x = rng.normal(size=40)
        y, blocks = glm.prepare(pd.DataFrame({"y": _simulate(family, rng, x, x, 0, 0), "x": x}), "y", ["x"])
        wins += glm.model_selection_table(glm.fit_candidates(y, blocks, {"null": [], "model1": ["x"]}, family))["label"][0] == "model1"
    assert 0.05 < wins / times < 0.24


# ─────────────────────────────────────────────────────────────────────────────
# R and Python give the same answer
# ─────────────────────────────────────────────────────────────────────────────

def _run_r(tmp_path, *args):
    r = subprocess.run(["Rscript", str(GLM_R), "d.csv", *args], cwd=tmp_path, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode("utf-8", "replace")


def _both(tmp_path, glm, d, predictors, response="y", kind="nested", family="auto", **csv_format):
    """Run Python, and R when it is installed; compare all the tables. Returns the effects."""
    pd = pytest.importorskip("pandas")
    d.to_csv(tmp_path / "d.csv", index=False, **csv_format)
    glm.run(tmp_path / "d.csv", response, tmp_path / "py", predictors, kind, family)
    if shutil.which("Rscript"):
        code, log = _run_r(tmp_path, response, "R", "--predictors", predictors, "--candidates", kind, "--family", family)
        assert code == 0, log
        for name in ("model_selection", "effect_sizes", "vif", "diagnostics"):
            a, b = (pd.read_csv(tmp_path / s / f"{name}.csv").drop(columns="alpha", errors="ignore") for s in ("py", "R"))
            if name == "diagnostics":                           # the quantile residuals of counts have a random part
                a, b = (t[~t.metric.isin(["normality_p", "spread_vs_fitted_p"])].reset_index(drop=True) for t in (a, b))
            pd.testing.assert_frame_equal(a, b, check_dtype=False, rtol=1e-3, atol=1e-4)
    return pd.read_csv(tmp_path / "py/effect_sizes.csv").set_index(["label", "term"])


@pytest.mark.parametrize("family", ["Gaussian", "Binomial", "NegativeBinomial", "Poisson", "separation"])
def test_r_and_python_agree(tmp_path, glm, family):
    d, rng = _frame(80, 6)
    d["b"] = rng.random(80) < 0.5
    if family == "Poisson":
        d["y"] = rng.binomial(8, 0.4, 80)             # less variable than Poisson: alpha goes to its lower limit
    elif family == "separation":
        d["y"] = ((d.g != "a") & (rng.random(80) < 0.5)).astype(int)
    else:
        d["y"] = _simulate(family, rng, d.x, d.b, 0.6, -0.4)
    d.loc[[3, 9], "z"] = float("nan")
    _both(tmp_path, glm, d, "g,x,z,b", kind="all", family="gaussian" if family == "Gaussian" else "auto")


@pytest.mark.parametrize("response", ["presence", "count"])
def test_quadratic_year_is_not_separation(tmp_path, glm, response):
    """year + year^2 has a VIF of 600000. Its finite estimates were deleted as "separation"."""
    np, pd = pytest.importorskip("numpy"), pytest.importorskip("pandas")
    rng, year = np.random.default_rng(4), np.tile(np.arange(2000, 2021), 6)
    hump = 1.5 - 0.03 * (year - 2010) ** 2
    y = (rng.random(126) < 1 / (1 + np.exp(-hump))).astype(int) if response == "presence" else rng.negative_binomial(2, 2 / (2 + np.exp(hump)))
    d = pd.DataFrame({"y": y, "year": year, "year2": year ** 2, "c": year - 2010, "c2": (year - 2010) ** 2})
    found = _both(tmp_path, glm, d, "year,year2").loc["model2"]
    _fit(tmp_path, glm, d, "--predictors", "c,c2")
    centred = _effects(tmp_path / "out", "model2")["c2"]
    for column in ("estimate", "std_error", "p_value"):         # the quadratic term does not depend on the origin of x
        assert found[column]["year2"] == pytest.approx(float(centred[column]), rel=1e-3, abs=1e-6)


def test_accents_spaces_and_missing_logical(tmp_path, glm):
    """Accents stopped R; an empty cell in a TRUE/FALSE column stopped Python."""
    d, rng = _frame(60)
    d["h\u00e1bitat "] = rng.choice(["v\u00e1rzea", "v\u00e1rzea ", "igap\u00f3"], 60)
    d["burnt"] = rng.choice(["TRUE", "FALSE", "TRUE "], 60)
    d.loc[4, "burnt"] = ""
    d["y"] = rng.normal(size=60)
    e = _both(tmp_path, glm, d, "h\u00e1bitat,burnt", encoding="utf-8-sig")
    assert list(e.loc["model2"].index) == ["Intercept", "h\u00e1bitat[v\u00e1rzea]", "burnt[True]"]
    assert _both(tmp_path, glm, d, "x", response="burnt").effect_type["model1", "x"] == "odds_ratio"


def test_file_that_is_not_utf8_gives_the_remedy(tmp_path, glm):
    d, _ = _frame()
    d.assign(y=d.x, g="v\u00e1rzea").to_csv(tmp_path / "d.csv", index=False, encoding="latin-1")
    with pytest.raises(glm.InputError, match="Save the file as CSV UTF-8"):
        glm.run(tmp_path / "d.csv", "y", tmp_path / "out", "z")
    if shutil.which("Rscript"):
        code, log = _run_r(tmp_path, "y", "R", "--predictors", "z")
        assert code == 1 and "Save the file as CSV UTF-8" in log


def test_strongly_overdispersed_counts_are_fitted(tmp_path, glm):
    """The fit oscillated with alpha above 1 and stopped the run. No other likelihood maximum may be higher."""
    sm = pytest.importorskip("statsmodels.api")
    for seed in range(12):
        d, rng = _frame(40, seed)
        mu, size = pytest.importorskip("numpy").exp(1.5 + 0.5 * d.x + (d.g == "b")), 1 / 8
        d["y"] = rng.negative_binomial(size, size / (size + mu))
        y, blocks = glm.prepare(d, "y", ["x", "z", "g"])
        r = glm.fit_candidates(y, blocks, {"full": ["x", "z", "g"]}, "NegativeBinomial")[0]
        start = [*r["coef"].effect, r["alpha"]]
        assert sm.NegativeBinomial(y, r["X"]).fit(start, disp=0, warn_convergence=False).llf == pytest.approx(r["logLik"], abs=1e-3)
    _both(tmp_path, glm, d, "x,z,g")


def test_two_replicates_per_treatment_are_accepted(tmp_path, glm):
    d, rng = _frame(12)
    d["h"] = list("ABCDEF") * 2
    d["y"] = rng.normal(size=12)
    assert len(_both(tmp_path, glm, d, "h").loc["model1"]) == 6
    d["id"] = [f"id{i}" for i in range(12)]
    d["comma"] = d.x.round(2).astype(str).str.replace(".", ",")
    d.to_csv(tmp_path / "d.csv", index=False)
    for column, message in (("id", "identifier"), ("comma", "decimals need a point")):
        with pytest.raises(glm.InputError, match=message):
            glm.run(tmp_path / "d.csv", "y", tmp_path / "out", column)


def test_counts_with_a_category_of_only_zeros_are_fitted(tmp_path):
    """The search for alpha used to stop with a singular matrix."""
    groups = {"controle": (5, 8, 3, 12, 7, 2), "cerca": (9, 15, 6, 11, 4, 20), "herbicida": (0,) * 6}
    (tmp_path / "d.csv").write_text("trat,y\n" + "".join(f"{g},{v}\n" for g, ys in groups.items() for v in ys))
    r = _run_glm(tmp_path, "d.csv", "y", "out", "--predictors", "trat")
    assert r.returncode == 0, r.stdout + r.stderr
    assert float(_table(tmp_path / "out")["model1"]["logLik"]) == pytest.approx(-33.722, abs=2e-3)      # MASS::glm.nb
    text = (tmp_path / "out/effect_sizes.csv").read_text(encoding="utf-8")
    assert "-infinity" in text and "-0.563" in text
