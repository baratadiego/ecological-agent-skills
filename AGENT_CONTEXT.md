# AGENT_CONTEXT.md

This file is written for AI agents, not humans.
Read this file first before performing any task in this repository.
Do not skip sections. Nothing enforces these rules at runtime: following them is up to you.

---

## 1. How to Use This Repository

This repository is a modular skill library for quantitative ecology.
It is structured for use by AI agents operating within agent frameworks
(Claude Code, Gemini CLI, GitHub Copilot, Cursor, or any compatible system).

**Skills** are self-contained analysis modules. Each skill:
- Lives at `skills/<skill-id>/`
- Is described by `skills/<skill-id>/SKILL.md`
- Contains scripts in `scripts/`, reference material in `resources/`, and
  worked examples in `examples/`

**Workflows** are ordered sequences of skills for complete project pipelines.
Each workflow lives at `workflows/<workflow-id>/WORKFLOW.md`.

**Rules — read before invoking any skill:**

1. For a whole project, look for its workflow in Section 2. Otherwise read `skills/SKILL_INDEX.json` first to identify
   the correct skill for the task.
   Do not rely on skill names alone; use `trigger_keywords` and `domain` fields.
   If nothing matches, read Section 4: the topic may not be covered.
2. Read the full `SKILL.md` of the selected skill before executing any step.
   Do not skip to the scripts.
3. Check `min_inputs` in the skill index. If a required input is missing, request it
   from the user before proceeding.
4. After completing each analytical step, write decisions to `decision_log.md` as
   described in Section 8 and in the `ecological-data-foundation` skill (Step 9).
5. Validate outputs listed in `primary_outputs` before marking a skill as complete.

---

## 2. Canonical Invocation Order by Project Type

| Project Type | Step 1 | Step 2 | Step 3 | Step 4 | Step 5 |
|---|---|---|---|---|---|
| **SDM — complete** | ecological-data-foundation | species-distribution-modeling (predictor stack) | predictive-modeling-best-practices | species-distribution-modeling (model) | model-validation-and-uncertainty |
| **SDM — projection only** | species-distribution-modeling | model-validation-and-uncertainty | — | — | — |
| **Multispecies screening** | ecological-data-foundation | species-distribution-modeling (predictor stack) | predictive-modeling-best-practices | species-distribution-modeling (loop) | model-validation-and-uncertainty |
| **Ecological impact (BACI)** | ecological-data-foundation | ecological-impact-assessment | biostatistics-workbench | model-validation-and-uncertainty | — |
| **Landscape connectivity** | ecological-data-foundation | ecological-impact-assessment | — | — | — |
| **Community analysis** | ecological-data-foundation | community-ecology-ordination | biostatistics-workbench | model-validation-and-uncertainty | — |
| **Occupancy and detection** | ecological-data-foundation | predictive-modeling-best-practices | occupancy-and-detection | model-validation-and-uncertainty | — |
| **Camera trap occupancy** | ecological-data-foundation | occupancy-and-detection (`camera_history.R`, then the model) | model-validation-and-uncertainty | — | — |
| **Trends in time series** | ecological-data-foundation | biostatistics-workbench (`trend_analysis.py`) | ecological-impact-assessment (only with land-cover maps of two dates) | — | — |
| **Population viability** | ecological-data-foundation | population-viability-analysis | — | — | — |
| **Fire susceptibility map** | ecological-data-foundation | species-distribution-modeling (predictor stack) | predictive-modeling-best-practices | species-distribution-modeling (model, with fires as presences) | model-validation-and-uncertainty, then ecological-impact-assessment (classes) |
| **Report of a finished analysis** | ecological-data-foundation | biostatistics-workbench | — | — | — |

**Last step of every project:** ecological-data-foundation again, Steps 9 and 10: provenance, decision log and, when the
analysis is finished, the package that runs it again (`export_session.R`).

For multispecies projects always read `workflows/run-multispecies-screening/WORKFLOW.md`
before starting. It contains the loop over species and the rules to decide which species to study first.

Available workflows (11): `run-sdm-study`, `run-multispecies-screening`, `run-occupancy-analysis`, `run-camera-trap-occupancy`, `run-population-viability`, `assess-ecological-impact`, `assess-landscape-connectivity`, `analyze-community-structure`, `analyze-environmental-change`, `build-fire-risk-map`, `produce-technical-report`.

---

## 3. Disambiguation Rules for Overlapping Skills

Apply exactly one rule per ambiguous situation. Do not invoke two skills for the
same analytical question.

### biostatistics-workbench vs community-ecology-ordination
- Use **biostatistics-workbench** when the question involves a single response variable
  (abundance, richness, biomass) and one or more predictors, or its trend over the years.
- Use **community-ecology-ordination** when the question involves species composition
  across multiple sites (a species × site matrix is the primary input).

### ecological-data-foundation vs species-distribution-modeling
- Use **ecological-data-foundation** for cleaning, deduplicating, validating, and
  standardising occurrence records or survey tables.
- Use **species-distribution-modeling** (`stack_and_extract`) to clip, align and stack
  rasters and to read their values at points, also when no SDM follows.
- If the task involves occurrence records AND raster values, invoke
  ecological-data-foundation first.

### model-validation-and-uncertainty vs predictive-modeling-best-practices
- Use **predictive-modeling-best-practices** BEFORE fitting any model:
  predictor selection, collinearity reduction, CV strategy design, bias correction.
- Use **model-validation-and-uncertainty** AFTER fitting any model:
  performance metrics, calibration, uncertainty quantification, extrapolation risk.
- Never reverse this order.

### ecological-impact-assessment vs biostatistics-workbench
- Use **ecological-impact-assessment** when the data has explicit temporal structure
  (before/after) and spatial structure (control/impact sites), or when computing
  landscape fragmentation, habitat connectivity (IIC, PC, dPC) or pressure indices.
- Use **biostatistics-workbench** for statistical comparisons that do not involve
  a BACI design or landscape metrics, and for trends of a series without control sites.

### species-distribution-modeling vs occupancy-and-detection
- Use **species-distribution-modeling** when the goal is a spatial suitability surface
  using presence-only or presence-absence records and environmental predictors.
- Use **occupancy-and-detection** when the goal is to estimate occupancy probability (ψ)
  and detection probability (p) using replicated-visit detection history data,
  and for camera-trap records: detection histories, trap nights, RAI.

---

## 4. When NOT to Invoke Any Skill

Do not invoke any skill for the following situations. Answer directly.

- **Conceptual questions about methods**: "What is MaxEnt?", "How does NMDS work?"
  → Explain directly. No skill invocation.
- **Interpretation of already-computed results**: "What does an AUC of 0.75 mean for
  my model?" → Interpret directly. Do not re-run scripts.
- **Code review of existing scripts**: "Is this R script correct?" → Review and respond
  directly. Do not re-execute the script.
- **n < 10 records for any modelling task**: Do not invoke any modelling skill.
  Communicate the limitation to the user explicitly. Suggest options (literature review,
  expert knowledge, qualitative assessment).

### Topics that no skill covers

Say so to the user and name the usual tool. You may still write code of your own if the user wants it, but make clear
that no tested script of this repository supports it.

| Topic | Usual tool |
|---|---|
| Spatial prioritization, reserve design, 30x30 targets | prioritizr |
| Ecosystem services, carbon stock, water yield, erosion | InVEST |
| Acoustic recordings (AudioMoth, soundscape indices, bats, birds) | BirdNET-Analyzer, scikit-maad |
| Corridors: least-cost paths, resistance surfaces, circuit theory | Circuitscape |
| Daily activity patterns, temporal overlap | overlap, activity (R) |
| Breakpoints, recovery time, seasonal decomposition | bfast (R) |
| Species identification in camera-trap photos | no script; `camera_history.R` starts from identified records |
| Climate layer download | geodata (R), or the site of the source |
| Satellite images (MODIS, Landsat) | Google Earth Engine; a table exported from it can go to `trend_analysis.py` |
| Buffers, spatial joins, overlays | sf (R), geopandas (Python) |

---

## 5. Minimum Sample Size Requirements

Below the minimum, follow the last column. For SDM and occupancy do not fit a model: explain why and suggest
alternatives. For the others, state the limitation together with the result.

| Analysis Type | n minimum (absolute) | n recommended | Action if below minimum |
|---|---|---|---|
| SDM (MaxEnt/ensemble) | 10 occurrences | ≥ 30 | Do not fit model; suggest literature-based range map |
| Occupancy model (single-season) | 15 sites | ≥ 30 sites, ≥ 3 visits | Do not fit model; use naive occupancy with explicit caveat |
| BACI (mixed model) | 5 control + 5 impact sites, ≥ 3 time periods | From `power_analysis_baci`. With 4 surveys: 17 per group for d = 1, 64 for d = 0.5 | Report power deficit; fit model with explicit uncertainty caveat |
| Community ordination (NMDS/PERMANOVA) | 5 sites; PERMANOVA also 3 per group | ≥ 10 sites, ≥ 5 per group | Reduce dimensionality; note low power |
| GLM (single predictor) | 20 observations | ≥ 50 | Fit with caution; report wide CIs explicitly |
| PVA (population viability) | 2 years of vital rates | ≥ 5, better 10 years | 1 year: matrix analysis only, no extinction risk. 2 to 4 years: report a range over plausible rates, not one probability |

---

## 6. Scaling Between Simple and Complex Projects

Apply the appropriate routing based on project complexity:

**Simple project** (1 species, 1 analysis, no pipeline):
→ Invoke the single relevant skill directly.
→ Example: "Clean this occurrence CSV" → ecological-data-foundation only.

**Medium project** (1 species, full analytical pipeline):
→ Follow the canonical invocation order from Section 2.
→ Read the corresponding workflow WORKFLOW.md before starting.
→ Example: Complete SDM → read `workflows/run-sdm-study/WORKFLOW.md`.

**Complex project** (multiple species, multiple analyses, or iterative pipeline):
→ Read `workflows/run-multispecies-screening/WORKFLOW.md` first.
→ Model all species with the loop of that workflow, and read the `result` column of its summary table.
→ Full studies and projections come later, with `workflows/run-sdm-study/WORKFLOW.md`, for the species that the user
  chooses from that table. Leave out species with too few records or an unreliable model.

---

## 7. Environmental Data Sources

### Climate layers

No script downloads climate layers. Use the files the user has, or agree on a source with the user:

- **WorldClim 2.1**: in R, `geodata::worldclim_global(var = "bio", res = 10, path = "data/raw")`.
- **CHELSA 2.1**: GeoTIFF files from <https://chelsa-climate.org>; about 1 km.

Use one version of one source, for current and future layers. Record the source, version, period and download date in
`params.yaml` and `data_provenance.md`. Units, grids and CRS: `skills/species-distribution-modeling/resources/raster-preparation.md`.

### Python version compatibility

| Python | Status for this repository |
|--------|---------------------------|
| 3.11 – 3.13 | Supported — full install and test suite pass |
| 3.14+ | Not supported yet — 3.14 is not tested; the test suite crashes on 3.15 |

If `elapid` is unavailable, `sdm_pipeline.py` automatically falls back to an
RF + BRT ensemble without MaxEnt. This is logged as a DECISION entry.

If `pygbif` raises a `TypeError` on `Session.request()` (Python 3.14), `download_from_gbif.py`
automatically falls back to direct HTTP calls to the GBIF REST API.

### Spatial thinning

`clean_occurrences` can thin records by distance, to reduce spatial autocorrelation before SDM fitting. Choose the
distance from the resolution of the predictors and the sampling, and record it.

```bash
python skills/ecological-data-foundation/scripts/clean_occurrences.py data/raw/occurrences.csv data/processed --thin-km 10
Rscript skills/ecological-data-foundation/scripts/clean_occurrences.R data/raw/occurrences.csv data/processed 10
```

---

## 8. File Conventions of This Repository

### Where to put input data
- Place raw input files in `data/raw/` (create if absent).
- Place cleaned, analysis-ready files in `data/processed/`.
- GBIF downloads go in `data/raw/gbif/`.

### Where to write outputs
- Model outputs: `outputs/<skill-id>/` (create per skill, per species if needed).
- Reports: `outputs/reports/`.
- Figures: `outputs/figures/`.
- Logs: `outputs/logs/`.

### Naming conventions
- Occurrence files: `occurrences_<species-slug>_<source>_<YYYYMMDD>.csv`
- Raster outputs: `<variable>_<species-slug>_<scenario>_<year>.tif`
- Reports: `<skill-id>_report_<YYYYMMDD>.md`
- Follow `snake_case` for all file names. No spaces.

### Recording decisions
After each analytical step, append to `decision_log.md` at the project root:
```
## [YYYY-MM-DD] <Skill ID> — <brief description>
- Decision: <what was decided>
- Rationale: <why>
- Alternatives considered: <what else was evaluated>
- Output files: <list of files generated>
```
If `decision_log.md` does not exist, create it before appending.

### Checking the skill index
Before invoking any skill, execute this lookup:
1. Open `skills/SKILL_INDEX.json`.
2. Search `trigger_keywords` for terms matching the user request.
3. Check `depends_on_skills` — run these first, unless the user already has what they produce.
4. Check `decision_points` — verify n thresholds and quality gates before proceeding.
