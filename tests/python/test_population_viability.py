# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Runs the scripts of population-viability-analysis on populations with a known answer."""
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

SCRIPTS = Path(__file__).parents[2] / "skills/population-viability-analysis/scripts"
STAGES = {"a_1_2": [1.4, 0.9, 1.6, 1.1, 1.0], "a_2_1": [0.35, 0.25, 0.4, 0.3, 0.3], "a_2_2": [0.7, 0.55, 0.75, 0.6, 0.65]}

DECLINE = {**STAGES, "a_2_2": [0.6, 0.4, 0.7, 0.45, 0.6], "N": [500, 450, 400, 350, 300]}


CLEAN = "year,a_1_2,a_2_1,a_2_2,N\n1,1.4,0.25,0.7,900\n2,0.5,0.1,0.4,800\n3,1.6,0.4,0.75,700\n"


def start(cwd, rates, *args):
    """Runs the script; rates is a dict of columns or the text of the CSV."""
    if not isinstance(rates, str):
        table = pd.DataFrame(rates)
        if "year" not in table:
            table.insert(0, "year", range(2000, 2000 + len(table)))
        rates = table.to_csv(index=False)
    (cwd / "rates.csv").write_text(rates, encoding="latin-1")
    return subprocess.run([sys.executable, str(SCRIPTS / "pva_analysis.py"), "rates.csv", "out", *map(str, args)],
                          cwd=cwd, capture_output=True, text=True)


def pva(cwd, rates, *args):
    """Result tables of the script: lambda, results, criterion E, curve."""
    done = start(cwd, rates, *args)
    assert done.returncode == 0, done.stdout + done.stderr
    return tables(cwd)


def tables(cwd):
    lam, res = (pd.read_csv(cwd / "out" / f).set_index("metric")["value"] for f in ("lambda_summary.csv", "stochastic_pva_results.csv"))
    return lam, res, pd.read_csv(cwd / "out/iucn_criterion_e.csv").set_index("category"), pd.read_csv(cwd / "out/extinction_curve.csv")


def test_growth_rate_sensitivity_and_generation_time(tmp_path):
    lam, *_ = pva(tmp_path, {**STAGES, "N": [500] * 5})
    f, s, a = (np.mean(STAGES[c]) for c in ("a_1_2", "a_2_1", "a_2_2"))
    growth = lambda f, s, a: (a + np.sqrt(a**2 + 4 * f * s)) / 2    # root of x^2 - a x - f s  # noqa: E731
    x = growth(f, s, a)
    assert lam["lambda"] == pytest.approx(x, abs=1e-5)
    # Age of parents: a female breeds from age 2; share of the births at age t is f s a^(t-2) / x^t
    age = np.arange(2, 400)
    assert lam["generation_time_yr"] == pytest.approx((age * f * s * a ** (age - 2) / x**age).sum(), abs=1e-3)
    assert lam["lambda_CI_2.5"] < x < lam["lambda_CI_97.5"]
    table = pd.read_csv(tmp_path / "out/sensitivity_elasticity.csv").set_index(["row_stage", "col_stage"])
    for cell, slope, rate in (((1, 2), (growth(f + 1e-5, s, a) - x) / 1e-5, f), ((2, 1), (growth(f, s + 1e-5, a) - x) / 1e-5, s),
                              ((2, 2), (growth(f, s, a + 1e-5) - x) / 1e-5, a)):
        assert table.sensitivity[cell] == pytest.approx(slope, abs=1e-4)
        assert table.elasticity[cell] == pytest.approx(slope * rate / x, abs=1e-4)


def test_start_size_comes_from_column_n_and_the_seed_changes_the_result(tmp_path):
    _, first, _, curve = pva(tmp_path, DECLINE, "--n_sim", 300)
    assert float(first["n_init"]) == 300
    _, _, _, other = pva(tmp_path, DECLINE, "--n_sim", 300, "--seed", 7)
    assert not curve.equals(other)
    assert curve.p_extinction.between(0.01, 0.99).any()


def test_extinction_risk_and_growth_of_lognormal_growth(tmp_path):
    g = np.array([1.5, 0.6, 1.3, 0.7, 1.0, 0.65])
    _, res, _, curve = pva(tmp_path, {"a_1_1": g}, "--n_init", 500, "--n_sim", 8000, "--gen_time", 4, "--t_max", 60)
    s2 = np.log1p(g.var(ddof=1) / g.mean() ** 2)
    m = np.log(g.mean()) - s2 / 2
    assert float(res["lambda_s"]) == pytest.approx(np.exp(m), rel=0.01)      # runs that fell below the threshold count too
    walk = np.random.default_rng(1).normal(m, np.sqrt(s2), (40000, 60)).cumsum(axis=1)
    hit = np.minimum.accumulate(walk, axis=1) <= np.log(50 / 500)
    for t in (10, 30, 60):
        assert curve.p_extinction[t - 1] == pytest.approx(hit[:, t - 1].mean(), abs=0.025)
    year = np.where(hit.any(axis=1), hit.argmax(axis=1) + 1, np.nan)
    assert float(res["mte_mean_yr"]) == pytest.approx(np.nanmean(year), rel=0.05)
    assert float(res["median_time_all_runs_yr"]) == pytest.approx(np.flatnonzero(hit.mean(axis=0) >= 0.5)[0] + 1, abs=1)


def test_survival_draws_match_an_independent_simulation(tmp_path):
    X = np.array([[0.3, 0.6, 0.9], [0.6, 0.35, 0.3], [0.4, 0.5, 0.7], [0.7, 0.2, 0.2], [0.2, 0.7, 0.8]])   # a_1_1, a_2_1, a_2_2
    f, years, runs = 0.25, 40, 20000
    _, res, _, curve = pva(tmp_path, {"a_1_1": X[:, 0], "a_1_2": [f] * 5, "a_2_1": X[:, 1], "a_2_2": X[:, 2]},
                           "--n_init", 300, "--n_sim", 6000, "--t_max", years)
    m, v = X.mean(axis=0), X.var(axis=0, ddof=1)
    size = m * (1 - m) / v - 1
    A = np.array([[m[0], f], [m[1], m[2]]])
    w = np.linalg.matrix_power(A, 200) @ [1, 1]
    n = np.tile(300 * w / w.sum(), (runs, 1))
    rng, low, risk, growth = np.random.default_rng(3), np.zeros(runs, bool), [], []
    for _ in range(years):
        s = rng.beta(m * size, (1 - m) * size, (runs, 3))
        s[:, :2] /= np.maximum(1, s[:, :1] + s[:, 1:2])            # survival out of stage 1 cannot be above 1
        before = n.sum(axis=1)
        n = np.column_stack([s[:, 0] * n[:, 0] + f * n[:, 1], s[:, 1] * n[:, 0] + s[:, 2] * n[:, 1]])
        low |= n.sum(axis=1) <= 50
        risk.append(low.mean())
        growth.append(np.log(n.sum(axis=1) / before).mean())
    assert np.abs(curve.p_extinction - risk).max() < 0.03
    assert float(res["lambda_s"]) == pytest.approx(np.exp(np.mean(growth[10:])), abs=0.004)


def test_untidy_table_gives_the_same_result(tmp_path):
    """Spaces, missing codes, 'Year', rows out of order and a year without one rate."""
    untidy = "Year, a_1_2,a_2_1, a_2_2 ,population_N,N\n3,1.6,0.4,0.75, 700,1\n4,1.1, N/A,0.6,null,1\n1, 1.4,0.25,0.7,900,1\n,,,,,\n2,0.5,0.1,0.4,800,1\n"
    lam, res, _, curve = pva(tmp_path, CLEAN, "--n_sim", 200)
    done = start(tmp_path, untidy, "--n_sim", 200)
    assert "1 of 4 years have a missing rate" in done.stdout and "from year 3, but the table ends in year 4" in done.stdout
    lam2, res2, _, curve2 = tables(tmp_path)
    pd.testing.assert_series_equal(lam, lam2)
    pd.testing.assert_series_equal(res, res2)
    pd.testing.assert_frame_equal(curve, curve2)
    assert res["n_init"] == "700"


def test_whole_years_keep_the_correlation_between_rates(tmp_path):
    c = np.array([0.5, 0.8, 1.2, 1.3])      # all rates move together: the matrix is c times a fixed one
    f, s, a = 0.9, 0.3, 0.45
    _, res, *_ = pva(tmp_path, {"a_1_2": f * c, "a_2_1": s * c, "a_2_2": a * c, "N": [900] * 4}, "--method", "years")
    exact = np.exp(np.log(c).mean()) * (a + np.sqrt(a**2 + 4 * f * s)) / 2
    assert float(res["lambda_s"]) == pytest.approx(exact, rel=0.005)


def test_criterion_e_horizons_follow_the_generation_time(tmp_path):
    rates = {"a_1_1": [0.9] * 3, "N": [1000] * 3}      # N falls below 50 in year 29, without chance
    _, res, e, curve = pva(tmp_path, rates, "--gen_time", 4, "--t_max", 20)
    assert list(e.time_horizon) == [12, 20, 100] and list(e.p_extinction) == [0, 0, 1]      # 100 years although t_max is 20
    assert res["iucn_category"] == "VU" and len(curve) == 20 and "quasi-extinction" in e.event["VU"]
    _, res, e, _ = pva(tmp_path, rates, "--gen_time", 10)
    assert list(e.time_horizon) == [30, 50, 100] and res["iucn_category"] == "CR"
    _, res, e, _ = pva(tmp_path, rates, "--gen_time", 1, "--n_init", 10**7)
    assert list(e.time_horizon) == [10, 20, 100] and res["iucn_category"] == "Not met"      # other criteria may still apply


def test_demographic_chance_has_the_exact_extinction_risk(tmp_path):
    f, s0, s = 0.5, 0.4, 0.75       # births Poisson(f), deaths binomial: a branching process
    lam, res, e, curve = pva(tmp_path, {"a_1_2": [f] * 2, "a_2_1": [s0] * 2, "a_2_2": [s] * 2}, "--n_init", 10, "--n_sim", 8000,
                             "--quasi_ext", 0, "--demographic")
    w = np.array([f, lam["lambda"]]) / (f + lam["lambda"])
    q, risk = np.zeros(2), []
    for _ in range(100):
        q = np.array([1 - s0 + s0 * q[1], (1 - s + s * q[1]) * np.exp(f * (q[0] - 1))])
        risk.append((w @ q) ** 10)
    for t in (10, 30, 100):
        assert curve.p_extinction[t - 1] == pytest.approx(risk[t - 1], abs=0.02)
    assert e.event["CR"] == "extinction (N <= 0)"


def test_reproduction_in_stage_1_can_be_named(tmp_path):
    rates = {"a_1_1": [1.2, 0.8, 1.4, 1.0], "a_1_2": [1.5, 1.1, 1.6, 1.2], "a_2_1": [0.3, 0.2, 0.3, 0.25], "N": [400] * 4}
    bad = start(tmp_path, rates)
    assert bad.returncode != 0 and "--fecundity" in bad.stdout
    lam, res, *_ = pva(tmp_path, rates, "--fecundity", "a_1_1,a_1_2")
    assert 1 < lam["generation_time_yr"] < 2
    rates = {"a_1_1": [0.10, 0.15, 0.12], "a_1_2": [0.35, 0.40, 0.38], "a_2_1": [0.5, 0.6, 0.5], "a_2_2": [0.55, 0.50, 0.52], "N": [400] * 3}
    assert "use --fecundity a_1_1,a_1_2" in start(tmp_path, rates, "--n_init", 10).stdout      # stops before the simulation
    assert "a_1_2 not in --fecundity" in start(tmp_path, rates, "--n_init", 10, "--fecundity", "a_1_1").stdout


@pytest.mark.parametrize("rates, args, message", [
    ({**STAGES, "a_2_2": [0.7, 0.9, 0.75, 0.6, 1.65], "N": [500] * 5}, [], "above 1"),
    ({**STAGES, "a_2_1": [-0.1, 0.2, 0.3, 0.3, 0.3], "N": [500] * 5}, [], ">= 0"),
    (STAGES, [], "--n_init"),
    (STAGES, ["--n_init", 40], "already happened"),
    ({c: v[:1] for c, v in STAGES.items()}, ["--n_init", 500], "at least 2"),
    ({"a_1_1": [0.9, 1.1]}, ["--n_init", 500], "--gen_time"),
    (STAGES, ["--n_init", 500, "--fecundity", "a_9_9"], "do not exist"),
    (STAGES, ["--n_init", 500, "--quasi_ext", 0], "--demographic"),
    ({"a_1_2": [0.3], "a_2_1": [0.3], "a_2_2": [0.5], "a_3_2": [0.1], "a_3_3": [0.95]}, ["--n_init", 500], "dominates lambda"),
    (CLEAN.replace("a_2_2", "A_2_2"), [], "look like rates"),
    (CLEAN + "Mean,1.2,0.25,0.6,800\n", [], "'Mean'"),
    (CLEAN + "3,1.6,0.4,0.75,700\n", [], "different year"),
    (CLEAN.replace("700", '"1,700"'), [], "Column N is not numeric: '1,700'"),
    (CLEAN.replace("a_2_2", "a_2_1"), [], "appears twice"),
    (CLEAN + "4,1.6\n", [], "same number of columns"),
    (CLEAN.replace(",", ";"), [], "commas between columns"),
    (CLEAN.replace("N\n", "N\xe3o\n"), [], "Save the file as CSV UTF-8"),
])
def test_bad_input_stops_with_advice(tmp_path, rates, args, message):
    done = start(tmp_path, rates, *args)
    assert done.returncode != 0 and message in done.stdout


def test_r_scripts_agree(tmp_path):
    rscript = shutil.which("Rscript")
    if not rscript or subprocess.run([rscript, "-e", "library(ggplot2)"], capture_output=True).returncode:
        pytest.skip("R with ggplot2 is not installed")
    lam, res, e, curve = pva(tmp_path, DECLINE, "--n_sim", 4000)
    for script, args in (("matrix_pva.R", []), ("stochastic_pva.R", ["NA", "100", "4000"])):
        done = subprocess.run([rscript, str(SCRIPTS / script), "rates.csv", "r", *args], cwd=tmp_path, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
    r_lam = pd.read_csv(tmp_path / "r/lambda_summary.csv").set_index("metric")["value"]
    pd.testing.assert_series_equal(lam, r_lam, atol=0.02)
    for name in ("sensitivity_elasticity.csv", "stable_stage.csv"):
        pd.testing.assert_frame_equal(pd.read_csv(tmp_path / "out" / name), pd.read_csv(tmp_path / "r" / name), check_dtype=False)
    r_res = pd.read_csv(tmp_path / "r/stochastic_pva_results.csv").set_index("metric")["value"]
    assert list(res.index) == list(r_res.index)
    for name, error in (("lambda_s", 0.005), ("p_extinction", 0.04), ("mte_mean_yr", 3), ("generation_time_yr", 0.01), ("n_init", 0)):
        assert float(res[name]) == pytest.approx(float(r_res[name]), abs=error), name
    r_e = pd.read_csv(tmp_path / "r/iucn_criterion_e.csv").set_index("category")
    assert list(e.time_horizon) == list(r_e.time_horizon)
    assert np.allclose(e.p_extinction, r_e.p_extinction, atol=0.04)
