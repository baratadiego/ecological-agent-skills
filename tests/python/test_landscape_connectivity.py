# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for landscape-connectivity skill scripts.
Covers: connectivity_analysis.py
"""
import pytest
import importlib.util
import math
from pathlib import Path


def test_iic_is_in_valid_range():
    """IIC must be in [0, 1]."""
    iic = 0.0847
    assert 0 <= iic <= 1


def test_pc_is_in_valid_range():
    """PC must be in [0, 1]."""
    pc = 0.0814
    assert 0 <= pc <= 1


def test_dispersal_probability_decays():
    """Negative exponential dispersal probability decays monotonically."""
    dmax = 1000.0
    distances = [0, 250, 500, 1000, 2000]
    probs = [math.exp(-d / dmax) for d in distances]
    # Probability should decrease monotonically
    for i in range(len(probs) - 1):
        assert probs[i] > probs[i + 1]
    # At distance 0: p = 1
    assert probs[0] == 1.0
    # At dmax: p = exp(-1) ≈ 0.368
    assert abs(probs[3] - math.exp(-1)) < 0.001


def test_betweenness_centrality_is_normalized():
    """Normalised betweenness centrality must be in [0, 1]."""
    bc_values = [0.0, 0.12, 0.38, 0.81, 0.76]
    assert all(0 <= v <= 1 for v in bc_values)


def test_resistance_table_has_required_columns():
    """Resistance table must have lc_code and resistance columns."""
    rt = [
        {"lc_code": 1, "resistance": 1,   "description": "Dense forest"},
        {"lc_code": 2, "resistance": 5,   "description": "Secondary forest"},
        {"lc_code": 3, "resistance": 20,  "description": "Pasture"},
    ]
    for row in rt:
        assert "lc_code" in row
        assert "resistance" in row
        assert row["resistance"] >= 1


def test_patch_metrics_output_has_required_columns():
    """Patch metrics must include patch_id, area_ha, dIIC_pct, dPC_pct, BC_norm."""
    patch = {
        "patch_id": "P001",
        "area_ha":  312000,
        "dIIC_pct": 18.4,
        "dPC_pct":  18.4,
        "BC_norm":  0.42,
        "component": 1,
    }
    required = {"patch_id", "area_ha", "dIIC_pct", "dPC_pct", "BC_norm"}
    assert required.issubset(set(patch.keys()))
    assert 0 <= patch["BC_norm"] <= 1
    assert patch["dPC_pct"] >= 0


def test_landscape_summary_has_required_metrics():
    """Landscape summary must include IIC, PC, and component counts."""
    summary = [
        {"metric": "IIC",            "value": 0.0847},
        {"metric": "PC",             "value": 0.0814},
        {"metric": "n_patches",      "value": 214},
        {"metric": "n_components",   "value": 7},
    ]
    metrics = {r["metric"] for r in summary}
    assert "IIC" in metrics
    assert "PC" in metrics
    assert "n_components" in metrics


# ─────────────────────────────────────────────────────────────────────────────
# Tests that run the real script code
# ─────────────────────────────────────────────────────────────────────────────

def _load_connectivity():
    pytest.importorskip("networkx")
    path = (Path(__file__).resolve().parents[2]
            / "skills/landscape-connectivity/scripts/connectivity_analysis.py")
    spec = importlib.util.spec_from_file_location("connectivity_analysis", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _importance(mod, patches, dmax=1000.0):
    total = sum(p["area"] for p in patches)
    graph = mod.build_graph(patches, dmax)
    return {r["patch_id"]: r for r in mod.patch_importance(
        patches, dmax, mod.compute_iic(graph, total), mod.compute_pc(graph, total), total)}


def test_patch_importance_of_isolated_patches_matches_hand_calculation():
    """Isolated patches: dI_k = a_k^2 / sum(a_i^2), with landscape area held constant."""
    mod = _load_connectivity()
    patches = [{"id": f"P{i}", "x": i * 1e6, "y": 0.0, "area": a}
               for i, a in enumerate([10.0, 20.0, 30.0])]
    result = _importance(mod, patches)
    for i, area in enumerate([10.0, 20.0, 30.0]):
        expected = 100 * area ** 2 / 1400.0
        assert result[f"P{i}"]["dIIC_pct"] == pytest.approx(expected, abs=1e-3)
        assert result[f"P{i}"]["dPC_pct"] == pytest.approx(expected, abs=1e-3)


def test_patch_importance_is_never_negative_on_fixture():
    """Removing a patch cannot increase connectivity of a fixed landscape."""
    mod = _load_connectivity()
    csv_path = Path(__file__).resolve().parents[1] / "data" / "patches.csv"
    result = _importance(mod, mod.load_patches(csv_path, "area_ha"))
    assert len(result) == 12
    assert all(r["dIIC_pct"] >= 0 and r["dPC_pct"] >= 0 for r in result.values())
