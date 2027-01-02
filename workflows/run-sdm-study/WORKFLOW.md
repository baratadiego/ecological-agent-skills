# Workflow: run-sdm-study

**Purpose:** End-to-end species distribution modeling study  
**Skills:** ecological-data-foundation → species-distribution-modeling → predictive-modeling-best-practices → species-distribution-modeling → model-validation-and-uncertainty → ecological-data-foundation

---

## Trigger

Invoke when the user wants to model species distributions, predict habitat suitability, or project distributions under alternative scenarios.

**Example prompts:**
- "Run an SDM for Panthera onca in the Amazon"
- "Build a habitat suitability model for [species] using WorldClim predictors"
- "Project the distribution of [species] under SSP2-4.5 by 2050"

Example with real data: `examples/sdm/bradypus_real/`.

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
The third argument is the thinning distance in km; choose it from the predictor resolution and the sampling pattern. The
skill also has scripts that download records (`download_from_gbif.R` and others).
- Written by the script: `data_clean.csv`, `flagged_records.csv`, `thinned_records.csv`, `qa_report.md`
- Done by the agent: check the name against the GBIF Backbone, and look at the records on a map

### Step 2 — species-distribution-modeling: predictors
```bash
Rscript skills/species-distribution-modeling/scripts/stack_and_extract.R data/raw/rasters data/processed/data_clean.csv data/spatial/M_area.shp data/processed
```
No script downloads the layers: get them from WorldClim or CHELSA, or with the R package `geodata`; see
`skills/species-distribution-modeling/resources/raster-preparation.md`. The polygon is the calibration area: background
points are sampled only inside it. The agent or the user draws it
(`skills/species-distribution-modeling/resources/calibration-area-guide.md`).
- Layers on one grid need nothing else. Otherwise add the reference layer and the class layers, for example `bio1 landcover`
- Read the counts of points without a value in the log
- Written by the script: `predictors_stack.tif`, `points_with_env.csv`, `env_matrix.csv`

### Step 3 — predictive-modeling-best-practices
```bash
Rscript skills/predictive-modeling-best-practices/scripts/collinearity_check.R data/processed/env_matrix.csv outputs 5
```
Edit `outputs/selected_predictors.txt` if ecology argues for a different set, and record why. An edited file must be
written by a command of `commands.sh`, or the new run of Step 6 uses the original set.
- Written by the script: `selected_predictors.txt`, `vif_results.csv`, `high_correlation_pairs.csv`, `collinearity_report.csv`
- Written by the agent: the size of the spatial blocks and its reason, in `decision_log.md`

### Step 4 — species-distribution-modeling: models
Copy `skills/species-distribution-modeling/resources/params-yaml-template.yaml` to `params.yaml` and set
`data.occurrences`, `data.predictors_stack` and `data.selected_predictors` to the files above, and `species` to the name
in the file. If the file has more than one species, each model takes only that one: run this step once per species,
with its own output folder, and add `--species="Genus epithet"` to `tune_maxnet.R`.
```bash
# optional: choose the MaxEnt settings, then copy the best into params.yaml
Rscript skills/species-distribution-modeling/scripts/tune_maxnet.R data/processed/data_clean.csv data/processed/predictors_stack.tif outputs/tuning 0.5,1,2,3,4 L,LQ,LQH outputs/selected_predictors.txt
Rscript skills/species-distribution-modeling/scripts/run_ensemble_sdm.R params.yaml outputs/sdm
```
Background points: `background_n` random cells of the clipped stack, unless `data.background` names a file.
- Written by the scripts: `calibration_results.csv`, `best_model_params.csv` (tuning); `suitability_current.tif`,
  `suitability_binary.tif`, `ensemble_sd.tif`, `cv_performance.csv`, `cv_predictions.csv`, `variable_importance.csv`,
  `response_curves.png`, `prediction_summary.csv`, `ensemble_models.rds`, `sdm_report.md`

For scenarios, prepare one stack per scenario, add the present-day stack as `current.tif`, and project them together:
```bash
Rscript skills/species-distribution-modeling/scripts/prepare_future_layers.R data/processed/predictors_stack.tif data/raw/ssp245_2050 data/spatial/M_area.shp data/scenarios ssp245 2050
cp data/processed/predictors_stack.tif data/scenarios/current.tif
Rscript skills/species-distribution-modeling/scripts/project_scenarios.R outputs/sdm/ensemble_models.rds data/scenarios outputs/projections
Rscript skills/model-validation-and-uncertainty/scripts/extrapolation_risk.R data/processed/predictors_stack.tif data/scenarios/future_stack_ssp245_2050.tif outputs/extrapolation_ssp245_2050
```
- If the stack has a class layer, add its name at the end of `prepare_future_layers.R`, or it is interpolated
- Written by the scripts: `suitability_{scenario}.tif`, `binary_{scenario}.tif`, `scenario_comparison.csv`,
  `scenario_change_map.tif`, `scenario_summary_plot.png`; `mess_layer.tif`, `mop_layer.tif`, `extrapolation_summary.csv`
- The maps are not masked. The agent masks the cells with MESS < 0, or marks them in the figure

### Step 5 — model-validation-and-uncertainty
```bash
Rscript skills/model-validation-and-uncertainty/scripts/validate_sdm.R outputs/sdm/cv_predictions.csv outputs/validation
```
- The script gives AUC, maximum TSS, Boyce index and calibration on the points left out of each fold. With background
  points instead of absences, calibration has no meaning: report the Boyce index
- Uncertainty map: `outputs/sdm/ensemble_sd.tif`
- Written by the script: `performance_metrics.csv`, `calibration_plot.png`
- Done by the agent, if asked: test on independent records, and sensitivity to the predictors or the background

### Step 6 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Distribution model"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the sources, the thinning distance, the calibration area, the background, the predictors kept, the settings and the threshold

---

## Expected Deliverables

- Continuous and binary suitability maps (current and scenarios)
- Model performance table
- Variable importance and response curves
- Uncertainty map
- Package that runs the analysis again

---

## Minimum Data Requirements

- ≥ 30 cleaned occurrence records after thinning (≥ 100 recommended)
- ≥ 3 environmental predictors, ≤ 10 after collinearity reduction
- Study area polygon

---

## Reporting Standard

Follow the **ODMAP protocol** (Zurell et al. 2020) for methods reporting; the agent fills it in from
`skills/species-distribution-modeling/resources/sdm-checklist.md`.

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| AUC in spatial blocks < 0.70 | Poor model, or a species with a broad niche in this area | Look at the response curves; revise predictors, calibration area and coordinates |
| n_occurrences < 30 after thinning | Little data for an SDM | Warn the user; high regularisation; report the uncertainty. Below 10, do not fit |
| MOP = 0 in > 40% of projected area | Severe extrapolation beyond calibration data | Restrict interpretation to the calibration area; say so in the abstract and the figure caption |
| MESS < 0 in core suitable area | Novel environmental combinations in projection | Mask those cells, or mark them in the figure |
| Several MaxEnt settings nearly equal in tuning | Selection uncertainty | Take the simpler one, and say so |
| Selected regularisation at the end of the grid | Grid too narrow | Extend the grid in that direction and tune again |
| AUC on the training data far above AUC in blocks | Overfitting or spatial autocorrelation | Report the AUC in blocks; never the training AUC as validation |
