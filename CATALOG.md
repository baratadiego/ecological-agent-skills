# Skill Catalog — ecological-agent-skills

A quick-reference index for all 9 skills. Each entry summarises the skill's domain, when to invoke it, expected inputs, expected outputs, and which workflows depend on it.

---

## Index

| # | Skill | Domain | Phase | Maturity |
|---|-------|--------|-------|----------|
| 1 | [ecological-data-foundation](#1-ecological-data-foundation) | Data management, provenance | 1 | core |
| 2 | [biostatistics-workbench](#2-biostatistics-workbench) | Statistics, trends | 1 | core |
| 3 | [predictive-modeling-best-practices](#3-predictive-modeling-best-practices) | ML / modeling | 1 | core |
| 4 | [model-validation-and-uncertainty](#4-model-validation-and-uncertainty) | Evaluation | 2 | core |
| 5 | [species-distribution-modeling](#5-species-distribution-modeling) | SDM / ENM, predictor rasters | 2 | core |
| 6 | [occupancy-and-detection](#6-occupancy-and-detection) | Occupancy models, camera traps | 3 | core |
| 7 | [community-ecology-ordination](#7-community-ecology-ordination) | Community ecology | 3 | core |
| 8 | [ecological-impact-assessment](#8-ecological-impact-assessment) | Impact, fragmentation, connectivity | 2 | core |
| 9 | [population-viability-analysis](#9-population-viability-analysis) | Population viability / extinction risk | 3 | core |

**Maturity.** All skills are *core*: their main scripts are tested end to end against data with a known answer. Outputs that
the agent writes itself, without a script, are marked in each `SKILL.md`. A new skill without such tests starts as *experimental*.

---

## Not Covered

No skill here does the following. Use the tool named instead of adapting one of the skills.

| Topic | Usual tool |
|---|---|
| Spatial conservation prioritization, reserve design | prioritizr (R) |
| Ecosystem services: carbon, water yield, erosion, valuation | InVEST |
| Acoustic recordings: species detection, acoustic indices | BirdNET-Analyzer, scikit-maad |
| Corridors: least-cost paths, circuit theory, resistance surfaces | Circuitscape |
| Daily activity patterns and temporal overlap | overlap, activity (R) |
| Breakpoints and recovery time in time series | bfast (R) |
| Download of climate layers | geodata (R) |
| Satellite image processing | Google Earth Engine |
| Buffers, spatial joins, overlays | sf (R), geopandas (Python) |

### Skills merged into others

| Former skill | What remains | Now in |
|---|---|---|
| geoprocessing-for-ecology | `stack_and_extract.R`, `stack_and_extract.py` | species-distribution-modeling |
| camera-trap-processing | `camera_history.R` | occupancy-and-detection |
| landscape-connectivity | `connectivity_metrics.R` | ecological-impact-assessment |
| environmental-time-series | `trend_analysis.py` | biostatistics-workbench |
| reproducible-ecology-pipeline | `export_session.R`, template for provenance and decision log | ecological-data-foundation |

---

## Skill Details

### 1. ecological-data-foundation
**Domain:** Data cleaning and download, schema validation, metadata, provenance, packaging of a finished analysis  
**When to use:** At the start of any project, before modeling; again at the end, to record provenance and decisions and to pack the analysis so that it can be run again.  
**Inputs:** Raw occurrence records, field survey tables; for the package, the file with the commands that were run and the results folder  
**Outputs:** Cleaned, validated dataset; QA report; metadata record; provenance table and decision log; `analysis.Rmd`, which runs the analysis again and compares the numbers, with checksums  
**Used by workflows:** all  

---

### 2. biostatistics-workbench
**Domain:** Hypothesis testing, GLM/GLMM, assumption checking, effect size, confidence intervals, trends in time series  
**When to use:** For inferential statistics, model selection between statistical models, validating assumptions of any test, or testing whether a series (NDVI, rainfall, temperature, abundance) rises or falls over the years.  
**Inputs:** Tabular ecological data, response and predictor variables; for trends, a table with date, value and optional site  
**Outputs:** Model comparison table (AICc), coefficients and effect sizes with 95% CI, VIF, residual diagnostics; for trends, seasonal Kendall test corrected for autocorrelation, Sen slope per year and seasonal anomalies  
**Used by workflows:** assess-ecological-impact, analyze-environmental-change, analyze-community-structure, produce-technical-report  

---

### 3. predictive-modeling-best-practices
**Domain:** Train/test split, cross-validation, hyperparameter tuning, collinearity, overfitting, data leakage  
**When to use:** Before fitting any machine learning or algorithmic model (SDM, random forest, BRT, etc.).  
**Inputs:** Feature matrix, target variable, candidate model list  
**Outputs:** CV strategy, tuning results, collinearity report, leakage audit  
**Used by workflows:** run-sdm-study, run-multispecies-screening, run-occupancy-analysis, build-fire-risk-map  

---

### 4. model-validation-and-uncertainty
**Domain:** Performance metrics, calibration, sensitivity analysis, external validation, uncertainty quantification  
**When to use:** After any model is fitted; always required before reporting results.  
**Inputs:** Model object, validation dataset, predictions  
**Outputs:** AUC/TSS/RMSE/etc., calibration plots, sensitivity report, uncertainty maps/intervals  
**Used by workflows:** run-sdm-study, run-multispecies-screening, run-occupancy-analysis, run-camera-trap-occupancy, assess-ecological-impact, analyze-community-structure, build-fire-risk-map  

---

### 5. species-distribution-modeling
**Domain:** SDM/ENM full pipeline: predictor rasters (clip, align, stack, extract), MaxEnt, BRT, random forest, ensemble, projection  
**When to use:** To model the potential or realised distribution of one or more species, or to prepare rasters and read their values at points.  
**Inputs:** Cleaned occurrence records, predictor rasters (any grid) or a stack, study area polygon  
**Outputs:** Predictor stack, points with predictor values, suitability map, variable importance, ensemble, projection under scenarios  
**Used by workflows:** run-sdm-study, run-multispecies-screening, build-fire-risk-map  

---

### 6. occupancy-and-detection
**Domain:** Single-season and dynamic occupancy models, imperfect detection, replicate surveys, camera-trap records  
**When to use:** When detection is imperfect and occupancy must be estimated separately from it. Also turns identified camera-trap records (CSV) into detection histories, trap nights and RAI.  
**Inputs:** Detection/non-detection matrix, or camera-trap records, stations and failures; site covariates, observation covariates  
**Outputs:** Occupancy estimates (ψ), detection estimates (p), covariate effects, AIC table; for camera traps, detection histories, effort and RAI  
**Used by workflows:** run-occupancy-analysis, run-camera-trap-occupancy  

---

### 7. community-ecology-ordination
**Domain:** NMDS, PCA, PCoA, diversity indices, cluster analysis, community composition  
**When to use:** For multivariate analysis of species assemblages, beta diversity, or community structure comparisons.  
**Inputs:** Species × site matrix, environmental metadata  
**Outputs:** NMDS and PCoA plots and scores, stress/eigenvalues, diversity metrics, Bray-Curtis matrix, cluster dendrogram, PERMANOVA and PERMDISP results  
**Used by workflows:** analyze-community-structure  

---

### 8. ecological-impact-assessment
**Domain:** BACI design, before/after analysis, landscape fragmentation, habitat connectivity (IIC, PC, dPC), anthropogenic pressure synthesis  
**When to use:** To quantify the effect of a disturbance, land-use change, or management intervention on ecological indicators, to measure fragmentation, or to rank habitat patches by their importance for connectivity.  
**Inputs:** Pre/post datasets, control/impact site data, land cover map, pressure layers; for connectivity, patch polygons with `patch_id` and the dispersal distance  
**Outputs:** Impact magnitude estimates, fragmentation metrics, connectivity metrics, importance of each patch, pressure index, synthesis narrative  
**Used by workflows:** assess-ecological-impact, assess-landscape-connectivity, analyze-environmental-change, build-fire-risk-map  

---

### 9. population-viability-analysis
**Domain:** Matrix population models (Leslie/Lefkovitch), stochastic PVA, extinction risk, IUCN Criterion E
**When to use:** To project population trajectories, estimate extinction probability, compute lambda/elasticity/sensitivity, or assess a species against IUCN Criterion E quantitative thresholds.
**Inputs:** Vital rates (survival, fecundity per stage/age), initial population size, time horizon, quasi-extinction threshold
**Outputs:** Lambda summary, sensitivity/elasticity matrices, stochastic PVA trajectories, extinction probability curve, IUCN Criterion E classification
**Used by workflows:** run-population-viability  

---

## Workflow × Skill Matrix

|  | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|--|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| run-sdm-study | ✓ |   | ✓ | ✓ | ✓ |   |   |   |   |
| run-multispecies-screening | ✓ |   | ✓ | ✓ | ✓ |   |   |   |   |
| run-occupancy-analysis | ✓ |   | ✓ | ✓ |   | ✓ |   |   |   |
| run-camera-trap-occupancy | ✓ |   |   | ✓ |   | ✓ |   |   |   |
| assess-ecological-impact | ✓ | ✓ |   | ✓ |   |   |   | ✓ |   |
| assess-landscape-connectivity | ✓ |   |   |   |   |   |   | ✓ |   |
| analyze-environmental-change | ✓ | ✓ |   |   |   |   |   | ✓ |   |
| analyze-community-structure | ✓ | ✓ |   | ✓ |   |   | ✓ |   |   |
| run-population-viability | ✓ |   |   |   |   |   |   |   | ✓ |
| build-fire-risk-map | ✓ |   | ✓ | ✓ | ✓ |   |   | ✓ |   |
| produce-technical-report | ✓ | ✓ |   |   |   |   |   |   |   |

---

## Main Resources and Scripts

### skills/species-distribution-modeling/
| File | Description |
|---|---|
| `scripts/stack_and_extract.R`, `scripts/stack_and_extract.py` | Clip, align and stack rasters; values at points |
| `resources/raster-preparation.md` | Climate layers, units, common grid, CRS for areas and distances |
| `resources/params-yaml-template.yaml` | Parameters of an SDM run |
| `resources/maxent-calibration-guide.md` | RM × FC grid, OR_AICc criterion, kuenm vs ENMeval comparison |
| `resources/climate-scenario-preparation.md` | CHELSA/WorldClim sources, SSPs, mandatory preparation pipeline |
| `scripts/tune_maxnet.R` | ENMeval calibration grid search (35 models), OR_AICc selection |
| `scripts/prepare_future_layers.R` | Align future layers to the current stack, check their names; class layers named in the last argument are not interpolated |

### skills/predictive-modeling-best-practices/
| File | Description |
|---|---|
| `resources/sampling-bias-correction.md` | Target-group background, KDE weighting, environmental filtering, decision table |

### skills/model-validation-and-uncertainty/
| File | Description |
|---|---|
| `resources/extrapolation-risk-guide.md` | MOP, ExDet (NT1/NT2), MESS — comparison table, thresholds, masking protocol |
| `scripts/extrapolation_risk.R` | MOP + MESS computation, summary CSV, extrapolation plots, severity warnings |

### skills/ecological-data-foundation/
| File | Description |
|---|---|
| `resources/gbif-data-citation-guide.md` | DOI retrieval, occ_search vs occ_download, ODMAP O4 reporting |
| `scripts/download_from_gbif.R` | Single + batch GBIF download with DOI, rgbif, filters, metadata |
| `scripts/download_from_gbif.py` | Python equivalent via pygbif |
| `resources/provenance-and-decision-log-template.md` | Blank provenance table and decision entry |
| `scripts/export_session.R` | Packs a finished analysis so that it can be run again and its tables compared |

### skills/occupancy-and-detection/
| File | Description |
|---|---|
| `scripts/camera_history.R` | Camera-trap records, stations and failures → detection histories, effort, events, RAI |
| `resources/camera-trap-events.md` | Independent events, trap nights, RAI, dates |

### skills/ecological-impact-assessment/
| File | Description |
|---|---|
| `scripts/connectivity_metrics.R` | IIC, PC, ECA and the importance of each patch (dIIC, dPC) from edge-to-edge distances |
| `resources/connectivity-indices.md` | Meaning and limits of the indices, choice of distance |

### skills/biostatistics-workbench/
| File | Description |
|---|---|
| `scripts/trend_analysis.py` | Seasonal Kendall test corrected for autocorrelation, Sen slope, anomalies |
| `resources/trend-rules.md` | Rules for the test and its measured rate of false trends |

### skills/population-viability-analysis/
| File | Description |
|---|---|
| `resources/matrix-model-guide.md` | Leslie vs Lefkovitch, R code for λ/sensitivity/elasticity, uncertainty |
| `resources/extinction-risk-thresholds.md` | IUCN Criterion E table, 50/500 rule, CV thresholds, stochastic guidance |
| `resources/sensitivity-elasticity-reference.md` | LTRE, prospective vs retrospective, stochastic elasticity, management use |
| `scripts/matrix_pva.R` | Mean matrix: λ with CI, generation time, sensitivity, elasticity, CV |
| `scripts/stochastic_pva.R` | Simulation with Beta/lognormal draws or whole years, optional chance among individuals, λ_s, Criterion E |
| `scripts/pva_analysis.py` | Both analyses in Python |
| `examples/example-prompts.md` | 5 prompt scenarios |
| `examples/african_elephant_pva_example.md` | Walkthrough with made-up rates: elasticity, drought year, extinction risk, adult survival limit |

---

## Documentation (v2.3.0)

| File | Description |
|---|---|
| `docs/theoretical-foundations.md` | Citable justifications for 10 methodological decisions: spatial CV, ensemble, partial ROC, M delimitation, Bray-Curtis, MESH, IIC/PC, OR10, RM calibration, BACI random effects |
| `docs/global-examples-index.md` | Inventory of all 14 worked examples with coverage analysis (6 continents, 9 biomes, 7 taxonomic groups, 11 analysis types) |
| `docs/comparison-with-alternatives.md` | Objective comparison vs. Wallace, SDMtoolbox, biomod2, kuenm, ENMTML, Zonation, Vortex |

## New Examples (v2.3.0)

| File | Species / System | Region | Analysis |
|---|---|---|---|
| `examples/sdm/wolf_recolonization_europe_example.md` | *Canis lupus* | Western Europe | SDM + recolonization + conflict |
| `examples/sdm/koala_climate_change_example.md` | *Phascolarctos cinereus* | Eastern Australia | SDM + future SSP + MOP |
| `examples/community/reef_fish_indopacific_example.md` | Reef fish (987 spp.) | Indo-Pacific | Beta diversity + PERMANOVA |
| `examples/community/arctic_tundra_vegetation_example.md` | Tundra vegetation | Greenland / Canada | NDVI time series + community shift |
| `examples/occupancy/snow_leopard_himalayas_example.md` | *Panthera uncia* | Central Himalayas | Occupancy + camera trap |
| `examples/impact/forest_loss_borneo_timeseries_example.md` | Tropical forest | Borneo | BFAST + MESH + BACI |
| `examples/reproducible/whittaker_biome_sdm_example.md` | *Vulpes vulpes* | Holarctic | Fully reproducible SDM pipeline |
