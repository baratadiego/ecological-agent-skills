# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
Tests for predictive-modeling-best-practices skill scripts.
Run: pytest tests/python/test_predictive_modeling.py -v
"""
import pytest
import sys
import numpy as np
import pandas as pd
from pathlib import Path

DATA   = Path(__file__).parents[1] / "data"
SCRIPT = Path(__file__).parents[2] / "skills" / "predictive-modeling-best-practices" / "scripts" / "spatial_cv.py"

sys.path.insert(0, str(SCRIPT.parent))
import importlib.util
spec = importlib.util.spec_from_file_location("spatial_cv", SCRIPT)
mod  = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class TestSpatialBlocks:
    def make_df(self, n=100, seed=42):
        rng = np.random.default_rng(seed)
        return pd.DataFrame({
            "decimalLongitude": rng.uniform(-60, -45, n),
            "decimalLatitude":  rng.uniform(-15, -5,  n),
            "pa": rng.integers(0, 2, n),
        })

    def folds(self, df, size_km=111, k=5, response="pa"):
        return mod.assign_spatial_blocks(df, "decimalLongitude", "decimalLatitude", size_km, k, response)

    def test_all_points_get_fold(self):
        assert self.folds(self.make_df())[1].isna().sum() == 0

    def test_fold_values_in_range(self):
        fold = self.folds(self.make_df())[1]
        assert fold.min() == 1 and fold.max() == 5

    def test_n_folds_correct(self):
        assert self.folds(self.make_df(500))[1].nunique() == 5

    def test_close_points_stay_together(self):
        """Two distant clusters, each smaller than a block: a block is never split between folds."""
        rng = np.random.default_rng(42)
        df = pd.DataFrame({"decimalLongitude": np.r_[rng.uniform(-60, -59, 50), rng.uniform(-44, -43, 50)],
                           "decimalLatitude": np.r_[rng.uniform(-15, -14, 50), rng.uniform(-6, -5, 50)]})
        block, fold = self.folds(df, 1000, 2, None)
        assert fold[:50].nunique() == 1 and fold[50:].nunique() == 1 and fold[0] != fold[50]
        assert (fold.groupby(block).nunique() == 1).all()


class TestCollinearityReport:
    def test_high_correlation_detected(self):
        rng = np.random.default_rng(42)
        x = rng.normal(0, 1, 100)
        df = pd.DataFrame({"var1": x, "var2": x + rng.normal(0, 0.05, 100),
                           "var3": rng.normal(0, 1, 100)})
        result = mod.collinearity_report(df, ["var1","var2","var3"], r_thresh=0.7)
        assert len(result) >= 1
        assert "var1" in result["var1"].values or "var1" in result["var2"].values

    def test_uncorrelated_not_flagged(self):
        rng = np.random.default_rng(42)
        df = pd.DataFrame({
            "a": rng.normal(0, 1, 200),
            "b": rng.normal(0, 1, 200),
            "c": rng.normal(0, 1, 200),
        })
        result = mod.collinearity_report(df, ["a","b","c"], r_thresh=0.7)
        assert len(result) == 0

    def test_report_has_correct_columns(self):
        rng = np.random.default_rng(42)
        x = rng.normal(0, 1, 100)
        df = pd.DataFrame({"a": x, "b": x + rng.normal(0, 0.01, 100)})
        result = mod.collinearity_report(df, ["a","b"], r_thresh=0.7)
        assert "var1" in result.columns
        assert "var2" in result.columns
        assert "spearman_r" in result.columns


class TestEndToEnd:
    def test_script_on_env_data(self, tmp_path):
        import subprocess, sys
        result = subprocess.run(
            [sys.executable, str(SCRIPT),
             str(DATA / "points_with_env.csv"),
             str(tmp_path), "5", "300"],
            capture_output=True, text=True
        )
        assert result.returncode == 0, f"Script failed:\n{result.stderr}"
        out_csv = tmp_path / "data_with_cv_folds.csv"
        assert out_csv.exists()
        df = pd.read_csv(out_csv)
        assert "cv_fold" in df.columns
        assert df["cv_fold"].nunique() == 5
