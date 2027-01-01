# ecological-agent-skills

[![CI](https://github.com/baratadiego/ecological-agent-skills/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/baratadiego/ecological-agent-skills/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-3.2.1-informational)](CHANGELOG.md)
[![Skills](https://img.shields.io/badge/skills-9-blue)](CATALOG.md)
[![Workflows](https://img.shields.io/badge/workflows-11-blue)](#workflows-11)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

Teach your AI agent to do rigorous ecology.

**ecological-agent-skills** is a structured instruction library that turns any AI coding agent into a quantitative ecology assistant — capable of cleaning occurrence data, fitting species distribution models, estimating occupancy, assessing impacts and landscape connectivity, and running population viability analyses, all with built-in decision logic, reproducibility guidance, and R/Python scripts.

**Maturity.** All nine skills are tested against data with a known answer: data cleaning and packaging, statistics and trends, predictor selection and spatial folds, model validation, species distribution modeling, occupancy and camera traps, community ecology, impact and connectivity, and population viability. Topics the repository does not cover are listed in [CATALOG.md](CATALOG.md#not-covered), with the usual tool for each.

**Does it make an agent more correct?** Not shown. In [five simulated analyses](benchmark/simulated/README.md), Claude Opus got everything right with and without the skills, and used more with them. What the skills offer is analyses that run again, tested scripts and documented decisions.

Works with Claude Code, Gemini CLI, Cursor, GitHub Copilot, and any agent that reads Markdown.

**9 modular skills** | **11 multi-step workflows** | **51 R/Python scripts** | **2 examples with real data** | **14 illustrative examples (unverified numbers)**

---

## Table of Contents

- [New Here? Start Here!](#new-here-start-here)
- [Installation](#installation)
- [Core Concepts](#core-concepts)
- [Skills (9)](#skills-9)
- [Workflows (11)](#workflows-11)
- [How to Use Skills](#how-to-use-skills)
- [For AI Agents](#for-ai-agents)
- [Examples (14)](#examples-14)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

---

## New Here? Start Here!

**What is this?** A collection of structured Markdown instructions (skills) that teach AI agents how to perform quantitative ecology analyses — from cleaning GBIF data to running species distribution models, occupancy analysis, impact assessment, and PVA.

**Who is it for?** Ecologists, conservation biologists, and environmental scientists who use AI coding agents to assist with data analysis in R or Python.

**1-minute quick start:**

```bash
# 1. Clone the repository
git clone https://github.com/baratadiego/ecological-agent-skills.git

# 2. Tell your agent about it (example for Claude Code)
cd ecological-agent-skills
# The agent reads AGENT_CONTEXT.md and skills/SKILL_INDEX.json automatically

# 3. Ask your agent to run an analysis
```

```
Use the species-distribution-modeling skill to build a MaxEnt model
for Panthera onca in the Amazon biome using WorldClim v2.1 predictors.
```

**That's it.** The agent reads the skill instructions, follows the decision points, runs the R/Python scripts, and records its decisions. Review the outputs before you use them.

**Pick a starting workflow:**

| Your goal | Workflow to run |
|-----------|----------------|
| Model where a species occurs | `run-sdm-study` |
| Estimate occupancy from camera traps | `run-camera-trap-occupancy` |
| Assess impact of a disturbance | `assess-ecological-impact` |
| Compare community composition | `analyze-community-structure` |
| Rank habitat patches by connectivity | `assess-landscape-connectivity` |
| Test whether a series rises or falls | `analyze-environmental-change` |

---

## Installation

### Option A: npx (recommended)

```bash
npx ecological-agent-skills --claude
```

One command. Clones the repository, copies skills to the right location for your agent, and prints next steps.

### Option B: Git clone

```bash
git clone https://github.com/baratadiego/ecological-agent-skills.git
```

### Option C: Download ZIP

Download from [Releases](https://github.com/baratadiego/ecological-agent-skills/releases) and extract to your preferred location.

---

### Choose Your Tool

| Tool | Install command |
|------|----------------|
| **Claude Code** | `npx ecological-agent-skills --claude` |
| **Gemini CLI / Antigravity** | `npx ecological-agent-skills --gemini` |
| **Cursor** | `npx ecological-agent-skills --cursor` |
| **GitHub Copilot** | `npx ecological-agent-skills --copilot` |
| **Codex CLI** | `npx ecological-agent-skills --codex` |
| **Custom path** | `npx ecological-agent-skills --path ./my-skills` |

**What each flag does:**

| Flag | Install path | Notes |
|------|-------------|-------|
| `--claude` | `.claude/skills/<skill>/`, one folder per skill, and `.claude/ecological-agent-skills/` for the workflows and shared files | Project-local. Claude Code finds the skills by itself. A skill of yours with the same name is not overwritten |
| `--gemini` | `~/.gemini/ecological-agent-skills/skills/` | Global. Auto-discovered by Gemini CLI |
| `--cursor` | `.cursor/skills/ecological-agent-skills/` | Project-local. Add reference to `.cursor/rules/` |
| `--copilot` | `.github/skills/ecological-agent-skills/` | Project-local. Reference in `copilot-instructions.md` |
| `--codex` | `.codex/skills/ecological-agent-skills/` | Project-local |
| `--path <dir>` | Custom directory | For any agent or manual setup |

### Manual setup per agent

If you prefer to clone manually, here's how to wire it up for each tool:

| Agent Framework | Setup after cloning |
|----------------|---------------------|
| **Claude Code** | Add to `CLAUDE.md`: `Read AGENT_CONTEXT.md from ecological-agent-skills/ before any ecology task` |
| **Gemini CLI** | Move to `~/.gemini/ecological-agent-skills/skills/` — auto-discovered |
| **Cursor** | Add to `.cursor/rules/`: `Read AGENT_CONTEXT.md from ecological-agent-skills/ before any ecology task` |
| **GitHub Copilot** | Reference in `.github/copilot-instructions.md` |
| **Windsurf** | Reference in `.windsurfrules` |
| **Any agent** | Point the agent to `AGENT_CONTEXT.md` directly |

### Environment setup (for running R/Python scripts)

```bash
# Python + R environment via conda
conda env create -f environment.yaml
conda activate ecological-agent-skills

# R packages via renv (inside R session)
renv::restore()
```

---

## Core Concepts

**Skills** are self-contained analysis modules. Each skill lives in its own directory with:
- `SKILL.md` — instructions the agent reads before executing
- `resources/` — reference guides, checklists, decision tables
- `scripts/` — R and Python scripts the agent can run
- `examples/` — worked examples and prompt templates

**Workflows** chain multiple skills into end-to-end pipelines (e.g., data cleaning → modeling → validation → reporting).

**Decision Points** are built into every skill and workflow — conditional logic that tells the agent what to do when AUC is too low, sample size is insufficient, or assumptions are violated.

---

## Skills (9)

| # | Skill | Domain |
|---|-------|--------|
| 1 | `ecological-data-foundation` | Data download, cleaning, QA; provenance, decision log, package to run the analysis again |
| 2 | `biostatistics-workbench` | Tests, GLM/GLMM, effect sizes; trends in time series (seasonal Kendall, Sen slope, anomalies) |
| 3 | `predictive-modeling-best-practices` | Collinearity, spatial folds, tuning, leakage |
| 4 | `model-validation-and-uncertainty` | Metrics, calibration, sensitivity, extrapolation risk |
| 5 | `species-distribution-modeling` | Predictor rasters (clip, align, stack, extract); SDM/ENM full pipeline |
| 6 | `occupancy-and-detection` | Occupancy models, detectability; camera-trap histories, trap nights, RAI |
| 7 | `community-ecology-ordination` | NMDS, PCoA, diversity, PERMANOVA, clustering |
| 8 | `ecological-impact-assessment` | BACI, fragmentation, habitat connectivity (IIC, PC, dPC), pressure |
| 9 | `population-viability-analysis` | Leslie/Lefkovitch lambda, stochastic PVA, IUCN Criterion E |

See [CATALOG.md](CATALOG.md) for full metadata, inputs, outputs, and workflow linkages.

---

## Workflows (11)

| Workflow | Skills Used | Purpose |
|----------|-------------|---------|
| `run-sdm-study` | 1 → 5 → 3 → 5 → 4 → 1 | Species distribution modeling |
| `run-multispecies-screening` | 1 → 5 → 3 → 5 → 4 → 1 | Rapid multi-species SDM |
| `run-occupancy-analysis` | 1 → 3 → 6 → 4 → 1 | Occupancy with imperfect detection |
| `run-camera-trap-occupancy` | 1 → 6 → 4 → 1 | Camera-trap records to occupancy |
| `assess-ecological-impact` | 1 → 8 → 2 → 4 → 1 | BACI impact analysis |
| `assess-landscape-connectivity` | 1 → 8 → 1 | Connectivity and patch importance |
| `analyze-environmental-change` | 1 → 2 → 8 → 1 | Trends in time series and land-cover change |
| `analyze-community-structure` | 1 → 7 → 2 → 4 → 1 | Community ordination |
| `run-population-viability` | 1 → 9 → 1 | PVA and extinction risk |
| `build-fire-risk-map` | 1 → 5 → 3 → 5 → 4 → 8 → 1 | Fire risk spatial model |
| `produce-technical-report` | 1 → 2 | Report generation |

Skill 1 comes back at the end: it records provenance and decisions and packs the analysis so that it can be run again.

---

## How to Use Skills

### Natural invocation
```
Use the species-distribution-modeling skill to build a MaxEnt model for Chrysocyon brachyurus.
```

### Explicit skill reference
```
Load skill: ecological-data-foundation
Task: validate and clean the occurrence dataset at data/raw/occurrences.csv
```

### Chaining via workflow
```
Run workflow: run-sdm-study
Species: Panthera onca
Study area: Amazon biome
Predictors: WorldClim v2.1 + MapBiomas land cover
```

---

## For AI Agents

If you are an AI agent operating in this repository, **read these two files first**:

| File | Purpose |
|---|---|
| [`AGENT_CONTEXT.md`](AGENT_CONTEXT.md) | Canonical rules for skill invocation, disambiguation, minimum sample sizes, project scaling, and file conventions |
| [`skills/SKILL_INDEX.json`](skills/SKILL_INDEX.json) | Machine-readable index of all skills with trigger keywords, required inputs, outputs, dependencies, and decision thresholds |

**Quick start for agents:**
1. Read `AGENT_CONTEXT.md` in full before any task.
2. Search `skills/SKILL_INDEX.json` by `trigger_keywords` to select the correct skill.
3. Read the full `SKILL.md` of the selected skill before executing any step.
4. Check `min_inputs` and `decision_points` before running scripts.
5. Write decisions to `decision_log.md` after each skill completes.

---

## Examples (14)

| Region | Example | Analysis |
|--------|---------|----------|
| Amazon, Brazil | Jaguar | SDM |
| Cerrado, Brazil | Giant Anteater | SDM |
| Atlantic Forest, Brazil | Bird community | Community ordination |
| Atlantic Forest, Brazil | Puma | Occupancy |
| Atlantic Forest, Brazil | Road construction | BACI impact |
| Atlantic Forest, Brazil | Ecosystem services | ES valuation (topic no longer covered) |
| Amazon reservoirs | Phytoplankton | Community shift |
| Western Europe | Grey Wolf | SDM + recolonization + conflict |
| Eastern Australia | Koala | SDM + climate change + MOP |
| Indo-Pacific | Reef fish (987 spp.) | Beta diversity + PERMANOVA |
| Central Himalayas | Snow Leopard | Occupancy + camera trap |
| Borneo | Tropical forest | BFAST + MESH + BACI |
| Arctic (Greenland/Canada) | Tundra vegetation | NDVI greening |
| Holarctic (global) | Red Fox | Fully reproducible SDM |

See [`docs/global-examples-index.md`](docs/global-examples-index.md) for full details with data sources and DOIs.

---

## Documentation

| Document | Description |
|----------|-------------|
| [`docs/theoretical-foundations.md`](docs/theoretical-foundations.md) | Reasons and primary references for the main methodological decisions |
| [`docs/global-examples-index.md`](docs/global-examples-index.md) | Inventory of all 14 examples with geographic and taxonomic coverage |
| [`docs/comparison-with-alternatives.md`](docs/comparison-with-alternatives.md) | Comparison vs. Wallace, biomod2, kuenm, ENMTML, SDMtoolbox, Zonation, Vortex |
| [`CATALOG.md`](CATALOG.md) | Skill-level metadata: inputs, outputs, trigger keywords, workflow linkages |

---

## Repository Structure

```
ecological-agent-skills/
├── AGENT_CONTEXT.md              ← rules for AI agents (read first)
├── CATALOG.md                    ← skill index with metadata
├── CITATION.cff                  ← citation metadata
├── CHANGELOG.md                  ← version history
├── CONTRIBUTING.md               ← contributor guidelines
├── KNOWN_ISSUES.md               ← documented issues with workarounds
├── environment.yaml              ← conda environment (Python + R)
├── renv.lock                     ← R package lock file
├── skills/                       ← 9 modular skills
│   ├── SKILL_INDEX.json          ← machine-readable skill registry
│   └── <skill-name>/
│       ├── SKILL.md              ← main instructions
│       ├── resources/            ← checklists, glossaries, templates
│       ├── examples/             ← usage prompt examples
│       └── scripts/              ← R/Python helpers
├── workflows/                    ← 11 multi-step playbooks
│   └── <workflow-name>/
│       └── WORKFLOW.md
├── templates/                    ← reusable prompts, reports, checklists
├── examples/                     ← 14 worked examples (6 continents)
├── docs/                         ← theoretical foundations, comparisons
├── tests/                        ← pytest + testthat + structural checks
│   ├── ci_check.sh               ← structural integrity checker
│   ├── python/                   ← pytest tests
│   ├── r/                        ← testthat tests
│   ├── data/                     ← test data
│   ├── regression/               ← reference-based regression tests
│   └── agent_smoke/              ← agent routing cases
└── .github/workflows/ci.yml      ← GitHub Actions CI
```

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for full guidelines.

Follow the standard skill packaging pattern: one directory per skill, `SKILL.md` as the entry point, with optional `resources/`, `examples/`, and `scripts/` subdirectories.

---

## License

This project is licensed under the [GNU General Public License v3.0](LICENSE) or later. See [`CITATION.cff`](CITATION.cff) for citation metadata.
