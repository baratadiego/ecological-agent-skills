# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript tune_maxnet.R <occurrences_csv> <predictor_stack_tif> <output_dir> [rm_values] [fc_values] [selected_predictors_txt] [--species="Genus epithet"]
# Requires: ENMeval (2.0 or later), maxnet, terra, ggplot2
#
# Compares MaxEnt settings with ENMeval and spatial block partitions, then selects by
# omission rate and AICc. Defaults: rm "0.5,1,1.5,2,3,4,6", fc "L,LQ,LQH,LQHP,LQHPT".
# --species is needed only if the occurrence file has more than one species.

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "species-distribution-modeling"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

suppressPackageStartupMessages({
  library(ENMeval)
  library(terra)
  library(ggplot2)
})
# No datum grids from the internet: the coordinates would depend on the connection
if ("projNetwork" %in% getNamespaceExports("terra")) suppressMessages(projNetwork(FALSE)) else
  invisible(terra:::.PROJ_network(FALSE, ""))   # older terra
this_file <- sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1])
source(file.path(dirname(gsub("~+~", " ", this_file, fixed = TRUE)), "sdm_common.R"))

fail <- function(...) {
  log_error(...)
  stop(sprintf(...), call. = FALSE)
}

# ── 1. Arguments and inputs ───────────────────────────────────────────────────
log_step(1, "Load occurrences and predictors")
args <- commandArgs(trailingOnly = TRUE)
named   <- startsWith(args, "--species=")
species <- if (any(named)) sub("^--species=", "", args[named])
args    <- args[!named]
if (length(args) < 3) fail("Three arguments are required: occurrences_csv, predictor_stack_tif, output_dir.")
occ_csv    <- args[1]
stack_tif  <- args[2]
output_dir <- args[3]
rm_vals <- as.numeric(strsplit(if (length(args) >= 4) args[4] else "0.5,1,1.5,2,3,4,6", ",")[[1]])
fc_vals <- strsplit(if (length(args) >= 5) args[5] else "L,LQ,LQH,LQHP,LQHPT", ",")[[1]]
sel_txt <- if (length(args) >= 6) args[6] else NULL
if (anyNA(rm_vals) || any(rm_vals <= 0)) fail("rm_values must be positive numbers separated by commas, not: %s", args[4])
for (f in c(occ_csv, stack_tif, sel_txt)) if (!file.exists(f)) fail("Input not found: %s", f)
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)

occ   <- tryCatch(select_species(read.csv(occ_csv), species), error = function(e)
  fail("%s: %s. Give one of these names with --species=", occ_csv, conditionMessage(e)))
stack <- terra::rast(stack_tif)
names(stack) <- valid_names(names(stack))
if (!is.null(sel_txt)) {
  keep <- intersect(make.names(trimws(readLines(sel_txt))), names(stack))
  if (length(keep) == 0) fail("No predictor in %s matches the raster layers: %s", sel_txt, paste(names(stack), collapse = ", "))
  stack <- stack[[keep]]
}
lon_col <- intersect(c("decimalLongitude", "longitude", "lon", "x"), names(occ))[1]
lat_col <- intersect(c("decimalLatitude",  "latitude",  "lat", "y"), names(occ))[1]
if (is.na(lon_col) || is.na(lat_col)) fail("Coordinate columns not found. Columns present: %s", paste(names(occ), collapse = ", "))

# Longitude/latitude columns are WGS84; x/y columns are in the CRS of the raster
xy <- as.matrix(occ[, c(lon_col, lat_col)])
if (lon_col != "x" && terra::crs(stack) != "" && !terra::same.crs("EPSG:4326", terra::crs(stack))) {
  xy <- terra::project(xy, from = "EPSG:4326", to = terra::crs(stack))
}
# One presence per cell, on cells with data
cell <- terra::cellFromXY(stack, xy)
ok   <- !is.na(cell) & !duplicated(cell) & stats::complete.cases(terra::extract(stack, xy))
occ_pts <- setNames(as.data.frame(xy[ok, , drop = FALSE]), c("x", "y"))
log_info("Presences used: %d of %d (one per cell, inside the predictors)", nrow(occ_pts), nrow(occ))
if (nrow(occ_pts) < 10) fail("Too few occurrences (%d) for calibration. At least 10 are needed.", nrow(occ_pts))
if (nrow(occ_pts) < 30) log_warn("Only %d presences. Calibration may be unstable below about 30.", nrow(occ_pts))

set.seed(42)
bg_pts <- sample_background(stack, 10000)
log_decision("background", nrow(bg_pts), "random cells of the predictor stack, by area")

# ── 2. Grid search ────────────────────────────────────────────────────────────
log_step(2, "Fit and evaluate every combination")
log_decision("grid", length(rm_vals) * length(fc_vals), "regularisation multiplier x feature classes")
log_decision("partitions", "block", "spatial blocks; random folds overstate performance (Roberts et al. 2017)")
eval_out <- tryCatch(
  ENMevaluate(occs = occ_pts, envs = stack, bg = bg_pts, algorithm = "maxnet", partitions = "block",
              tune.args = list(rm = rm_vals, fc = fc_vals), quiet = TRUE),
  error = function(e) fail("ENMevaluate failed: %s", conditionMessage(e)))

res <- eval.results(eval_out)
res <- data.frame(rm = as.numeric(as.character(res$rm)), fc = as.character(res$fc), n_parameters = res$ncoef,
                  AUC_train = res$auc.train, AUC_val = res$auc.val.avg, OR10 = res$or.10p.avg, AICc = res$AICc,
                  delta_AICc = res$AICc - min(res$AICc, na.rm = TRUE), row.names = NULL)
if (all(is.na(res$AICc))) fail("No model has a valid AICc: too few presences for these feature classes. Try fc_values 'L,LQ'.")

# ── 3. Selection ──────────────────────────────────────────────────────────────
log_step(3, "Select by omission rate and AICc")
or_max <- 0.15; daicc_max <- 2
log_decision("rule", "OR10 <= 0.15 and delta_AICc < 2", "low omission and low AICc (Warren & Seifert 2011; Cobos et al. 2019)")
good <- which(res$OR10 <= or_max & res$delta_AICc < daicc_max)
rule <- "OR10 <= 0.15 and delta_AICc < 2"
if (length(good) == 0) {
  good <- which.min(res$AICc)
  rule <- "lowest AICc; no model met OR10 <= 0.15 and delta_AICc < 2"
  log_warn("No model meets the rule. Using the lowest AICc instead; report this.")
}
good <- good[order(res$OR10[good], res$delta_AICc[good])]
best <- res[good[1], ]
if (length(rm_vals) > 1 && best$rm %in% range(rm_vals)) {
  log_warn("The selected rm (%g) is at the edge of the grid. Extend rm_values in that direction and run again.", best$rm)
}
write.csv(res[order(res$delta_AICc), ], file.path(output_dir, "calibration_results.csv"), row.names = FALSE)
write.csv(cbind(res[good, ], rule = rule), file.path(output_dir, "best_model_params.csv"), row.names = FALSE)

shown <- res[!is.na(res$AICc), ]
ggsave(file.path(output_dir, "calibration_plot.png"), width = 10, height = 7, dpi = 150,
  plot = ggplot(shown, aes(delta_AICc, OR10, colour = fc, size = rm)) +
    geom_point(alpha = 0.8) +
    geom_hline(yintercept = or_max, linetype = "dashed") +
    geom_vline(xintercept = daicc_max, linetype = "dashed") +
    labs(x = "delta AICc", y = "Omission rate at the 10th percentile threshold", colour = "Feature classes",
         size = "Regularisation multiplier", subtitle = "Dashed lines: selection limits; best models at lower left") +
    theme_bw(base_size = 12))

log_info("Selected: rm = %g, fc = %s | OR10 = %.3f | validation AUC = %.3f", best$rm, best$fc, best$OR10, best$AUC_val)
log_info("Copy into params.yaml > hyperparameters > maxnet: regularization_multiplier: %g, feature_classes: \"%s\"",
         best$rm, best$fc)
log_info("Outputs saved to: %s", output_dir)
