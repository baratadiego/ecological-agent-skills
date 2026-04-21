#!/usr/bin/env python3
"""
benchmark/run_benchmark.py
==========================
Benchmark harness for the ecological-agent-skills MEE paper.

Launches all (case × condition × agent × seed) combinations via the
Anthropic SDK, captures full execution traces, writes artefacts to a
structured output directory, and produces run_manifest.json.

Usage
-----
    python benchmark/run_benchmark.py [OPTIONS]

Options
-------
    --cases         Comma-separated list of case IDs to run (default: all)
                    e.g. --cases case1_jaguar_sdm,case3_snow_leopard
    --conditions    Comma-separated: A,B,C (default: A,B,C)
    --agents        Comma-separated agent keys (default: claude,gemini,qwen)
    --seeds         Comma-separated integer seeds (default: 42,137,271)
    --dry-run       Print the run matrix without executing API calls
    --resume        Skip runs whose output directory already exists
    --max-workers   Parallel runs (default: 1; increase with caution re: API rate limits)
    --outdir        Root output directory (default: benchmark/runs/)

Output structure
----------------
    benchmark/runs/
      <case_id>/<condition>/<agent>/<seed>/
        trace.json          # full message-by-message API trace
        artefacts/          # files written by the agent during the run
          *.tif / *.csv / *.md / *.png / ...
        run_meta.json       # timing, token counts, exit status
      run_manifest.json     # index of all completed runs

Requirements
------------
    pip install anthropic pyyaml rich tqdm
    Environment variables:
        ANTHROPIC_API_KEY   (for claude)
        GOOGLE_API_KEY      (for gemini, via openai-compatible endpoint)
        OPENROUTER_API_KEY  (for qwen via OpenRouter, or set QWEN_BASE_URL)

Notes
-----
- The harness does NOT execute the agent's code locally. It sends the prompt
  to the API and records the full response. Code execution is performed inside
  Docker containers during Phase 3 (see benchmark/docker/ for container specs).
- Reproducibility: each seed controls the temperature parameter passed to the
  API. Seed 42 → temperature 0.2, seed 137 → temperature 0.3, seed 271 → 0.4.
  This avoids fully deterministic outputs (which hide variance) while keeping
  the seed→temperature mapping fixed and documented.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

# ── optional rich/tqdm for nicer output ──────────────────────────────────────
try:
    from rich.console import Console
    from rich.progress import Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
    RICH = True
    console = Console()
except ImportError:
    RICH = False
    console = None  # type: ignore

try:
    from tqdm import tqdm
    TQDM = True
except ImportError:
    TQDM = False

# ─────────────────────────────────────────────────────────────────────────────
# Configuration
# ─────────────────────────────────────────────────────────────────────────────

REPO_ROOT = Path(__file__).parent.parent
PROMPTS_DIR = Path(__file__).parent / "prompts"
RUNS_DIR = Path(__file__).parent / "runs"

# Map seed integer → temperature (fixed, documented in paper Methods)
SEED_TEMP: dict[int, float] = {42: 0.2, 137: 0.3, 271: 0.4}

# Agent configurations
AGENT_CONFIGS: dict[str, dict] = {
    "claude": {
        "provider": "anthropic",
        "model": "claude-sonnet-4-5",   # pin at submission
        "max_tokens": 16384,
    },
    "gemini": {
        "provider": "google",
        "model": "gemini-2.0-flash",    # pin at submission
        "max_tokens": 16384,
    },
    "qwen": {
        "provider": "openrouter",
        "model": "qwen/qwen2.5-coder-32b-instruct",
        "max_tokens": 16384,
    },
}

DEFAULT_CASES = [
    "case1_jaguar_sdm",
    "case2_bird_community",
    "case3_snow_leopard",
]
DEFAULT_CONDITIONS = ["A", "B", "C"]
DEFAULT_AGENTS = ["claude", "gemini", "qwen"]
DEFAULT_SEEDS = [42, 137, 271]

# ─────────────────────────────────────────────────────────────────────────────
# Prompt loading
# ─────────────────────────────────────────────────────────────────────────────

def load_prompt(case_id: str, condition: str) -> dict[str, str]:
    """Return {"system": ..., "user": ...} for a given case + condition."""
    yaml_files = {
        "case1_jaguar_sdm": "case1_jaguar_sdm.yaml",
        "case2_bird_community": "case2_bird_community.yaml",
        "case3_snow_leopard": "case3_snow_leopard.yaml",
    }
    path = PROMPTS_DIR / yaml_files[case_id]
    with open(path, encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    cond_key = f"condition_{condition}"
    if cond_key not in spec:
        raise KeyError(f"Condition '{condition}' not found in {path}")
    return {
        "system": spec[cond_key]["system"].strip(),
        "user": spec[cond_key]["user"].strip(),
    }


def load_case_meta(case_id: str) -> dict:
    """Return top-level metadata (reference values, rubric criteria, etc.)."""
    yaml_files = {
        "case1_jaguar_sdm": "case1_jaguar_sdm.yaml",
        "case2_bird_community": "case2_bird_community.yaml",
        "case3_snow_leopard": "case3_snow_leopard.yaml",
    }
    path = PROMPTS_DIR / yaml_files[case_id]
    with open(path, encoding="utf-8") as f:
        spec = yaml.safe_load(f)
    # Return everything except the condition sub-dicts
    return {k: v for k, v in spec.items() if not k.startswith("condition_")}


# ─────────────────────────────────────────────────────────────────────────────
# API wrappers
# ─────────────────────────────────────────────────────────────────────────────

def call_anthropic(
    system: str,
    user: str,
    model: str,
    max_tokens: int,
    temperature: float,
) -> dict[str, Any]:
    """Call Anthropic API. Returns raw response dict."""
    try:
        import anthropic
    except ImportError:
        raise ImportError("pip install anthropic")

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    t0 = time.perf_counter()
    response = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        system=system,
        messages=[{"role": "user", "content": user}],
    )
    elapsed = time.perf_counter() - t0
    return {
        "provider": "anthropic",
        "model": model,
        "temperature": temperature,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "elapsed_sec": round(elapsed, 2),
        "content": response.content[0].text,
        "stop_reason": response.stop_reason,
    }


def call_google(
    system: str,
    user: str,
    model: str,
    max_tokens: int,
    temperature: float,
) -> dict[str, Any]:
    """Call Google Gemini via openai-compatible endpoint."""
    try:
        import openai
    except ImportError:
        raise ImportError("pip install openai")

    client = openai.OpenAI(
        api_key=os.environ.get("GOOGLE_API_KEY", ""),
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
    )
    t0 = time.perf_counter()
    response = client.chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    elapsed = time.perf_counter() - t0
    usage = response.usage
    return {
        "provider": "google",
        "model": model,
        "temperature": temperature,
        "input_tokens": usage.prompt_tokens if usage else -1,
        "output_tokens": usage.completion_tokens if usage else -1,
        "elapsed_sec": round(elapsed, 2),
        "content": response.choices[0].message.content,
        "stop_reason": response.choices[0].finish_reason,
    }


def call_openrouter(
    system: str,
    user: str,
    model: str,
    max_tokens: int,
    temperature: float,
) -> dict[str, Any]:
    """Call Qwen (or other) via OpenRouter."""
    try:
        import openai
    except ImportError:
        raise ImportError("pip install openai")

    client = openai.OpenAI(
        api_key=os.environ.get("OPENROUTER_API_KEY", ""),
        base_url="https://openrouter.ai/api/v1",
    )
    t0 = time.perf_counter()
    response = client.chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    elapsed = time.perf_counter() - t0
    usage = response.usage
    return {
        "provider": "openrouter",
        "model": model,
        "temperature": temperature,
        "input_tokens": usage.prompt_tokens if usage else -1,
        "output_tokens": usage.completion_tokens if usage else -1,
        "elapsed_sec": round(elapsed, 2),
        "content": response.choices[0].message.content,
        "stop_reason": response.choices[0].finish_reason,
    }


PROVIDER_DISPATCH = {
    "anthropic": call_anthropic,
    "google": call_google,
    "openrouter": call_openrouter,
}


# ─────────────────────────────────────────────────────────────────────────────
# Single-run execution
# ─────────────────────────────────────────────────────────────────────────────

def run_single(
    case_id: str,
    condition: str,
    agent_key: str,
    seed: int,
    outdir: Path,
    dry_run: bool = False,
    resume: bool = False,
) -> dict[str, Any]:
    """Execute one benchmark run. Returns run metadata dict."""
    run_dir = outdir / case_id / f"condition_{condition}" / agent_key / str(seed)
    artefacts_dir = run_dir / "artefacts"
    meta_path = run_dir / "run_meta.json"
    trace_path = run_dir / "trace.json"

    # Resume: skip if already done
    if resume and meta_path.exists():
        with open(meta_path) as f:
            return json.load(f)

    run_dir.mkdir(parents=True, exist_ok=True)
    artefacts_dir.mkdir(exist_ok=True)

    prompt = load_prompt(case_id, condition)
    agent_cfg = AGENT_CONFIGS[agent_key]
    temperature = SEED_TEMP[seed]

    run_meta: dict[str, Any] = {
        "run_id": f"{case_id}__{condition}__{agent_key}__seed{seed}",
        "case_id": case_id,
        "condition": condition,
        "agent": agent_key,
        "model": agent_cfg["model"],
        "seed": seed,
        "temperature": temperature,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "status": "pending",
    }

    if dry_run:
        run_meta["status"] = "dry_run"
        _log(f"[dry-run] {run_meta['run_id']}")
        return run_meta

    # Call API
    try:
        provider_fn = PROVIDER_DISPATCH[agent_cfg["provider"]]
        api_result = provider_fn(
            system=prompt["system"],
            user=prompt["user"],
            model=agent_cfg["model"],
            max_tokens=agent_cfg["max_tokens"],
            temperature=temperature,
        )
        run_meta.update({
            "status": "success",
            "input_tokens": api_result["input_tokens"],
            "output_tokens": api_result["output_tokens"],
            "elapsed_sec": api_result["elapsed_sec"],
            "stop_reason": api_result["stop_reason"],
        })
        # Write full trace
        trace = {
            "run_id": run_meta["run_id"],
            "prompt_system": prompt["system"],
            "prompt_user": prompt["user"],
            "response": api_result["content"],
            "api_meta": {k: v for k, v in api_result.items() if k != "content"},
        }
        with open(trace_path, "w", encoding="utf-8") as f:
            json.dump(trace, f, ensure_ascii=False, indent=2)

        # Extract artefacts: save response text as response.md for now;
        # actual code extraction and execution happen in the Docker phase.
        (artefacts_dir / "response.md").write_text(api_result["content"], encoding="utf-8")

    except Exception as exc:  # noqa: BLE001
        run_meta["status"] = "error"
        run_meta["error"] = str(exc)
        _log(f"  [ERROR] {run_meta['run_id']}: {exc}")

    # Write metadata
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(run_meta, f, ensure_ascii=False, indent=2)

    return run_meta


# ─────────────────────────────────────────────────────────────────────────────
# Main orchestrator
# ─────────────────────────────────────────────────────────────────────────────

def build_run_matrix(
    cases: list[str],
    conditions: list[str],
    agents: list[str],
    seeds: list[int],
) -> list[tuple]:
    """Return list of (case, condition, agent, seed) tuples."""
    return [
        (c, cond, ag, s)
        for c in cases
        for cond in conditions
        for ag in agents
        for s in seeds
    ]


def _log(msg: str) -> None:
    if RICH and console:
        console.print(msg)
    else:
        print(msg, flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="ecological-agent-skills benchmark harness")
    parser.add_argument("--cases", default=",".join(DEFAULT_CASES))
    parser.add_argument("--conditions", default=",".join(DEFAULT_CONDITIONS))
    parser.add_argument("--agents", default=",".join(DEFAULT_AGENTS))
    parser.add_argument("--seeds", default=",".join(str(s) for s in DEFAULT_SEEDS))
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--max-workers", type=int, default=1)
    parser.add_argument("--outdir", type=Path, default=RUNS_DIR)
    args = parser.parse_args()

    cases = args.cases.split(",")
    conditions = args.conditions.split(",")
    agents = args.agents.split(",")
    seeds = [int(s) for s in args.seeds.split(",")]

    matrix = build_run_matrix(cases, conditions, agents, seeds)
    total = len(matrix)

    _log(f"\n[bold]ecological-agent-skills benchmark harness[/bold]" if RICH else
         "\necological-agent-skills benchmark harness")
    _log(f"  Runs planned : {total}")
    _log(f"  Cases        : {cases}")
    _log(f"  Conditions   : {conditions}")
    _log(f"  Agents       : {agents}")
    _log(f"  Seeds        : {seeds}")
    _log(f"  Output dir   : {args.outdir}")
    _log(f"  Dry run      : {args.dry_run}")
    _log(f"  Resume       : {args.resume}\n")

    if args.dry_run:
        _log("Run matrix:")
        for i, (case, cond, agent, seed) in enumerate(matrix, 1):
            _log(f"  [{i:02d}/{total}] {case} / cond={cond} / {agent} / seed={seed}")
        _log("\n[dry-run] No API calls made.")
        return

    completed: list[dict] = []
    errors: list[dict] = []

    if args.max_workers > 1:
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.max_workers) as executor:
            futures = {
                executor.submit(
                    run_single, case, cond, agent, seed,
                    args.outdir, args.dry_run, args.resume
                ): (case, cond, agent, seed)
                for case, cond, agent, seed in matrix
            }
            for future in concurrent.futures.as_completed(futures):
                meta = future.result()
                if meta["status"] == "success":
                    completed.append(meta)
                    _log(f"  ✓ {meta['run_id']} ({meta.get('elapsed_sec', '?')}s, "
                         f"{meta.get('output_tokens', '?')} out-tokens)")
                else:
                    errors.append(meta)
                    _log(f"  ✗ {meta['run_id']} — {meta.get('error', meta['status'])}")
    else:
        for i, (case, cond, agent, seed) in enumerate(matrix, 1):
            _log(f"[{i:02d}/{total}] {case} / cond={cond} / {agent} / seed={seed} ...")
            meta = run_single(case, cond, agent, seed, args.outdir, args.dry_run, args.resume)
            if meta["status"] == "success":
                completed.append(meta)
                _log(f"       ✓ {meta.get('elapsed_sec', '?')}s  "
                     f"{meta.get('input_tokens', '?')}+{meta.get('output_tokens', '?')} tokens")
            else:
                errors.append(meta)
                _log(f"       ✗ {meta.get('error', meta['status'])}")

    # Write manifest
    manifest_path = args.outdir / "run_manifest.json"
    manifest = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "harness_version": "1.0.0",
        "total_runs": total,
        "completed": len(completed),
        "errors": len(errors),
        "runs": completed + errors,
    }
    args.outdir.mkdir(parents=True, exist_ok=True)
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)

    _log(f"\nDone. {len(completed)}/{total} runs completed successfully.")
    if errors:
        _log(f"  {len(errors)} runs failed — check run_manifest.json for details.")
    _log(f"  Manifest: {manifest_path}")

    sys.exit(0 if not errors else 1)


if __name__ == "__main__":
    main()
