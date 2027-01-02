---
name: species-distribution-modeling
description: "Runs the complete species distribution modeling (SDM/ENM) pipeline: occurrence preparation, predictor rasters (clip, align, stack, extract at points), model fitting (MaxEnt, ensemble), thresholding, projection under climate scenarios, and interpretation. Use this skill when the user mentions habitat suitability, niche modeling, MaxEnt, biomod2, potential distribution, range maps, suitable area mapping, climate projections, invasion risk, range shift analysis, suitability mapping, ENM, ecological niche model, calibration area definition, a predictor stack, WorldClim or CHELSA layers, raster clipping or resampling, or extraction of raster values at points."
skill_version: 2.0.0
maturity: core
---

# Skill: species-distribution-modeling

**Domain:** SDM · ENM · MaxEnt · Ensemble · Projection  
**Phase:** 2 — Modeling  
**Used by:** run-sdm-study, run-multispecies-screening, build-fire-risk-map

---

## Purpose

Guides the agent through the complete species distribution / ecological niche modeling pipeline: from occurrence and predictor preparation to model fitting, ensemble building, thresholding, projection, and interpretation.

---

## When to Invoke

- Modeling the potential or realised distribution of one or more species
- Projecting distributions under climate or land-use scenarios
- Comparing niche overlap between taxa or time periods
- Assessing invasion risk
- Preparing predictor rasters: clipping, aligning to one grid, stacking, reading values at points

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Occurrence records (cleaned) | CSV UTF-8 with `decimalLongitude`, `decimalLatitude` (WGS84). One species per model: if the file has several in `species` or `scientificName`, set `species` in `params.yaml` | Yes |
| Environmental predictors | Folder of GeoTIFF layers, or a stack already made | Yes |
| Study area / calibration area | SHP, GPKG: polygons with CRS | Yes, used to clip the predictors |
| Future/alternative scenario rasters | GeoTIFF | Optional |
| Background / pseudo-absence points | CSV | Optional; without it, `background_n` raster cells are sampled |

---

## Outputs

| Output | Description |
|--------|-------------|
| `predictors_stack.tif` | Predictors clipped to the study area, one named band each, in physical units |
| `points_with_env.csv`, `env_matrix.csv` | Points with the predictor values of their cell, and the values alone; the second is the input of `collinearity_check` |
| `suitability_current.tif` | Continuous suitability map (current) |
| `suitability_binary.tif` | Thresholded binary map |
| `suitability_{scenario}.tif` | Projected map per scenario, with its `binary_{scenario}.tif` |
| `ensemble_sd.tif` | Uncertainty (SD across algorithms) |
| `cv_performance.csv` | AUC and TSS in each cross-validation fold |
| `cv_predictions.csv` | Predictions for the points left out of each fold; input of `validate_sdm` |
| `variable_importance.csv` | Loss of AUC when each predictor is shuffled, per algorithm |
| `response_curves.png` | Marginal response per predictor |
| `sdm_report.md` | Full methodological narrative |

---

## Steps

### 1. Occurrence Curation
- Apply spatial thinning to reduce sampling bias (minimum distance = target resolution)
- Split into calibration and evaluation partitions using spatial blocks
- Report final occurrence count after thinning

### 2. Background / Pseudo-absence Sampling
- Sample background within the calibration area (or a bias-corrected version)
- Number: for MaxEnt, GLM and GAM, 10,000 cells (`background_n`), or all cells if there are fewer; in GLM and GAM give
  presences and background the same total weight. BRT and RF do better with as many background points as presences,
  averaged over several runs (Barbet-Massin et al. 2012, doi:10.1111/j.2041-210X.2011.00172.x). The scripts use one background for all algorithms. Document the choice
- For pseudo-absence methods: apply geographic or environmental constraints

### 3. Predictor Stack and Selection
- Run `stack_and_extract` with the calibration area; read the counts of points without a value in its log
- Apply `predictive-modeling-best-practices` skill for collinearity reduction
- Prefer ecologically justified predictor subsets over data-driven selection alone
- Document final predictor set and sources

### 4. Algorithm Selection
- Run minimum 3 algorithms for ensemble:
  - MaxEnt (presence-background)
  - BRT / GBM (presence-absence or presence-background)
  - Random Forest
  - GLM (baseline)
- Additional: SVM, ANN, GAM as needed

### 5. Model Fitting and Tuning
- Tune regularisation/complexity per algorithm using spatial CV
- Store all tuned model objects and parameters

### 6. Ensemble Building
- Combine algorithms using weighted average (weights = TSS or AUC per algorithm)
- Report ensemble weights
- Compute ensemble SD as uncertainty layer

### 7. Thresholding
- Apply chosen threshold to produce binary map
- Report area predicted suitable (km²) above threshold

### 8. Projection
- Project ensemble to future/alternative scenarios
- Mask extrapolation areas (MESS or ExDet) to flag novel environments
- Report change in suitable area between current and projected

### 9. Interpretation
- Identify the 3 most important predictors
- Describe response curve shapes in ecological terms
- Flag any ecologically implausible responses
- Discuss model limitations and transferability

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `Rscript scripts/stack_and_extract.R <raster_dir> <points_csv> <study_area_shp> <output_dir> [reference_layer] [categorical_layers]`<br>`python scripts/stack_and_extract.py <raster_dir> <points_csv> <study_area_shp> <output_dir> [reference_layer] [categorical_layers]` | Clips every layer of a folder to the study area, stacks them and reads the cell values at the points. Give a layer name as `reference_layer` to align layers on different grids. Same values in R and Python | `predictors_stack.tif`, `points_with_env.csv`, `env_matrix.csv` |
| `Rscript scripts/run_ensemble_sdm.R <params_yaml> <output_dir>` | Fits MaxEnt, BRT and random forest with spatial cross-validation, builds the ensemble and maps current suitability | `suitability_current.tif`, `suitability_binary.tif`, `ensemble_sd.tif`, `cv_performance.csv`, `cv_predictions.csv`, `variable_importance.csv`, `response_curves.png`, `prediction_summary.csv`, `ensemble_models.rds`, `sdm_report.md`, `run_metadata.json` |
| `python scripts/sdm_pipeline.py <params_yaml> <output_dir>` | Same in Python, without response curves. MaxEnt needs `elapid` | `suitability_current.tif`, `suitability_binary.tif`, `ensemble_sd.tif`, `cv_performance.csv`, `cv_predictions.csv`, `variable_importance.csv`, `prediction_summary.csv`, `ensemble_models.pkl`, `sdm_report.md`, `run_metadata.json` |
| `Rscript scripts/tune_maxnet.R <occurrences_csv> <predictor_stack_tif> <output_dir> [rm_values] [fc_values] [selected_predictors_txt] [--species="Genus epithet"]` | Compares MaxEnt settings (regularisation x feature classes) with spatial blocks; copy the best into `params.yaml`. `--species` only for a file with several species | `calibration_results.csv`, `best_model_params.csv`, `calibration_plot.png` |
| `Rscript scripts/predict_distribution.R <model_rds> <predictor_stack_tif> <output_dir> [threshold_method] [scenario_label]` | Projects a fitted ensemble to other layers, with MESS | `suitability_{label}.tif`, `binary_{label}.tif`, `uncertainty_{label}.tif`, `mess_{label}.tif`, `prediction_summary.csv` |
| `python scripts/predict_distribution.py <model_pkl> <predictor_tif> <output_dir> [--threshold P10] [--scenario current]` | Same for the `.pkl` of sdm_pipeline.py | `suitability_{label}.tif`, `binary_{label}.tif`, `uncertainty_{label}.tif`, `mess_{label}.tif`, `prediction_summary.csv` |
| `Rscript scripts/prepare_future_layers.R <current_stack_tif> <future_layers_dir> <study_area_shp> <output_dir> [ssp_label] [year_label] [categorical_layers]` | Aligns future layers to the current stack, by the same rule as `stack_and_extract`. Name class layers (land cover, soil) in `categorical_layers`, as they are named in the current stack; otherwise they are interpolated | `future_stack_{ssp}_{year}.tif` |
| `Rscript scripts/project_scenarios.R <model_rds> <scenarios_dir> <output_dir> [threshold_from_csv]` | Projects to every stack in a folder (`{ssp}_{year}.tif` or `future_stack_{ssp}_{year}.tif`) and compares the areas | `scenario_comparison.csv`, `scenario_change_map.tif`, `scenario_summary_plot.png`, `suitability_{scenario}.tif`, `binary_{scenario}.tif` |

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|-----------|-----------|-------------------|
| `stack_and_extract` stops: layers with another CRS, extent or resolution | Layers from different sources | Give `reference_layer` (usually the coarsest important layer) and name class layers in `categorical_layers` |
| A predictor holds class codes (land cover, soil type) | The models read every layer as a number | Use the proportion of each class in the cell, one layer per class |
| A script stops: "no species was chosen in a file with several" | The occurrence file holds more than one species | Set `species` in `params.yaml` (`--species=` in `tune_maxnet.R`) and run each species separately; never pool them |
| Points without a value, "in an edge cell" | The cell centre is outside the study area | Widen the area by one cell if these records matter; otherwise report how many were lost |
| n_occurrences < 10 | Insufficient data for reliable model fitting | Do not fit model; use literature-based range map with explicit caveat |
| 10 ≤ n_occurrences < 30 | Low sample size — model may be unreliable | Proceed with caution; apply high regularisation (RM ≥ 2); report uncertainty |
| AUC_test < 0.7 | Potentially poor discriminative ability, OR a species that uses most of the area | **First, diagnose the cause:** (1) Plot marginal response curves — if presences span most of the available gradient, low AUC may reflect ecological reality (generalist species), NOT a poor model. Document as "generalist species; AUC expected to be low". (2) If presences cluster in a narrow range and AUC is still low, the model is genuinely poor — revise predictor set, expand calibration grid, check coordinate quality and spatial autocorrelation. See: Lobo et al. 2008 (Glob. Ecol. Biogeogr.), Warren & Seifert 2011 |
| Cells with MOP = 0 or MESS < 0 | At least one predictor outside its calibration range | Mask them in the final map and report their share. Above 30% the extrapolation is severe: follow `extrapolation-risk-guide.md` of `model-validation-and-uncertainty` |
| ΔAICc between top models < 2 | Top model is not clearly best | Use ensemble of top models; report Akaike weights alongside mean suitability map |

---

## Key Decisions to Document

- Source, version and units of the predictors; reference grid and class layers
- Spatial thinning distance
- Calibration area definition method
- Background sampling strategy
- Algorithm set and tuning ranges
- Ensemble weighting method
- Threshold selection method
- MESS/ExDet extrapolation masking

---

## Tools and Libraries

**Scripts:** `terra`, `sf`, `maxnet`, `gbm`, `randomForest`, `blockCV`, `ENMeval` (R); `rasterio`, `geopandas`, `scikit-learn`, `elapid` (Python)  
**Other algorithms (agent):** `biomod2` (R)

---

## Resources

- `resources/sdm-decision-guide.md` — each decision with why, how and references; read it before Step 1
- `resources/raster-preparation.md` — climate layers, units, resampling, CRS for areas and distances
- `resources/params-yaml-template.yaml` — copy to `params.yaml`: input of `run_ensemble_sdm.R` and `sdm_pipeline.py`
- `resources/sdm-checklist.md` — SDM reporting checklist (based on ODMAP protocol)
- `resources/calibration-area-guide.md` — M area selection methods
- `resources/algorithm-comparison.md` — algorithm strengths and limitations
- `resources/maxent-calibration-guide.md` — choice of MaxEnt settings with `tune_maxnet.R`
- `resources/climate-scenario-preparation.md` — sources, scenarios and preparation of future layers
- `examples/example-prompts.md` — example requests. With real data: `examples/sdm/bradypus_real/`, in the repository

---

## Critical Caveats

> **Suitability ≠ probability of occurrence.**
> The continuous output (`suitability_current.tif`) is an *index of relative environmental
> suitability*, not a probability.  Do not label outputs as "probability of presence" in
> reports, maps, or captions.  Use terms such as "habitat suitability index" or
> "climatic suitability score".

> **Bounding-box clip ≠ study area mask.**
> Clipping rasters by a rectangular bounding box (e.g., `-75,-35` to `-30,6`) does **not**
> restrict predictions to a political boundary or ecological region.  If results must be
> restricted to a specific territory (e.g., Brazil), load a vector polygon
> (`st_read()` / `gpd.read_file()`) and mask the raster to that geometry before any
> further analysis.  Failure to do so will inflate apparent suitable area and may
> produce ecologically misleading maps.

> **Demo / synthetic predictors.**
> If predictors were generated by a mock script rather than downloaded from WorldClim,
> CHELSA, or another validated source, all model outputs are for pipeline demonstration
> only.  Do not report metrics (AUC, TSS) or suitable area figures as if they describe
> real species ecology.  Replace synthetic predictors before any scientific use.

---

## Notes

- Follow the ODMAP reporting standard (Overview, Data, Model, Assessment and Prediction; Zurell et al. 2020, doi:10.1111/ecog.04960)
- Always mask predictions to the calibration area unless explicitly projecting to novel regions
- Climate projections should use multiple GCMs and report uncertainty across models
- Use Python 3.11 to 3.13; later versions are not supported yet
- No script downloads climate layers or processes satellite images: use the R package `geodata`, or Google Earth Engine
