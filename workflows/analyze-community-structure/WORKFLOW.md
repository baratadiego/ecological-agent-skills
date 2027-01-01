# Workflow: analyze-community-structure

**Purpose:** Multivariate analysis of species community composition and diversity  
**Skills:** ecological-data-foundation → biostatistics-workbench → community-ecology-ordination → model-validation-and-uncertainty → reproducible-ecology-pipeline

---

## Trigger

Invoke when the user wants to describe or compare species assemblages across sites, treatments, or gradients.

**Example prompts:**
- "Compare bird community composition between forest and pasture sites"
- "Ordinate plant communities along an elevational gradient"
- "Identify indicator species for each land use type"

---

## Steps

### Step 1 — ecological-data-foundation
- Validate species × site matrix (check species names, abundance values, site IDs)
- QA environmental metadata
- Output: `data_clean.csv`, `species_site_matrix.csv`

### Step 2 — biostatistics-workbench
- Test assumptions for parametric diversity comparisons (normality, homogeneity)
- Fit GLM/LMM for alpha diversity response to environmental gradients
- Output: `model_selection.csv`, `effect_sizes.csv`, `diagnostics.csv`

### Step 3 — community-ecology-ordination
- Compute alpha diversity metrics (S, H', 1−D); rarefaction curves
- Compute beta diversity; partition into turnover and nestedness
- Run NMDS ordination; report stress
- PERMANOVA + PERMDISP for group comparisons
- SIMPER for species contributions
- Hierarchical clustering
- Written by the scripts: `ordination_plot.png`, `diversity_metrics.csv`, `bray_curtis_matrix.csv`, `permanova_results.csv`, `permdisp_results.csv`, `cluster_dendrogram.png`
- Rarefaction, turnover/nestedness and SIMPER have no script here: use `vegan` and `betapart`

### Step 4 — model-validation-and-uncertainty
- Assess NMDS stress and convergence
- Validate PERMANOVA assumptions (PERMDISP)
- Report sensitivity to rare species inclusion/exclusion
- Output: `validation_report.md`

### Step 5 — reproducible-ecology-pipeline
- Document ordination parameters, seed, and dissimilarity metric
- Output: `parameter_manifest.yaml`, `decision_log.md`

---

## Expected Deliverables

- NMDS ordination biplot
- Alpha diversity summary per group
- PERMANOVA results table
- Indicator species list
- Cluster dendrogram

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| NMDS stress > 0.20 | Poor ordination fit in 2D | Increase to 3D; alternatively use PCoA (metric) or PCA after Hellinger transformation |
| PERMANOVA significant but R² < 0.05 | Statistically significant but ecologically trivial effect | Report R² (effect size) prominently alongside p-value; contextualise effect magnitude |
| Species with > 80% zeros in matrix dominating ordination | Rare species creating artefacts | Apply Hellinger transformation; remove singletons or use Bray-Curtis on untransformed data |
| Groups fully overlap in ordination space | Environmental gradient is weak or wrong variables tested | Test additional environmental covariates; check if grouping factor is ecologically meaningful |
| SIMPER output does not match ecological expectations | Potential data entry error or taxonomic issues | Verify species identity and abundance values; check for transposed rows/columns |
| PERMANOVA significant but PERMDISP also significant | Cannot distinguish composition vs. dispersion differences | Report both; use betadisper plot; consider within-group diversity analysis |
| Rarefaction curves not asymptoting | Insufficient sampling effort | Report sampling completeness (Chao1 completeness); caveat diversity comparisons |
