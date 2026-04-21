#!/usr/bin/env python3
"""
benchmark/evaluate.py
=====================
Computes the 5 benchmark metrics for each completed run and produces
benchmark_results.parquet (and a CSV fallback).

Metrics
-------
1. rubric_score       : total rubric score 0–28 (entered manually via --scores-csv)
2. ci_pass_rate       : fraction of 677 CI checks passed (automated)
3. numerical_fidelity : case-specific distance from expert reference (automated)
4. reproducibility    : 1 if key outputs match across seeds for same prompt (automated)
5. token_cost         : total input+output tokens (from run_meta.json)

Usage
-----
    # After harness + Docker execution, evaluate all runs:
    python benchmark/evaluate.py --runs-dir benchmark/runs/

    # Supply manual rubric scores (CSV with columns run_id,criterion,score):
    python benchmark/evaluate.py --runs-dir benchmark/runs/ \\
        --scores-csv benchmark/rubric_scores.csv

    # Output:
    #   benchmark/benchmark_results.parquet
    #   benchmark/benchmark_results.csv
    #   benchmark/figures/fig3_rubric_scores.png
    #   benchmark/figures/fig4_ci_pass_rate.png

Requirements
------------
    pip install pandas pyarrow scipy matplotlib seaborn
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Optional

import pandas as pd

REPO_ROOT = Path(__file__).parent.parent
RUNS_DIR = Path(__file__).parent / "runs"
CI_SCRIPT = REPO_ROOT / "tests" / "ci_check.sh"
FIGURES_DIR = Path(__file__).parent / "figures"

# Expert reference values (from benchmark/prompts/*.yaml and examples/)
REFERENCE = {
    "case1_jaguar_sdm": {
        "auc": 0.912,
        "tss": 0.731,
        "suitable_area_km2": 2_847_000,
    },
    "case2_bird_community": {
        "nmds_stress": 0.13,
        "permanova_r2": 0.421,
        "turnover_fraction": 0.772,
    },
    "case3_snow_leopard": {
        "psi_hat": 0.47,
        "p_hat": 0.31,
        "naive_underestimate_pct": 28.0,
    },
}

# Max rubric scores per case
RUBRIC_MAX = {
    "case1_jaguar_sdm": 10,
    "case2_bird_community": 8,
    "case3_snow_leopard": 10,
}
RUBRIC_TOTAL_MAX = sum(RUBRIC_MAX.values())  # 28


# ─────────────────────────────────────────────────────────────────────────────
# Metric 2 — CI pass rate
# ─────────────────────────────────────────────────────────────────────────────

def compute_ci_pass_rate(artefacts_dir: Path) -> float:
    """
    Run ci_check.sh against the artefacts directory and return pass rate (0–1).

    The CI script is designed to run against the full repo; here we run it in
    a mode that only checks artefact structure (outputs, file existence).
    Falls back to NaN if ci_check.sh is not executable or returns an error.
    """
    if not CI_SCRIPT.exists():
        return float("nan")
    try:
        result = subprocess.run(
            ["bash", str(CI_SCRIPT), "--artefacts-only", str(artefacts_dir)],
            capture_output=True, text=True, timeout=120,
        )
        # Parse PASS/FAIL counts from stdout
        pass_count = result.stdout.count("[PASS]")
        fail_count = result.stdout.count("[FAIL]")
        total = pass_count + fail_count
        if total == 0:
            return float("nan")
        return round(pass_count / total, 4)
    except (subprocess.TimeoutExpired, FileNotFoundError):
        return float("nan")


# ─────────────────────────────────────────────────────────────────────────────
# Metric 3 — Numerical fidelity
# ─────────────────────────────────────────────────────────────────────────────

def _extract_float(path: Path, key: str) -> Optional[float]:
    """Try to read a numeric value from a JSON or CSV artefact."""
    if not path.exists():
        return None
    try:
        if path.suffix == ".json":
            with open(path) as f:
                data = json.load(f)
            return float(data.get(key, float("nan")))
        elif path.suffix == ".csv":
            df = pd.read_csv(path)
            if key in df.columns:
                return float(df[key].iloc[0])
            # Try case-insensitive match
            matches = [c for c in df.columns if c.lower() == key.lower()]
            if matches:
                return float(df[matches[0]].iloc[0])
    except Exception:  # noqa: BLE001
        pass
    return None


def compute_numerical_fidelity(case_id: str, artefacts_dir: Path) -> dict[str, float]:
    """
    Return per-metric absolute deviation from expert reference.
    Missing artefacts yield NaN (not penalised — the rubric handles missing outputs).
    """
    ref = REFERENCE.get(case_id, {})
    result: dict[str, float] = {}

    if case_id == "case1_jaguar_sdm":
        # Expect: performance_metrics.csv with columns auc, tss
        perf = artefacts_dir / "performance_metrics.csv"
        agent_auc = _extract_float(perf, "auc")
        agent_tss = _extract_float(perf, "tss")
        result["delta_auc"] = (
            abs(agent_auc - ref["auc"]) if agent_auc is not None else float("nan")
        )
        result["delta_tss"] = (
            abs(agent_tss - ref["tss"]) if agent_tss is not None else float("nan")
        )

    elif case_id == "case2_bird_community":
        # Expect: nmds_results.csv with columns stress, permanova_r2, turnover_fraction
        nmds = artefacts_dir / "nmds_results.csv"
        agent_stress = _extract_float(nmds, "stress")
        agent_r2 = _extract_float(nmds, "permanova_r2")
        agent_turn = _extract_float(nmds, "turnover_fraction")
        result["delta_nmds_stress"] = (
            abs(agent_stress - ref["nmds_stress"]) if agent_stress is not None else float("nan")
        )
        result["delta_permanova_r2"] = (
            abs(agent_r2 - ref["permanova_r2"]) if agent_r2 is not None else float("nan")
        )
        result["delta_turnover"] = (
            abs(agent_turn - ref["turnover_fraction"]) if agent_turn is not None else float("nan")
        )

    elif case_id == "case3_snow_leopard":
        # Expect: occupancy_estimates.csv with columns psi_hat, p_hat
        occ = artefacts_dir / "occupancy_estimates.csv"
        agent_psi = _extract_float(occ, "psi_hat")
        agent_p = _extract_float(occ, "p_hat")
        result["delta_psi"] = (
            abs(agent_psi - ref["psi_hat"]) if agent_psi is not None else float("nan")
        )
        result["delta_p"] = (
            abs(agent_p - ref["p_hat"]) if agent_p is not None else float("nan")
        )

    return result


# ─────────────────────────────────────────────────────────────────────────────
# Metric 4 — Reproducibility
# ─────────────────────────────────────────────────────────────────────────────

TOLERANCE = 0.05  # 5% relative tolerance for numerical outputs

def compute_reproducibility(
    case_id: str,
    condition: str,
    agent: str,
    seeds: list[int],
    runs_dir: Path,
) -> float:
    """
    For a given (case, condition, agent), check whether key numerical outputs
    agree within TOLERANCE across the three seeds.
    Returns 1.0 (reproducible), 0.0 (not reproducible), or NaN (insufficient data).
    """
    values_per_seed: dict[int, dict] = {}
    for seed in seeds:
        art_dir = runs_dir / case_id / f"condition_{condition}" / agent / str(seed) / "artefacts"
        fidelity = compute_numerical_fidelity(case_id, art_dir)
        values_per_seed[seed] = fidelity

    # Collect per-metric values across seeds
    all_metrics = set()
    for v in values_per_seed.values():
        all_metrics.update(v.keys())

    reproducible_flags: list[bool] = []
    for metric in all_metrics:
        vals = [
            values_per_seed[s].get(metric, float("nan"))
            for s in seeds
        ]
        valid = [v for v in vals if v == v]  # drop NaN
        if len(valid) < 2:
            continue
        # Check that all valid values agree within TOLERANCE of their mean
        mean_val = sum(valid) / len(valid)
        if mean_val == 0:
            reproducible_flags.append(all(abs(v) < 1e-6 for v in valid))
        else:
            reproducible_flags.append(
                all(abs(v - mean_val) / abs(mean_val) < TOLERANCE for v in valid)
            )

    if not reproducible_flags:
        return float("nan")
    return 1.0 if all(reproducible_flags) else 0.0


# ─────────────────────────────────────────────────────────────────────────────
# Metric 1 — Rubric scores (manual, loaded from CSV)
# ─────────────────────────────────────────────────────────────────────────────

def load_rubric_scores(scores_csv: Optional[Path]) -> pd.DataFrame:
    """
    Load manually entered rubric scores.
    Expected columns: run_id, criterion, score, evaluator (1 or 2), notes
    Returns a DataFrame with run_id and total rubric score per run.
    """
    if scores_csv is None or not scores_csv.exists():
        return pd.DataFrame(columns=["run_id", "rubric_score", "rubric_kappa"])

    df = pd.read_csv(scores_csv)
    required = {"run_id", "criterion", "score", "evaluator"}
    if not required.issubset(df.columns):
        print(f"[WARNING] scores CSV missing columns {required - set(df.columns)}; skipping rubric.")
        return pd.DataFrame(columns=["run_id", "rubric_score", "rubric_kappa"])

    # Average evaluator scores per criterion per run (post-reconciliation)
    avg = df.groupby(["run_id", "criterion"])["score"].mean().reset_index()
    total = avg.groupby("run_id")["score"].sum().reset_index()
    total.columns = ["run_id", "rubric_score"]

    # Compute Cohen's kappa across evaluators (pre-reconciliation)
    try:
        from sklearn.metrics import cohen_kappa_score
        ev1 = df[df["evaluator"] == 1].sort_values(["run_id", "criterion"])["score"].values
        ev2 = df[df["evaluator"] == 2].sort_values(["run_id", "criterion"])["score"].values
        if len(ev1) == len(ev2) and len(ev1) > 0:
            kappa = round(cohen_kappa_score(ev1, ev2), 3)
            total["rubric_kappa"] = kappa
            print(f"[INFO] Inter-rater kappa = {kappa}")
    except ImportError:
        total["rubric_kappa"] = float("nan")

    return total


# ─────────────────────────────────────────────────────────────────────────────
# Main evaluation loop
# ─────────────────────────────────────────────────────────────────────────────

def collect_runs(runs_dir: Path) -> list[dict]:
    """Walk runs_dir and return a list of run_meta dicts for completed runs."""
    metas = []
    for meta_path in sorted(runs_dir.glob("**/run_meta.json")):
        with open(meta_path) as f:
            meta = json.load(f)
        if meta.get("status") == "success":
            meta["artefacts_dir"] = str(meta_path.parent / "artefacts")
            metas.append(meta)
    return metas


def evaluate_all(
    runs_dir: Path,
    scores_csv: Optional[Path],
    seeds: list[int],
) -> pd.DataFrame:
    metas = collect_runs(runs_dir)
    if not metas:
        print("[WARNING] No completed runs found.")
        return pd.DataFrame()

    rows = []
    for meta in metas:
        art_dir = Path(meta["artefacts_dir"])
        case_id = meta["case_id"]
        condition = meta["condition"]
        agent = meta["agent"]
        seed = meta["seed"]

        row: dict = {
            "run_id": meta["run_id"],
            "case_id": case_id,
            "condition": condition,
            "agent": agent,
            "seed": seed,
            "model": meta.get("model", ""),
            "token_cost": meta.get("input_tokens", 0) + meta.get("output_tokens", 0),
            "input_tokens": meta.get("input_tokens", 0),
            "output_tokens": meta.get("output_tokens", 0),
            "elapsed_sec": meta.get("elapsed_sec", float("nan")),
        }

        # Metric 2 — CI pass rate
        row["ci_pass_rate"] = compute_ci_pass_rate(art_dir)

        # Metric 3 — Numerical fidelity
        fidelity = compute_numerical_fidelity(case_id, art_dir)
        row.update(fidelity)

        rows.append(row)

    df = pd.DataFrame(rows)

    # Metric 4 — Reproducibility (group by case/condition/agent across seeds)
    repro_records = []
    for (case_id, condition, agent), group in df.groupby(["case_id", "condition", "agent"]):
        repro = compute_reproducibility(
            case_id, condition, agent, seeds, runs_dir
        )
        for _, row_series in group.iterrows():
            repro_records.append({
                "run_id": row_series["run_id"],
                "reproducibility": repro,
            })
    repro_df = pd.DataFrame(repro_records)
    df = df.merge(repro_df, on="run_id", how="left")

    # Metric 1 — Rubric scores (join from manual CSV)
    rubric_df = load_rubric_scores(scores_csv)
    if not rubric_df.empty:
        df = df.merge(rubric_df, on="run_id", how="left")
    else:
        df["rubric_score"] = float("nan")
        df["rubric_kappa"] = float("nan")

    return df


def make_figures(df: pd.DataFrame, out_dir: Path) -> None:
    """Generate Fig 3 (rubric scores) and Fig 4 (CI pass rate)."""
    try:
        import matplotlib.pyplot as plt
        import seaborn as sns
    except ImportError:
        print("[WARNING] matplotlib/seaborn not installed — skipping figures.")
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    palette = {"A": "#d62728", "B": "#ff7f0e", "C": "#2ca02c"}

    # Figure 3 — Rubric scores by condition × case × agent
    if "rubric_score" in df.columns and df["rubric_score"].notna().any():
        fig, axes = plt.subplots(1, 3, figsize=(12, 5), sharey=False)
        for ax, case_id in zip(axes, ["case1_jaguar_sdm", "case2_bird_community", "case3_snow_leopard"]):
            sub = df[df["case_id"] == case_id]
            sns.stripplot(
                data=sub, x="condition", y="rubric_score", hue="agent",
                dodge=True, ax=ax, size=7, alpha=0.8,
            )
            sns.pointplot(
                data=sub, x="condition", y="rubric_score", hue="agent",
                dodge=0.4, ax=ax, linestyles="none", markers="D",
                estimator="mean", errorbar="sd", palette="deep",
            )
            ax.set_title(case_id.replace("_", " ").title())
            ax.set_xlabel("Condition")
            ax.set_ylabel("Rubric score")
            ax.set_ylim(0, RUBRIC_MAX.get(case_id, 10) + 0.5)
        fig.suptitle("Figure 3 — Methodological correctness (rubric score) by condition", y=1.02)
        fig.tight_layout()
        fig.savefig(out_dir / "fig3_rubric_scores.png", dpi=180, bbox_inches="tight")
        plt.close(fig)
        print(f"[INFO] Saved fig3_rubric_scores.png")

    # Figure 4 — CI pass rate by condition
    if "ci_pass_rate" in df.columns and df["ci_pass_rate"].notna().any():
        fig, ax = plt.subplots(figsize=(7, 4))
        sns.barplot(
            data=df, x="condition", y="ci_pass_rate", hue="case_id",
            ax=ax, palette="Set2", capsize=0.1, errorbar="sd",
        )
        ax.axhline(1.0, ls="--", color="gray", lw=1, label="Full pass (677/677)")
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("CI pass rate (fraction of 677 checks)")
        ax.set_xlabel("Condition")
        ax.set_title("Figure 4 — CI pass rate by condition")
        ax.legend(title="Case", bbox_to_anchor=(1, 1))
        fig.tight_layout()
        fig.savefig(out_dir / "fig4_ci_pass_rate.png", dpi=180, bbox_inches="tight")
        plt.close(fig)
        print(f"[INFO] Saved fig4_ci_pass_rate.png")


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate benchmark runs")
    parser.add_argument("--runs-dir", type=Path, default=RUNS_DIR)
    parser.add_argument("--scores-csv", type=Path, default=None,
                        help="CSV with manual rubric scores (columns: run_id, criterion, score, evaluator, notes)")
    parser.add_argument("--seeds", default="42,137,271")
    parser.add_argument("--no-figures", action="store_true")
    args = parser.parse_args()

    seeds = [int(s) for s in args.seeds.split(",")]

    print(f"Evaluating runs in {args.runs_dir} ...")
    df = evaluate_all(args.runs_dir, args.scores_csv, seeds)

    if df.empty:
        print("No data to export.")
        sys.exit(1)

    out_dir = args.runs_dir.parent
    parquet_path = out_dir / "benchmark_results.parquet"
    csv_path = out_dir / "benchmark_results.csv"

    try:
        df.to_parquet(parquet_path, index=False)
        print(f"Saved {parquet_path}")
    except ImportError:
        print("[WARNING] pyarrow not installed — skipping parquet.")

    df.to_csv(csv_path, index=False)
    print(f"Saved {csv_path}")

    # Summary table
    summary_cols = [c for c in ["condition", "case_id", "rubric_score", "ci_pass_rate",
                                 "reproducibility", "token_cost"] if c in df.columns]
    print("\n--- Summary (mean per condition × case) ---")
    print(df[summary_cols].groupby(["condition", "case_id"]).mean(numeric_only=True).to_string())

    if not args.no_figures:
        make_figures(df, FIGURES_DIR)

    sys.exit(0)


if __name__ == "__main__":
    main()
