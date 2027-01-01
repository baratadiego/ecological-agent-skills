# Workflow: run-population-viability

**Purpose:** Project a population with matrix models and estimate its extinction risk  
**Skills:** ecological-data-foundation → population-viability-analysis → ecological-data-foundation

---

## Trigger

Invoke when the user wants to project population growth, estimate extinction probability, compute lambda/elasticity, or evaluate a species against IUCN Criterion E.

**Example prompts:**
- "Run a PVA for African elephants using a Lefkovitch matrix"
- "Estimate extinction probability for [species] over the next 100 years"
- "Compute lambda and elasticity for a population with 4 life stages"

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation
No script cleans vital rates; the agent makes `data/processed/vital_rates.csv`: one row per year, with the columns `year`,
`a_i_j` (rate from stage j to stage i) and, if known, `N`. Absent elements are 0.
- Ask which elements are fecundity: individuals of stage 1 at the next census per individual now, not clutch size
- The survival of a stage (stasis plus growth) cannot be above 1
- N, the threshold and the matrix must count the same individuals, for example females only

### Step 2 — population-viability-analysis: mean matrix
```bash
Rscript skills/population-viability-analysis/scripts/matrix_pva.R data/processed/vital_rates.csv outputs/matrix --fecundity a_1_3
```
- Written by the script: `lambda_summary.csv`, `stable_stage.csv`, `sensitivity_elasticity.csv`, `vital_rate_cv.csv`,
  `elasticity_heatmap.png`, `pva_trajectories.png`

### Step 3 — population-viability-analysis: simulation
First the default quasi-extinction at 50 individuals, then extinction for IUCN Criterion E. `NA` takes N from the table.
```bash
Rscript skills/population-viability-analysis/scripts/stochastic_pva.R data/processed/vital_rates.csv outputs/quasi NA 100 1000 50 --fecundity a_1_3
Rscript skills/population-viability-analysis/scripts/stochastic_pva.R data/processed/vital_rates.csv outputs/criterion_e NA 100 1000 1 --fecundity a_1_3 --demographic --gen_time 8
```
- `--gen_time` is the generation time in years; prefer a published value
- `--method years` draws whole observed years. Prefer it with about 10 years or more, when good and bad years affect all
  rates; bad years of the table, catastrophes included, are then repeated
- Written by the script: `stochastic_pva_results.csv`, `extinction_curve.csv`, `iucn_criterion_e.csv`,
  `extinction_curve.png`, `trajectory_plot.png`

### Step 4 — population-viability-analysis: uncertainty
No script varies the rates; the agent writes two more tables, with plausible low and high rates, and repeats Step 3 with
each in other output folders. Report the range of the probability, not one value.

### Step 5 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Population viability"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the source of each rate, the limits of the stages, the fecundity elements, the threshold, the generation time and the method

---

## Expected Deliverables

- λ with 95% CI, sensitivity and elasticity
- Probability of quasi-extinction and of extinction by year, with its range over plausible rates
- Result of IUCN Criterion E
- Package that runs the analysis again

---

## Minimum Data Requirements

- Survival and fecundity for at least 2 stages, in at least 2 years (5 or more recommended). One year allows only Step 2
- Population size
- Generation time; without it, the script computes it from the mean matrix

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| CI of λ includes 1 | Growth and decline are both possible | Say so; do not claim stability |
| CV of a rate > 0.3 | Strong variation between years | Report λ_s and the simulation, not λ alone |
| `iucn_category` = `Not met` | Criterion E is not met | It does not mean Least Concern: Criteria A to D are not evaluated here |
| 2 to 4 years of rates | The variance is hardly known | Report a range over plausible variances, not one probability |
| High elasticity of one rate | λ depends most on it | Discuss whether management can change that rate |
| Catastrophes not in the table | The risk is underestimated | Add years with catastrophes as a scenario, with `--method years`; say that they are assumed |
| Habitat sets a low ceiling | Density dependence is not in the model | Say that the risk is higher than reported |
