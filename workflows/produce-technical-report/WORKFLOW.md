# Workflow: produce-technical-report

**Purpose:** Write a technical report from the results of a finished analysis  
**Skills:** ecological-data-foundation → biostatistics-workbench

---

## Trigger

Invoke when the user wants to generate a structured technical report from the outputs of a completed analysis.

**Example prompts:**
- "Write a technical report from the SDM results"
- "Generate a methods and results section based on these outputs"
- "Produce the final impact assessment report"

---

## Prerequisites

At least one other workflow has been completed. Use what exists, and say what is missing:
- `outputs/`: the tables and figures
- `decision_log.md` and `data_provenance.md`
- `report/`: `commands.sh`, `metadata.csv`, `packages.bib`, `rerun_check.csv`, from the last step of the other workflow

---

## Steps

No script writes the report: every text below is work of the agent. Take every number from a file, never from memory.

### Step 1 — ecological-data-foundation: is the analysis confirmed?
If `report/` does not exist, save the commands that were run in `commands.sh` and make it:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Technical report"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
If it exists, check that the results are still the recorded ones:
```bash
md5sum -c report/checksums.md5
```
- Written by the scripts: `report/analysis.Rmd`, `report/analysis.html`, `report/rerun_check.csv`, `report/checksums.md5`
- Name in the report the files marked `not compared` in `rerun_check.csv`

### Step 2 — Inventory (agent)
- List the tables, maps and figures, and the command that wrote each one (`report/commands.sh`)
- Read the decisions and the data sources. Ask the user for what is missing; do not guess a source, date or licence

### Step 3 — Methods (agent)
- Data sources, cleaning, analysis, validation and uncertainty, from `decision_log.md` and `report/metadata.csv`
- Software and versions, from `report/metadata.csv`; citations from `report/packages.bib`
- Follow the standard of the table below

### Step 4 — biostatistics-workbench: Results (agent)
- Order: data summary, model performance, main findings, uncertainty
- Give estimate, 95% CI, test statistic, p-value and effect size. See
  `skills/biostatistics-workbench/resources/effect-size-reference.md`
- Cite each table and figure in the text

### Step 5 — Discussion (agent)
- Interpret in ecological context; separate what the data show from what is suggested
- State limits and uncertainty; give management implications only if the user asked for them

### Step 6 — Final check (agent)
- [ ] Every number matches its file
- [ ] Figures and tables numbered, with captions
- [ ] Data and code availability statement
- [ ] Software and data citations
- [ ] The references exist: check each DOI

Save the report outside `outputs/`, for example as `technical_report.md` or `.docx`.

---

## Report Template Structure

```
1. Introduction
2. Methods
   2.1 Study area
   2.2 Data sources
   2.3 Data preparation
   2.4 Analysis
   2.5 Validation and uncertainty
3. Results
   3.1 Data summary
   3.2 Model performance
   3.3 Main findings
   3.4 Uncertainty
4. Discussion
5. Conclusions
6. References
Appendix: how to run the analysis again
```

---

## Reporting Standards Reference

| Analysis type | Standard |
|---------------|---------|
| SDM | ODMAP (Zurell et al. 2020, Ecography) |
| Occupancy | MacKenzie et al. (2018), textbook |
| Community ecology | PERMANOVA with PERMDISP, permutations and dissimilarity; stress with every NMDS |
| Impact assessment | The rules of the country or of the licensing agency |

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| `rerun_check.csv` has `DIFFERENT` or `NOT RECOMPUTED` | The numbers are not confirmed | Find the cause before writing; see the decision points of `ecological-data-foundation` |
| A decision is not in the log | Undocumented choice | Ask the user; write "not recorded" if unknown |
| Results change with another seed | Simulation error is not small | Report the seed and the range |
| Unpublished dataset | Incomplete citation | Write a data availability statement with the user |
| Methods too long for the journal | Too much detail in the main text | Move parameters to the supplement; use the ODMAP table for SDMs |
| Prediction without uncertainty | Too confident | Always give the two together |
