# ecological-agent-skills

[![CI](https://github.com/baratadiego/ecological-agent-skills/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/baratadiego/ecological-agent-skills/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-4.0.0-informational)](CHANGELOG.md)
[![Skills](https://img.shields.io/badge/skills-9-blue)](CATALOG.md)
[![Workflows](https://img.shields.io/badge/workflows-11-blue)](#workflows-11)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)

**Tested, repeatable ecological analyses that an AI agent runs for you.**

You ask in plain language. The agent picks the analysis, runs R or Python scripts that were checked against data with a known answer, records its decisions, and can pack the work so that anyone can run it again and get the same numbers.

For ecologists, conservation biologists and environmental scientists. Works with Claude Code, Gemini CLI, Cursor, GitHub Copilot and any agent that reads Markdown.

**9 skills** | **11 workflows** | **51 R/Python scripts** | **2 examples with real data**

## What you get

- **Tested scripts.** The main scripts of every skill run on data whose right answer is known, and the tests run on every change. Scripts that download data depend on outside services and are tested without them.
- **Analyses that run again.** A finished analysis becomes a package with its commands, settings, checksums and citations. Running it again compares every table of results with the recorded one and stops with an error if a number differs.
- **Decisions on record.** Each skill says what to do when data are few, a model is weak or an assumption fails, and the agent writes down what it chose and why.
- **Clear limits.** Scripts stop with a reason instead of guessing. Topics that are not covered are [listed](CATALOG.md#not-covered), with the usual tool for each.

**What it does not do.** It does not replace your judgement: review the results before you use them. It was also not shown to make an agent more correct. In [five simulated analyses](benchmark/simulated/README.md), Claude Opus got everything right with and without the skills, and used more with them.

---

## Start here

```bash
npx ecological-agent-skills --claude      # other agents: see Installation
```

Then ask your agent, for example:

```
I have records of Chrysocyon brachyurus in data/raw/occurrences.csv, climate rasters in
data/raw/rasters and the study area in data/spatial/area.gpkg. Map where the species can occur.
```

| Your goal | Workflow |
|-----------|----------|
| Map where a species can occur | `run-sdm-study` |
| Estimate occupancy from camera traps | `run-camera-trap-occupancy` |
| Assess the impact of a disturbance | `assess-ecological-impact` |
| Compare communities | `analyze-community-structure` |
| Rank habitat patches by connectivity | `assess-landscape-connectivity` |
| Test whether a series rises or falls | `analyze-environmental-change` |
| Estimate extinction risk | `run-population-viability` |

To see a full result first, run one of the two examples with real data: [a sloth distribution model](examples/sdm/bradypus_real/README.md) or [frog occupancy](examples/occupancy/frogs_real/README.md).

---

## Installation

### Option A: npx (recommended)

```bash
npx ecological-agent-skills --claude
```

One command. Copies the skills to the right place for your agent and prints the next steps. The scripts need R and Python: see [Environment setup](#environment-setup-for-running-rpython-scripts).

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
| **Gemini CLI** | `npx ecological-agent-skills --gemini` |
| **Cursor** | `npx ecological-agent-skills --cursor` |
| **GitHub Copilot** | `npx ecological-agent-skills --copilot` |
| **Codex CLI** | `npx ecological-agent-skills --codex` |
| **Custom path** | `npx ecological-agent-skills --path ./my-skills` |

**What each flag does:**

| Flag | Install path | Notes |
|------|-------------|-------|
| `--claude` | `.claude/skills/<skill>/`, one folder per skill, and `.claude/ecological-agent-skills/` for the workflows and shared files | Project-local. Claude Code finds the skills by itself. A skill of yours with the same name is not overwritten |
| `--gemini` | `~/.gemini/skills/<skill>/`, one folder per skill, and `~/.gemini/ecological-agent-skills/` for the workflows and shared files | Global. Gemini CLI finds the skills by itself. A skill of yours with the same name is not overwritten |
| `--cursor` | `.cursor/skills/ecological-agent-skills/` | Project-local. Add reference to `.cursor/rules/` |
| `--copilot` | `.github/skills/ecological-agent-skills/` | Project-local. Copilot CLI finds the skills by itself. In an editor, reference in `copilot-instructions.md` |
| `--codex` | `.codex/skills/ecological-agent-skills/` | Project-local. Codex CLI finds the skills by itself |
| `--path <dir>` | Custom directory | For any agent or manual setup. Stops if it would replace files of yours |

### Manual setup per agent

If you prefer to clone manually, here's how to wire it up for each tool:

| Agent Framework | Setup after cloning |
|----------------|---------------------|
| **Claude Code** | Add to `CLAUDE.md`: `Read AGENT_CONTEXT.md from ecological-agent-skills/ before any ecology task` |
| **Gemini CLI** | Copy each folder of `skills/` to `~/.gemini/skills/` — Gemini CLI finds them by itself |
| **Cursor** | Add to `.cursor/rules/`: `Read AGENT_CONTEXT.md from ecological-agent-skills/ before any ecology task` |
| **GitHub Copilot** | Reference in `.github/copilot-instructions.md` |
| **Windsurf** | Reference in `.windsurfrules` |
| **Any agent** | Point the agent to `AGENT_CONTEXT.md` directly |

### Environment setup (for running R/Python scripts)

```bash
# Python + R environment via conda (after npx, the file is in the install folder)
conda env create -f environment.yaml
conda activate ecological-agent-skills

# R packages that conda-forge does not have
Rscript -e "install.packages(c('CoordinateCleaner', 'blockCV', 'rinat', 'auk'), repos = 'https://cloud.r-project.org')"
```

---

## How it is organized

- **Skill:** one type of analysis, in `skills/<name>/`. `SKILL.md` holds the instructions, `scripts/` the R and Python code, `resources/` the guides.
- **Workflow:** the order of skills for a whole project, in `workflows/<name>/WORKFLOW.md`, with the commands of each step.

You can also name one: "Use the occupancy-and-detection skill" or "Run workflow run-sdm-study".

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

## Examples

- **With real data, run on every change:** [sloth distribution model](examples/sdm/bradypus_real/README.md) and [frog occupancy](examples/occupancy/frogs_real/README.md). `make examples` runs both from the start and compares the numbers.
- **Illustrative:** 14 written walkthroughs from six continents, in [`docs/global-examples-index.md`](docs/global-examples-index.md). Their numbers were not verified.

---

## Documentation

| Document | Description |
|----------|-------------|
| [`docs/theoretical-foundations.md`](docs/theoretical-foundations.md) | Reasons and primary references for the main methodological decisions |
| [`docs/global-examples-index.md`](docs/global-examples-index.md) | The 14 illustrative examples, by region and group |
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
├── examples/                     ← 2 examples with real data, 14 illustrative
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
