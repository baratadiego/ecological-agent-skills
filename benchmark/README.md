# Benchmark — ecological-agent-skills MEE paper

This directory contains the full benchmark harness used to evaluate
*ecological-agent-skills* against baseline LLM agents.

## Overview

The benchmark runs **81 combinations**: 3 cases × 3 conditions × 3 agents × 3 seeds.

| Dimension | Values |
|-----------|--------|
| Cases | `case1_jaguar_sdm`, `case2_bird_community`, `case3_snow_leopard` |
| Conditions | A (vanilla), B (prompted), C (with skills) |
| Agents | `claude` (claude-sonnet), `gemini` (gemini-2.0-flash), `qwen` (Qwen2.5-Coder-32B) |
| Seeds | 42, 137, 271 → temperatures 0.2, 0.3, 0.4 |

## Prerequisites

```bash
pip install anthropic openai pyyaml rich tqdm pandas pyarrow matplotlib seaborn scipy
```

Environment variables required:

```bash
export ANTHROPIC_API_KEY="sk-ant-..."
export GOOGLE_API_KEY="AIza..."
export OPENROUTER_API_KEY="sk-or-..."
```

## Directory Structure

```
benchmark/
├── run_benchmark.py          # harness: launches API calls, writes traces
├── evaluate.py               # metrics: CI pass rate, fidelity, reproducibility
├── prompts/
│   ├── case1_jaguar_sdm.yaml
│   ├── case2_bird_community.yaml
│   └── case3_snow_leopard.yaml
├── reference_outputs/        # expert-coded gold standards (one subdir per case)
│   ├── case1_jaguar/
│   ├── case2_birds/
│   └── case3_snow_leopard/
├── runs/                     # created at runtime
│   └── <case>/<condition>/<agent>/<seed>/
│       ├── trace.json
│       ├── run_meta.json
│       └── artefacts/
├── rubric_scores.csv         # filled by evaluators (columns: run_id,criterion,score,evaluator,notes)
├── benchmark_results.parquet # output of evaluate.py
├── benchmark_results.csv     # CSV fallback
└── figures/
    ├── fig3_rubric_scores.png
    └── fig4_ci_pass_rate.png
```

## Step-by-step Reproduction

### Step 1 — Dry run (verify matrix, no API calls)

```bash
python benchmark/run_benchmark.py --dry-run
```

### Step 2 — Run all 81 API calls

```bash
python benchmark/run_benchmark.py
```

To run only specific cases/conditions:

```bash
python benchmark/run_benchmark.py --cases case3_snow_leopard --conditions A,C --agents claude
```

To resume after interruption (skips completed runs):

```bash
python benchmark/run_benchmark.py --resume
```

### Step 3 — Execute agent code in Docker (Phase 3b)

Each run's `artefacts/response.md` contains the agent's code.
The Docker containers (in `benchmark/docker/`) provide isolated, pinned
environments for executing the code and generating the actual output artefacts.

```bash
# (Docker execution scripts — to be added in Phase 3b)
bash benchmark/docker/execute_run.sh benchmark/runs/case1_jaguar_sdm/condition_A/claude/42/
```

### Step 4 — Compute automated metrics

```bash
python benchmark/evaluate.py --runs-dir benchmark/runs/
```

### Step 5 — Enter rubric scores (manual, two evaluators)

Fill in `benchmark/rubric_scores.csv` following `../07_appendix_S3_rubric_EN.md`.
Required columns: `run_id, criterion, score, evaluator, notes`

Then re-run evaluate.py with the scores:

```bash
python benchmark/evaluate.py \
    --runs-dir benchmark/runs/ \
    --scores-csv benchmark/rubric_scores.csv
```

### Step 6 — Verify results

Key outputs to check:

- `benchmark_results.parquet` — full results dataframe
- `figures/fig3_rubric_scores.png` — Figure 3 of the paper
- `figures/fig4_ci_pass_rate.png` — Figure 4 of the paper

## Metrics

| # | Metric | How computed | Unit |
|---|--------|-------------|------|
| 1 | Methodological correctness | Manual rubric (Appendix S3); 2 blind evaluators | 0–28 |
| 2 | CI pass rate | `ci_check.sh --artefacts-only` | fraction 0–1 |
| 3 | Numerical fidelity | \|agent_value − reference_value\| | case-specific |
| 4 | Reproducibility | Key outputs agree within 5% across 3 seeds | binary 0/1 |
| 5 | Token cost | input_tokens + output_tokens from API response | integer |

## Pre-registration

The case-study set, outcome metrics, and benchmark protocol were pre-registered
on OSF **before** Phase 3 execution. The OSF link will be added here at submission.

## Reference values

| Case | Metric | Expert reference |
|------|--------|-----------------|
| Jaguar SDM | Ensemble AUC (spatial CV) | 0.912 |
| Jaguar SDM | Ensemble TSS (spatial CV) | 0.731 |
| Jaguar SDM | Suitable area (MaxTSS) | 2,847,000 km² |
| Bird community | NMDS stress (2D) | 0.13 |
| Bird community | PERMANOVA R² | 0.421 |
| Bird community | Turnover fraction | 0.772 |
| Snow leopard | ψ̂ (model-averaged) | 0.47 |
| Snow leopard | p̂ (per-occasion) | 0.31 |
| Snow leopard | Naive underestimate | 28% |

Reference pipelines: `examples/sdm/jaguar_amazon_example.md`,
`examples/community/bird_landuse_example.md`,
`examples/occupancy/snow_leopard_himalayas_example.md`

## Estimated API Cost

| Agent | Input tokens/run | Output tokens/run | Runs | Est. cost |
|-------|-----------------|------------------|------|-----------|
| Claude sonnet | ~3,000 | ~4,000 | 27 | ~$10–15 |
| Gemini 2.0-flash | ~3,000 | ~4,000 | 27 | ~$2–5 |
| Qwen-Coder (OpenRouter) | ~3,000 | ~4,000 | 27 | ~$3–6 |
| **Total** | | | **81** | **~$15–26** |

Costs will increase substantially if agents use extended tool-use / agentic loops.
Cache artifact outputs to avoid re-running if possible.
