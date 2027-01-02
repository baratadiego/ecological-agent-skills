# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Runs the scripts of ecological-impact-assessment on data with a known answer."""
import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

pytest.importorskip("statsmodels")
rasterio = pytest.importorskip("rasterio")
import rasterio.warp  # noqa: E402
from scipy import stats  # noqa: E402

ROOT = Path(__file__).parents[2]
SCRIPTS = ROOT / "skills/ecological-impact-assessment/scripts"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run(cwd, name, *args):
    return subprocess.run([sys.executable, str(SCRIPTS / f"{name}.py"), *map(str, args)], cwd=cwd,
                          capture_output=True, text=True)


def simulate(rng, effect=0.0, n_sites=8, years=3, site_change=0.3, trend=0.0):
    """Counts. The true change of each site differs between sites (site_change, on the log scale)."""
    rows = []
    for impact in (0, 1):
        for i in range(n_sites):
            level, change = 3 + rng.normal(0, 0.4), rng.normal(0, site_change * np.sqrt(2))
            for after in (0, 1):
                for y in range(years):
                    year = after * years + y
                    mu = np.exp(level + after * change + effect * after * impact + trend * year * impact)
                    rows.append((f"{impact}_{i}", ("before", "after")[after], ("control", "impact")[impact],
                                 2010 + year, rng.poisson(mu)))
    return pd.DataFrame(rows, columns=["site", "period", "treatment", "year", "abundance"])


# -- BACI ---------------------------------------------------------------------

def baci(tmp_path, dat, response="abundance"):
    dat.to_csv(tmp_path / "d.csv", index=False)
    done = run(tmp_path, "baci_analysis", "d.csv", response, "out")
    assert done.returncode == 0, done.stderr
    return pd.read_csv(tmp_path / "out/baci_results.csv").iloc[0], done.stderr


def test_baci_uses_the_sites_as_replicates(tmp_path):
    rng = np.random.default_rng(3)
    dat = simulate(rng)
    dat["value"] = dat["abundance"] + rng.normal(0, 1, len(dat))
    row, _ = baci(tmp_path, dat, "value")
    means = dat.pivot_table(index=["treatment", "site"], columns="period", values="value")
    change = means["after"] - means["before"]
    c, i = change["control"], change["impact"]
    t_test = stats.ttest_ind(i, c)
    assert row["estimate"] == pytest.approx(i.mean() - c.mean())
    assert row["df"] == 14
    # Mancl & DeRouen: the standard error of the t-test on the changes, times sqrt(n / (n - 1))
    assert row["statistic"] == pytest.approx(t_test.statistic * np.sqrt(7 / 8))


def test_baci_finds_an_impact_only_when_there_is_one():
    script, rng = load("baci_analysis"), np.random.default_rng(1)
    rejected, covered = [], []
    for k in range(200):
        effect = -0.5 * (k % 2)
        dat = simulate(rng, effect).sort_values("site").reset_index(drop=True)
        row, _ = script.fit_interaction(dat, "abundance", (dat["period"] == "after").astype(float),
                                        (dat["treatment"] == "impact").astype(float), True)
        covered.append(row["ci_low"] <= effect <= row["ci_high"])
        if effect == 0:
            rejected.append(row["p_value"] < 0.05)
    assert np.mean(rejected) <= 0.10                   # nominal 0.05; surveys as replicates gave about 0.20
    assert np.mean(covered) >= 0.90


def test_baci_levels_ignore_case_and_unknown_ones_stop(tmp_path):
    dat = pd.read_csv(ROOT / "tests/data/baci_data.csv")
    low, _ = baci(tmp_path, dat)
    dat["period"], dat["treatment"] = " " + dat["period"].str.title(), dat["treatment"].str.upper()
    high, _ = baci(tmp_path, dat)
    assert high["estimate"] == low["estimate"]
    dat.loc[0, "period"] = "antes"
    dat.to_csv(tmp_path / "bad.csv", index=False)
    done = run(tmp_path, "baci_analysis", "bad.csv", "abundance", "bad")
    assert done.returncode != 0 and "antes" in done.stderr
    assert not (tmp_path / "bad/baci_results.csv").exists()


def test_baci_with_one_impact_site_gives_no_p_value(tmp_path):
    dat = simulate(np.random.default_rng(4))
    row, log = baci(tmp_path, dat[(dat["treatment"] == "control") | (dat["site"] == "1_0")])
    assert np.isnan(row["p_value"]) and np.isnan(row["ci_low"]) and np.isfinite(row["estimate"])
    assert "Only one site" in log


def test_baci_without_individuals_in_a_group_gives_no_estimate(tmp_path):
    dat = simulate(np.random.default_rng(7))
    lost = (dat["treatment"] == "impact") & (dat["period"] == "after")
    dat.loc[lost, "abundance"] = 0
    row, log = baci(tmp_path, dat)
    assert row[["estimate", "std_error", "ci_low", "ci_high", "p_value", "ratio", "ratio_low", "ratio_high"]].isna().all()
    assert "impact/after" in row["note"]
    assert "[WARNING] No individuals in impact/after" in log and "complete absence" in log
    assert np.isfinite(pd.read_csv(tmp_path / "out/parallel_trends.csv").loc[0, "p_value"])
    dat.loc[dat.index[lost][0], "abundance"] = 1       # one individual is enough for a finite effect
    assert baci(tmp_path, dat)[0]["p_value"] < 0.05


@pytest.mark.parametrize("last_year_with_animals", [None, 2010])
def test_trend_without_individuals_in_two_years_is_not_tested(tmp_path, last_year_with_animals):
    dat = simulate(np.random.default_rng(8))
    empty = (dat["treatment"] == "impact") & (dat["period"] == "before")
    dat.loc[empty & (dat["year"] > (last_year_with_animals or 0)), "abundance"] = 0
    row, log = baci(tmp_path, dat)
    trend = pd.read_csv(tmp_path / "out/parallel_trends.csv").iloc[0]
    assert np.isnan(trend["estimate"]) and np.isnan(trend["p_value"])
    assert "Parallel trends not tested" in log and "impact/before" in log
    assert np.isnan(row["p_value"]) == (last_year_with_animals is None)


def test_baci_site_names(tmp_path):
    dat = pd.read_csv(ROOT / "tests/data/baci_data.csv")
    clean, _ = baci(tmp_path, dat)
    padded = dat.copy()
    padded.loc[1, "site"] += " "
    assert baci(tmp_path, padded)[0]["std_error"] == clean["std_error"]
    numbers = dat.assign(site=pd.factorize(dat["site"])[0].astype(float))
    numbers.loc[2, "site"] = np.nan
    dat.loc[2, "site"], dat.loc[6, "site"] = "", "  "
    for bad, rows in ((dat, "data rows 3, 7"), (numbers, "data rows 3")):
        bad.to_csv(tmp_path / "bad.csv", index=False)
        done = run(tmp_path, "baci_analysis", "bad.csv", "abundance", "bad")
        assert done.returncode != 0 and rows in done.stderr
        assert not (tmp_path / "bad/baci_results.csv").exists()


@pytest.mark.parametrize("trend, differ", [(0.0, False), (-0.4, True)])
def test_trends_before_the_impact(tmp_path, trend, differ):
    _, log = baci(tmp_path, simulate(np.random.default_rng(5), trend=trend, years=4, site_change=0.05))
    row = pd.read_csv(tmp_path / "out/parallel_trends.csv").iloc[0]
    assert row["ci_low"] <= trend <= row["ci_high"]
    assert ("already differed" in log) == differ


# -- Power --------------------------------------------------------------------

@pytest.mark.parametrize("n, surveys, effect, variance, change_variance",
                         [(10, 4, 0.5, 1, 0), (64, 4, 0.5, 1, 0), (8, 5, 1.2, 1, 0.5), (6, 12, 1, 1, 0.5)])
def test_power_matches_simulated_experiments(n, surveys, effect, variance, change_variance):
    rng, reps = np.random.default_rng(6), 20000
    before = surveys // 2
    sd = np.sqrt(variance)

    def change(mean):
        return (rng.normal(mean, np.sqrt(change_variance), (reps, n)) + rng.normal(0, sd / np.sqrt(surveys - before), (reps, n))
                - rng.normal(0, sd / np.sqrt(before), (reps, n)))
    simulated = np.mean(stats.ttest_ind(change(effect), change(0), axis=1).pvalue < 0.05)
    assert load("power_analysis_baci").baci_power(n, surveys, effect, variance, 0.05, change_variance) == pytest.approx(simulated, abs=0.015)


def test_power_script(tmp_path):
    done = run(tmp_path, "power_analysis_baci", "out", 0.5, 10, 4, 0.05, 1)
    assert done.returncode == 0, done.stderr
    res = pd.read_csv(tmp_path / "out/power_summary.csv").set_index("parameter")["value"].astype(float)
    assert res["power_current"] == pytest.approx(0.185, abs=0.001)
    assert res["min_sites_power80"] == 64              # textbook value for d = 0.5, two groups, 80%
    power = load("power_analysis_baci").baci_power
    assert power(10, 4, 1e-9, 1, 0.05) == pytest.approx(0.05, abs=1e-6)
    assert np.isnan(power(10, 1, 0.5, 1, 0.05))


def test_power_of_strong_designs_is_not_nan(tmp_path):
    """The left tail of the non-central t was NaN: 20 sites with a large effect had 'nan%' power, 'INSUFFICIENT'."""
    done = run(tmp_path, "power_analysis_baci", "out", 1.5, 20, 8, 0.05, 0.5)
    assert "INSUFFICIENT" not in (tmp_path / "out/minimum_n_recommendation.md").read_text(encoding="utf-8"), done.stdout
    res = pd.read_csv(tmp_path / "out/power_summary.csv").set_index("parameter")["value"].astype(float)
    assert res["power_current"] == pytest.approx(1)
    m = load("power_analysis_baci")
    grid = [m.baci_power(n, 8, effect, 0.5, 0.05) for effect in (1, 2, 4, 8) for n in range(2, 200)]
    assert not np.isnan(grid).any() and m.find_min_n(0.8, "sites", 20, 4, 1, 0.05, 30) == 2


def test_power_table_of_the_guide():
    guide = (SCRIPTS.parent / "resources/study-design-guide.md").read_text(encoding="utf-8")
    table = re.findall(r"^\| (\d+) +\| ([>\d.]+) +\| ([>\d.]+) +\|", guide, re.M)
    assert [int(row[0]) for row in table] == [3, 5, 10, 15, 20, 64]
    power = load("power_analysis_baci").baci_power
    for n, *values in table:
        for effect, value in zip((0.5, 1.0), values):
            true = power(int(n), 4, effect, 1, 0.05)
            assert true > float(value[1:]) if value[0] == ">" else true == pytest.approx(float(value), abs=0.0051)


# -- Fragmentation ------------------------------------------------------------

def metrics(tmp_path, grid, crs, transform):
    with rasterio.open(tmp_path / "lc.tif", "w", driver="GTiff", height=grid.shape[0], width=grid.shape[1], count=1,
                       dtype="uint8", crs=crs, transform=transform, nodata=0) as dst:
        dst.write(grid.astype("uint8"), 1)
    done = run(tmp_path, "fragmentation_analysis", "lc.tif", 1, "out")
    assert done.returncode == 0, done.stdout + done.stderr
    return pd.read_csv(tmp_path / "out/fragmentation_metrics.csv", index_col=0).iloc[:, 0]


def test_fragmentation_by_hand(tmp_path):
    # 1-ha cells; 0 = no data. Patches of 2 and 1 cells in a landscape of 10 cells.
    grid = np.array([[1, 1, 2, 2], [2, 2, 2, 1], [0, 0, 2, 2]])
    m = metrics(tmp_path, grid, "EPSG:31982", rasterio.transform.from_origin(5e5, 9e6, 100, 100))
    assert (m["total_habitat_ha"], m["landscape_area_ha"], m["habitat_cover_pct"]) == (3, 10, 30)
    assert (m["n_patches"], m["largest_patch_ha"], m["mean_patch_size_ha"], m["lpi_pct"]) == (2, 2, 1.5, 20)
    assert m["mesh_ha"] == pytest.approx((2 ** 2 + 1 ** 2) / 10)
    assert m["total_edge_m"] == 600                    # 3 sides of the large patch, 3 of the small one
    assert m["edge_density_m_ha"] == 60


@pytest.mark.parametrize("top, km2", [(1, 12309), (61, 6123)])
def test_fragmentation_in_degrees_uses_the_true_area(tmp_path, top, km2):
    # Area of one 1 x 1 degree cell on the WGS84 ellipsoid: 0-1 and 60-61 degrees north
    m = metrics(tmp_path, np.array([[1, 2]]), "EPSG:4326", rasterio.transform.from_origin(-60, top, 1, 1))
    assert m["total_habitat_ha"] == pytest.approx(km2 * 100, rel=0.01)
    assert m["total_edge_m"] == pytest.approx(111195, rel=0.01)


@pytest.mark.parametrize("crs, lon, lat", [("EPSG:3857", -45, -22), ("EPSG:3857", 10, 55), ("EPSG:31983", -60, -5)])
def test_fragmentation_stops_when_the_projection_changes_the_area(tmp_path, crs, lon, lat):
    """Web Mercator gave 17% more habitat at 22 S and 3 times more at 55 N; the last one is a UTM zone 15 degrees away."""
    (x,), (y,) = rasterio.warp.transform("EPSG:4326", crs, [lon], [lat])
    with pytest.raises(AssertionError, match="does not measure in true metres"):
        metrics(tmp_path, np.array([[1, 2], [2, 1]]), crs, rasterio.transform.from_origin(x, y, 100, 100))


ALBERS_BRAZIL = "+proj=aea +lat_0=-12 +lon_0=-54 +lat_1=-2 +lat_2=-22 +x_0=5000000 +y_0=10000000 +ellps=GRS80 +units=m"


@pytest.mark.parametrize("crs, lon, lat, warns", [("EPSG:31983", -48, -5, False), ("EPSG:5070", -100, 40, False), (ALBERS_BRAZIL, -50, -10, True)])
def test_fragmentation_accepts_utm_and_equal_area(tmp_path, crs, lon, lat, warns):
    """True areas: UTM at the edge of its zone, Albers of the USA, and Albers of Brazil at 10 S (lengths off by 1.5%)."""
    (x,), (y,) = rasterio.warp.transform("EPSG:4326", crs, [lon], [lat])
    m = metrics(tmp_path, np.array([[1, 2], [2, 1]]), crs, rasterio.transform.from_origin(x, y, 100, 100))
    assert m["total_habitat_ha"] == 2
    log = "".join(f.read_text(encoding="utf-8") for f in (tmp_path / "logs").glob("*.log"))
    assert ("lengths are off" in log) == warns
