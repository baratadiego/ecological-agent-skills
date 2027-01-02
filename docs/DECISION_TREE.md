# Skill Selection Decision Tree

Use this guide to identify which skill (or sequence of skills) to invoke based on your data type and analytical goal. Start at the top and follow the branches that match your situation.

---

## Quick Reference Table

| If your data is... | And your goal is... | Start with skill |
|--------------------|---------------------|------------------|
| Occurrence records (species coordinates) | Download, clean, validate | ecological-data-foundation |
| Occurrence records + environmental layers | Model species distribution | ecological-data-foundation → species-distribution-modeling (predictor stack) → predictive-modeling-best-practices → species-distribution-modeling (model) |
| Raster layers | Clip, align, stack, extract values at points | species-distribution-modeling (`stack_and_extract`) |
| Tabular ecological data (1 response, N predictors) | Statistical test or regression | biostatistics-workbench |
| Species × site matrix | Community composition / ordination | ecological-data-foundation → community-ecology-ordination |
| Replicated detection/non-detection surveys | Occupancy and detection probability | ecological-data-foundation → occupancy-and-detection |
| Before/after, control/impact data | Quantify disturbance effect (BACI) | ecological-data-foundation → ecological-impact-assessment |
| Time-indexed variable, one or many sites | Trend, anomaly | ecological-data-foundation → biostatistics-workbench (`trend_analysis.py`) |
| Camera-trap records, species already identified | Detection histories, trap nights, RAI, occupancy | ecological-data-foundation → occupancy-and-detection (`camera_history.R`) |
| Habitat patches (polygons) + dispersal distance | Connectivity, importance of each patch | ecological-impact-assessment (`connectivity_metrics.R`) |
| Vital rates (survival, fecundity by stage) | Population viability, IUCN Criterion E | ecological-data-foundation → population-viability-analysis |
| Any fitted model | Evaluate performance, quantify uncertainty | model-validation-and-uncertainty |
| Any completed analysis | Provenance, decision log, package that runs it again | ecological-data-foundation (`export_session.R`) |

Topics that no skill covers, with the usual tool for each: [CATALOG.md](../CATALOG.md#not-covered).

---

## Decision Tree — Detailed

### Step 1: What type of data do you have?

```
Root
 ├── A. Occurrence records (species lat/lon)        → go to Branch A
 ├── B. Spatial rasters or vectors only             → go to Branch B
 ├── C. Tabular survey data (sites × variables)     → go to Branch C
 ├── D. Time series data                            → go to Branch D
 ├── E. Camera-trap records                         → go to Branch E
 └── F. Model outputs (predictions, suitability)   → go to Branch F
```

---

### Branch A — Occurrence Records

```
A. Occurrence records
 ├── A1. Raw / uncleaned records?
 │    └── ALWAYS start with: ecological-data-foundation
 │         (cleaning, QA, deduplication, coordinate flags)
 │
 ├── A2. Goal: map species distribution / suitability?
 │    └── ecological-data-foundation
 │         → species-distribution-modeling   (stack_and_extract: predictor stack, values at points)
 │         → predictive-modeling-best-practices  (predictor selection, CV design)
 │         → species-distribution-modeling   (MaxEnt / RF / BRT / ensemble)
 │         → model-validation-and-uncertainty (AUC, TSS, uncertainty maps)
 │         → ecological-data-foundation      (Steps 9 and 10: decision log, package)
 │
 ├── A3. Goal: occupancy and detection probability?
 │    → Replicated visit data required (detection history matrix)
 │    └── ecological-data-foundation
 │         → predictive-modeling-best-practices  (collinearity of the site covariates)
 │         → occupancy-and-detection
 │         → model-validation-and-uncertainty
 │         → ecological-data-foundation      (Steps 9 and 10: decision log, package)
 │
 └── A4. Multiple species simultaneously?
      └── Follow workflow: run-multispecies-screening
           (ecological-data-foundation → species-distribution-modeling (stack, then loop)
            → model-validation-and-uncertainty)
```

---

### Branch B — Spatial Rasters or Vectors

```
B. Spatial rasters or vectors
 ├── B1. Need to clip, align or stack rasters, or read values at points?
 │    └── species-distribution-modeling (stack_and_extract.R or .py)
 │         → then predictive-modeling-best-practices, if a model follows
 │
 ├── B2. Land cover raster → fragmentation of a habitat class?
 │    └── ecological-impact-assessment (fragmentation_analysis.py)
 │
 └── B3. Habitat patches + dispersal distance → connectivity?
      └── ecological-impact-assessment (connectivity_metrics.R: IIC, PC, dPC)
```

---

### Branch C — Tabular Survey Data

```
C. Tabular survey data
 ├── C1. Single response variable (abundance, richness, biomass)?
 │    └── ecological-data-foundation → biostatistics-workbench
 │         (GLM/GLMM, hypothesis testing, model selection)
 │
 ├── C2. Species × site matrix (multiple species, multiple sites)?
 │    └── ecological-data-foundation → community-ecology-ordination
 │         (NMDS, PCA, PCoA, diversity indices, PERMANOVA)
 │
 ├── C3. Before/after, control/impact sites (BACI)?
 │    └── ecological-data-foundation → ecological-impact-assessment
 │         → biostatistics-workbench → model-validation-and-uncertainty
 │
 └── C4. Vital rates by age/stage class?
      └── ecological-data-foundation → population-viability-analysis
           (lambda, elasticity, stochastic PVA, IUCN Criterion E)
```

---

### Branch D — Time Series Data

```
D. Time series data
 ├── D1. Environmental signal (NDVI, temperature, rainfall) or species index, by site?
 │    └── ecological-data-foundation → biostatistics-workbench
 │         (trend_analysis.py: seasonal Kendall test, Sen slope, anomalies)
 │
 ├── D2. Before and after a disturbance, with control sites?
 │    └── ecological-data-foundation → ecological-impact-assessment (BACI)
 │
 └── D3. Fire risk or land cover change?
      └── Follow workflow: build-fire-risk-map or analyze-environmental-change
```

---

### Branch E — Camera-Trap Records

```
E. Camera-trap records (CSV: station, species, date and time)
 └── occupancy-and-detection
      (camera_history.R: independent events, trap nights, RAI, detection histories)
      → occupancy model with the history of one species, if needed
```

---

### Branch F — Model Outputs

```
F. Model outputs
 ├── F1. Model fitted; need performance metrics?
 │    └── model-validation-and-uncertainty
 │         (AUC, TSS, RMSE, calibration, sensitivity, uncertainty maps)
 │
 └── F2. Finished analysis; must others be able to run it again?
      └── ecological-data-foundation
           (provenance, decision log; export_session.R)
```

---

## Disambiguation Rules

Apply exactly one rule when two skills seem applicable.

### ecological-data-foundation vs. species-distribution-modeling
- **ecological-data-foundation**: cleaning, deduplication, column validation, coordinate QA.
- **species-distribution-modeling**: clipping, aligning and stacking rasters, values at points (also when no SDM follows).
- If the task involves occurrence records AND rasters, run **ecological-data-foundation first**.

### predictive-modeling-best-practices vs. model-validation-and-uncertainty
- **predictive-modeling-best-practices**: BEFORE fitting — predictor selection, collinearity, CV design.
- **model-validation-and-uncertainty**: AFTER fitting — metrics, calibration, uncertainty quantification.
- Never reverse this order.

### species-distribution-modeling vs. occupancy-and-detection
- **species-distribution-modeling**: suitability surface from presence/absence + environmental predictors.
- **occupancy-and-detection**: occupancy probability (psi) + detection (p) from replicated visit data; camera-trap histories, trap nights and RAI.

### ecological-impact-assessment vs. biostatistics-workbench
- **ecological-impact-assessment**: data with explicit before/after + control/impact structure (BACI), landscape fragmentation, or habitat connectivity.
- **biostatistics-workbench**: statistical comparisons without BACI design, and trends of a series.

### biostatistics-workbench vs. community-ecology-ordination
- **biostatistics-workbench**: one response variable, one or more predictors.
- **community-ecology-ordination**: species × site matrix as primary input (multivariate assemblage data).

---

## Minimum Records Quick Reference

Below the minimum, do what the table in Section 5 of `AGENT_CONTEXT.md` says: some analyses stop, others go on with a caveat.

| Analysis | Minimum | Recommended |
|----------|---------|-------------|
| SDM (any algorithm) | 10 occurrences | >= 30 |
| Occupancy model | 15 sites | >= 30 sites, >= 3 visits |
| BACI mixed model | 5 control + 5 impact sites | From `power_analysis_baci` |
| Community ordination | 5 sites; PERMANOVA also 3 per group | >= 10 sites, >= 5 per group |
| GLM (single predictor) | 20 observations | >= 50 |
| Stochastic PVA | 2 years of vital rates | >= 5, better 10 years |
