# Workflow: run-sdm-study

**Purpose:** End-to-end species distribution modeling study  
**Skills:** ecological-data-foundation → geoprocessing-for-ecology → predictive-modeling-best-practices → species-distribution-modeling → model-validation-and-uncertainty → reproducible-ecology-pipeline

---

## Trigger

Invoke when the user wants to model species distributions, predict habitat suitability, or project distributions under alternative scenarios.

**Example prompts:**
- "Run an SDM for Panthera onca in the Amazon"
- "Build a habitat suitability model for [species] using WorldClim predictors"
- "Project the distribution of [species] under SSP2-4.5 by 2050"

---

## Steps

The commands below form one chain: each reads the files that the previous one wrote. `tests/r/test-sdm-workflow.R` and
`tests/python/test_sdm_workflow.py` run it in this order. Run from the project root, with `skills/` standing for the
folder that holds the skills. Python equivalents, with the same arguments unless noted: `clean_occurrences.py` (thinning
is `--thin-km 10`), `stack_and_extract.py`, `collinearity_check.py`, `sdm_pipeline.py`, `validate_sdm.py`.

| Step | File handed to the next step |
|---|---|
| 1 | `data/processed/data_clean.csv` |
| 2 | `data/processed/predictors_stack.tif`, `data/processed/env_matrix.csv` |
| 3 | `outputs/selected_predictors.txt` |
| 4 | `outputs/sdm/cv_predictions.csv`, `outputs/sdm/ensemble_models.rds` |

### Step 1 — ecological-data-foundation
```bash
Rscript skills/ecological-data-foundation/scripts/clean_occurrences.R data/raw/occurrences.csv data/processed 10
```
The third argument is the thinning distance in km; choose it from the predictor resolution and the sampling pattern.
- Ingest and validate occurrence records
- Apply coordinate cleaning (CoordinateCleaner flags)
- Validate taxonomy against GBIF Backbone
- Output: `data_clean.csv`, `qa_report.md`

### Step 2 — geoprocessing-for-ecology
```bash
Rscript skills/geoprocessing-for-ecology/scripts/stack_and_extract.R data/raw/rasters data/processed/data_clean.csv data/spatial/M_area.shp data/processed
```
The rasters must share one grid. The polygon is the calibration area: background points are sampled only inside it.
- Define study area / calibration area (M area)
- Reproject predictors to project CRS
- Clip and mask rasters to study area
- Extract predictor values at the occurrences
- Output: `predictors_stack.tif`, `points_with_env.csv`, `env_matrix.csv`

### Step 3 — predictive-modeling-best-practices
```bash
Rscript skills/predictive-modeling-best-practices/scripts/collinearity_check.R data/processed/env_matrix.csv outputs 5
```
Edit `outputs/selected_predictors.txt` if ecology argues for a different set, and record why.
- Assess collinearity; remove redundant predictors
- Define spatial CV block structure
- Design tuning grid for each algorithm
- Output: `selected_predictors.txt`, `vif_results.csv`, `high_correlation_pairs.csv`; write `cv_strategy.md`

### Step 4 — species-distribution-modeling
Start `params.yaml` from `skills/reproducible-ecology-pipeline/resources/params-yaml-template.yaml` and set
`data.occurrences`, `data.predictors_stack` and `data.selected_predictors` to the files above.
```bash
# optional: choose the MaxEnt settings, then copy the best into params.yaml
Rscript skills/species-distribution-modeling/scripts/tune_maxnet.R data/processed/data_clean.csv data/processed/predictors_stack.tif outputs/tuning 0.5,1,2,3,4 L,LQ,LQH outputs/selected_predictors.txt
Rscript skills/species-distribution-modeling/scripts/run_ensemble_sdm.R params.yaml outputs/sdm
```
For scenarios, prepare one stack per scenario, add the present-day stack as `current.tif`, and project them together:
```bash
Rscript skills/species-distribution-modeling/scripts/prepare_future_layers.R data/processed/predictors_stack.tif data/raw/ssp245_2050 data/spatial/M_area.shp data/scenarios ssp245 2050
cp data/processed/predictors_stack.tif data/scenarios/current.tif
Rscript skills/species-distribution-modeling/scripts/project_scenarios.R outputs/sdm/ensemble_models.rds data/scenarios outputs/projections
```
- Background points: `background_n` random cells of the clipped stack, unless `data.background` names a file
- Fit ≥3 algorithms with tuned hyperparameters
- Build weighted ensemble
- Project to current and scenario conditions
- Mask extrapolation areas (MESS)
- Output: `suitability_current.tif`, `suitability_binary.tif`, `ensemble_sd.tif`, `variable_importance.csv`, `cv_predictions.csv`; for scenarios `suitability_{scenario}.tif`, `scenario_comparison.csv`

### Step 5 — model-validation-and-uncertainty
```bash
Rscript skills/model-validation-and-uncertainty/scripts/validate_sdm.R outputs/sdm/cv_predictions.csv outputs/validation
```
- The script gives AUC, maximum TSS and calibration on the points left out of each fold. Compute the Boyce index, and
  any metric on an independent test set, separately
- Assess calibration
- Uncertainty map: `outputs/sdm/ensemble_sd.tif`
- Run sensitivity analysis on top predictors
- Output: `performance_metrics.csv`, `calibration_plot.png`; write `validation_report.md`

### Step 6 — reproducible-ecology-pipeline
```bash
python skills/reproducible-ecology-pipeline/scripts/generate_file_manifest.py outputs outputs/file_manifest.md
# commands.sh: the commands of the steps above, one per line
Rscript skills/reproducible-ecology-pipeline/scripts/export_session.R commands.sh outputs report "Distribution model"
```
- Capture software environment
- Finalise parameter manifest
- Complete reproducibility checklist
- Archive outputs and parameter file
- Output: `reproducibility_checklist.md`, `parameter_manifest.yaml`, `decision_log.md`

---

## Expected Deliverables

- Continuous and binary suitability maps (current + scenarios)
- Model performance table
- Variable importance and response curves
- Uncertainty map
- Reproducibility package (code + parameters + checksums)

---

## Minimum Data Requirements

- ≥ 30 cleaned occurrence records after thinning (≥ 100 recommended)
- ≥ 3 environmental predictors, ≤ 10 after collinearity reduction
- Study area polygon

---

## Reporting Standard

Follow the **ODMAP protocol** (Zurell et al. 2020) for methods reporting.

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| AUC < 0.70 after calibration | Model has no predictive power | Revise predictor set; increase calibration effort (extend RM × FC grid); verify coordinate quality |
| n_occurrences < 30 after thinning | Insufficient data for reliable SDM | Document and do not publish SDM results; consider target-group background or literature review only |
| MOP = 0 in > 40% of projected area | Severe extrapolation beyond calibration data | Restrict interpretation to calibration area; add explicit caveat in abstract and figure caption |
| delta_AICc < 2 for multiple models | Model selection uncertainty | Report ensemble of all equivalent models; do not pick a single "best" model arbitrarily |
| MESS < 0 in core suitable area | Novel environmental combinations in projection | Flag in figure caption; consider masking MESS < 0 pixels in main figure |
| Selected RM is at grid boundary (0.5 or 6) | Grid too narrow; optimal value outside range | Extend RM grid in that direction and re-run calibration |
| Training AUC >> block CV AUC (gap > 0.15) | Spatial autocorrelation inflating training AUC | Report block CV AUC as primary metric; do not report training AUC as validation |
