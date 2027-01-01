# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript predict_distribution.R <model_rds> <predictor_stack_tif> <output_dir> [threshold_method] [scenario_label]
# Predict suitability from a fitted SDM (maxnet, gbm, randomForest, or ensemble list).
# Applies MaxTSS / P10 / MTP thresholding, computes MESS, and saves all rasters.

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "species-distribution-modeling"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive = TRUE, showWarnings = FALSE)

suppressPackageStartupMessages({
  library(terra)
})

this_file <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])
source(file.path(dirname(gsub("~+~", " ", this_file, fixed = TRUE)), "sdm_common.R"))

# ── Arguments ─────────────────────────────────────────────────────────────────
args             <- commandArgs(trailingOnly = TRUE)
model_rds        <- if (length(args) >= 1) args[1] else stop("model_rds required")
predictor_tif    <- if (length(args) >= 2) args[2] else stop("predictor_stack_tif required")
output_dir       <- if (length(args) >= 3) args[3] else "outputs/predictions"
threshold_method <- if (length(args) >= 4) args[4] else NA  # default: the one chosen when fitting
scenario_label   <- if (length(args) >= 5) args[5] else "current"

log_decision("scenario_label", scenario_label, "Label embedded in output filenames")

# ── Precondition checks ───────────────────────────────────────────────────────
if (!file.exists(model_rds)) {
  log_error("Model RDS not found: %s\nProbable cause: run_ensemble_sdm.R was not executed.\nCheck: the output of skills/species-distribution-modeling.\nPrevious skill: species-distribution-modeling", model_rds)
  stop("Missing model file: ", model_rds)
}
if (!file.exists(predictor_tif)) {
  log_error("Predictor stack not found: %s\nProbable cause: stack was not prepared.\nCheck: run stack_and_extract, or prepare_future_layers.R for a scenario.\nPrevious skill: species-distribution-modeling (stack_and_extract)", predictor_tif)
  stop("Missing predictor stack: ", predictor_tif)
}
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)

log_step(1, "Loading model and predictor stack")
model_obj  <- tryCatch(readRDS(model_rds), error = function(e) {
  log_error("Failed to read model RDS: %s\nProbable cause: corrupted file ou formato incompativel.\nCheck: Rscript que gerou o modelo usou saveRDS().", conditionMessage(e))
  stop(e)
})
predictors <- tryCatch(rast(predictor_tif), error = function(e) {
  log_error("Failed to read raster stack: %s\nProbable cause: invalid GeoTIFF or incorrect path.\nCheck: predictor_tif exists and has multiple layers.", conditionMessage(e))
  stop(e)
})
log_info("Model loaded: class = %s", class(model_obj)[1])
log_info("Predictor stack: %d layers, CRS = %s", nlyr(predictors), crs(predictors, describe = TRUE)$name)

# run_ensemble_sdm.R saves a list with $models; a single fitted model also works
is_ensemble <- !is.null(model_obj$models)
models  <- if (is_ensemble) model_obj$models else list(model = model_obj)
weights <- (if (is_ensemble) model_obj$auc_weights else NULL) %||%
           setNames(rep(1 / length(models), length(models)), names(models))
log_decision("ensemble_weights", paste(sprintf("%s = %.3f", names(weights), weights), collapse = ", "),
             "weights saved with the model; equal if none were saved")

# ── Step 2: Check predictors ──────────────────────────────────────────────────
log_step(2, "Checking predictor layers")
needed <- if (is_ensemble) model_obj$predictors %||% names(model_obj$training_data) else NULL
absent <- setdiff(needed, names(predictors))
if (length(absent) > 0) {
  log_error("Predictor stack lacks layers used by the model: %s\nCheck: layer names of %s\nPrevious skill: species-distribution-modeling (stack_and_extract)",
            paste(absent, collapse = ", "), predictor_tif)
  stop("Missing predictor layers: ", paste(absent, collapse = ", "))
}
if (!is.null(needed)) predictors <- predictors[[needed]]

# ── Step 3: Generate suitability predictions ──────────────────────────────────
log_step(3, "Predicting suitability")
pred <- tryCatch(predict_ensemble_raster(models, weights, predictors), error = function(e) {
  log_error("Prediction failed: %s\nCheck: the stack has the same predictors as the model.", conditionMessage(e))
  stop(e)
})
suit_mean <- pred$mean
if (length(models) > 1) {
  unc_file <- file.path(output_dir, paste0("uncertainty_", scenario_label, ".tif"))
  writeRaster(pred$sd, unc_file, overwrite = TRUE)
  log_info("Uncertainty raster saved: %s", unc_file)
}
suit_file <- file.path(output_dir, paste0("suitability_", scenario_label, ".tif"))
writeRaster(suit_mean, suit_file, overwrite = TRUE)
log_info("Suitability raster saved: %s", suit_file)

# ── Step 4: Threshold to binary map ───────────────────────────────────────────
log_step(4, "Applying threshold")
tv <- if (is_ensemble) model_obj$threshold_values else NULL
if (is.null(tv)) {
  log_error("The model file has no thresholds from the training presences, so no binary map can be made.\nCheck: refit with the current run_ensemble_sdm.R.\nPrevious skill: species-distribution-modeling")
  stop("No threshold_values in model file.")
}
if (is.na(threshold_method)) threshold_method <- model_obj$threshold_method %||% "P10"
if (!threshold_method %in% names(tv)) {
  log_error("Unknown threshold method '%s'. Use one of: %s", threshold_method, paste(names(tv), collapse = ", "))
  stop("Unknown threshold method: ", threshold_method)
}
threshold_val <- unname(tv[threshold_method])
log_decision("threshold", sprintf("%.4f", threshold_val), paste(threshold_method, "from the training presences"))

binary_map <- ifel(suit_mean >= threshold_val, 1L, 0L)
bin_file   <- file.path(output_dir, paste0("binary_", scenario_label, ".tif"))
writeRaster(binary_map, bin_file, overwrite = TRUE, datatype = "INT1U")
log_info("Binary map saved: %s (threshold = %.4f)", bin_file, threshold_val)

# ── Step 5: MESS analysis ──────────────────────────────────────────────────────
log_step(5, "Computing MESS (multivariate environmental similarity surface)")
mess_map <- if (is_ensemble && !is.null(model_obj$training_data)) {
  mess_raster(predictors, model_obj$training_data)
} else {
  log_warn("No training_data in model file; MESS not computed."); NULL
}

if (!is.null(mess_map)) {
  mess_file <- file.path(output_dir, paste0("mess_", scenario_label, ".tif"))
  writeRaster(mess_map, mess_file, overwrite = TRUE)

  pct_novel <- mean(values(mess_map) < 0, na.rm = TRUE) * 100
  if (pct_novel > 20) {
    log_warn("%.1f%% of the prediction area is in novel climate space (MESS < 0). Predictions in those areas are unreliable.", pct_novel)
  } else {
    log_info("MESS: %.1f%% of area is novel climate space (threshold: 20%%)", pct_novel)
  }
  log_info("MESS raster saved: %s", mess_file)
}

# ── Step 6: Summary CSV ────────────────────────────────────────────────────────
log_step(6, "Computing prediction summary statistics")

area <- suitable_area(suit_mean, binary_map)

summary_df <- data.frame(
  scenario          = scenario_label,
  threshold_method  = threshold_method,
  threshold_value   = round(threshold_val, 4),
  total_area_km2    = round(area$total_km2, 1),
  suitable_area_km2 = round(area$suitable_km2, 1),
  pct_suitable      = round(area$pct, 2),
  mean_suitability  = round(mean(values(suit_mean), na.rm = TRUE), 4),
  stringsAsFactors  = FALSE
)

sum_file <- file.path(output_dir, "prediction_summary.csv")
write.csv(summary_df, sum_file, row.names = FALSE)
log_info("Summary: suitable area = %.1f km2 (%.1f%% of %.1f km2 total)",
         area$suitable_km2, area$pct, area$total_km2)
log_info("Prediction summary saved: %s", sum_file)

log_step(7, sprintf("Done — all outputs written to: %s", output_dir))
