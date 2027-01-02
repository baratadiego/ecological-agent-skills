# Climate Scenario Preparation Guide

Preparing future climate layers for SDM projection: sources, SSPs, time horizons, and pipeline.

---

## 1. Sources of Future Climate Data

| Source | Resolution | SSPs available | Temporal coverage | Recommended for |
|---|---|---|---|---|
| **CHELSA-Future** | ~1 km (30 arc-sec) | SSP1-2.6, SSP3-7.0, SSP5-8.5; **no SSP2-4.5** | 2041–2070, 2071–2100; for others see the provider page | High resolution, bias-corrected; studies that do not need SSP2-4.5 |
| **WorldClim v2.1 future** | 30 arc-sec (~1 km), 2.5, 5 and 10 arc-min (~18 km) | SSP1-2.6, SSP2-4.5, SSP3-7.0, SSP5-8.5 | 2021–2040, 2041–2060, 2061–2080, 2081–2100 | **First choice when SSP2-4.5 is needed** |
| **CMIP6 raw** | ~100 km (1°) | All SSPs from each GCM | Monthly, 1850–2100 | Research requiring specific GCM; requires statistical downscaling |
| **TerraClimate** | ~4 km | N/A (historical only) | 1958–present | Historical baseline calibration |

The sources differ in scenarios and periods, and both change with time. Before you choose, check on the provider page
which scenarios, periods, GCMs and resolutions exist. Take the current layers from the same source and version.

**Key reference:** Karger et al. 2017 (CHELSA v1). DOI: [10.1038/sdata.2017.122](https://doi.org/10.1038/sdata.2017.122)

**Download portals:**
- CHELSA: https://chelsa-climate.org/downloads/
- WorldClim: https://worldclim.org/data/cmip6/cmip6climate.html

---

## 2. SSPs — Shared Socioeconomic Pathways

| SSP | Common name | Radiative forcing (2100) | Temperature anomaly (°C, 2100) | When to use |
|---|---|---|---|---|
| **SSP1-2.6** | Optimistic / sustainability | 2.6 W/m² | ~1.8°C | Show "best case" scenario |
| **SSP2-4.5** | Intermediate | 4.5 W/m² | ~2.7°C | Include if the source has it (WorldClim) — intermediate trajectory |
| **SSP3-7.0** | Regional rivalry | 7.0 W/m² | ~3.6°C | Regional fragmentation scenarios |
| **SSP5-8.5** | High emissions / fossil fuel | 8.5 W/m² | ~4.4°C | **Always include** — worst-case bound |

Warming is for 2081–2100 relative to 1850–1900, as in IPCC AR6. The baseline of CHELSA (1981–2010) and WorldClim (1970–2000)
is already warmer than 1850–1900, so the change between your current and future layers is smaller than the table says.

**Minimum reporting standard:** at least two scenarios, one lower and one worst-case:
- WorldClim: **SSP2-4.5** and **SSP5-8.5**
- CHELSA, which has no SSP2-4.5: **SSP1-2.6** or **SSP3-7.0**, and **SSP5-8.5**. Say in the report that the intermediate scenario is missing

Including SSP1-2.6 (optimistic) is recommended to illustrate the conservation value of mitigation.

---

## 3. Standard Time Horizons

| Label | WorldClim period | Commonly called |
|---|---|---|
| Near future | 2021–2040 | "2030" |
| Mid-century | 2041–2060 | **"2050"** (most used) |
| Late-century | 2061–2080 | **"2070"** (most used) |
| End-of-century | 2081–2100 | "2100" |

CHELSA uses periods of 30 years: 2041–2070 for mid-century and 2071–2100 for the end of the century.

**Recommendation:** Report at minimum two periods for each SSP, as the source defines them: 2041–2060 and 2061–2080 with WorldClim, 2041–2070 and 2071–2100 with CHELSA. Two SSPs then give 4 projections. Name the full period in the report: "2050" means different years in each source.

---

## 4. Mandatory Preparation Pipeline

`scripts/prepare_future_layers.R` does steps 2 to 5 in one run, for layers that may differ in grid. Name the class
layers (land cover, soil) in its last argument, `categorical_layers`: they take the class of the cell at the centre.

```bash
Rscript scripts/prepare_future_layers.R predictors_stack.tif future_dir g_area.shp output ssp585 2050 landcover
```

The output has the extent of the first argument. To project beyond the area where the model was fitted, for example to
see a range shift, first build a current stack that covers the whole G area with `stack_and_extract`, and pass that one.
It needs the same layers, names and resolution as the calibration stack. The script warns when part of the G area is missing.

Layers are matched by name, or by bioclimatic number (`wc2.1_10m_bio_12` and `bio12`). Check the pairs in the log.

The code below shows the same steps by hand for continuous layers only. `method = "bilinear"` on a class layer
invents classes; use `method = "near"` for it.

Follow these steps in order before passing any future layer to a model:

### Step 1 — Download future layers
Download the same set of bioclimatic/environmental variables that were selected
during calibration. **Never add or remove variables between current and future.**

```r
# Example: listing CHELSA-Future files for a specific SSP and GCM
# Usual file name: CHELSA_{var}_2041-2070_{gcm}_{ssp}_V.2.1.tif (compare with the files you downloaded)
chelsa_files <- list.files("data/chelsa_future/ssp585_2041-2070/", pattern = "\\.tif$",
                            full.names = TRUE)
```

### Step 2 — Reproject to the grid of the current stack

```r
suppressPackageStartupMessages(library(terra))

# Current stack that covers the G area, with the layers and resolution of the calibration stack
ref_stack    <- rast("data/predictors/env_current_G.tif")
future_stack <- rast(chelsa_files)

# Reproject once, straight to the grid of the current stack
future_stack <- project(future_stack, ref_stack, method = "bilinear")
```

### Step 3 — Mask to projection area (G area)

The projection area (G area) is typically the full study continent or biome.
It must be the same for all SSPs and time periods.

```r
study_area <- vect("data/study_area/g_area.shp")
future_stack <- mask(future_stack,   study_area)
```

### Step 4 — Verify identical geometry with terra::compareGeom()

This is **critical** — silent geometry mismatches cause wrong predictions.

```r
# compareGeom returns TRUE if extent, resolution, CRS all match
if (!compareGeom(ref_stack, future_stack, res = TRUE, stopOnError = FALSE)) stop("Geometry mismatch. Check CRS and extent.")
message("Geometry check passed.")
```

### Step 5 — Verify layer names match calibration stack

Layer name matching is **critical for maxnet and biomod2** — the model uses
names to match predictors. A mismatch causes silent wrong variable assignment.

```r
# Check names
ref_names    <- names(ref_stack)
future_names <- names(future_stack)

missing_in_future <- setdiff(ref_names, future_names)
extra_in_future   <- setdiff(future_names, ref_names)

if (length(missing_in_future) > 0) {
  stop("Future stack is missing layers present in calibration: ",
       paste(missing_in_future, collapse = ", "))
}

if (length(extra_in_future) > 0) {
  message("Extra layers in future stack (will be dropped): ",
          paste(extra_in_future, collapse = ", "))
  future_stack <- future_stack[[ref_names]]  # subset to calibration variables
}

# Reorder to match calibration
future_stack <- future_stack[[ref_names]]
message("Layer names verified and ordered.")
```

---

## 5. Quick-Reference Checklist

| Step | Check | Status |
|---|---|---|
| Same variables as calibration | All bioclim variables identical | ☐ |
| CRS matches calibration stack | `crs(future) == crs(train)` | ☐ |
| Resolution matches | `res(future) == res(train)` | ☐ |
| Extent matches after crop | `compareGeom()` returns TRUE | ☐ |
| Layer names identical and in same order | `names(future) == names(train)` | ☐ |
| Masked to G area polygon | `mask()` applied | ☐ |
| Output file saved with SSP+year label | `future_stack_ssp585_2050.tif` | ☐ |

---

## 6. Common Errors

- **Using different variables between current and future:** e.g., using bio1–bio5 for calibration but bio1–bio3 for future. This is an automatic error in maxnet.
- **Not clipping to G area:** projecting to a wider area than intended inflates apparent suitable area and may increase extrapolation.
- **Silent CRS incompatibilities:** `terra::project()` will reproject, but if you skip this step and the CRS differs by even the datum, predictions will be geographically offset.
- **Using a different GCM for each SSP:** GCMs have different temperature sensitivities; using different GCMs per SSP conflates SSP and GCM effects. Use the same GCM(s) across all SSPs.
- **Layer name mismatch after renaming:** CHELSA uses long names like `CHELSA_bio1_2041-2070_mpi-esm1-2-hr_ssp585_V.2.1`; rename layers to match short names (`bio1`, `bio2`, …) immediately after loading.

---

## 7. References

| Citation | DOI |
|---|---|
| Karger et al. 2017. Sci. Data 4:170122 (CHELSA) | [10.1038/sdata.2017.122](https://doi.org/10.1038/sdata.2017.122) |
| Fick & Hijmans 2017. Int. J. Climatol. (WorldClim 2) | [10.1002/joc.5086](https://doi.org/10.1002/joc.5086) |
| Eyring et al. 2016. Geosci. Model Dev. (CMIP6) | [10.5194/gmd-9-1937-2016](https://doi.org/10.5194/gmd-9-1937-2016) |
| O'Neill et al. 2016. Geosci. Model Dev. (SSPs) | [10.5194/gmd-9-3461-2016](https://doi.org/10.5194/gmd-9-3461-2016) |
| Zurell et al. 2020. Ecography (ODMAP) | [10.1111/ecog.04960](https://doi.org/10.1111/ecog.04960) |
