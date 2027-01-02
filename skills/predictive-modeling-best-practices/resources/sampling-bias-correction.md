# Sampling Bias Correction Guide

Detecting and correcting geographic sampling bias in occurrence records before SDM fitting.

---

## 1. Why Sampling Bias Distorts SDMs

Occurrence data from aggregated databases (GBIF, VertNet, iNaturalist) rarely represent
true species distributions. They reflect **where people search**, not where species occur.

### Sources of geographic bias

| Bias source | Mechanism | Effect on SDM |
|---|---|---|
| **Road/trail proximity** | Collectors follow accessible paths | Roadsides over-represented in environmental space |
| **Urban proximity** | Amateur naturalists concentrate near cities | Urban bioclimates over-represented |
| **Research institutions** | Field stations generate intense local records | Hyper-local clusters in training data |
| **National boundaries** | Data sharing policies differ by country | Abrupt density gradients at borders |
| **Language barriers** | Non-English-speaking regions under-sampled in GBIF | Geographic gaps unrelated to species ecology |

### Consequence for model fitting

When occurrence records are biased toward roadsides, MaxEnt or BRT will learn that
road-adjacent environments predict presence. Background points sampled randomly will
under-represent those environments. The model will incorrectly associate road proximity
with habitat suitability.

**Key reference:** Phillips et al. 2009. Sample selection bias and presence-only distribution models.
*Ecological Applications* 19: 181–197. DOI: [10.1890/07-2153.1](https://doi.org/10.1890/07-2153.1)

---

## 2. Detecting Sampling Bias

### Spatial thinning (standard — already in `ecological-data-foundation`)

Remove records closer than a specified distance to reduce spatial clustering:

```r
suppressPackageStartupMessages(library(spThin))
thinned <- thin(loc.data = occ_df,
                lat.col = "decimalLatitude",
                long.col = "decimalLongitude",
                spec.col = "species",
                thin.par = 10,        # minimum distance in km
                reps = 10,
                locs.thinned.list.return = TRUE,
                write.files = FALSE)
```

### Kernel density bias map

Visualise sampling density to diagnose the pattern of bias:

```r
suppressPackageStartupMessages(library(MASS))
suppressPackageStartupMessages(library(terra))

# Estimate 2D kernel density of occurrences
kde <- kde2d(occ_df$decimalLongitude, occ_df$decimalLatitude,
             n = 200,
             lims = c(range(occ_df$decimalLongitude) + c(-2, 2),
                      range(occ_df$decimalLatitude)  + c(-2, 2)))

# Convert to SpatRaster
bias_rast <- rast(list(x = kde$x, y = kde$y, z = kde$z))
plot(bias_rast, main = "Sampling density kernel (yellow = more sampled)")     # default palette of terra
```

### Environmental distribution comparison

Compare the sites visited with what is available. Use records of the whole taxonomic group (target group), not only the
focal species: occurrences of one species differ from the background because of its niche, so that difference is not
evidence of bias.

```r
visited_env   <- extract(env_stack, target_group_pts, ID = FALSE)   # all records of the group
available_env <- extract(env_stack, random_pts, ID = FALSE)         # random points of the study area

for (v in names(env_stack)) {
  ks_result <- ks.test(visited_env[[v]], available_env[[v]])
  cat(v, ": D =", round(ks_result$statistic, 3), "\n")
}
# A large D means that sampling effort does not represent the environment. Judge by D and by plots:
# with thousands of clustered records the p-value is always small.
```

---

## 3. Correction Methods

### Method 1 — Target-Group Background

**Concept:** Use occurrence records of all species from the same taxonomic group (e.g.,
all mammals, all birds) as the background. This approximates the sampling effort:
if a site was visited (evidenced by other species records), it should appear in the background.

**When to use:**
- When sampling effort tracks detectability (organised surveys, citizen science platforms)
- When a large pool of co-occurring taxonomic relatives exists in GBIF

**Limitations:**
- Assumes all species in the group have similar detectability
- Fails if the focal species was specifically targeted (e.g., camera trap targeted at jaguars)

```r
suppressPackageStartupMessages(library(rgbif))

# Target group: Carnivora records in the study region. occ_search() returns only the first `limit` records;
# for all of them use occ_download()
tg_bg <- occ_search(
  orderKey = 732,           # Carnivora taxon key
  hasCoordinate = TRUE,
  occurrenceStatus = "PRESENT",
  country = "BR",
  limit = 50000
)$data

# Remove focal species from background
tg_bg <- tg_bg[tg_bg$species != "Panthera onca", ]

bg_pts <- tg_bg[, c("decimalLongitude", "decimalLatitude")]
bg_pts <- na.omit(bg_pts)
```

**Report in ODMAP (Data section, background data):** "Background sampled from target-group (Carnivora) GBIF records (n = X) to account for collector bias."

---

### Method 2 — Bias-Weighted Background

**Concept:** Draw background points with probability proportional to sampling density, so that background and occurrences
share the same bias and it cancels out. Do not use the inverse: weights of 1 / density belong to the occurrences, and on
the background they double the bias.

```r
suppressPackageStartupMessages(library(MASS))
suppressPackageStartupMessages(library(terra))

# Density of sampling effort: use records of the whole target group if available
kde <- kde2d(effort_df$decimalLongitude, effort_df$decimalLatitude, n = 200,
             lims = c(range(effort_df$decimalLongitude) + c(-5, 5),
                      range(effort_df$decimalLatitude)  + c(-5, 5)))
bias_rast <- rast(list(x = kde$x, y = kde$y, z = kde$z))
crs(bias_rast) <- "EPSG:4326"

# Background drawn in proportion to effort, inside the study area only
bias_rast <- mask(resample(bias_rast, env_stack[[1]]), env_stack[[1]])
bg_pts <- spatSample(bias_rast, 10000, method = "weights", replace = TRUE, na.rm = TRUE, xy = TRUE)[, c("x", "y")]
```

With the density of the focal species itself, the correction also removes part of the true habitat signal.

---

### Method 3 — Environmental Filtering (thin in environmental space)

**Concept:** Instead of geographic thinning (by distance), thin occurrence records in
environmental space to reduce over-representation of common bioclimates.

**When to use:**
- When geographic thinning removes records in distinct habitats that happen to be close
- When most records cluster in one bioclimatic region

```r
suppressPackageStartupMessages(library(terra))

# Extract env values at occurrences
occ_env <- extract(env_stack, occ_pts, ID = FALSE)

# Create a raster in environmental space (first two PCA axes)
pca_res <- prcomp(na.omit(occ_env), scale. = TRUE)
occ_pca <- predict(pca_res, occ_env)[, 1:2]

# Grid sampling in environmental space (keep 1 record per cell)
env_grid_size <- 0.5  # in PC1/PC2 units — adjust based on variance explained

occ_pca_df <- as.data.frame(occ_pca)
occ_pca_df$cell_id <- paste(
  floor(occ_pca_df$PC1 / env_grid_size),
  floor(occ_pca_df$PC2 / env_grid_size)
)

# Keep one record per environmental cell (random); records without predictor values are left out
set.seed(42)
shuffled    <- sample(which(complete.cases(occ_pca)))
occ_thinned <- occ_df[shuffled[!duplicated(occ_pca_df$cell_id[shuffled])], ]
message("Environmental thinning: ", nrow(occ_df), " → ", nrow(occ_thinned), " records")
```

---

### Method 4 — Checkerboard / Spatial Partitioning

See `resources/spatial-cv-guide.md` for detailed implementation. Spatial partitioning
(checkerboard or block CV) does not correct bias but ensures that validation data are
geographically independent from training data, making model evaluation more realistic
under spatially biased training.

---

## 4. Decision Table — Which Method to Use

| Type of bias | Data available | Recommended method |
|---|---|---|
| Road/city proximity, known from KDE | Target-group records in GBIF | Target-group background |
| General sampling density gradient | Any | Bias-weighted background |
| Bioclimatic clustering (few env types over-sampled) | Environmental predictors | Environmental filtering |
| All of the above | Any | Combine: bias-weighted background + environmental filtering |
| Bias unknown but suspicious | Any | Spatial thinning (1 record per grid cell) as minimum |

---

## 5. Reporting in ODMAP

The **Data** section of ODMAP has the fields "Errors and biases" and "Background data". State there:
1. Which bias was detected and how (KDE, KS test, visual inspection)
2. Which correction method was applied
3. Key parameters (target group taxon, KDE bandwidth, grid cell size)

**Example text:**
> "Sampling bias was detected by comparing the environment of all Carnivora records with
> random points (KS statistic D = X for bio1 and Y for bio12). Bias was
> corrected using target-group background (all Carnivora records from GBIF within the
> study area, n = 12,450), excluding the focal species."

---

## 6. Common Pitfalls

- **Spatial thinning alone is not bias correction:** it reduces spatial clustering but
  does not address the underlying pattern of collector effort.
- **KDE bandwidth selection is subjective:** `kde2d` uses a rule of thumb (`MASS::bandwidth.nrd`);
  compare with a data-driven one such as `ks::Hscv`, and report the value used.
- **Target-group background can introduce new bias:** it works only if the group was
  recorded in the same places and way as the focal species. If not, it adds its own bias. Compare the two maps.
- **Environmental filtering gives rare environments more weight:** each cell keeps one record
  however many it had, so a wrong coordinate in an odd environment also gains weight. Check the
  isolated points, and check how many records are left.

---

## 7. References

| Citation | DOI |
|---|---|
| Phillips et al. 2009. Ecol. Apps. 19:181–197 | [10.1890/07-2153.1](https://doi.org/10.1890/07-2153.1) |
| Fourcade et al. 2014. PLoS ONE 9:e97122 | [10.1371/journal.pone.0097122](https://doi.org/10.1371/journal.pone.0097122) |
| Kramer-Schadt et al. 2013. Diversity and Distributions 19:1366–1379 | [10.1111/ddi.12096](https://doi.org/10.1111/ddi.12096) |
| Warton & Shepherd 2010. Ann. Appl. Stat. | [10.1214/10-AOAS331](https://doi.org/10.1214/10-AOAS331) |
