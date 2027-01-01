# Workflow: analyze-community-structure

**Purpose:** Compare species composition and diversity between groups of sites or along gradients  
**Skills:** ecological-data-foundation → community-ecology-ordination → biostatistics-workbench → model-validation-and-uncertainty → ecological-data-foundation

---

## Trigger

Invoke when the user wants to describe or compare species assemblages across sites, treatments, or gradients.

**Example prompts:**
- "Compare bird community composition between forest and pasture sites"
- "Ordinate plant communities along an elevational gradient"
- "Identify indicator species for each land use type"

---

## Steps

Run the commands from the project root, with `skills/` standing for the folder that holds the skills. File names and
numbers are examples. Each step separates what a script writes from what the agent does without a script.

### Step 1 — ecological-data-foundation
No script cleans a species matrix; the agent prepares two tables and checks names, ids, blanks and negative values.

| File | Layout |
|---|---|
| `data/processed/species_site_matrix.csv` | One row per site, site id first, one column per species |
| `data/processed/site_metadata.csv` | One row per site, the same site id first, a column `group`, and the gradients |

If sampling effort differs between sites, standardise or rarefy before Step 2.

### Step 2 — community-ecology-ordination
```bash
Rscript skills/community-ecology-ordination/scripts/community_analysis.R data/processed/species_site_matrix.csv data/processed/site_metadata.csv outputs/community
```
- Written by the script: `diversity_metrics.csv`, `bray_curtis_matrix.csv`, `nmds_scores.csv`, `ordination_plot.png`,
  `cluster_dendrogram.png`, `permanova_results.csv`, `permdisp_results.csv`, `permdisp_distances.csv`
- Done by the agent, if asked: rarefaction and SIMPER (`vegan`), turnover and nestedness (`betapart`), indicator
  species (`indicspecies`)
- The Python version, with the same arguments, gives a PCoA instead of the NMDS

### Step 3 — biostatistics-workbench
Model alpha diversity against the gradients of the metadata.
```bash
Rscript -e 'write.csv(merge(read.csv("outputs/community/diversity_metrics.csv"), read.csv("data/processed/site_metadata.csv")), "data/processed/diversity_with_metadata.csv", row.names = FALSE)'
Rscript skills/biostatistics-workbench/scripts/glm_pipeline.R data/processed/diversity_with_metadata.csv richness outputs/alpha --predictors group,elevation
```
- Written by the script: `model_selection.csv`, `effect_sizes.csv`, `vif.csv`, `diagnostics.csv`,
  `best_model_summary.txt`, `diagnostics_{model}.png`
- For Shannon, use `shannon` as the response in another output folder

### Step 4 — model-validation-and-uncertainty: sensitivity to rare species
No script does this; the agent repeats Step 2 without the species found at a single site, and compares stress, R² and p.
```bash
Rscript -e 'm <- read.csv("data/processed/species_site_matrix.csv", check.names = FALSE); write.csv(m[sapply(m, function(x) !is.numeric(x) || sum(x > 0) > 1)], "data/processed/species_site_matrix_common.csv", row.names = FALSE)'
Rscript skills/community-ecology-ordination/scripts/community_analysis.R data/processed/species_site_matrix_common.csv data/processed/site_metadata.csv outputs/community_common
```

### Step 5 — ecological-data-foundation: log and export
Save the commands that were really run in `commands.sh`, at the project root. Then:
```bash
Rscript skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Community structure"
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'
```
The second command runs the analysis again with an empty results folder, and fails if a command fails, a result is not
written again or a number differs. Keep inputs, and files that no command writes, out of `outputs/`.
- Written by the scripts: `report/analysis.Rmd`, `report/checksums.md5`, `report/analysis.html`, `report/rerun_check.csv`
- Written by the agent: `data_provenance.md` and `decision_log.md`, from
  `skills/ecological-data-foundation/resources/provenance-and-decision-log-template.md`.
  Log the transformation, the dissimilarity, the sites and species removed, and the permutations

---

## Expected Deliverables

- NMDS plot with its stress, and cluster dendrogram
- Diversity per site, and the model of its response to the gradients
- PERMANOVA and PERMDISP tables
- Indicator species list, if asked (written by the agent)
- Package that runs the analysis again

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| NMDS stress > 0.20 | Poor ordination fit in 2D | Use 3 dimensions, or report the PCoA of the Python script |
| PERMANOVA significant but R² < 0.05 | Small effect | Report R² first, next to the p-value |
| PERMANOVA and PERMDISP both significant | Composition and dispersion cannot be told apart | Report both; look at the ordination |
| Fewer than 5 sites in a group | Little power; the scripts stop below 3 | Treat the tests as descriptive |
| Result changes without the rare species | The pattern rests on few records | Report both versions |
| Repeated visits, blocks or nested sites | The scripts permute sites freely | Use `vegan::adonis2` with a restricted design (agent) |
| Rarefaction curves do not level off | Insufficient sampling | Compare rarefied richness, and report completeness |
