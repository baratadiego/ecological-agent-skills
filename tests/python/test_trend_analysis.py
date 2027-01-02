# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for trend_analysis.py (biostatistics-workbench): answers worked out by hand or taken from other programs."""
import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "skills/biostatistics-workbench/scripts/trend_analysis.py"
MONTHS = pd.date_range("2000-01-01", periods=120, freq="MS").strftime("%Y-%m-%d")
T = np.arange(120)
CYCLE = np.sin(2 * np.pi * T / 12)


def execute(tmp_path, data, *args, encoding="utf-8"):
    data.to_csv(tmp_path / "data.csv", index=False, encoding=encoding)
    return subprocess.run([sys.executable, str(SCRIPT), "data.csv", "out", *map(str, args)], cwd=tmp_path, capture_output=True,
                          text=True, encoding="utf-8", env={**os.environ, "MPLBACKEND": "Agg", "PYTHONUTF8": "1"})


def trend(tmp_path, data, *args):
    r = execute(tmp_path, data, "--value", "value", *args)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (tmp_path / "out/trend_plot.png").stat().st_size > 1000
    return pd.read_csv(tmp_path / "out/trend_results.csv"), pd.read_csv(tmp_path / "out/anomalies.csv"), r.stdout


def series(value, date=MONTHS, **more):
    return pd.DataFrame({"date": date, **more, "value": value})


@pytest.fixture(scope="module")
def module(tmp_path_factory):
    with pytest.MonkeyPatch.context() as mp:
        mp.chdir(tmp_path_factory.mktemp("log"))
        with mock.patch("logging.basicConfig"):
            spec = importlib.util.spec_from_file_location("trend_analysis", SCRIPT)
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
    return m


def ar1(rng, n, phi):
    x = np.empty(n)
    x[0] = rng.normal()
    for i in range(1, n):
        x[i] = phi * x[i - 1] + np.sqrt(1 - phi ** 2) * rng.normal()
    return x


def test_annual_series_with_ties_by_hand(tmp_path):
    """1,1,2,2,...,5,5: S = 45 - 5 tied pairs = 40; var = (10*9*25 - 5*2*1*9) / 18 = 120; tau-b = 40 / sqrt(45 * 40)."""
    r = trend(tmp_path, series(np.repeat(range(1, 6), 2), range(2001, 2011)), "--period", 1)[0].iloc[0]
    assert (r["S"], r["n"], r["n_gaps"]) == (40, 10, 0)
    assert r["z"] == pytest.approx(39 / np.sqrt(120))
    assert r["tau"] == pytest.approx(40 / np.sqrt(45 * 40))
    assert r["p_corrected"] >= r["p_raw"]
    assert "short" in r["note"]


def test_same_numbers_as_r(tmp_path):
    """Annual: trend::mk.test and sens.slope (trend 1.1.10). Seasonal: Kendall::SeasonalMannKendall (S, its variance and
    tau; that function has no continuity correction) and trend::sea.sens.slope."""
    y = [0.3, 0.6, 0.8, 0.1, 1.2, 0.9, 0.2, 1.4, 1.1, 0.7, 1.6, 0.9]
    r = trend(tmp_path, series(y, range(2001, 2013)), "--period", 1)[0].iloc[0]
    assert [r["S"], r["z"], r["p_raw"], r["tau"], r["sen_slope_per_year"]] == pytest.approx(
        [25, 1.6496241518963, 0.0990198320625, 0.3816905103453, 0.0690476190476])
    y = [5, 1, 3, 6, 2, 3, 7, 2, 4, 6, 4, 4, 9, 3, 2, 8, 5, 5]
    date = [f"{2001 + i // 3}-{1 + 4 * (i % 3):02d}" for i in range(18)]
    r = trend(tmp_path, series(y, date), "--period", 3)[0].iloc[0]
    assert [r["S"], r["z"], r["tau"], r["sen_slope_per_year"]] == pytest.approx([27, 26 / 9, 0.62868192612342, 0.5])


def test_seasonal_trend_hidden_by_the_cycle(tmp_path):
    """Audit: 0.02 per month under a cycle of amplitude 5 was 'no trend', with slope 0.0163 per row."""
    r = trend(tmp_path, series(0.02 * T + 5 * CYCLE), "--period", 12)[0].iloc[0]
    assert r["S"] == 12 * 45 and r["tau"] == pytest.approx(1)                  # 10 years: 45 pairs in each month
    assert r["z"] == pytest.approx(539 / np.sqrt(12 * 10 * 9 * 25 / 18))
    assert [r["sen_slope_per_year"], r["slope_ci_low"], r["slope_ci_high"]] == pytest.approx([0.24] * 3)
    assert r["p_corrected"] < 1e-10


def test_order_gaps_and_missing_values_do_not_change_the_slope(tmp_path):
    """Audit: shuffled rows gave -0.087 for a slope of 0.5, and irregular dates were ignored."""
    data = series(10 + 0.5 * T)
    data.loc[[5, 50], "value"] = np.nan
    data = data.drop(index=range(70, 80)).sample(frac=1, random_state=1)
    r = trend(tmp_path, data, "--period", 12)[0].iloc[0]
    assert r["sen_slope_per_year"] == pytest.approx(6) and r["tau"] == pytest.approx(1)
    assert (r["n"], r["n_gaps"], r["first"], r["last"]) == (108, 12, "2000-01-01", "2009-12-01")


def test_annual_then_monthly_rows_use_real_time(tmp_path):
    """Audit: exactly 1 unit per year, 20 annual and then 60 monthly rows, gave 0.0837."""
    date = pd.date_range("1980-01-01", periods=20, freq="YS").append(pd.date_range("2000-01-01", periods=60, freq="MS"))
    data = series(date.year + (date.month - 1) / 12, date.strftime("%Y-%m"))
    r = trend(tmp_path, data, "--period", 12)[0].iloc[0]
    assert r["sen_slope_per_year"] == pytest.approx(1)
    assert "many gaps" in r["note"]


def test_each_site_gets_its_own_trend_and_fdr(tmp_path):
    """Audit: a rising and a falling site were pooled into one rising series."""
    rng = np.random.default_rng(1)
    data = pd.concat([series(s * 0.01 * T + rng.normal(0, 0.1, 120), plot=name) for name, s in (("São José", 1), ("B", -1), ("C", 0))]
                     + [series([1.0, 2, 3], MONTHS[:3], plot="short")])
    r = trend(tmp_path, data, "--period", 12, "--site", "plot")[0].set_index("site")
    assert r["sen_slope_per_year"][["São José", "B"]].round(2).tolist() == [0.12, -0.12]
    p = r["p_corrected"]
    assert r["p_fdr"]["C"] == pytest.approx(p["C"]) and p["C"] > 0.05          # the largest of 3 stays as it is
    small, second = sorted(p[["São José", "B"]])
    assert min(r["p_fdr"]) == pytest.approx(min(3 * small, 1.5 * second))
    assert np.isnan(p["short"]) and np.isnan(r["p_fdr"]["short"]) and "not tested" in r["note"]["short"]


def test_drought_month_is_an_anomaly_for_its_season(tmp_path):
    """Audit: a drop of 15 SD in the peak month had z = 0.38. Here mean and SD come from the other years."""
    value = 0.5 + 0.2 * CYCLE + np.random.default_rng(2).normal(0, 0.01, 120)
    value[99] -= 0.15                                                          # 2008-04
    _, a, _ = trend(tmp_path, series(value), "--period", 12, "--baseline", "2000-2007")
    april = value[3:96:12]
    row = a.iloc[99]
    assert row["z"] == pytest.approx((value[99] - april.mean()) / april.std(ddof=1)) and row["z"] < -8
    assert (row["season"], row["baseline_n"], row["baseline"]) == (4, 8, "2000-2007")


def test_modis_composites_have_23_seasons(tmp_path):
    date = pd.to_datetime([f"{y}-{d:03d}" for y in range(2000, 2006) for d in range(1, 366, 16)], format="%Y-%j")
    _, a, _ = trend(tmp_path, series(np.arange(len(date)) * 0.1, date.strftime("%Y-%m-%d")), "--period", 23)
    assert a["season"].tolist() == list(range(1, 24)) * 6


def test_constant_series_has_no_trend(tmp_path):
    r = trend(tmp_path, series(5.0), "--period", 12)[0].iloc[0]
    assert (r["p_corrected"], r["sen_slope_per_year"]) == (1, 0) and "constant" in r["note"]


def test_opposite_seasons_are_reported(tmp_path):
    r = trend(tmp_path, series(np.where(T % 12 < 6, 1, -1) * T * 1.0), "--period", 12)[0].iloc[0]
    assert "opposite" in r["note"]


@pytest.mark.parametrize("data, args, reason", [
    (series(1.0 * T, [*MONTHS[:119], MONTHS[0]]), ["--period", 12], "More than one value in the same period"),
    (series(1.0 * T), ["--period", 1], "Is --period right?"),
    (series(1.0 * T[:20], pd.date_range("2000-01-01", periods=20, freq="YS").strftime("%Y-%m-%d")), ["--period", 12], "Use --period 1"),
    (series(1.0 * T, pd.to_datetime(MONTHS).strftime("%d/%m/%Y")), ["--period", 12], "Dates must be"),
    (series(1.0 * T, ["2000-02-30", *MONTHS[1:]]), ["--period", 12], "2000-02-30"),
    (series(["1,5", *T[1:]]), ["--period", 12], "not numbers"),
    (series(["inf", *T[1:]]), ["--period", 12], "not numbers"),
    (series(1.0 * T[:24], MONTHS[:24]), ["--period", 12], "Too short"),
    (series(1.0 * T, plot=""), ["--period", 12, "--site", "plot"], "is empty"),
    (series(1.0 * T), ["--period", 12, "--site", "plot"], "Columns not in the data"),
    (series(1.0 * T), ["--period", 12, "--baseline", "1990-1995"], "No values in the baseline"),
    (series(1.0 * T), ["--period", 12, "--baseline", "2005"], "two years"),
], ids=range(12))
def test_unusable_input_stops_with_the_reason(tmp_path, data, args, reason):
    r = execute(tmp_path, data, "--value", "value", *args)
    assert r.returncode == 1 and reason in r.stdout, r.stdout
    assert not (tmp_path / "out").exists()


def test_value_and_encoding(tmp_path):
    """Audit: the last column was taken even when it was text."""
    data = pd.DataFrame({"date": MONTHS, "precipitação": 1.0 * T, "estação": "São José"})
    assert execute(tmp_path, data, "--period", 12).returncode == 2             # --value is required
    r = execute(tmp_path, data, "--value", "precipitação", "--period", 12, encoding="latin-1")
    assert r.returncode == 1 and "UTF-8" in r.stdout
    assert execute(tmp_path, data, "--value", "precipitação", "--period", 12).returncode == 0


def test_blank_rows_and_dollar_signs_are_harmless(tmp_path):
    data = pd.concat([series(1.0 * T, plot=r"R$\x_ 1$"), pd.DataFrame({"date": ["", ""]})])
    r = trend(tmp_path, data, "--period", 12, "--site", "plot")[0].iloc[0]
    assert (r["n"], r["site"]) == (120, r"R$\x_ 1$")


@pytest.mark.parametrize("text", ["", "date,value\n2001,1\n2002,2,3,4\n"])
def test_file_that_is_not_a_table_stops_with_the_reason(tmp_path, text):
    (tmp_path / "bad.csv").write_text(text)
    r = subprocess.run([sys.executable, str(SCRIPT), "bad.csv", "out", "--value", "value", "--period", "1"], cwd=tmp_path,
                       capture_output=True, text=True)
    assert r.returncode == 1 and "not a regular table" in r.stdout and "Traceback" not in r.stderr


def test_rows_longer_than_the_header_stop(tmp_path):
    """A comma at the end of each row moved the names one column: date was the end of the survey, and value was n."""
    (tmp_path / "d.csv").write_text("date,end,value,n\n" + "".join(f"{2001 + i},{2002 + i},{i},{i % 3},\n" for i in range(12)))
    r = subprocess.run([sys.executable, str(SCRIPT), "d.csv", "out", "--value", "value", "--period", "1"], cwd=tmp_path,
                       capture_output=True, text=True)
    assert r.returncode == 1 and "more values than the header" in r.stdout


@pytest.mark.parametrize("n, period, phi, raw_above, limit", [(120, 12, 0.8, 0.3, 0.12), (120, 1, 0.8, 0.3, 0.14), (60, 1, 0.0, 0, 0.08)])
def test_false_positive_rate(module, n, period, phi, raw_above, limit):
    """Audit: 50% false positives with AR(1) 0.8. The limits leave room for the error of 200 series."""
    rng, k = np.random.default_rng(7), np.arange(n) + 2000 * period
    frame = pd.DataFrame({"step": k, "season": k % period, "year": k // period, "date": pd.Timestamp("2000-01-01")})
    p = pd.DataFrame([module.kendall(frame.assign(value=ar1(rng, n, phi)), period, 1) for _ in range(200)])
    assert (p["p_raw"] < 0.05).mean() >= raw_above
    assert (p["p_corrected"] < 0.05).mean() <= limit


def test_inflation_of_strongly_autocorrelated_series(module):
    """Variance of S over its variance without autocorrelation, from simulated series. At phi = 0.95 the correction gave
    2.8 instead of 8, and at 0.99 none at all."""
    rng, n = np.random.default_rng(10), 20
    weight, sequence = 2.0 * np.arange(n) - n + 1, np.arange(n)
    for phi in (0.8, 0.95):
        x = np.array([ar1(rng, n, phi) for _ in range(4000)])
        s = np.sign(x[:, None, :] - x[:, :, None])[:, *np.triu_indices(n, 1)].sum(axis=1)
        true = s.var() / (n * (n - 1) * (2 * n + 5) / 18)
        with mock.patch.object(module.np, "interp", return_value=phi):
            inflation = module.variance_inflation(sequence, sequence * 0, x[0], weight, 1)[1]
        assert inflation == pytest.approx(true, rel=0.25)


def test_random_walks_are_corrected_and_noted(module):
    """20 random walks of 20 years: with an AR(1) coefficient of 0.99 the inflation was 1."""
    rng, k = np.random.default_rng(1), np.arange(20)
    frame = pd.DataFrame({"step": k, "season": 0, "year": 2000 + k, "date": pd.Timestamp("2000-01-01")})
    r = pd.DataFrame([module.kendall(frame.assign(value=rng.normal(size=20).cumsum()), 1, 1) for _ in range(200)])
    strong = r[r["ar1"] >= 0.9]
    assert len(strong) > 50 and strong["variance_inflation"].min() > 5 and strong["note"].str.contains("0.9 or more").all()
    assert (r["p_raw"] < 0.05).mean() > 0.5 and (r["p_corrected"] < 0.05).mean() < 0.3


def test_bias_of_the_autocorrelation_is_removed(module):
    """The residuals of 40 values lose much of an AR(1) of 0.6; the estimate must not."""
    rng, k = np.random.default_rng(8), np.arange(40)
    phi = [module.variance_inflation(k, k * 0, ar1(rng, 40, 0.6), 2.0 * k - 39, 1)[0] for _ in range(200)]
    assert np.median(phi) == pytest.approx(0.6, abs=0.1)


def test_outliers_do_not_hide_the_autocorrelation(module):
    """3 spikes in 120 months: with the plain values the median estimate for an AR(1) of 0.8 was 0.41."""
    rng, k, phi = np.random.default_rng(9), np.arange(120), []
    for _ in range(60):
        x = ar1(rng, 120, 0.8)
        x[rng.choice(120, 3, replace=False)] += 10
        phi.append(module.variance_inflation(k, k % 12, x, k - 59.5, 1)[0])
    assert np.median(phi) > 0.55


def test_fdr_by_hand(module):
    """Benjamini-Hochberg of 0.01, 0.04, 0.03: 0.03, 0.04, 0.04 (0.03 * 3 / 2 = 0.045 is limited by 0.04)."""
    assert module.fdr(pd.Series([0.01, 0.04, np.nan, 0.03])).tolist() == pytest.approx([0.03, 0.04, np.nan, 0.04], nan_ok=True)
