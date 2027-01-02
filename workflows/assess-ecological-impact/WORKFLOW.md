# Workflow: assess-ecological-impact

**Purpose:** Estimate the ecological effect of a disturbance or land-use change  
**Skills:** ecological-data-foundation → ecological-impact-assessment → biostatistics-workbench → model-validation-and-uncertainty → ecological-data-foundation

---

## Trigger

Invoke when the user wants to evaluate the impact of a disturbance (deforestation, fire, infrastructure, agriculture) on ecological indicators.

**Example prompts:**
- "Assess the impact of the road construction on bird richness using BACI"
- "Quantify habitat loss and fragmentation from sugarcane expansion"
- "Did bird abundance fall at the burnt sites after the 2020 fire?"

**Not covered:** ecosystem services such as carbon, water or pollination (use InVEST). A carbon stock measured in field
plots can be the response in Step 2.

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation
No script prepares survey tables; the agent makes `data/processed/baci_data.csv`, one row per site and survey:

| Column | Content |
|---|---|
| `site` | Site id |
| `period` | `before` or `after` |
| `treatment` | `control` or `impact` |
| `year` | Number; needed for the test of the trends before the impact |
| `abundance` | The indicator, one column each |

Without surveys before the disturbance this is not a BACI: use a GLM of `biostatistics-workbench` and claim less.

### Step 2 — ecological-impact-assessment: BACI
```bash
Rscript skills/ecological-impact-assessment/scripts/baci_analysis.R data/processed/baci_data.csv abundance outputs/baci
```
- Written by the script: `baci_results.csv`, `parallel_trends.csv`, `baci_plot.png`
- Read `parallel_trends.csv` first. If the trends already differed, report an observed difference, not an effect

### Step 3 — ecological-impact-assessment: landscape (if there are maps)
```bash
python skills/ecological-impact-assessment/scripts/fragmentation_analysis.py data/raw/landcover_before.tif 1 outputs/fragmentation_before
python skills/ecological-impact-assessment/scripts/fragmentation_analysis.py data/raw/landcover_after.tif 1 outputs/fragmentation_after
```
The second argument is the code of the habitat class.
- Written by the script: `fragmentation_metrics.csv` for each date
- Connectivity before and after: see the workflow `assess-landscape-connectivity`
- Pressure map, if asked: written by the agent from `skills/ecological-impact-assessment/resources/pressure-index-template.md`

### Step 4 — biostatistics-workbench
The BACI output already has the effect with its CI. This step is work of the agent:
- Check the residuals of the model (`DHARMa` in R)
- With several indicators, correct the p-values (`p.adjust(p, "BH")`)

### Step 5 — model-validation-and-uncertainty
Work of the agent, without a script: repeat Step 2 without each control site in turn and compare the estimates. Write
`validation_report.md` outside `outputs/`.

For a follow-up study, compute the sites needed. The arguments are the smallest effect that matters (in units of the
indicator), sites per group, surveys per site (before plus after), alpha, and the two variances found or expected:
```bash
Rscript skills/ecological-impact-assessment/scripts/power_analysis_baci.R outputs/power 15 10 6 0.05 200 100
```
- Written by the script: `power_summary.csv`, `power_curves.png`, `minimum_n_recommendation.md`

### Step 6 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Ecological impact"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the choice of control sites, the date of the impact, the result of the trend test and the action taken

---

## Expected Deliverables

- BACI effect with 95% CI, and the test of the trends before the impact
- Habitat area and patch metrics before and after, if there are maps
- `impact_synthesis.md`: size of the impact (none, minor, moderate, major, critical) with the reasons (written by the agent)
- Package that runs the analysis again

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| BACI effect not significant | Effect not detected; this does not show that there is none | Report the effect with its 95% CI and say which effects the data cannot exclude. Do not compute power from the observed effect |
| Trends before the impact differ | The BACI assumption fails | Do not call it a causal effect; consider covariates or a synthetic control |
| One impact site | No replication of the impact | The script gives the estimate without a p-value; report it so |
| No individuals in a whole group and period | The effect cannot be estimated on the log scale; the script gives NA | Report the counts as complete absence, not as lack of effect |
| One survey before the impact | The trends cannot be tested | State the limit |
| Small effect with p < 0.05 | Significant but perhaps not important | Compare it with the smallest effect that matters to the user |
| The estimate changes without one control site | The result rests on that site | Report the range |
| The model does not converge | Too few data for the random effects | Average the surveys of each site and period, and compare the changes between groups (agent) |
