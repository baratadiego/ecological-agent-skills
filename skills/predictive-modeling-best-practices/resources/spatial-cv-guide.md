# Spatial Cross-Validation Guide

## Why Spatial CV?

Standard random k-fold CV assumes independence between train and test folds. Ecological and SDM data are almost always spatially autocorrelated — nearby sites share similar environments and species composition. Random splits leak spatial information across folds, producing optimistically biased performance estimates.

**Rule:** If the response variable is spatially structured (which is almost always true for ecological data), use spatial CV.

## Block CV

Divides the study area into square blocks. All points of a block go to the same fold.

```bash
python scripts/spatial_cv.py points_with_env.csv outputs/cv 5 300   # 5 folds, blocks of 300 km
```

The script lays blocks out in km at each latitude, spreads presences and absences evenly across folds, and compares
the block size with the approximate autocorrelation range of the 0/1 response (see Block Size). In R:

```r
library(blockCV)
# Auto-select block size based on spatial autocorrelation range
sac <- cv_spatial_autocor(
  x   = occ_sf,             # sf object with presence/background
  column = "response",
  plot = TRUE
)
blocks <- cv_spatial(
  x          = occ_sf,
  column     = "response",
  k          = 5,
  size       = sac$range,   # metres; the autocorrelation range as block size
  hexagon    = FALSE,
  report     = TRUE,
  plot       = TRUE
)
```

## Buffered Leave-One-Out (spatial LOO)

For each test point, exclude all training points within a buffer distance. Costly, but useful for small datasets.

```r
loo <- cv_buffer(
  x           = occ_sf,
  column      = "response",
  size        = sac$range,  # metres
  presence_bg = TRUE        # FALSE for presence-absence data
)
```

`ENMevaluate(partitions = "block")` of ENMeval is a different method: it splits the area into four groups.

## Block Size

Blocks should be at least as large as the spatial autocorrelation range. There is no rule by raster resolution or study
area: measure the range with `cv_spatial_autocor()` or a variogram of model residuals, and compare it with the log of
`spatial_cv.py`. That log gives a rough range: in simulations with 200 or more points it was within a factor of 2 in most
runs, less often when the range was more than half the width of the study area. It does not depend on the block size tried. "Not detected / low power" is common when points are few or far apart,
and neither that message nor the absence of a warning proves that the blocks are large enough. What matters most is the autocorrelation left in
the model residuals. The range of the response is usually longer, because predictors explain part of it, so it is a safe
first choice. If the blocks leave too few groups, reduce the number of folds before the block size.

## Number of Folds

- **k = 4 or 5:** Standard. Balances bias and variance.
- **k = 10:** For larger datasets (> 500 occurrences).
- **Leave-one-out with a buffer:** For very small datasets (< 30 occurrences).

## Checklist Before Running CV

- [ ] Measured the spatial autocorrelation range
- [ ] Block size ≥ autocorrelation range
- [ ] Each fold has presence AND background points
- [ ] No fold is empty or severely imbalanced (< 10 presences per fold)
- [ ] Same CV folds used across all candidate algorithms for fair comparison
