# Workflow: run-camera-trap-occupancy

**Purpose:** Turn identified camera-trap records into detection histories and estimate occupancy with imperfect detection  
**Skills:** ecological-data-foundation → occupancy-and-detection → model-validation-and-uncertainty → ecological-data-foundation

---

## Trigger

Invoke when the user has camera trap records, already identified to species, and wants to estimate occupancy accounting for imperfect detection.

**Example prompts:**
- "Process my camera trap data and estimate jaguar occupancy in the study area"
- "Build detection histories from camera trap records and run an occupancy model"
- "Estimate puma occupancy from camera trap surveys across 40 stations"

**Not covered:** identification of species in photos, and activity patterns or their overlap between species (use the R
packages `activity` and `overlap`).

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation
No script cleans camera-trap tables; the agent prepares three files, in UTF-8:

| File | Columns |
|---|---|
| `data/processed/records.csv` | `station`, `species`, `datetime` (YYYY-MM-DD HH:MM:SS), optional `camera`; one row per photo |
| `data/processed/stations.csv` | `station`, `setup`, `retrieval`, then the site covariates; one row per station, **also those without photos** |
| `data/processed/problems.csv` | `station`, `from`, `to`: days without operation |

- Use one name per species. Check the clocks of the cameras
- A failure that is not listed is read as absence of the species. Without failures, leave `--problems` out below

### Step 2 — occupancy-and-detection: histories
```bash
Rscript skills/occupancy-and-detection/scripts/camera_history.R data/processed/records.csv data/processed/stations.csv outputs/camera --occasion_days=7 --problems=data/processed/problems.csv
```
- Written by the script: `detection_history_<species>.csv` for each species, `effort.csv` (trap nights),
  `site_covariates.csv`, `independent_records.csv`, `rai.csv`, and `excluded_records.csv` if records were left out
- Events are independent after 30 minutes by default (`--independence_minutes`). This changes events and RAI, hardly the
  0/1 history

### Step 3 — occupancy-and-detection: models
The agent writes `candidate_models.csv` from the hypotheses of the user, before seeing any result:
```
name,p_formula,psi_formula
null,~1,~1
effort,~effort,~1
effort_forest,~effort,~forest_cover
```
```bash
Rscript skills/occupancy-and-detection/scripts/occupancy_analysis.R outputs/camera/detection_history_Puma_concolor.csv outputs/camera/site_covariates.csv outputs/occupancy candidate_models.csv --obs-covs=outputs/camera/effort.csv
```
- Written by the script: `model_selection_table.csv`, `covariate_effects.csv`, `occupancy_estimates.csv`,
  `detection_estimates.csv`, `gof_report.md`. It uses QAICc by itself when ĉ > 1.5
- The test of the fit repeats the model 1,000 times. If it takes many minutes, run `export OMP_NUM_THREADS=1` first
- For a large animal and close cameras, ψ is the share of stations used, not the share of the area occupied

### Step 4 — model-validation-and-uncertainty
Work of the agent, without a script:
- Repeat Steps 2 and 3 with another occasion length (such as 5 and 10 days) in other output folders; compare ψ
- Visits needed to miss the species at an occupied station in less than 5% of cases: log(0.05) / log(1 − p), rounded up
- Write `validation_report.md`, outside `outputs/`

### Step 5 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Camera-trap occupancy"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the occasion length, the independence rule, the closure assumption and the reason for each candidate model

---

## Expected Deliverables

- Detection history and trap nights per station and occasion
- Photos, independent events and RAI per species
- Occupancy (ψ) and detection (p) with 95% CI
- Model selection table, covariate effects and goodness of fit
- Package that runs the analysis again

---

## Minimum Data Requirements

- At least 15 stations (30 or more recommended) with at least 3 occasions each
- Setup and retrieval date of every station
- At least 5 stations with the species

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| Species never recorded | No model can be fitted | Report the trap nights without a record |
| Species at fewer than 5 stations | Estimates are unreliable | Report naive occupancy and effort; do not test covariates |
| Species at every station | Nothing to estimate for ψ | Report naive occupancy and p |
| Many records excluded | Wrong clocks or wrong dates | Correct them before going on |
| Trap nights differ between occasions | Detection depends on effort | Put `~effort` among the candidates |
| Goodness of fit p < 0.05 | Lack of closure or unmodelled variation | Shorter season or other detection covariates; report ĉ |
| RAI compared between species or sites | RAI mixes abundance and detection | Do not read it as abundance; see `skills/occupancy-and-detection/resources/camera-trap-events.md` |
