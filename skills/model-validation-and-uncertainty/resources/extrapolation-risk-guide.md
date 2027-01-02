# Extrapolation Risk Guide

Assessing environmental novelty before interpreting model projections.

---

## 1. Interpolation vs Extrapolation in Environmental Space

A species distribution model learns relationships between occurrence records and
environmental predictors within the **calibration area** (M area). When a model
is projected to a new region or time period, every prediction pixel falls into one
of two categories:

| Category | Definition | Risk |
|---|---|---|
| **Interpolation** | Pixel lies within the multivariate environmental range seen at calibration | Low — model is working within its learned space |
| **Extrapolation (strict)** | Pixel has at least one predictor value outside the full range observed in calibration | High — model must extrapolate; response is undefined |
| **Extrapolation (combinatorial)** | Pixel has individual values within calibration range, but their *combination* was not observed | Medium-High — subtler but still novel |

**Key principle:** All three methods below (MOP, ExDet, MESS) detect different
aspects of environmental novelty. None of them tells you *whether* the model will
extrapolate correctly — only that it *is* extrapolating.

---

## 2. MOP — Mobility-Oriented Parity

**Reference:** Owens et al. 2013. Constraints on interpretation of ecological niche
models by limited environmental ranges on calibration areas.
*Ecological Modelling* 263: 10–18.
DOI: [10.1016/j.ecolmodel.2013.04.011](https://doi.org/10.1016/j.ecolmodel.2013.04.011)

### What MOP measures

For each projection cell, MOP takes the mean distance, in standardised predictor space, to the nearest 10% of the
calibration cells. `extrapolation_risk` writes it as `1 - distance / largest distance`:

- **MOP = 0:** strict extrapolation. At least one predictor is outside the range seen in calibration.
- **MOP above 0:** every predictor is in range. Higher values are closer to the calibration conditions.

The division by the largest distance makes values above 0 **relative to one projection**. They show where, within a map,
predictions are least supported. Do not compare them between scenarios, and do not read 0.25 or 0.50 as general limits.
To compare scenarios, use the share of the area in strict extrapolation (MOP = 0, the same cells as MESS < 0).

### Interpretation

| MOP value | Interpretation | Action |
|---|---|---|
| = 0 | Strict extrapolation | Mask in publication figures |
| Above 0, low | In range, but far from most calibration conditions | Show the MOP map beside the prediction |
| High | Close to the calibration conditions | Interpret predictions normally |

Use `scripts/extrapolation_risk.R` or `scripts/extrapolation_risk.py`; both use the same formulas.

---

## 3. ExDet — Extrapolation Detection

**Reference:** Mesgaran et al. 2014. Here be dragons: a tool for quantifying novelty
due to covariate range and correlation change when projecting species distribution
models. *Diversity and Distributions* 20: 1147–1159.
DOI: [10.1111/ddi.12209](https://doi.org/10.1111/ddi.12209)

### What ExDet measures

ExDet distinguishes two types of extrapolation:

| Type | Code | Meaning |
|---|---|---|
| **NT1** (univariate) | Below 0 | At least one predictor is outside its calibration min–max range |
| **Analogue** | 0 to 1 | All predictors in range, and the combination is no further from the centre than the calibration data |
| **NT2** (combinatorial) | Above 1 | All predictors in range, but the combination is novel |

**NT1 extrapolation is the most dangerous** — the model is predicting beyond any
observed value for that variable. NT2 is subtler but still represents novel
environmental combinations that the model has not seen.

### R code (manual ExDet)

```r
calc_exdet <- function(train_mat, proj_mat) {
  train_mat <- train_mat[complete.cases(train_mat), , drop = FALSE]
  lo <- apply(train_mat, 2, min)
  hi <- apply(train_mat, 2, max)
  # NT1: distance outside the range, in units of the range, summed over predictors (0 if all are inside)
  below <- sweep(sweep(proj_mat, 2, lo, "-"), 2, hi - lo, "/")
  above <- sweep(sweep(-proj_mat, 2, hi, "+"), 2, hi - lo, "/")
  nt1   <- rowSums(pmin(below, above, 0))
  # NT2: squared Mahalanobis distance, divided by the largest one in the calibration data
  mu  <- colMeans(train_mat)
  S   <- cov(train_mat)
  nt2 <- mahalanobis(proj_mat, mu, S) / max(mahalanobis(train_mat, mu, S))
  ifelse(nt1 < 0, nt1, nt2)
}
```

---

## 4. MESS — Multivariate Environmental Similarity Surfaces

**Tool:** `scripts/extrapolation_risk.R` or `.py`. By hand, `predicts` (`dismo::mess()` does not read `terra` rasters).

**Reference:** Elith et al. 2010. The art of modelling range-shifting species.
*Methods in Ecology and Evolution* 1: 330–342.
DOI: [10.1111/j.2041-210X.2010.00036.x](https://doi.org/10.1111/j.2041-210X.2010.00036.x)

### What MESS measures

MESS computes a similarity score for each projection pixel relative to the
calibration reference set. Negative MESS values indicate novel environments.

```r
suppressPackageStartupMessages(library(terra))
suppressPackageStartupMessages(library(predicts))   # not in environment.yaml

# Reference points from calibration area
ref_pts <- as.data.frame(train_stack, na.rm = TRUE)

# MESS calculation
mess_rast <- predicts::mess(proj_stack, ref_pts)
```

- **MESS > 0:** similar to calibration set
- **MESS = 0:** boundary of calibration range
- **MESS < 0:** novel environment; magnitude indicates degree of novelty

---

## 5. Comparative Summary

| Method | What it detects | Scale | Distinguishes NT1/NT2 | R package | Java needed |
|---|---|---|---|---|---|
| **MOP** | Overall proximity to calibration cloud | 0–1 (continuous) | No | `terra` (custom) | No |
| **ExDet** | Univariate (NT1) and combinatorial (NT2) extrapolation | Continuous (below 0 = NT1, 0–1 = analogue, above 1 = NT2) | Yes | Custom / `ntbox` | No |
| **MESS** | Multivariate similarity | Continuous (negative=novel) | No | The script, or `predicts` | No |

**Recommendation for publication:**
- **Minimum:** always compute MOP; mask MOP = 0 pixels in figures
- **Recommended:** compute MESS as well: it shows how far out of range a cell is
- **Full analysis:** use ExDet to distinguish NT1 from NT2 and to find novel combinations of values that are in range

---

## 6. Practical Recommendations

1. **Always run MOP before interpreting future projections.** Do not publish
   suitability maps without showing MOP alongside them.
2. **Mask MOP = 0 pixels in publication figures.** Use `terra::mask()` with the
   MOP layer thresholded at 0.
3. **Report the % of projection area with MOP = 0** in the methods section.
4. If it is large, add an explicit caveat in the abstract or results section.
5. Strict extrapolation tends to grow with more extreme SSPs and longer time
   horizons: report it for each SSP.

### Concern thresholds

Always mask the cells with MOP = 0; the table says what to add. The limits are rules of thumb, not published thresholds.

| % area with MOP = 0 | Recommended action |
|---|---|
| < 10% | Report the share in the methods |
| 10–30% | Report it in the results and in the figure caption |
| > 30% | Severe: also show the MOP map, and say so in the abstract |
| > 50% | Also consider a smaller projection area |

---

## 7. Common Pitfalls

- **Ignoring MOP entirely:** projecting to future SSP5-8.5 without any novelty
  assessment is a major reviewer concern and methodological flaw.
- **Confusing MESS negative values with unsuitable habitat:** MESS < 0 means
  *novel environment*, not predicted *absence*. These are independent signals.
- **Taking MESS as a check of MOP:** both mark the same cells as out of range, so one does not
  confirm the other. MESS adds how far out of range a cell is; MOP adds how far a cell in range is from the data.
- **Not separating NT1 from NT2 when temperatures exceed calibration range:** for
  climate change projections where temperature strictly exceeds historical range,
  NT1 extrapolation is certain — ExDet makes this explicit.
- **Masking too aggressively:** masking low values above 0 removes cells that are in range. Use MOP = 0 as the primary mask.

---

## 8. References

| Citation | DOI |
|---|---|
| Owens et al. 2013. Ecol. Model. 263:10–18 | [10.1016/j.ecolmodel.2013.04.011](https://doi.org/10.1016/j.ecolmodel.2013.04.011) |
| Mesgaran et al. 2014. Div. Dist. 20:1147–1159 | [10.1111/ddi.12209](https://doi.org/10.1111/ddi.12209) |
| Elith et al. 2010. Meth. Ecol. Evol. 1:330–342 | [10.1111/j.2041-210X.2010.00036.x](https://doi.org/10.1111/j.2041-210X.2010.00036.x) |
| Peterson et al. 2011. Ecological Niches and Geographic Distributions. Princeton UP | ISBN 978-0691136882 |
