---
name: predictive-modeling-best-practices
description: "Guides predictor selection, collinearity checks, cross-validation strategy, and hyperparameter tuning for ecological predictive models. Use this skill when the user mentions VIF, collinearity, feature selection, spatial cross-validation, block CV, hyperparameter tuning, overfitting prevention, data leakage auditing, background point selection, pseudo-absence generation, ENMeval tuning, regularization, or spatial autocorrelation correction."
skill_version: 1.0.0
maturity: core
---

# Skill: predictive-modeling-best-practices

**Domain:** CV · Tuning · Leakage · Collinearity · Overfitting  
**Phase:** 1 — Foundation  
**Used by:** run-sdm-study, run-multispecies-screening, run-occupancy-analysis, build-fire-risk-map

---

## Purpose

Ensures that any predictive model in the project is built with sound ML practices: proper data splitting, cross-validation strategy, hyperparameter tuning, collinearity reduction, leakage prevention, and overfitting diagnosis.

---

## When to Invoke

- Before fitting any algorithmic model (MaxEnt, BRT, Random Forest, ANN, GLM for prediction)
- When designing the validation strategy for a modeling study
- When the user asks about feature selection, predictor reduction, or model tuning

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Feature matrix (predictors) | CSV, data frame | Yes |
| Target variable | Vector (binary, continuous, multiclass) | Yes |
| Spatial coordinates (if applicable) | lat/lon columns | Recommended |
| Candidate model list | Text description | Optional |

---

## Outputs

| Output | Description |
|--------|-------------|
| `cv_strategy.md` | Chosen CV method with rationale |
| `data_with_cv_folds.csv` | Input table plus `cv_block` and `cv_fold` (1 to k) |
| `cv_fold_map.png` | Map of the folds |
| `collinearity_report.csv` | For every predictor: VIF, largest \|r\|, kept or removed, step and VIF at removal |
| `vif_results.csv` | VIF of the selected predictors |
| `high_correlation_pairs.csv` | Pairs with \|r\| > 0.7 |
| `selected_predictors.txt` | Final predictor set after reduction |
| `tuning_results.csv` | Hyperparameter grid search results |
| `leakage_audit.md` | Confirmation of no data leakage |
| `modeling_plan.md` | Complete modeling plan document |

---

## Steps

### 1. Define the Modeling Objective
- Regression, binary classification, or multiclass?
- Interpolation within the study area or extrapolation to new areas/times?
- Primary metric: AUC, TSS, RMSE, R², F1?

### 2. Data Splitting Strategy

**For non-spatial data:**
- Random split: 70% train / 15% validation / 15% test (or use k-fold CV)

**For spatial data (required for SDMs and most ecological models):**
- Spatial block cross-validation: run `spatial_cv.py`. In R, use `blockCV::cv_spatial()`; this skill has no R script for it
- Block size should exceed the spatial autocorrelation range. The script gives a rough range of the 0/1 response (often within a factor of 2) and warns if blocks are smaller. No warning is not proof: choose the size with `blockCV::cv_spatial_autocor()` or a variogram of model residuals
- Every fold must hold presences and absences (or background). The script stops if the blocks do not allow it
- Never use random splits for spatially autocorrelated data

**For temporal data:**
- Forward-chaining (walk-forward) CV; never shuffle temporal order

### 3. Collinearity Assessment
- Compute Pearson/Spearman correlation matrix for all predictors
- Flag pairs with |r| > 0.7
- Compute VIF; flag predictors above the chosen threshold (5 is strict, 10 is lenient; the scripts use 5 by default)
- Reduce collinear predictors using:
  - Ecological/domain knowledge priority
  - PCA (when interpretability is not critical)
  - VIF-stepwise removal (`collinearity_check`). It knows nothing about ecology: when two predictors tie, such as a pair of copies, the later column is removed, so put preferred predictors first
- VIF <= 5 still allows a pair with |r| up to 0.89. The scripts warn about such pairs; choose one of each by hand
- Pearson r and VIF do not apply to class codes (land cover, soil type): keep those columns out of the table

### 4. Leakage Audit
- Confirm that target variable information does not appear in any predictor
- Confirm that future information is not used for past predictions
- Confirm that validation/test data were not used during feature engineering or scaling

### 5. Hyperparameter Tuning
- Define tuning grid for each candidate algorithm
- Use the training set + CV folds only; never touch the test set
- Report best hyperparameters and CV performance curve
- Flag overfitting: large gap between train and CV performance

### 6. Feature Importance Pre-selection (optional)
- Run a preliminary model to rank feature importance, inside each training fold (ranking on all the data leaks the test fold)
- Remove predictors with near-zero importance AND high collinearity burden
- Re-run CV with reduced predictor set; confirm no performance loss

### 7. Finalize and Document Modeling Plan
- Chosen algorithm(s)
- CV strategy
- Final predictor set
- Tuned hyperparameters
- Primary evaluation metric

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script. Input tables must be CSV in UTF-8 with a decimal point and different column
names; empty cells, `NA`, `N/A`, `NaN` and `null` are missing values. The two Python scripts share `predictive_common.py`;
keep it beside them.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `Rscript scripts/collinearity_check.R <env_matrix_csv> <output_dir> [vif_threshold]`<br>`python scripts/collinearity_check.py <env_matrix_csv> <output_dir> [vif_threshold]` | Correlated pairs (Pearson) and stepwise VIF; both versions give the same result. Use a table of predictors only (`env_matrix.csv` of stack_and_extract): coordinates, `pa`/`presence`, identifiers (`ID`, `site_id`), fold, text and unnamed columns are left out with a warning; rows with missing values are dropped and counted | `selected_predictors.txt`, `vif_results.csv`, `high_correlation_pairs.csv`, `collinearity_report.csv` |
| `python scripts/spatial_cv.py <points_with_env_csv> <output_dir> [n_folds] [block_size_km]` | Spatial block folds for a table of points. Needs one longitude and one latitude column in degrees; uses a 0/1 `pa` or `presence` column, in any letter case, to balance the folds. Use an `<output_dir>` other than that of `collinearity_check`: the pairs file has the same name but holds Spearman r | `data_with_cv_folds.csv`, `cv_fold_map.png`, `high_correlation_pairs.csv` |

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|-----------|-----------|-------------------|
| VIF above the threshold (5 or 10) for any predictor | Collinearity — model coefficients are unstable | Remove the predictor with the highest VIF, one at a time, until all are at or below the threshold |
| Pearson \|r\| > 0.7 between predictors | High correlation — the two effects cannot be separated and their standard errors grow | Retain only one from each correlated pair based on ecological relevance |
| Random-CV AUC well above spatial-CV or independent AUC (gap > 0.1) | CV too optimistic, often from spatial autocorrelation | Switch to spatial block CV; document block size in `decision_log.md` |
| n_folds > n_observations / 10 | Too many folds — test sets are too small for reliable metrics | Reduce to max(5, floor(n/10)) folds; use repeated CV if n < 50 |

---

## Key Decisions to Document

- CV strategy and block size (for spatial CV)
- Collinearity threshold used
- Predictor selection method
- Tuning method (grid search, random search, Bayesian)
- Train/validation/test split sizes

---

## Tools and Libraries

**Scripts:** base R; `numpy`, `pandas`, `matplotlib` (Python)  
**Other steps (agent):** `blockCV`, `ENMeval` (R); `scikit-learn`, `optuna` (Python)

---

## Resources

- `resources/spatial-cv-guide.md` — spatial block CV configuration guide
- `resources/sampling-bias-correction.md` — target-group background, density weighting, environmental filtering (no script)
- `resources/collinearity-decision-tree.md` — when and how to remove predictors
- `examples/example-prompts.md` — example requests

---

## Notes

- Use spatial CV for SDMs and any model with spatially autocorrelated responses
- Report both training and CV/test performance; never report training performance alone
- Regularisation (LASSO, ridge) is preferred over manual stepwise selection
