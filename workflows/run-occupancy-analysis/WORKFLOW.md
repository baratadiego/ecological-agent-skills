# Workflow: run-occupancy-analysis

**Purpose:** Estimate species occupancy and detection probability from repeated survey data  
**Skills:** ecological-data-foundation → predictive-modeling-best-practices → occupancy-and-detection → model-validation-and-uncertainty → ecological-data-foundation

---

## Trigger

Invoke when the user has repeated presence/absence survey data and wants to estimate occupancy while accounting for imperfect detection. For camera-trap records, use `run-camera-trap-occupancy`.

**Example prompts:**
- "Run a single-season occupancy model for [species] using repeated point counts"
- "How does occupancy probability vary with habitat quality after accounting for detection?"

Example with real data: `examples/occupancy/frogs_real/`.

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation
No script prepares survey tables; the agent makes these files. The first column of the first two is the site ID.

| File | Layout |
|---|---|
| `data/processed/detection_history.csv` | One row per site, one column per visit, with 1, 0 or empty (not surveyed) |
| `data/processed/site_covariates.csv` | One row per site, one column per covariate |
| `data/processed/obs_covariates.csv` (optional) | Columns `site`, `occasion` and one numeric column per covariate |
| `candidate_models.csv` | Columns `name`, `p_formula`, `psi_formula`, for example `forest,~effort,~forest_cover` |

Write the candidate models from the hypotheses of the user, before seeing any result.

### Step 2 — predictive-modeling-best-practices
```bash
Rscript skills/predictive-modeling-best-practices/scripts/collinearity_check.R data/processed/site_covariates.csv outputs/collinearity
```
Do not put two covariates of a correlated pair in the same model. The occupancy script standardises the covariates itself.
- Written by the script: `high_correlation_pairs.csv`, `vif_results.csv`, `selected_predictors.txt`, `collinearity_report.csv`

### Step 3 — occupancy-and-detection
```bash
Rscript skills/occupancy-and-detection/scripts/occupancy_analysis.R data/processed/detection_history.csv data/processed/site_covariates.csv outputs/occupancy candidate_models.csv --obs-covs=data/processed/obs_covariates.csv
```
`--obs-covs` is needed only if a detection covariate changes between visits. Without `candidate_models.csv` the script
fits the null model and one model per site covariate, which is exploratory. It tests the fit with the MacKenzie-Bailey χ²
(parametric bootstrap) and uses QAICc by itself when ĉ > 1.5.
- The test of the fit repeats the model 1,000 times. If it takes many minutes, run `export OMP_NUM_THREADS=1` first
- Written by the script: `model_selection_table.csv`, `covariate_effects.csv`, `occupancy_estimates.csv`,
  `detection_estimates.csv`, `gof_report.md`

### Step 4 — model-validation-and-uncertainty
Work of the agent, without a script:
- Visits needed to miss the species at an occupied site in less than 5% of cases: log(0.05) / log(1 − p), rounded up. See
  `skills/occupancy-and-detection/resources/occupancy-study-design.md`
- Repeat Step 3 without the last visit, in another output folder, and compare ψ
- Write `validation_report.md`, outside `outputs/`

### Step 5 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Occupancy"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log why the sites can be taken as closed during the season, and the reason for each candidate model

---

## Expected Deliverables

- Occupancy (ψ) and detection (p) with 95% CI
- Model selection table (AICc or QAICc, weights)
- Covariate effects
- Goodness of fit
- Package that runs the analysis again

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| Goodness of fit p < 0.05 | Lack of closure, or unmodelled variation in detection | Add a detection covariate; check the length of the season |
| ĉ > 1.5 | More variation than the model expects | The script uses QAICc and wider intervals; report ĉ |
| ψ near 1 with a large SE | ψ and p cannot be separated | Simplify the model |
| Fewer than 3 visits | Little information on p | Report the limit; plan more visits |
| Detection differs between observers | Unmodelled effect | Add the observer as a detection covariate, as 0/1 columns |
| Species found at every site | Nothing to estimate for ψ | Report naive occupancy and p |
| Several models within 2 units | Model uncertainty | Report them all |
