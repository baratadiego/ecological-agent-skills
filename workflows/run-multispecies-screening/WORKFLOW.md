# Workflow: run-multispecies-screening

**Purpose:** Quick distribution models for a list of species, to decide which ones deserve a full study  
**Skills:** ecological-data-foundation → species-distribution-modeling → predictive-modeling-best-practices → model-validation-and-uncertainty → ecological-data-foundation

---

## Trigger

Invoke when the user has a list of species and wants a fast, comparable first look at their suitable area.

**Example prompts:**
- "Screen these 20 species for distribution modeling"
- "Triagem de 30 espécies ameaçadas: quais têm pouca área adequada?"
- "Which species of this list have enough records for a model?"

**Not covered:** choice of areas for conservation (use `prioritizr` in R). The ranking here says which species to study
first. It is not an extinction risk assessment.

---

## Inputs

| Input | Format | Required |
|---|---|---|
| `species_list.csv` | CSV with the column `scientificName` | Yes |
| `data/raw/rasters/` | One GeoTIFF per predictor | Yes |
| `data/spatial/study_area.shp` | Polygon with CRS, the same for all species | Yes |
| Minimum number of records | Default 30, after thinning | No |
| Minimum AUC | Default 0.7 | No |
| Small area, in km² | No default: ask the user | Yes, for the ranking |

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation: records
```bash
Rscript skills/ecological-data-foundation/scripts/download_from_gbif.R species_list.csv data/raw/gbif
```
This needs the internet. Keep the command out of `commands.sh`: GBIF grows, so a new download gives other records.
- To count only records of your region, add the country code and the years: `... data/raw/gbif BR 1970 2024`
- Written by the script: `occurrences_raw_GBIF_{species}_{date}.csv` and `download_metadata_{species}.txt`, which has what
  is needed to cite the data. Keep one file per species in the folder

### Step 2 — species-distribution-modeling and predictive-modeling-best-practices: one predictor set
Use the same predictors for all species, so that the models can be compared. The agent joins the records of all species:
```bash
mkdir -p data/processed outputs
Rscript -e 'f <- list.files("data/raw/gbif", "^occurrences_raw_GBIF_.*[.]csv$", full.names = TRUE); write.csv(do.call(rbind, lapply(f, function(x) read.csv(x)[c("decimalLongitude", "decimalLatitude")])), "data/processed/all_points.csv", row.names = FALSE)'
Rscript skills/species-distribution-modeling/scripts/stack_and_extract.R data/raw/rasters data/processed/all_points.csv data/spatial/study_area.shp data/processed
Rscript skills/predictive-modeling-best-practices/scripts/collinearity_check.R data/processed/env_matrix.csv outputs 5
```
- Written by the scripts: `data/processed/predictors_stack.tif`, `outputs/selected_predictors.txt`

### Step 3 — species-distribution-modeling and model-validation-and-uncertainty: loop over species
Copy `skills/species-distribution-modeling/resources/params-yaml-template.yaml` to `params.yaml` and choose one set of
settings for all species, without tuning. The agent saves this loop as `screen.sh`:
```bash
# screen.sh: clean, model and validate each species. 30 = minimum number of records, 10 = thinning distance in km
set -euo pipefail
for raw in data/raw/gbif/occurrences_raw_GBIF_*.csv; do
  sp=$(basename "$raw" .csv); sp=${sp#occurrences_raw_GBIF_}; sp=${sp%_*}
  python skills/ecological-data-foundation/scripts/clean_occurrences.py "$raw" "outputs/$sp/records" --thin-km 10
  n=$(Rscript -e 'cat(nrow(read.csv(commandArgs(TRUE)[1])))' "outputs/$sp/records/data_clean.csv")
  if [ "$n" -lt 30 ]; then echo "$sp: $n records, not modelled"; continue; fi
  sed -e "s#^\( *occurrences:\).*#\1 outputs/$sp/records/data_clean.csv#" -e "s#^species:.*#species: ${sp//_/ }#" params.yaml > "data/processed/params_$sp.yaml"
  Rscript skills/species-distribution-modeling/scripts/run_ensemble_sdm.R "data/processed/params_$sp.yaml" "outputs/$sp/sdm" ||
    { echo "$sp: could not be modelled, see the error above"; continue; }
  Rscript skills/model-validation-and-uncertainty/scripts/validate_sdm.R "outputs/$sp/sdm/cv_predictions.csv" "outputs/$sp/validation"
done
```
Then run `bash screen.sh`. Each species takes from some seconds to some minutes, with the size of the rasters.
- Written by the scripts, in `outputs/{species}/`: `records/data_clean.csv`, `records/qa_report.md`;
  `sdm/suitability_current.tif`, `sdm/suitability_binary.tif`, `sdm/cv_performance.csv`, `sdm/prediction_summary.csv`;
  `validation/performance_metrics.csv`
- The maps cover the area where the models were fitted, so there is no extrapolation. For another area or climate, run
  `skills/model-validation-and-uncertainty/scripts/extrapolation_risk.R` first

### Step 4 — Summary table (agent)
No script of the skills does this. The agent saves these lines as `summary.R` and runs `Rscript summary.R`:
```r
min_auc <- 0.7; small_km2 <- 50000   # the second value comes from the user
rows <- lapply(list.dirs("outputs", recursive = FALSE), function(d) {
  f <- file.path(d, "records/data_clean.csv"); if (!file.exists(f)) return(NULL)
  cv <- file.path(d, "sdm/cv_performance.csv"); done <- file.exists(cv)
  n <- nrow(read.csv(f))                                          # after thinning, also outside the study area
  data.frame(species = basename(d), n_records = n,
             n_used = if (done) jsonlite::read_json(file.path(d, "sdm/run_metadata.json"))$parameters$presences else NA,
             auc = if (done) mean(read.csv(cv)$auc_ensemble, na.rm = TRUE) else NA,
             tss = if (done) mean(read.csv(cv)$tss_ensemble, na.rm = TRUE) else NA,
             suitable_km2 = if (done) read.csv(file.path(d, "sdm/prediction_summary.csv"))$suitable_area_km2 else NA)
})
s <- do.call(rbind, rows)
s$result <- ifelse(is.na(s$auc), ifelse(s$n_records < 30, "too few records", "not modelled: see the log"), ifelse(s$auc < min_auc, "model not reliable",
            ifelse(s$suitable_km2 < small_km2, "small suitable area: study first", "larger suitable area")))
write.csv(s[order(s$suitable_km2), ], "outputs/screening_summary.csv", row.names = FALSE)
```
- Written by these lines: `outputs/screening_summary.csv`
- `n_records` counts the clean records, `n_used` those inside the study area. A species with few of them there stops with
  "Too few valid occurrences" and the loop goes on to the next
- Do not rank by area the species with too few records or an unreliable model. They may be the most threatened ones

### Step 5 — ecological-data-foundation: log and export
Put the commands of Steps 2 to 4 in `commands.sh`, with `bash screen.sh` and `Rscript summary.R`. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Screening"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the minimum number of records, the minimum AUC, the small area, the predictors and the settings

---

## Expected Deliverables

- `screening_summary.csv`: records, AUC, TSS and suitable area of each species, and what to do with it
- Suitability maps, continuous and binary, for each species that could be modelled
- Package that runs the analysis again, without the download

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| Fewer than 30 records after thinning, or in `n_used` | Little data | List as "too few records"; suggest field surveys |
| AUC in spatial blocks < 0.7 | Map not reliable | Leave out of the ranking |
| All species with low AUC | Wrong predictors, CRS or coordinates | Check the inputs before blaming the species |
| Species from only one part of the study area | The common area is too large for it | Model it alone, with its own calibration area (`run-sdm-study`) |
| No species under the small area | The limit may not fit this region | Discuss the limit with the user; do not move it to get a result |
| Result used for a decision | Screening is not enough | Run `run-sdm-study` for those species |
