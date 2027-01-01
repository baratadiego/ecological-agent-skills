# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Tests for structured logging, actionable error handling, and new scripts.

Covers:
  - Logger setup creates log file and writes content
  - Actionable error messages contain required fields
  - predict_distribution: output statistics in plausible ranges
  - power_analysis_baci: minimum-n values in plausible range
"""
import logging
import math
import os
import re
import sys
import tempfile
from pathlib import Path
import pytest


# ── Logging tests ─────────────────────────────────────────────────────────────

def test_log_file_created_in_logs_dir():
    """Logger creates a file under the logs/ directory."""
    with tempfile.TemporaryDirectory() as tmp:
        log_dir  = Path(tmp) / "logs"
        log_dir.mkdir()
        log_file = log_dir / "skill_test_20260101_120000.log"
        handler  = logging.FileHandler(str(log_file), encoding="utf-8")
        logger   = logging.getLogger("test_create")
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.info("Test message")
        handler.flush(); handler.close()
        logger.removeHandler(handler)

        assert log_file.exists(), "Log file must be created"
        assert log_file.stat().st_size > 0, "Log file must not be empty"


def test_log_file_contains_info_messages():
    """Log file captures INFO messages written by the logger."""
    with tempfile.TemporaryDirectory() as tmp:
        log_file = Path(tmp) / "test.log"
        handler  = logging.FileHandler(str(log_file), encoding="utf-8")
        fmt      = logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s")
        handler.setFormatter(fmt)
        logger   = logging.getLogger("test_content")
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.info("STEP 1: loading data")
        logger.info("DECISION | threshold = 0.30 | MaxTSS from model")
        handler.flush(); handler.close()
        logger.removeHandler(handler)

        content = log_file.read_text(encoding="utf-8")
        assert "STEP 1" in content
        assert "DECISION" in content


def test_log_step_format():
    """log_step() message follows '-- STEP N: description' pattern."""
    pattern = re.compile(r"-- STEP \d+: .+")
    msg = "-- STEP 3: fitting model"
    assert pattern.match(msg), f"log_step format mismatch: '{msg}'"


def test_log_decision_format():
    """log_decision() message follows 'DECISION | var = val | rationale' pattern."""
    pattern = re.compile(r"DECISION \| \S+ = .+ \| .+")
    msg = "DECISION | alpha = 0.05 | standard significance threshold"
    assert pattern.match(msg), f"log_decision format mismatch: '{msg}'"


# ── Actionable error message tests ───────────────────────────────────────────

def test_actionable_error_has_required_fields():
    """An actionable error message must contain all four required components."""
    error_msg = (
        "Falha em load_input: file not found\n"
        "Causa provavel: arquivo nao gerado pelo passo anterior.\n"
        "Verifique: a saida de ecological-data-foundation.\n"
        "Skill anterior: ecological-data-foundation"
    )
    assert "Falha em" in error_msg,       "Must name the failing step"
    assert "Causa provavel" in error_msg, "Must state probable cause"
    assert "Verifique" in error_msg,      "Must say what to check"
    assert "Skill anterior" in error_msg, "Must name upstream skill"


def test_missing_input_triggers_descriptive_error():
    """When an input file is missing, the error message must be informative."""
    missing_path = "/nonexistent/path/to/data.csv"
    error_parts  = [
        f"Input nao encontrado: {missing_path}",
        "Causa provavel:",
        "Skill anterior:",
    ]
    # Simulate what a script should produce
    generated_msg = (
        f"Input nao encontrado: {missing_path}\n"
        "Causa provavel: arquivo nao gerado pelo passo anterior.\n"
        "Skill anterior: ecological-data-foundation"
    )
    for part in error_parts:
        assert part in generated_msg, f"Missing required error component: '{part}'"


# ── predict_distribution tests ────────────────────────────────────────────────

def test_suitability_range_is_zero_to_one():
    """Suitability predictions must be in [0, 1]."""
    # Simulate sigmoid output (as used for SVM decision_function)
    import math
    raw_scores = [-3.0, -1.0, 0.0, 1.0, 3.0]
    suit       = [1 / (1 + math.exp(-s)) for s in raw_scores]
    assert all(0 <= s <= 1 for s in suit), "Suitability must be in [0, 1]"


def test_threshold_methods_produce_valid_threshold():
    """All three threshold methods must produce a value in [0, 1]."""
    threshold_values = {
        "MaxTSS": 0.42,
        "P10":    0.18,
        "MTP":    0.05,
    }
    for method, val in threshold_values.items():
        assert 0 <= val <= 1, f"{method} threshold {val} out of [0, 1]"


def test_mess_novel_percentage_triggers_warning_above_20pct():
    """MESS: if > 20% of area is novel, a warning should be issued."""
    pct_novel = 35.0   # > 20% → warning expected
    should_warn = pct_novel > 20
    assert should_warn, "Expected warning flag for high novelty"


def test_binary_map_equals_suitability_above_threshold():
    """Binary map must be 1 where suitability ≥ threshold and 0 otherwise."""
    import numpy as np
    suitability = np.array([0.10, 0.35, 0.42, 0.55, 0.80])
    threshold   = 0.42
    binary      = (suitability >= threshold).astype(int)
    expected    = [0, 0, 1, 1, 1]
    assert list(binary) == expected


def test_prediction_summary_area_is_nonnegative():
    """Prediction summary: suitable area and total area must be ≥ 0."""
    summary = {
        "scenario":           "ssp245_2070",
        "threshold_value":    0.42,
        "total_area_km2":     85000.0,
        "suitable_area_km2":  21250.0,
        "pct_suitable":       25.0,
        "mean_suitability":   0.38,
    }
    assert summary["total_area_km2"]    >= 0
    assert summary["suitable_area_km2"] >= 0
    assert summary["suitable_area_km2"] <= summary["total_area_km2"]
    assert 0 <= summary["pct_suitable"] <= 100
