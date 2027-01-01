# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Runs community_analysis.py (and compares it with community_analysis.R) on data with a known answer."""
import csv
import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

DATA = Path(__file__).parents[1] / "data"
SCRIPTS = Path(__file__).parents[2] / "skills/community-ecology-ordination/scripts"
spec = importlib.util.spec_from_file_location("community_analysis", SCRIPTS / "community_analysis.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def fixture():
    tab = pd.read_csv(DATA / "species_site_matrix.csv", index_col=0)
    return tab.drop(columns="group"), tab[["group"]]


def write(tmp_path, sp, meta, **form):
    sp.to_csv(tmp_path / "sp.csv", **form)
    meta.to_csv(tmp_path / "meta.csv", **form)


def run(tmp_path, sp, meta, out="out", ok=True, **form):
    write(tmp_path, sp, meta, **form)
    done = subprocess.run([sys.executable, str(SCRIPTS / "community_analysis.py"), "sp.csv", "meta.csv", out],
                          cwd=tmp_path, capture_output=True, text=True, env={**os.environ, "MPLBACKEND": "Agg"})
    assert (done.returncode == 0) is ok, done.stdout + done.stderr
    return lambda name: pd.read_csv(tmp_path / out / f"{name}.csv")


def test_row_order_and_numeric_codes_do_not_matter(tmp_path):
    sp, meta = fixture()
    a = run(tmp_path, sp, meta, "a")
    extra = pd.DataFrame({"group": ["bog"]}, index=["site_999"])
    b = run(tmp_path, sp, pd.concat([meta, extra]).sample(frac=1, random_state=3), "b")
    # Same data with site ids such as 001 and groups coded 1, 2, 3
    ids = [f"{i:03d}" for i in range(1, 31)]
    codes = meta["group"].map({"forest": 1, "pasture": 2, "savanna": 3}).to_frame()
    c = run(tmp_path, sp.set_axis(ids), codes.set_axis(ids).iloc[::-1], "c")
    for name in ("permanova_results", "permdisp_results"):
        pd.testing.assert_frame_equal(a(name), b(name))
        pd.testing.assert_frame_equal(a(name), c(name))


# F, R2 and PERMDISP F computed with adonis2, betadisper (bias.adjust = TRUE) and permutest of vegan 2.7-5
@pytest.mark.parametrize("rows, f, r2, disp", [
    (list(range(30)), 103.70785385, 0.88482001, 10.23482243),
    ([0, 1, 2, 3, *range(10, 17), *range(20, 30)], 60.87174264, 0.87119256, 6.06850311),
])
def test_tests_equal_vegan(tmp_path, rows, f, r2, disp):
    sp, meta = (x.iloc[rows] for x in fixture())
    out = run(tmp_path, sp, meta)
    perm, spread = out("permanova_results").iloc[0], out("permdisp_results").iloc[0]
    assert perm["statistic"] == pytest.approx(f, rel=1e-8) and perm["r2"] == pytest.approx(r2, abs=1e-8)
    assert spread["statistic"] == pytest.approx(disp, rel=1e-3)
    assert perm["p_value"] == 0.001 and spread["p_value"] < 0.02
    assert (perm["permutations"], perm["seed"], perm["df_between"], perm["df_within"]) == (999, 42, 2, len(rows) - 3)


def test_hand_computed_case(tmp_path):
    sp = pd.DataFrame({"x": [4, 3, 2, 1, 0, 0], "y": [0, 1, 2, 3, 4, 4]}, index=list("abcdef"))
    out = run(tmp_path, sp, pd.DataFrame({"group": [*"AAABBB"]}, index=sp.index))
    d = np.abs(np.subtract.outer(sp["x"].values, sp["x"].values)) / 4          # equal totals: |difference| / total
    assert np.allclose(out("bray_curtis_matrix").iloc[:, 1:], d)
    # Sums of squares of x / 4; the group means of x are 3 and 1/3
    within, total = (2 + 2 / 3) / 16, (30 - 100 / 6) / 16
    perm = out("permanova_results").iloc[0]
    assert perm["ss_within"] == pytest.approx(within) and perm["ss_between"] == pytest.approx(total - within)
    assert perm["statistic"] == pytest.approx((total - within) / (within / 4))
    div = out("diversity_metrics").set_index("site")
    assert list(div["richness"]) == [1, 2, 2, 2, 1, 1]
    assert div["shannon"]["a"] == 0 and div["simpson"]["a"] == 0
    assert div["shannon"]["b"] == pytest.approx(-(0.75 * np.log(0.75) + 0.25 * np.log(0.25)))
    assert div["shannon"]["c"] == pytest.approx(np.log(2)) and div["simpson"]["c"] == pytest.approx(0.5)
    # One dimension: the first axis holds all the distances
    assert np.allclose(np.abs(np.subtract.outer(*[out("pcoa_scores")["PC1"].values] * 2)), d)


def test_equal_centroids_with_different_spread(tmp_path):
    rng = np.random.default_rng(4)
    noise = rng.uniform(-1, 1, (12, 10))
    sites = np.vstack([50 + 2 * noise, 50 - 2 * noise, 50 + 40 * noise, 50 - 40 * noise])
    sp = pd.DataFrame(sites, index=[f"s{i}" for i in range(48)], columns=[f"sp{i}" for i in range(10)])
    out = run(tmp_path, sp, pd.DataFrame({"group": ["even"] * 24 + ["varied"] * 24}, index=sp.index))
    assert out("permdisp_results")["p_value"][0] == 0.001
    mean = out("permdisp_distances").groupby("group")["distance_to_median"].mean()
    assert mean["varied"] > 5 * mean["even"]
    assert out("permanova_results")["r2"][0] < 0.1


@pytest.mark.parametrize("sizes", [(7, 13), (5, 25)])
def test_p_values_are_uniform_without_a_difference(sizes):
    rng = np.random.default_rng(1)
    codes = np.repeat([0, 1], sizes)
    p = []
    for _ in range(600):
        d = mod.bray_curtis_matrix(pd.DataFrame(rng.negative_binomial(2, 0.2, (len(codes), 8)) + 1))
        p.append([mod.permanova(d, codes, 99, rng)["p_value"], mod.permdisp(*mod.pcoa(d), codes, 99, rng)[0]["p_value"]])
    p = np.array(p)
    assert ((p.mean(axis=0) > 0.46) & (p.mean(axis=0) < 0.54)).all()
    low = (p <= 0.05).mean(axis=0)
    assert ((low > 0.02) & (low < 0.08)).all() and p.min() >= 0.01


def test_agrees_with_scikit_bio():
    distance = pytest.importorskip("skbio.stats.distance")
    ordination = pytest.importorskip("skbio.stats.ordination")
    rng = np.random.default_rng(7)
    for sizes in ([5, 5], [4, 9, 20]):
        codes = np.repeat(np.arange(len(sizes)), sizes)
        d = mod.bray_curtis_matrix(pd.DataFrame(rng.negative_binomial(1, 0.1, (len(codes), 6)) + np.eye(6)[codes] * 9 + 1))
        dm = distance.DistanceMatrix(d)
        assert mod.permanova(d, codes, 9, rng)["statistic"] == pytest.approx(distance.permanova(dm, codes, permutations=0)["test statistic"])
        coords, eig = mod.pcoa(d)
        ref = ordination.pcoa(dm)
        assert np.allclose(eig[:3], ref.eigvals[:3])
        assert np.allclose(np.abs(coords[:, :3]), np.abs(ref.samples.iloc[:, :3]))
        assert eig.sum() == pytest.approx((d**2).sum() / (2 * len(d)))      # negative eigenvalues included


def test_identical_sites_within_groups(tmp_path):
    sp = pd.DataFrame([[1, 1, 0, 0, 0]] * 6 + [[0, 1, 1, 1, 0]] * 6, index=[f"p{i}" for i in range(12)], columns=list("abcde"))
    out = run(tmp_path, sp, pd.DataFrame({"group": [*"AAAAAABBBBBB"]}, index=sp.index))
    perm, disp = out("permanova_results").iloc[0], out("permdisp_results").iloc[0]
    assert np.isinf(perm["statistic"]) and perm["p_value"] < 0.02 and perm["r2"] == 1       # exact p = 2 / 924
    assert np.isnan(disp["statistic"]) and np.isnan(disp["p_value"])


def test_spaces_inside_quotes_do_not_matter(tmp_path):
    sp, meta = fixture()
    clean = run(tmp_path, sp, meta, "clean")
    padded = pd.DataFrame({"group ": [g + " " * (i % 2) for i, g in enumerate(meta["group"])]}, index=meta.index + " ")
    out = run(tmp_path, sp, padded, "padded", quoting=csv.QUOTE_ALL)
    pd.testing.assert_frame_equal(out("permanova_results"), clean("permanova_results"))


@pytest.mark.parametrize("form, message", [({"encoding": "latin-1"}, "Save the file as CSV UTF-8"), ({"sep": ";"}, "only one column")])
def test_wrong_file_format_stops(tmp_path, form, message):
    sp, meta = (x.rename(index={"site_020": "Água"}) for x in fixture())
    write(tmp_path, sp, meta, **form)
    with pytest.raises(ValueError, match=message):
        mod.load_data(tmp_path / "sp.csv", tmp_path / "meta.csv")


def test_rows_of_different_length_stop(tmp_path):
    write(tmp_path, *fixture())
    (tmp_path / "meta.csv").write_text("site,group,note\nsite_000,forest,x\nsite_001,forest\n")
    with pytest.raises(ValueError, match="different numbers of columns"):
        mod.load_data(tmp_path / "sp.csv", tmp_path / "meta.csv")


def test_without_group_the_ordination_is_saved(tmp_path):
    sp, meta = fixture()
    run(tmp_path, sp, meta)     # the tests of this run must not stay in the folder
    out = run(tmp_path, sp, meta.rename(columns={"group": "habitat"}))
    assert len(out("pcoa_scores")) == 30 and out("pcoa_eigenvalues")["eigenvalue"].min() < 0
    assert (tmp_path / "out/pcoa_plot.png").exists() and not (tmp_path / "out/permanova_results.csv").exists()


BAD = {
    "no metadata: site_000": lambda s, m: (s, m.iloc[1:]),
    "empty or NA": lambda s, m: (s.astype(float).mask(s == s.iloc[0, 0]), m),
    "no individuals: site_002": lambda s, m: (s.mul([1, 1, 0] + [1] * 27, axis=0), m),
    "negative": lambda s, m: (s - 3, m),
    "no group: site_004": lambda s, m: (s, m.where(m.index.to_numpy()[:, None] != "site_004")),
    "column differs": lambda s, m: (s.join(m.iloc[::-1].set_axis(m.index)), m),
    "text in column": lambda s, m: (s.assign(Species_A=["<5"] + [1] * 29), m),
    r"text in column\(s\) Species_B": lambda s, m: (s.assign(Species_B=["0x1A"] + [1] * 29), m),
    "both files": lambda s, m: (s.assign(elevation=5), m.assign(elevation=5)),
    "repeated site id": lambda s, m: (s, pd.concat([m, m.iloc[:1]])),
    "group sizes": lambda s, m: (s, m.assign(group="forest")),
    "at least 5 sites": lambda s, m: (s.iloc[:4], m),
}


@pytest.mark.parametrize("message", BAD)
def test_bad_input_stops(tmp_path, message):
    write(tmp_path, *BAD[message](*fixture()))
    with pytest.raises(ValueError, match=message):
        mod.load_data(tmp_path / "sp.csv", tmp_path / "meta.csv")


def test_bad_input_gives_an_error_code_and_no_output(tmp_path):
    sp, meta = fixture()
    run(tmp_path, sp - 3, meta, ok=False)
    assert not (tmp_path / "out").exists()


def test_r_and_python_agree(tmp_path):
    rscript = shutil.which("Rscript")
    if not rscript or subprocess.run([rscript, "-e", "library(vegan); library(ggplot2)"], capture_output=True).returncode:
        pytest.skip("R with vegan and ggplot2 is not available")
    sp, meta = (x.iloc[[*range(6), *range(12, 30)]] for x in fixture())
    py = run(tmp_path, sp, meta.sample(frac=1, random_state=5), "py")
    done = subprocess.run([rscript, str(SCRIPTS / "community_analysis.R"), "sp.csv", "meta.csv", "r"], cwd=tmp_path, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    for name, tol in (("diversity_metrics", 1e-9), ("bray_curtis_matrix", 1e-9), ("permdisp_distances", 1e-3)):
        pd.testing.assert_frame_equal(py(name), pd.read_csv(tmp_path / f"r/{name}.csv"), atol=tol, check_dtype=False)
    for name, tol in (("permanova_results", 1e-9), ("permdisp_results", 1e-3)):
        a, b = py(name).iloc[0], pd.read_csv(tmp_path / f"r/{name}.csv").iloc[0]
        assert set(a.index) == set(b.index) and a["p_value"] == pytest.approx(b["p_value"], abs=0.05)
        for col in set(a.index) - {"p_value"}:
            assert a[col] == pytest.approx(b[col], rel=tol), col
