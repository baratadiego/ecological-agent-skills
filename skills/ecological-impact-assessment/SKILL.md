---
name: ecological-impact-assessment
description: "Quantifies ecological impacts using BACI designs, landscape fragmentation and connectivity metrics, and pressure indices. Use this skill when the user mentions BACI analysis, before-after-control-impact, impact assessment, disturbance effects, land use change impacts, fragmentation metrics, landscape metrics, habitat connectivity (IIC, PC, dPC), patch importance, stepping stones, pressure or threat indices, intervention effectiveness, management outcome evaluation, or control-impact comparisons."
skill_version: 2.0.0
maturity: core
---

# Skill: ecological-impact-assessment

**Domain:** BACI · Before/After · Fragmentation · Connectivity · Pressure · Impact synthesis  
**Phase:** 2 — Modeling  
**Used by:** assess-ecological-impact, assess-landscape-connectivity, analyze-environmental-change, build-fire-risk-map

---

## Purpose

Guides the agent through the design and analysis of ecological impact assessments: BACI frameworks, before/after comparisons, landscape fragmentation analysis, anthropogenic pressure quantification, and synthesis of impact magnitude.

---

## When to Invoke

- Quantifying the effect of a disturbance, land-use change, or management intervention
- Designing a BACI study or interpreting BACI data
- Computing landscape fragmentation metrics
- Measuring habitat connectivity, or finding which habitat patch matters most if it is lost (IIC, PC, dPC)
- Building a composite pressure or threat index

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Ecological indicator time series (control and impact sites) | CSV | Yes |
| Disturbance event date(s) | Text / date | Yes |
| Land cover maps (pre/post) | GeoTIFF | Conditional |
| Habitat patches: one polygon per patch, with a unique `patch_id` | GPKG, SHP | For connectivity |
| Dispersal distance of the species (m) and its probability | Number | For connectivity |
| Pressure / threat layers | GeoTIFF, SHP | Optional |

---

## Outputs

| Output | Description |
|--------|-------------|
| `baci_results.csv` | BACI interaction term with CI and p-value |
| `parallel_trends.csv` | Difference between the trends before the impact, when the data have a `year` column |
| `fragmentation_metrics.csv` | Habitat area, patch sizes, largest patch index, effective mesh size, edge density |
| `connectivity_metrics.csv` | IIC, PC, equivalent connected area (ECA), links, components, and the settings used |
| `patch_importance.csv` | dIIC and dPC of each patch: loss of connectivity (%) if it disappears |
| `pressure_index.tif` | Composite pressure map |
| `impact_synthesis.md` | Narrative summary of impact magnitude |
| `impact_plots/` | Before/after and control/impact comparison plots |

---

## Steps

### 1. Define the Impact Hypothesis
- Identify the disturbance and its expected effect (direction, magnitude, timing)
- Define the ecological indicator(s) to measure
- Define control sites (unaffected by disturbance, similar baseline conditions)

### 2. BACI Design Assessment
- Verify: measurements Before AND After disturbance, at Control AND Impact sites
- Compute the BACI interaction: (After−Before)_Impact − (After−Before)_Control
- If multiple control or impact sites: use mixed model with site as random effect

### 2.5 Test Parallel Trends Assumption (mandatory before Step 3)
The BACI estimator is only valid if Control and Impact groups had parallel trajectories before the disturbance. This assumption is testable and must be reported.

**How to test:**
- Subset data to **pre-disturbance period only**
- `baci_analysis` does it when the data have a numeric `year` column: `indicator ~ year * treatment`, with the sites as replicates, using only Before data
- If the `time:treatment` interaction is **NOT significant** (p > 0.05): no difference was detected — proceed, and report the CI. With few sites or years this is weak evidence of parallel trends
- If the `time:treatment` interaction **IS significant** (p ≤ 0.05): baseline trends differed

**If assumption is violated:**
- Do NOT proceed with standard BACI as if causal
- Report the pre-disturbance divergence explicitly in the report
- Discuss whether the baseline difference confounds the impact estimate
- Consider matched controls, covariates that explain the divergence, or site trends if there are enough earlier surveys;
  otherwise report as "observed difference" rather than causal impact

**Document in `decision_log.md`:** the test result (estimate, 95% CI, df, p-value) and the action taken.

### 3. Statistical Analysis
- Mixed model: `indicator ~ period * treatment + (1|site) + (1|site:period)`. Without the last term, repeated surveys
  count as replicates: with no impact at all, such a model reported one in 13 to 19% of simulated studies instead of 5%
- The sites are the replicates. With one impact site the script gives the estimate without a p-value
- The interaction term (`period:treatment`) is the BACI effect
- Report coefficient, 95% CI, and p-value for the interaction
- Effect size: for counts, the ratio of change (`ratio`, with its CI); otherwise the estimate in units of the indicator
- If a whole group of counts is zero (e.g. no individuals in impact/after), the effect has no finite value on the log scale:
  the scripts write NA, a `note` and a warning. Report the counts as complete absence, never as "no effect"
- If the effect is not significant, discuss the CI. Do not compute power from the observed effect

### 4. Landscape Fragmentation (if applicable)
- `fragmentation_analysis.py` gives area, patch sizes, largest patch index, effective mesh size and edge density
- For shape or cohesion metrics use `landscapemetrics` (R) or `pylandstats` (Python)
- Compare pre/post land cover using transition matrix
- Report habitat loss and fragmentation separately

### 4.5 Habitat Connectivity (if applicable)
- Ask for a dispersal distance of the species and what it is: median (`--probability 0.5`) or near the maximum (0.05).
  If it is uncertain, run a low, a medium and a high value
- Run `connectivity_metrics.R`. Give `--landscape_area_ha` when IIC or PC will be compared between dates or areas
- Before/after: compare the change of ECA (%) with the change of habitat area (%)
- Rank patches by dPC. The values do not sum to 100%: see `resources/connectivity-indices.md`
- Distances are straight lines. For corridors, least-cost paths or circuit theory, say that this skill does not do it and name Circuitscape

### 5. Pressure Index (if applicable)
- Identify pressure layers: road density, agricultural intensity, human footprint, fire frequency
- Normalise each layer and limit it to 0–1
- Compute weighted sum (document weights and rationale)
- Classify pressure zones (low / moderate / high / critical)

### 6. Synthesis
- Combine BACI results, fragmentation metrics, and pressure index
- Classify overall impact as: none / minor / moderate / major / critical
- Describe spatial distribution of impact
- Identify most impacted areas and most important drivers

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `Rscript scripts/baci_analysis.R <data_csv> <response_var> <output_dir>`<br>`python scripts/baci_analysis.py <data_csv> <response_var> <output_dir>` | BACI model with the sites as replicates, and the test of the trends before the impact. Columns: `site`, `period` (before/after), `treatment` (control/impact), optional `year`. The R version is a mixed model, the Python version a GEE; expect close, not equal, values. With few sites the Python errors are larger: for a balanced design that is not counts, by sqrt(n / (n - 1)) with n sites per group | `baci_results.csv`, `parallel_trends.csv`, `baci_plot.png` |
| `python scripts/fragmentation_analysis.py <landcover_tif> <habitat_class> <output_dir>` | Patch and edge metrics of one land-cover class | `fragmentation_metrics.csv` |
| `Rscript scripts/connectivity_metrics.R <patches_gpkg> <output_dir> --distance <m> [--probability 0.5] [--landscape_area_ha <ha>]` | Connectivity of a set of patches and importance of each one, from edge-to-edge distances. `--distance`: metres, also the link threshold of IIC. `--probability`: probability of dispersal at that distance. Areas come from `area_ha` or from the polygons | `connectivity_metrics.csv`, `patch_importance.csv` |
| `Rscript scripts/power_analysis_baci.R <output_dir> [effect_size] [n_sites] [n_surveys] [alpha] [variance_estimate] [change_variance]`<br>`python scripts/power_analysis_baci.py <output_dir> [effect_size] [n_sites] [n_surveys] [alpha] [variance_estimate] [change_variance]` | Power and minimum number of sites per group. `variance_estimate`: between surveys of a site. `change_variance`: between sites, of the true change; 0 (default) is optimistic. The power is that of the t-test on the changes of the sites, which the R model of values that are not counts reproduces; with few sites the Python one has less power | `power_curves.png`, `power_summary.csv`, `minimum_n_recommendation.md` |

---

## Decision Points

- Control site selection criteria
- BACI model specification (fixed vs. random effects)
- Fragmentation metrics chosen and software version
- Dispersal distance, its probability and the landscape area, for connectivity
- Pressure layer sources and weighting scheme
- Impact classification thresholds

---

## Tools and Libraries

**Scripts:** `glmmTMB`, `sf`, `pwr`, `ggplot2` (R); `statsmodels`, `rasterio` (Python)  
**Other landscape metrics (agent):** `landscapemetrics` (R), `pylandstats` (Python), FRAGSTATS

---

## Resources

- `resources/baci-design-guide.md` — BACI design requirements and common pitfalls
- `resources/study-design-guide.md` — number of sites and surveys, choice of control sites
- `resources/fragmentation-metrics-reference.md` — FRAGSTATS metric definitions
- `resources/connectivity-indices.md` — IIC, PC, ECA and dPC: definitions, choices, how to read them, limits
- `resources/pressure-index-template.md` — standard pressure layer sources
- `examples/example-prompts.md` — example requests

---

## Notes

- BACI requires pre-disturbance data; post-hoc designs without pre-disturbance are not BACI
- Multiple control sites are strongly preferred; single control site severely limits inference
- Landscape metrics are scale-dependent; always report the spatial resolution used
