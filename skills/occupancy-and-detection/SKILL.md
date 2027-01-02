---
name: occupancy-and-detection
description: "Fits single-season occupancy models that account for imperfect detection in wildlife survey data, and turns camera-trap records into detection histories, trap nights and relative abundance index (RAI). Use this skill when the user mentions occupancy estimation, detection probability, imperfect detection, detection histories, repeated visits, MacKenzie models, psi estimation, dynamic occupancy (colonization/extinction; guidance only, without a script), goodness-of-fit testing (c-hat), site occupancy, unmarked package analyses, camera traps, trap nights, independent photo events, or RAI."
skill_version: 2.0.0
maturity: core
---

# Skill: occupancy-and-detection

**Domain:** Occupancy models · Imperfect detection · Replicate surveys · Camera-trap records  
**Phase:** 3 — Specialist  
**Used by:** run-occupancy-analysis, run-camera-trap-occupancy

---

## Purpose

Guides the agent through the design and analysis of occupancy studies that account for imperfect detection. Covers single-season and dynamic occupancy models, covariate specification, goodness-of-fit testing, and result interpretation. For camera traps, it also covers the step from identified photos to the detection history.

---

## When to Invoke

- Species were surveyed at multiple sites with repeated visits
- Detection probability is likely < 1 and must be estimated separately from occupancy
- The goal is to estimate ψ (occupancy) and p (detection) and their covariates
- Camera-trap photos, already identified to species, must become detection histories, trap nights or RAI
- Designing a new monitoring protocol where detection needs to be modelled

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Detection history matrix (sites × occasions) | CSV (1/0/NA) | Yes, or the camera-trap tables below |
| Camera-trap records: `station`, `species`, `datetime`, optional `camera` | CSV, one row per photo | For camera traps |
| Camera stations: `station`, `setup`, `retrieval`, other columns = site covariates | CSV, one row per station, also those without photos | For camera traps |
| Camera failures: `station`, `from`, `to` (whole days without operation) | CSV | If any camera failed |
| Site-level covariates (ψ covariates) | CSV | Recommended |
| Observation-level covariates (p covariates) | CSV or 3D array | Recommended |
| Number of seasons (for dynamic models) | Integer | Conditional |

---

## Outputs

| Output | Description |
|--------|-------------|
| `detection_history_<species>.csv` | One history per species; all stations as rows, empty cell = no effort |
| `effort.csv` | Trap nights per station and occasion, ready for `--obs-covs` |
| `site_covariates.csv` | Site covariates of the stations table |
| `independent_records.csv`, `excluded_records.csv` | Events kept; records outside the operation dates, with the reason |
| `rai.csv` | Photos, events and RAI (events per 100 trap nights of all stations) per species |
| `occupancy_estimates.csv` | ψ estimates per site (if site-level) |
| `detection_estimates.csv` | p estimates per occasion |
| `model_selection_table.csv` | AIC table for all candidate models |
| `covariate_effects.csv` | Beta coefficients with 95% CIs |
| `gof_report.md` | MacKenzie-Bailey χ² goodness-of-fit |

---

## Steps

### 0. Camera Traps Only: Build the Histories
- List every station in the stations table and every failure in the problems table: a failure left out is read as absence of the species
- Run `camera_history.R` with a new output folder (histories of an earlier run are not removed); choose the occasion length so that the season has several occasions (see Decision Points)
- Read the log: if records were left out, check camera clocks and dates before going on
- Continue with the history of one species, `site_covariates.csv` and `effort.csv`

### 1. Assess Study Design
- Confirm: multiple sites, multiple repeat surveys per site within a season
- Confirm: population is closed within season (single-season) or document seasons
- Calculate naive occupancy (proportion of sites with ≥1 detection) as a baseline
- Report detection rates per occasion

### 2. Format the Detection History
- Rows = sites, columns = survey occasions
- Values: 1 (detected), 0 (surveyed, not detected), NA (not surveyed)
- Standardise continuous covariates (mean = 0, SD = 1)

### 3. Define Candidate Models
- Build candidate model set based on a priori ecological hypotheses
- Include a null model (ψ(.), p(.)) as baseline
- Typical covariate hypotheses for ψ: habitat quality, elevation, disturbance index
- Typical covariate hypotheses for p: observer, time of day, weather, survey effort
- Avoid all-subsets model selection: keep a small set, chosen before seeing the results. Number of sites / 10 limits the
  parameters of one model, not the number of models

### 4. Fit Models
- Use maximum likelihood (unmarked package) or Bayesian (JAGS/Stan) estimation
- For single-season: `occu(~p_covariates ~psi_covariates)`
- For dynamic (multi-season): specify colonisation (γ) and extinction (ε) parameters. No script fits these models; write the code with `unmarked::colext`
- Check for convergence warnings

### 5. Goodness-of-Fit
- Apply MacKenzie-Bailey χ² test (parametric bootstrap, n = 1000 iterations)
- Report ĉ (overdispersion factor); if ĉ > 1.5, use QAICc instead of AICc
- Visualise observed vs expected detection frequencies

### 6. Model Selection
- Rank by AICc (or QAICc)
- Report ΔAIC and Akaike weights
- If top models are within ΔAIC < 2, use model averaging

### 7. Interpret Results
- Report ψ with 95% CI on the probability scale
- Report p with 95% CI; discuss implications for survey design
- Report covariate effects as odds ratios or backtransformed probabilities
- Compute minimum number of surveys needed to confirm absence (given estimated p)

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `Rscript scripts/camera_history.R <records_csv> <stations_csv> <output_dir> --occasion_days=N [--problems=FILE] [--independence_minutes=30] [--rule=last_event\|last_photo] [--date_format="%Y-%m-%d %H:%M:%S"]` | Camera-trap records to detection histories, trap nights and RAI. Stops on dates that do not match the format and on unknown stations | `detection_history_<species>.csv`, `effort.csv`, `site_covariates.csv`, `independent_records.csv`, `rai.csv`, `excluded_records.csv` |
| `Rscript scripts/occupancy_analysis.R <detection_history_csv> <site_covariates_csv> <output_dir> [candidate_models_csv] [--obs-covs=FILE] [--nsim=1000] [--seed=42]` | Fits and compares single-season occupancy models, with goodness of fit and covariate effects. `--obs-covs` adds covariates that change between visits | `model_selection_table.csv`, `covariate_effects.csv`, `occupancy_estimates.csv`, `detection_estimates.csv`, `gof_report.md`, `run_metadata.json` |
| `python scripts/occupancy_analysis.py <detection_history_csv> <output_dir>` | Naive occupancy only. **Does not replace the R script** | `detection_summary.csv` |

---

## Decision Points

- Camera traps, occasion length: short occasions give many zeros and low p; long ones leave few occasions. Days are grouped by calendar date for all stations
- Camera traps, independence: minutes and rule (`last_event` or `last_photo`) change events and RAI, not the 1/0 history
- Camera traps, effort: if trap nights differ between occasions, include `~effort` for p among the candidates
- Closure assumption justification
- Candidate model set rationale
- Goodness-of-fit result and action taken (e.g., use QAICc)
- Model averaging vs. best-model inference

---

## Tools and Libraries

**Scripts:** `unmarked` (R)  
**Bayesian models (agent):** `jagsUI`, `rstan` (R)

---

## Resources

- `resources/occupancy-study-design.md` — sites and surveys for a target precision
- `resources/detection-history-format.md` — how to format the input matrix
- `resources/camera-trap-events.md` — independence rules, trap nights and the limits of RAI
- `examples/example-prompts.md` — example requests. With real data: `examples/occupancy/frogs_real/`, in the repository

---

## Notes

- At least 3 repeat surveys per site are recommended for reliable p estimation
- For a rare species add sites; for a common species with low p add visits
- Dynamic models require careful closure assumption per season
- Not covered: identification of species in photos or sound recordings, and daily activity patterns (use the R packages `activity` and `overlap`)
