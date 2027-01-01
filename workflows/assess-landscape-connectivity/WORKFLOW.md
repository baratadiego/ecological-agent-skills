# Workflow: assess-landscape-connectivity

**Purpose:** Measure how connected a set of habitat patches is for a species, and which patches matter most  
**Skills:** ecological-data-foundation → ecological-impact-assessment → ecological-data-foundation

---

## Trigger

Invoke when the user wants to measure habitat connectivity, rank patches by importance, or compare connectivity between dates.

**Example prompts:**
- "Rank habitat patches by connectivity importance using IIC and dPC"
- "Which forest fragment matters most for a species that disperses 1 km?"
- "How much connectivity was lost between 2000 and 2020?"

**Not covered:** resistance surfaces, least-cost corridors, current flow and pinch points. Use Circuitscape, or
`gdistance` in R. Distances here are straight lines between patch edges.

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation
No script makes the patches; the agent prepares `data/processed/patches.gpkg`, polygons in a projected CRS with a unique
`patch_id`. From a land-cover raster, here with habitat = class 1:
```bash
Rscript -e 'library(terra); p <- patches(rast("data/raw/landcover.tif") == 1, directions = 8, zeroAsNA = TRUE); names(p) <- "patch_id"; writeVector(as.polygons(p), "data/processed/patches.gpkg", overwrite = TRUE)'
```
- Remove patches too small for the species, and say so
- Find the dispersal distance in the literature or in tracking data, and whether it is a median (`--probability 0.5`) or
  near the maximum (`--probability 0.05`)

### Step 2 — ecological-impact-assessment: connectivity
Run a low, a medium and a high dispersal distance, here in metres:
```bash
Rscript skills/ecological-impact-assessment/scripts/connectivity_metrics.R data/processed/patches.gpkg outputs/connectivity_500 --distance 500 --probability 0.5 --landscape_area_ha 12000
Rscript skills/ecological-impact-assessment/scripts/connectivity_metrics.R data/processed/patches.gpkg outputs/connectivity_1000 --distance 1000 --probability 0.5 --landscape_area_ha 12000
Rscript skills/ecological-impact-assessment/scripts/connectivity_metrics.R data/processed/patches.gpkg outputs/connectivity_2000 --distance 2000 --probability 0.5 --landscape_area_ha 12000
```
- `--landscape_area_ha` is the area of the whole landscape. It is needed to compare IIC and PC between dates or areas
- Written by the script: `connectivity_metrics.csv` (IIC, PC, equivalent connected area) and `patch_importance.csv`
  (dIIC and dPC of each patch)
- Written by the agent: a table with the rank of each patch at the three distances, and a map of dPC if asked
- Read `skills/ecological-impact-assessment/resources/connectivity-indices.md` before interpreting

### Step 3 — ecological-impact-assessment: fragmentation (optional)
```bash
python skills/ecological-impact-assessment/scripts/fragmentation_analysis.py data/raw/landcover.tif 1 outputs/fragmentation
```
- Written by the script: `fragmentation_metrics.csv`

### Step 4 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Landscape connectivity"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the source of the dispersal distance, its probability, the smallest patch kept and the landscape area

---

## Expected Deliverables

- Connectivity of the landscape at three dispersal distances
- Rank of the patches by dPC, and whether it holds at the three distances
- Package that runs the analysis again

---

## Minimum Data Requirements

- Polygons of the patches, or a land-cover map with the habitat class
- Dispersal distance of the species, in metres

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| The order by dPC follows the order by area | Patch area dominates the index | Say so; connectivity adds little to the ranking |
| The rank changes between distances | The ranking depends on an uncertain value | Report the three ranks; do not present one as final |
| No published dispersal distance | Value from expert opinion | Widen the range, and say that it is an opinion |
| Comparison between dates | IIC and PC depend on the landscape area | Use the same `--landscape_area_ha`, distance and probability; compare the change of ECA with the change of area |
| Many hundreds of patches | Slow: 300 take seconds, 1,000 take minutes | Remove very small patches, and say so |
| Roads or rivers stop the species | Straight-line distances ignore them | Not covered; use Circuitscape or least-cost paths |
