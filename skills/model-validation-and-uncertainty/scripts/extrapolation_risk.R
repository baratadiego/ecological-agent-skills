# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript extrapolation_risk.R <training_stack_tif> <projection_stack_tif> <output_dir>
#
# Arguments:
#   training_raster_stack.tif   : Multi-band GeoTIFF used for model calibration
#   projection_raster_stack.tif : Multi-band GeoTIFF for the projection area/period
#   output_dir                  : Directory for outputs (created if absent)
#
# Outputs:
#   mop_layer.tif              — MOP raster (0 = strict extrapolation, 1 = closest to the calibration conditions)
#   mess_layer.tif             — MESS raster (negative = novel environment)
#   extrapolation_summary.csv  — Summary statistics (% area per threshold)
#   extrapolation_plots.png    — Side-by-side MOP and MESS maps

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "model-validation-and-uncertainty"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

suppressPackageStartupMessages(library(terra))

# ── 1. Parse arguments ──────────────────────────────────────────────────────
log_step(1, "Parse arguments and validate inputs")
args <- commandArgs(trailingOnly = TRUE)

if (length(args) < 3) {
  log_warn("Fewer than 3 arguments provided. Using default paths for testing.")
  train_path  <- "data/predictors/env_train.tif"
  proj_path   <- "data/predictors/env_proj.tif"
  output_dir  <- "output/extrapolation"
} else {
  train_path  <- args[1]
  proj_path   <- args[2]
  output_dir  <- args[3]
}

log_decision("train_path", train_path, "raster stack used for model calibration")
log_decision("proj_path",  proj_path,  "raster stack for the projection area/period")

if (!file.exists(train_path)) {
  log_error(
    "Failed to validate inputs: training raster not found: %s\nProbable cause: incorrect path or GeoTIFF file not generated\nCheck: the training_raster_stack.tif argument and the working directory\nPrevious skill: species-distribution-modelling",
    train_path
  )
  stop("Training raster not found.")
}
if (!file.exists(proj_path)) {
  log_error(
    "Failed in validate inputs: projection raster not found: %s\nProbable cause: incorrect path or GeoTIFF file not yet generated\nCheck: the projection_raster_stack.tif argument and working directory\nPrevious skill: species-distribution-modelling",
    proj_path
  )
  stop("Projection raster not found.")
}

# ── 2. Create output directory ───────────────────────────────────────────────
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)

# ── 3. Load raster stacks ────────────────────────────────────────────────────
log_step(2, "Load raster stacks")
tryCatch({
  log_info("Loading training stack: %s", train_path)
  train_stack <- rast(train_path)

  log_info("Loading projection stack: %s", proj_path)
  proj_stack  <- rast(proj_path)
}, error = function(e) {
  log_error(
    "Failed in load rasters: %s\nProbable cause: corrupted GeoTIFF file or format not supported\nCheck: TIF file integrity using gdalinfo\nPrevious skill: species-distribution-modelling",
    conditionMessage(e)
  )
  stop(e)
})

# Validate that both stacks have the same layers
if (!setequal(names(train_stack), names(proj_stack))) {
  mismatched <- setdiff(names(train_stack), names(proj_stack))
  log_error(
    "Failed in validate layers: layer names differ between training and projection stacks.\nLayers missing in projection: %s\nProbable cause: stacks generated with different variables\nCheck: that both TIFs have the same named bands\nPrevious skill: species-distribution-modelling",
    paste(mismatched, collapse = ", ")
  )
  stop("Layer name mismatch between training and projection stacks.\n  Missing in projection: ",
       paste(mismatched, collapse = ", "))
}

# Reorder projection layers to match training layer order
proj_stack <- proj_stack[[names(train_stack)]]
n_vars <- nlyr(train_stack)
log_info("Variables (%d): %s", n_vars, paste(names(train_stack), collapse = ", "))

# ── 4. Extract calibration reference values ──────────────────────────────────
log_step(3, "Extract calibration reference values")
tryCatch({
  cal_vals <- as.data.frame(train_stack, na.rm = TRUE)
  log_info("Calibration pixels extracted: %d", nrow(cal_vals))

  if (nrow(cal_vals) < 100) {
    log_warn("Only %d non-NA calibration pixels. MOP estimates may be unstable.", nrow(cal_vals))
  }

}, error = function(e) {
  log_error(
    "Failed in extract calibration values: %s\nProbable cause: training raster with all NA pixels\nCheck: training raster mask and extent\nPrevious skill: species-distribution-modelling",
    conditionMessage(e)
  )
  stop(e)
})

# ── 5. Compute MOP (Mobility-Oriented Parity) ────────────────────────────────
# Reference: Owens et al. 2013. Ecol. Model. 263:10-18.
# DOI: 10.1016/j.ecolmodel.2013.04.011
#
# For each projection cell: mean distance (standardised Euclidean) to the nearest 10% of the calibration
# cells, as 1 - distance / largest distance. Cells with a predictor outside the calibration range are
# strict extrapolation: MOP = 0. In-range cells stay above 0. Because of the division by the largest
# distance, values above 0 rank cells within one projection; they do not compare different projections.

# MESS (Elith et al. 2010), same as in the SDM scripts: below 0 = a predictor is outside the range
mess_values <- function(newdata, reference) {
  sim <- vapply(names(reference), function(v) {
    p <- newdata[[v]]; ref <- sort(reference[[v]]); lo <- ref[1]; hi <- ref[length(ref)]
    f <- 100 * findInterval(p, ref, left.open = TRUE) / length(ref)
    span <- max(hi - lo, .Machine$double.eps)
    ifelse(f == 0, 100 * (p - lo) / span,
           ifelse(f <= 50, 2 * f, ifelse(f < 100, 2 * (100 - f), 100 * (hi - p) / span)))
  }, numeric(nrow(newdata)))
  do.call(pmin, as.data.frame(matrix(sim, nrow = nrow(newdata))))
}

mop_values <- function(newdata, reference, near = 0.1, max_reference = 2000, chunk = 2000) {
  X <- as.matrix(newdata); ref <- as.matrix(reference)
  outside <- rowSums(sweep(X, 2, apply(ref, 2, min), "<") | sweep(X, 2, apply(ref, 2, max), ">")) > 0
  centre <- colMeans(ref); sdev <- apply(ref, 2, sd); sdev[sdev == 0] <- 1
  if (nrow(ref) > max_reference) {     # the range above uses every cell; the distances, a sample
    set.seed(42)
    ref <- ref[sample(nrow(ref), max_reference), , drop = FALSE]
  }
  X <- t((t(X) - centre) / sdev); ref <- t((t(ref) - centre) / sdev)
  k <- max(1, ceiling(near * nrow(ref))); ref2 <- rowSums(ref^2)
  distance <- unlist(lapply(split(seq_len(nrow(X)), (seq_len(nrow(X)) - 1) %/% chunk), function(i) {
    x <- X[i, , drop = FALSE]
    d2 <- pmax(outer(rowSums(x^2), ref2, "+") - 2 * x %*% t(ref), 0)
    apply(d2, 1, function(d) mean(sqrt(sort(d, partial = k)[1:k])))
  }), use.names = FALSE)
  ifelse(outside, 0, pmax(1 - distance / max(distance, .Machine$double.eps), 1e-6))
}

log_step(4, "Compute MOP layer (Owens et al. 2013)")
log_decision("mop_reference", "nearest 10% of up to 2000 calibration cells", "Owens et al. 2013; sample with a fixed seed")
tryCatch({
  proj_vals <- as.data.frame(values(proj_stack))
  valid     <- which(stats::complete.cases(proj_vals))
  full_vals <- rep(NA_real_, ncell(proj_stack))
  full_vals[valid] <- mop_values(proj_vals[valid, , drop = FALSE], cal_vals)
  mop_rast <- rast(proj_stack[[1]])
  values(mop_rast) <- full_vals
  names(mop_rast)  <- "MOP"

  # Save MOP raster
  mop_path <- file.path(output_dir, "mop_layer.tif")
  writeRaster(mop_rast, mop_path, overwrite = TRUE)
  log_info("Saved: %s", mop_path)
}, error = function(e) {
  log_error(
    "Failed in MOP computation: %s\nProbable cause: insufficient memory for large rasters or unexpected NA values\nCheck: projection raster size and available memory\nPrevious skill: model-validation-and-uncertainty (calibration extraction)",
    conditionMessage(e)
  )
  stop(e)
})

# ── 6. Compute MESS (Multivariate Environmental Similarity Surfaces) ─────────
# Reference: Elith et al. 2010. Meth. Ecol. Evol. 1:330-342.
# DOI: 10.1111/j.2041-210X.2010.00036.x
#
# MESS < 0 indicates novel environment relative to calibration reference set.

log_step(5, "Compute MESS layer (Elith et al. 2010)")
tryCatch({
  log_info("Computing MESS layer...")

  full_vals[valid] <- mess_values(proj_vals[valid, , drop = FALSE], cal_vals)
  mess_rast <- rast(proj_stack[[1]])
  values(mess_rast) <- full_vals
  names(mess_rast) <- "MESS"

  # Save MESS raster
  mess_path <- file.path(output_dir, "mess_layer.tif")
  writeRaster(mess_rast, mess_path, overwrite = TRUE)
  log_info("Saved: %s", mess_path)
}, error = function(e) {
  log_error(
    "Failed in MESS computation: %s\nProbable cause: unexpected values in the rasters\nCheck: the projection stack\nPrevious skill: model-validation-and-uncertainty (calibration extraction)",
    conditionMessage(e)
  )
  stop(e)
})

# ── 7. Compute summary statistics ────────────────────────────────────────────
log_step(6, "Compute extrapolation summary statistics")
tryCatch({
  # Share of the true area, not of the cells: on a longitude/latitude grid the cells shrink towards the poles
  cell_area <- if (crs(mop_rast) == "") rep(1, ncell(mop_rast)) else values(cellSize(mop_rast, unit = "km"))[, 1]
  pct_area  <- function(r, test) {
    v <- values(r)[, 1]; ok <- !is.na(v)
    round(100 * sum(cell_area[ok & test(v)]) / sum(cell_area[ok]), 2)
  }
  pct_mop_zero <- pct_area(mop_rast,  function(v) v == 0)
  pct_mop_025  <- pct_area(mop_rast,  function(v) v < 0.25)
  pct_mop_050  <- pct_area(mop_rast,  function(v) v < 0.50)
  pct_mess_neg <- pct_area(mess_rast, function(v) v < 0)

  summary_df <- data.frame(
    metric = c("pct_area_MOP_zero",
               "pct_area_MOP_lt_0.25",
               "pct_area_MOP_lt_0.50",
               "pct_area_MESS_negative"),
    value  = c(pct_mop_zero, pct_mop_025, pct_mop_050, pct_mess_neg),
    interpretation = c(
      "Strict extrapolation (MOP = 0)",
      "Farthest from the calibration conditions, within this projection (MOP < 0.25)",
      "Far from the calibration conditions, within this projection (MOP < 0.50)",
      "Novel environment in MESS (MESS < 0)"
    )
  )

  csv_path <- file.path(output_dir, "extrapolation_summary.csv")
  write.csv(summary_df, csv_path, row.names = FALSE)
  log_info("Saved: %s", csv_path)
}, error = function(e) {
  log_error(
    "Failed in summary statistics: %s\nProbable cause: invalid MOP or MESS rasters\nCheck: previous steps for error messages\nPrevious skill: model-validation-and-uncertainty (MOP/MESS computation)",
    conditionMessage(e)
  )
  stop(e)
})

# ── 8. Automatic warning if extrapolation is severe ──────────────────────────
if (pct_mop_zero > 10) {
  log_warn(
    "STRICT EXTRAPOLATION WARNING: %.1f%% of the projection area has MOP = 0 (at least one predictor is outside the calibration range). These pixels MUST be masked in publication figures.",
    pct_mop_zero
  )
}

# ── 9. Side-by-side diagnostic plots ─────────────────────────────────────────
log_step(7, "Generate extrapolation diagnostic plots")
tryCatch({
  png(file.path(output_dir, "extrapolation_plots.png"),
      width = 1600, height = 700, res = 150)
  par(mfrow = c(1, 2), mar = c(4, 4, 3, 5))

  # MOP map
  plot(mop_rast, main = "MOP (0 = strict extrapolation)",
       col = rev(terrain.colors(100)),
       legend = TRUE, axes = FALSE)
  mtext(paste0("MOP = 0: ", pct_mop_zero, "% | MOP < 0.25: ", pct_mop_025, "%"),
        side = 1, cex = 0.8)

  # MESS map (diverging palette: red = novel, blue = similar)
  mess_cols <- colorRampPalette(c("red", "white", "steelblue"))(100)
  plot(mess_rast, main = "MESS (negative = novel environment)",
       col = mess_cols,
       legend = TRUE, axes = FALSE)
  mtext(paste0("MESS < 0: ", pct_mess_neg, "%"),
        side = 1, cex = 0.8)

  dev.off()
  log_info("Saved: %s", file.path(output_dir, "extrapolation_plots.png"))
}, error = function(e) {
  log_error(
    "Failed in diagnostic plots: %s\nProbable cause: graphics device not available or invalid rasters\nCheck: X11/display availability and raster integrity\nPrevious skill: model-validation-and-uncertainty (MOP/MESS computation)",
    conditionMessage(e)
  )
  stop(e)
})

# ── 10. Final summary ─────────────────────────────────────────────────────────
log_info("========== EXTRAPOLATION SUMMARY ==========")
log_info("%% area MOP = 0    (strict extrapolation): %.2f%%", pct_mop_zero)
log_info("%% area MOP < 0.25 (far, relative)       : %.2f%%", pct_mop_025)
log_info("%% area MOP < 0.50 (far, relative)       : %.2f%%", pct_mop_050)
log_info("%% area MESS < 0   (novel environment)   : %.2f%%", pct_mess_neg)
log_info("===========================================")
