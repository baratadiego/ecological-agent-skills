---
name: model-validation-and-uncertainty
description: "Validates predictive models and quantifies uncertainty including AUC/TSS metrics, calibration, extrapolation risk (MOP/MESS/ExDet), and ensemble uncertainty maps. Use this skill when the user needs model performance evaluation, ROC curves, cross-validation results, calibration curves, overfitting diagnostics, prediction intervals, bootstrap uncertainty, sensitivity/specificity assessment, or extrapolation risk analysis."
skill_version: 2.0.0
maturity: core
---

# Skill: model-validation-and-uncertainty

**Domain:** Metrics · Calibration · Sensitivity · External validation · Uncertainty  
**Phase:** 2 — Modeling  
**Used by:** run-sdm-study, run-multispecies-screening, run-occupancy-analysis, run-camera-trap-occupancy, assess-ecological-impact, analyze-community-structure, build-fire-risk-map

---

## Purpose

Guides the agent through rigorous evaluation of any fitted model: computing performance metrics on held-out data, assessing calibration, running sensitivity analyses, performing external validation, and quantifying and visualising prediction uncertainty.

---

## When to Invoke

- After any model is fitted, before results are reported
- When the user asks about model performance, reliability, or uncertainty
- When preparing results for publication or decision-making

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Fitted model object | RData, pkl, ONNX | Yes |
| Validation dataset (independent) | CSV | Yes |
| Training/CV predictions | CSV | Yes |
| Prediction surface/map | GeoTIFF | Conditional |

---

## Outputs

| Output | Description |
|--------|-------------|
| `performance_metrics.csv` | Full metric table (train, CV, test) |
| `calibration_plot.png` | Observed vs predicted calibration curve |
| `roc_curve.png` | ROC curve with AUC (for classifiers) |
| `sensitivity_report.md` | Effect of parameter/predictor perturbation |
| `uncertainty_map.tif` | Spatial uncertainty (SD across ensemble or bootstrap) |
| `validation_report.md` | Comprehensive validation narrative |

---

## Steps

### 1. Select Appropriate Metrics

| Task | Primary metrics | Secondary |
|------|----------------|-----------|
| Binary classification (SDM) | AUC-ROC, TSS, Boyce index | Sensitivity, specificity |
| Regression (abundance, biomass) | RMSE, MAE, R² | Bias, MAPE |
| Occupancy | AUC, WAIC, posterior predictive checks | |
| Community ordination | Stress (NMDS), R² (RDA/CCA) | Procrustes |
| Count / Poisson | RMSE, Pseudo-R², dispersion | |

### 2. Compute Metrics on Train, CV, and Test Sets
- Report all three to diagnose overfitting (train >> CV/test gap)
- Report metric mean ± SD across CV folds

### 3. Assess Calibration
- For classifiers: plot mean predicted probability vs. observed occurrence rate across bins
- For regression: plot predicted vs. observed scatter
- Calibration slope and intercept near 1 and 0 are ideal; a slope below 1 means overconfident predictions
- With background points instead of absences, calibration has no meaning: use the Boyce index

### 4. Threshold Selection (for binary predictions)
- Maximise TSS (Youden's J), the same as maximising Sensitivity + Specificity
- 10th percentile or minimum training presence (presence-only data)
- Fixed prevalence-based threshold
- Document chosen threshold and rationale

### 5. Variable Importance and Response Curves
- Compute permutation importance for each predictor
- Plot partial dependence / marginal effect curves for top predictors
- Flag predictors with response curves showing ecologically implausible patterns

### 6. Sensitivity Analysis
- Perturb each hyperparameter by ±10%; measure effect on primary metric
- Remove each predictor in turn; measure effect (jackknife importance)
- Assess sensitivity to background/pseudo-absence sampling strategy (for SDMs)

### 7. External Validation
- Apply model to an independent dataset (different time period, different region)
- Report metric degradation; quantify transferability
- Flag models with poor transferability before applying to novel conditions

### 8. Uncertainty Quantification
- Ensemble SD: standard deviation across ensemble members or bootstrap replicates
- Bayesian credible intervals: for Bayesian models, report posterior predictive intervals
- Map uncertainty spatially where relevant
- Report regions of high uncertainty explicitly

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `Rscript scripts/validate_sdm.R <predictions_csv> <output_dir>`<br>`python scripts/validate_sdm.py <predictions_csv> <output_dir>` | AUC, maximum TSS with its cut-off, Boyce index, calibration slope and intercept, from a table with columns `observed` (0/1) and `predicted` | `performance_metrics.csv`, `calibration_plot.png` |
| `python scripts/validate_model.py <predictions_csv> <output_dir>` | Same for any binary model, with the ROC curve | `performance_metrics.csv`, `calibration_plot.png`, `roc_curve.png` |
| `Rscript scripts/extrapolation_risk.R <training_stack_tif> <projection_stack_tif> <output_dir>`<br>`python scripts/extrapolation_risk.py <training_stack_tif> <projection_stack_tif> <output_dir>` | MESS and MOP between calibration and projection conditions | `mess_layer.tif`, `mop_layer.tif`, `extrapolation_summary.csv`, `extrapolation_plots.png` |

`validate_sdm.py` and `validate_model.py` share `validation_common.py`; keep it beside them.

---

## Decision Points

- Primary and secondary metrics chosen and rationale
- Threshold selection method
- External validation dataset description
- Uncertainty quantification method

---

## Tools and Libraries

**Scripts:** `terra`, `ggplot2`, `dplyr` (R); `scikit-learn`, `scipy`, `rasterio`, `matplotlib` (Python)  
**Other steps (agent):** `boot`, `brms` (R); `shap` (Python)

---

## Resources

- `resources/metric-selection-guide.md` — which metrics for which task
- `resources/extrapolation-risk-guide.md` — MOP, ExDet and MESS
- `resources/threshold-selection-guide.md` — threshold methods compared
- `examples/example-prompts.md` — example requests

---

## Notes

- Never report only training performance: give `validate_sdm` predictions of data held out from the fit, such as `cv_predictions.csv`
- Boyce index is preferred over AUC for presence-only SDMs
- For small samples, report bootstrapped CIs around all metrics
