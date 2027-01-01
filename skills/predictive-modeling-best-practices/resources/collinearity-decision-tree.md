# Collinearity Management — Decision Guide

## Step 1: Compute Correlations

```bash
Rscript scripts/collinearity_check.R env_matrix.csv outputs 5
python scripts/collinearity_check.py env_matrix.csv outputs 5   # same result
```

Both write the Pearson pairs with |r| > 0.7 and the VIF. VIF of predictor j is 1 / (1 - R2), where R2 comes from the
regression of j on the other predictors, with intercept. It does not depend on units or on the mean. An exact copy, or a
predictor that is the sum or difference of others (bio7 = bio5 - bio6), has an infinite VIF.

## Step 2: Apply the Decision Tree

```
Compute pairwise |r| for all predictors
     ↓
Any |r| > 0.7?
  NO  → Proceed; compute VIF as confirmation
  YES → Apply reduction strategy (Step 3)
     ↓
Any VIF > 5?
  NO  → Predictor set is acceptable
  YES → Continue removing highest-VIF predictors
```

## Step 3: Reduction Strategies

### A. Domain Knowledge Priority (preferred)
- List all predictors; mark those most ecologically relevant to the target species/process
- When two correlated predictors must be reduced, keep the one with stronger ecological rationale
- Document the justification for each kept predictor

### B. VIF Stepwise Removal
- Remove the predictor with the highest VIF, one at a time, until all VIF <= 5 (or <= 10, lenient)
- `collinearity_check` does this. On a tie the later column is removed, so put preferred predictors first
- VIF <= 5 still allows |r| up to 0.89 between two predictors: check the pairs left

### C. PCA (last resort, when interpretability is secondary)
- Apply PCA to collinear predictor block
- Retain axes explaining ≥ 90% of variance
- Trade-off: loses direct interpretation of individual predictors

## Step 4: Document

`collinearity_check` writes VIF, largest |r| and decision in `collinearity_report.csv`. Record the reasons as well, for example:

| Predictor | VIF | Max_pairwise_r | Decision | Justification |
|-----------|-----|----------------|----------|---------------|
| bio1 | 2.3 | 0.61 | Keep | Key temperature variable |
| bio4 | 8.7 | 0.83 | Remove | Collinear with bio1 |
| bio12 | 1.9 | 0.45 | Keep | Key precipitation variable |

## Common Collinear Groups in Bioclimatic Variables

Typical only: groups change with the study area, so check the correlations of your own data.

| Group | Variables | Keep |
|-------|-----------|------|
| Temperature mean | bio1, bio10, bio11 | bio1 |
| Temperature seasonality | bio4, bio7 | bio4 |
| Wet-season and annual precipitation | bio12, bio13, bio16 | bio12 |
| Dry-season precipitation | bio14, bio17 (often with bio15) | bio17 or bio15 |
| Thermal extremes | bio5, bio6 | bio5 or bio6 (context-dependent) |
