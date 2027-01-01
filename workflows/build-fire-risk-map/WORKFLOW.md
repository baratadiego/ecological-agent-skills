# Workflow: build-fire-risk-map

**Purpose:** Map where conditions resemble those of recorded fires, from fire records and predictor layers that the user prepares  
**Skills:** ecological-data-foundation → species-distribution-modeling → predictive-modeling-best-practices → model-validation-and-uncertainty → ecological-impact-assessment → ecological-data-foundation

---

## Trigger

Invoke when the user wants to map fire susceptibility, or how the risk of fire varies within a landscape.

**Example prompts:**
- "Build a fire risk map for the Cerrado"
- "Which parts of the park are most similar to the places that burnt?"
- "Map fire susceptibility from climate, slope, vegetation and distance to roads"

**What the map is:** the scripts are those of species distribution models, with fires in place of records of a species.
The result is an index from 0 to 1 of relative susceptibility, **not the probability of a fire**, and it has no date. It
does not forecast the next season, and does not replace a fire danger index based on weather, such as the Canadian FWI.

**Not covered:** download of fire records or predictors, drought indices (SPI), and maps of fire frequency. For a trend in
the number of fires or in rainfall, use the workflow `analyze-environmental-change`.

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation
The user obtains the fire records, for example from NASA FIRMS or INPE BDQueimadas. The agent makes
`data/raw/fires.csv`, without a script:
- Columns `species` (always `fire`), `decimalLongitude`, `decimalLatitude`, `eventDate`
- Keep high-confidence detections and the years of the study; remove permanent heat sources (factories, volcanoes)
- Put the last years aside in `data/raw/fires_test.csv`, same columns, for Step 5

```bash
python skills/ecological-data-foundation/scripts/clean_occurrences.py data/raw/fires.csv data/processed --thin-km 2
```
Satellites record one fire many times, so thin to at least the size of the predictor cells. Use this Python version: the R
version also removes points near towns and institutions, where fires are real.
- Written by the script: `data_clean.csv`, `flagged_records.csv`, `thinned_records.csv`, `qa_report.md`

### Step 2 — species-distribution-modeling: predictors
The user or the agent prepares one GeoTIFF per predictor in `data/raw/rasters`: for example dry-season rainfall, maximum
temperature, slope, NDVI, distance to roads. Distances and slope are computed beforehand (`terra`, QGIS).
```bash
Rscript skills/species-distribution-modeling/scripts/stack_and_extract.R data/raw/rasters data/processed/data_clean.csv data/spatial/burnable_area.shp data/processed
```
- The polygon must hold only land that can burn. With water, cities or bare rock inside, the model looks better than it is
- Layers on different grids: add the name of the reference layer as a fifth argument
- The model reads every layer as a number. Give land cover as one layer per class with its proportion, never as class codes
- Do not use a layer measured after the fires, such as NDVI of burnt land: it describes the result, not the cause
- Written by the script: `predictors_stack.tif`, `points_with_env.csv`, `env_matrix.csv`

### Step 3 — predictive-modeling-best-practices
```bash
Rscript skills/predictive-modeling-best-practices/scripts/collinearity_check.R data/processed/env_matrix.csv outputs 5
```
- Written by the script: `selected_predictors.txt`, `vif_results.csv`, `high_correlation_pairs.csv`, `collinearity_report.csv`

### Step 4 — species-distribution-modeling: model and map
Copy `skills/species-distribution-modeling/resources/params-yaml-template.yaml` to `params.yaml`. Its paths already match
Steps 2 and 3; set `cv_block_size_km` larger than a fire and the distance over which conditions are alike.
```bash
Rscript skills/species-distribution-modeling/scripts/run_ensemble_sdm.R params.yaml outputs/fire
```
- Written by the script: `suitability_current.tif` (the index), `suitability_binary.tif`, `ensemble_sd.tif` (disagreement
  between algorithms), `cv_performance.csv`, `cv_predictions.csv`, `variable_importance.csv`, `response_curves.png`,
  `prediction_summary.csv`, `sdm_report.md`. The report uses the words of species models: do not copy it as it is

### Step 5 — model-validation-and-uncertainty
```bash
Rscript skills/model-validation-and-uncertainty/scripts/validate_sdm.R outputs/fire/cv_predictions.csv outputs/validation
```
- Written by the script: `performance_metrics.csv`, `calibration_plot.png`. Report AUC, TSS and the Boyce index. Background
  points are not places without fire, so calibration has no meaning here

Check with the later fires: no script does it. The agent saves these lines as `later_fires.R` and runs
`Rscript later_fires.R`:
```r
library(terra)
map   <- rast("outputs/fire/suitability_current.tif")
later <- vect(read.csv("data/raw/fires_test.csv"), geom = c("decimalLongitude", "decimalLatitude"), crs = "EPSG:4326")
value <- na.omit(extract(map, project(later, crs(map)))[, 2])
limit <- global(map, quantile, probs = 0.75, na.rm = TRUE)[1, 1]
write.csv(data.frame(fires = length(value), share_in_top_quarter = mean(value > limit)),
          "outputs/validation/later_fires.csv", row.names = FALSE)
```
- Written by these lines: `later_fires.csv`, the share of the later fires in the quarter of the map with the highest
  index. A map without information gives about 0.25

### Step 6 — ecological-impact-assessment: classes
No script makes classes. The agent saves these lines as `fire_classes.R` and runs `Rscript fire_classes.R`:
```r
library(terra)
map    <- rast("outputs/fire/suitability_current.tif")
limits <- unlist(global(map, quantile, probs = 1:3 / 4, na.rm = TRUE))
class  <- classify(map, cbind(c(-Inf, limits), c(limits, Inf), 1:4))   # 1 = lowest, 4 = highest
writeRaster(class, "outputs/fire/fire_classes.tif", overwrite = TRUE, datatype = "INT1U")
```
- Written by these lines: `fire_classes.tif`. Each class holds about a quarter of the map: the classes rank places and do
  not measure danger
- Written by the agent, if asked: area of each class per land-cover type or protected area (`terra::zonal` on
  `terra::cellSize`), and use of the map as one layer of a pressure index
  (`skills/ecological-impact-assessment/resources/pressure-index-template.md`)

### Step 7 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Fire susceptibility"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the source and years of the fires, the confidence kept, the thinning distance, the land left out and the date of each predictor

---

## Expected Deliverables

- Map of relative fire susceptibility (0 to 1), with its four classes
- Map of the disagreement between algorithms
- Performance in spatial blocks, and the check with later fires
- Importance and response curves of the predictors
- Package that runs the analysis again

---

## Minimum Data Requirements

- At least 30 fires after thinning, and later fires for the check
- Three or more predictor layers, and a polygon of the land that can burn

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| The user wants a forecast or a probability | This method gives neither | Say so. A forecast needs daily weather (FWI); a probability needs burnt and unburnt cells per year |
| Few fires left after thinning | Few independent fires | Use more years; do not reduce the distance below the cell size |
| AUC in blocks < 0.7, or later fires near 0.25 | The map hardly tells burnt places from the rest | Do not use it for decisions; look for better predictors |
| The high class follows roads or towns | May be ignition by people, or easier detection | Report both readings |
| Predictors from years other than the fires | Conditions may have changed | Give the date of each layer; prefer averages of the same years |
| High `ensemble_sd` where the index is high | The algorithms disagree where it matters | Show both maps together |
