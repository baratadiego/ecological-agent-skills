# Workflow: analyze-environmental-change

**Purpose:** Test trends and find unusual values in environmental series, and measure change between two land-cover maps  
**Skills:** ecological-data-foundation → biostatistics-workbench → ecological-impact-assessment → ecological-data-foundation

---

## Trigger

Invoke when the user wants to analyse temporal trends in environmental conditions (NDVI, rainfall, temperature, habitat area) over years to decades.

**Example prompts:**
- "Is NDVI rising or falling at my monitoring sites in the Pantanal?"
- "Which months were drier than normal for the season?"
- "How much did forest area and patch size change between 2000 and 2020?"

**Not covered:** breakpoints and recovery time (use `bfast` in R), trend maps per pixel, and downloads from Google Earth
Engine. Export the series from Earth Engine as a table, and start at Step 1.

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation
No script prepares series; the agent makes one table per variable, `data/processed/ndvi_by_site.csv`, with the columns
`date`, `site` and `ndvi` and one row per month and site.
- From rasters, average the cells of each site or zone for each date (`terra::extract`), after masking clouds
- Check units, and note changes of sensor: a new sensor can look like a trend. Leave gaps empty; do not fill them

### Step 2 — biostatistics-workbench
```bash
python skills/biostatistics-workbench/scripts/trend_analysis.py data/processed/ndvi_by_site.csv outputs/trend --value ndvi --period 12 --site site
```
One value per month and site. The script runs a seasonal Kendall test corrected for autocorrelation, gives the Sen slope
per year with its 95% CI, and compares each value with the same month of the other years.
- `--period` is the number of values per year. Leave out `--site` when there is one series
- With several sites report `p_fdr`; with one, `p_corrected`. Read the `note` column and
  `skills/biostatistics-workbench/resources/trend-rules.md`
- Written by the script: `trend_results.csv`, `anomalies.csv`, `trend_plot.png`

### Step 3 — ecological-impact-assessment (only with land-cover maps of two dates)
```bash
python skills/ecological-impact-assessment/scripts/fragmentation_analysis.py data/raw/landcover_2000.tif 1 outputs/fragmentation_2000
python skills/ecological-impact-assessment/scripts/fragmentation_analysis.py data/raw/landcover_2020.tif 1 outputs/fragmentation_2020
```
The second argument is the code of the habitat class. Both maps need the same classes, grid and method.
- Written by the script: `fragmentation_metrics.csv` for each date
- Written by the agent: the table of differences, and `impact_synthesis.md` with possible causes. A trend does not show
  its cause; for the effect of an event, use the workflow `assess-ecological-impact`

### Step 4 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Environmental change"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the source and version of the data, the period, the baseline years and the gaps

---

## Expected Deliverables

- Trend per site: slope per year with 95% CI, corrected p-value, plot
- Table of anomalies per season
- Habitat area and patch metrics for each date, if there are two maps
- Package that runs the analysis again

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| Fewer than 10 values or 4 years | Too short; the script does not test it | Describe the values only |
| Fewer than 60 values | Autocorrelation is poorly estimated, and the test finds too many trends | Report the slope and its CI with this caution |
| `note` column not empty | Problem in that series | Report the note with the result |
| No trend detected but the plot suggests one | High variation between years | Report `p_corrected` and the slope with its CI; do not pre-whiten by hand |
| Long gaps in one season | The season weighs less in the test | Report the gaps; do not fill them before the test |
| The level changes when the sensor changes | Artefact | Analyse each sensor separately, or use a harmonised product |
| The user asks when the change happened | Breakpoint question | Not computed here; use `bfast` |
