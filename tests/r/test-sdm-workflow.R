# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# workflows/run-sdm-study in R: each step must be able to read what the previous one wrote.
library(testthat)

wf_root <- normalizePath(if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", ".."))

test_that("the SDM workflow runs from raw records to validation", {
  for (pkg in c("terra", "sf", "maxnet", "gbm", "randomForest", "yaml", "ggplot2", "readr", "janitor",
                "CoordinateCleaner")) skip_if_not_installed(pkg)
  d <- tempfile("wf"); dir.create(file.path(d, "rasters"), recursive = TRUE)
  old <- setwd(d); on.exit(setwd(old))
  step <- function(script, ...) {
    log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"),
      shQuote(c(file.path(wf_root, "skills", script), ...)), stdout = TRUE, stderr = TRUE))
    expect_null(attr(log, "status"), info = paste(c(script, tail(log, 25)), collapse = "\n"))
    invisible(log)
  }

  set.seed(2)
  r <- terra::rast(nrows = 60, ncols = 60, xmin = -55, xmax = -47, ymin = -15, ymax = -7, crs = "EPSG:4326")
  xy <- terra::crds(r)
  driver <- sin(xy[, 1] * 1.2) + cos(xy[, 2] * 1.1)
  save <- function(v, name) terra::writeRaster(setNames(terra::setValues(r, v), name), file.path("rasters", paste0(name, ".tif")))
  save(driver, "driver"); save(2 * driver + rnorm(3600, 0, .05), "copy"); save(sin(xy[, 1] * 2 + xy[, 2] * 3), "noise")
  k <- sample(3600, 200, prob = exp(2.5 * driver))
  raw <- data.frame(species = "Aa bb", decimalLongitude = xy[k, 1], decimalLatitude = xy[k, 2], eventDate = "2001-01-01")
  zeros <- raw[1:3, ]; zeros[, 2:3] <- 0
  write.csv(rbind(raw, raw[1:20, ], zeros), "raw.csv", row.names = FALSE)
  terra::writeVector(terra::as.polygons(terra::ext(-54, -48, -14, -8), crs = "EPSG:4326"), "area.shp")

  step("ecological-data-foundation/scripts/clean_occurrences.R", "raw.csv", "data", "15")
  expect_true(all(c("decimalLongitude", "decimalLatitude") %in% names(read.csv("data/data_clean.csv"))))
  expect_true(any(grepl("Raw records: 223", readLines("data/qa_report.md", encoding = "UTF-8"))))
  step("species-distribution-modeling/scripts/stack_and_extract.R", "rasters", "data/data_clean.csv", "area.shp", "data")
  step("predictive-modeling-best-practices/scripts/collinearity_check.R", "data/env_matrix.csv", "outputs")
  chosen <- readLines("outputs/selected_predictors.txt")
  expect_true("noise" %in% chosen); expect_length(intersect(chosen, c("driver", "copy")), 1)

  p <- list(random_seeds = list(global = 42),
            data = list(occurrences = "data/data_clean.csv", predictors_stack = "data/predictors_stack.tif",
                        selected_predictors = "outputs/selected_predictors.txt"),
            modeling = list(background_n = 800, cv_block_size_km = 150))
  yaml::write_yaml(p, "params.yaml")
  step("species-distribution-modeling/scripts/run_ensemble_sdm.R", "params.yaml", "outputs/sdm")
  expect_equal(nrow(read.csv("outputs/sdm/background.csv")), 800)
  skip_if_not_installed("jsonlite")
  meta <- jsonlite::fromJSON("outputs/sdm/run_metadata.json")
  expect_equal(meta$parameters$background, 800)
  expect_equal(meta$parameters$seeds$spatial_cv, 42)          # falls back to the global seed
  expect_true(all(c("maxnet", "gbm", "randomForest") %in% names(meta$packages)))
  suit <- terra::rast("outputs/sdm/suitability_current.tif")
  truth <- terra::crop(terra::rast("rasters/driver.tif"), suit)
  expect_gt(cor(terra::values(suit)[, 1], terra::values(truth)[, 1], method = "spearman", use = "complete.obs"), 0.8)

  step("model-validation-and-uncertainty/scripts/validate_sdm.R", "outputs/sdm/cv_predictions.csv", "outputs/validation")
  expect_true(file.exists("outputs/validation/performance_metrics.csv"))

  # Scenario: the driver falls everywhere, so the suitable area must shrink. The files come in
  # another order and with longer names, which must not swap the layers.
  dir.create("future")
  s <- terra::rast(file.path("rasters", c("noise.tif", "driver.tif", "copy.tif")))
  s[["driver"]] <- s[["driver"]] - 1; s[["copy"]] <- s[["copy"]] - 2
  for (k in 1:3) terra::writeRaster(setNames(s[[k]], paste0("X", k, "_", names(s)[k], "_2050")),
                                    file.path("future", paste0(k, ".tif")))
  step("species-distribution-modeling/scripts/prepare_future_layers.R", "data/predictors_stack.tif", "future",
       "area.shp", "scenarios", "ssp245", "2050")
  future <- terra::rast("scenarios/future_stack_ssp245_2050.tif")
  present <- terra::rast("data/predictors_stack.tif")
  shift <- terra::global(future - present[[names(future)]], "mean", na.rm = TRUE)[c("driver", "copy", "noise"), 1]
  expect_equal(shift, c(-1, -2, 0), tolerance = 0.02)
  file.copy("data/predictors_stack.tif", "scenarios/current.tif")
  step("species-distribution-modeling/scripts/project_scenarios.R", "outputs/sdm/ensemble_models.rds", "scenarios", "outputs/projections")
  area <- read.csv("outputs/projections/scenario_comparison.csv")
  expect_equal(area$scenario, c("current", "ssp245_2050"))
  expect_lt(area$suitable_area_km2[2], area$suitable_area_km2[1])
  expect_lt(terra::global(terra::rast("outputs/projections/scenario_change_map.tif"), "mean", na.rm = TRUE)[1, 1], 0)
})

test_that("tune_maxnet compares the settings on the predictor stack and saves the selected ones", {
  for (pkg in c("terra", "ENMeval", "maxnet", "ggplot2")) skip_if_not_installed(pkg)
  d <- tempfile("tune"); dir.create(d)
  old <- setwd(d); on.exit(setwd(old))
  set.seed(3)
  r <- terra::rast(nrows = 50, ncols = 50, xmin = 2e5, xmax = 7e5, ymin = 83e5, ymax = 88e5, crs = "EPSG:32723")
  xy <- terra::crds(r)
  a <- sin(xy[, 1] / 6e4) + cos(xy[, 2] / 7e4)
  s <- c(setNames(terra::setValues(r, a), "driver"), setNames(terra::setValues(r, rnorm(2500)), "noise"))
  terra::writeRaster(s, "stack.tif")
  ll <- terra::project(xy, from = "EPSG:32723", to = "EPSG:4326")[sample(2500, 150, prob = exp(2 * a)), ]
  # Columns that are not predictors must be ignored
  write.csv(data.frame(species = "Aa bb", decimalLongitude = ll[, 1], decimalLatitude = ll[, 2], year = 2001),
            "occ.csv", row.names = FALSE)
  script <- file.path(wf_root, "skills/species-distribution-modeling/scripts/tune_maxnet.R")
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"),
    shQuote(c(script, "occ.csv", "stack.tif", "out", "1,3", "L,LQ")), stdout = TRUE, stderr = TRUE))
  expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))
  res  <- read.csv("out/calibration_results.csv")
  best <- read.csv("out/best_model_params.csv")[1, ]
  expect_equal(nrow(res), 4)
  expect_equal(min(res$delta_AICc), 0)
  expect_gt(best$AUC_val, 0.7)
  row <- res[res$rm == best$rm & res$fc == best$fc, ]
  expect_equal(row$AICc, best$AICc)
  expect_true(best$OR10 <= 0.15 && best$delta_AICc < 2 || grepl("lowest AICc", best$rule))
})

test_that("tune_maxnet uses one species of a file with several", {
  for (pkg in c("terra", "ENMeval", "maxnet", "ggplot2")) skip_if_not_installed(pkg)
  d <- tempfile("tune"); dir.create(d)
  old <- setwd(d); on.exit(setwd(old))
  set.seed(4)
  r <- terra::rast(nrows = 40, ncols = 40, xmin = -50, xmax = -46, ymin = -12, ymax = -8, crs = "EPSG:4326")
  terra::writeRaster(c(setNames(terra::setValues(r, sin(terra::crds(r)[, 1] * 3)), "driver"),
                       setNames(terra::setValues(r, rnorm(1600)), "CHELSA_bio1_1981-2010_V.2.1")), "stack.tif")
  writeLines(c("driver", "CHELSA_bio1_1981-2010_V.2.1"), "sel.txt")        # a name that R formulas do not accept
  xy <- terra::crds(r)[sample(1600, 110), ]
  write.csv(data.frame(species = rep(c("Aa bb", "Cc dd"), c(80, 30)), lon = xy[, 1], lat = xy[, 2]), "occ.csv", row.names = FALSE)
  tune <- function(...) suppressWarnings(system2(file.path(R.home("bin"), "Rscript"),
    shQuote(c(file.path(wf_root, "skills/species-distribution-modeling/scripts/tune_maxnet.R"), "occ.csv", "stack.tif", "out", "1", "L", ...)),
    stdout = TRUE, stderr = TRUE))
  log <- tune("--species=Aa bb")
  expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))
  expect_true(any(grepl("Presences used: 80 of 80", log)))
  log <- tune("sel.txt", "--species=Aa bb")
  expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))
  log <- tune()
  expect_false(is.null(attr(log, "status")))
  expect_true(any(grepl("Aa bb.*Cc dd", log)))
})
