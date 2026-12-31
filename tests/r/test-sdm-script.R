# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real run_ensemble_sdm.R on simulated data in which only the FIRST
# raster layer drives presence. If that layer is lost, AUC falls to about 0.5.
library(testthat)

test_that("run_ensemble_sdm.R uses every predictor and finishes", {
  for (pkg in c("terra", "sf", "maxnet", "gbm", "randomForest", "dismo", "yaml",
                "ggplot2", "dplyr")) skip_if_not_installed(pkg)
  root <- if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", "..")
  root <- normalizePath(root)
  d <- tempfile("sdm_"); dir.create(d)
  set.seed(1)
  r <- terra::rast(nrows = 60, ncols = 60, xmin = -55, xmax = -47, ymin = -15, ymax = -7,
                   crs = "EPSG:4326")
  layer <- function() {
    x <- terra::focal(terra::setValues(r, rnorm(terra::ncell(r))), 15, mean, na.rm = TRUE)
    terra::setValues(r, as.numeric(scale(terra::values(x))))
  }
  s <- c(layer(), layer(), layer()); names(s) <- c("driver", "noise1", "noise2")
  xy  <- terra::crds(s)
  prob <- plogis(3 * terra::values(s[["driver"]])[, 1] - 1)
  pts <- function(i, f) write.csv(data.frame(decimalLongitude = xy[i, 1], decimalLatitude = xy[i, 2]),
                                  file.path(d, f), row.names = FALSE)
  pts(sample(terra::ncell(s), 150, prob = prob), "occ.csv")
  pts(sample(terra::ncell(s), 600), "bg.csv")
  terra::writeRaster(s, file.path(d, "stack.tif"))

  # Use the repository's own parameter template, only adding the input paths
  tpl <- file.path(root,
    "skills/reproducible-ecology-pipeline/resources/params-yaml-template.yaml")
  bytes <- readBin(tpl, "raw", file.size(tpl))
  p <- yaml::yaml.load(rawToChar(bytes[bytes < as.raw(0x80)]))  # ASCII only: works in any locale
  p$data[c("occurrences", "background", "predictors_stack")] <-
    file.path(d, c("occ.csv", "bg.csv", "stack.tif"))
  yaml::write_yaml(p, file.path(d, "params.yaml"))

  out <- file.path(d, "out")
  log <- suppressWarnings(system2(
    file.path(R.home("bin"), "Rscript"),
    shQuote(c(file.path(root, "skills/species-distribution-modeling/scripts/run_ensemble_sdm.R"),
              file.path(d, "params.yaml"), out)), stdout = TRUE, stderr = TRUE))
  expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))
  expect_true(any(grepl("Final models fitted: maxent, brt, rf", log)))
  expect_true(file.exists(file.path(out, "suitability_current.tif")))
  expect_gt(mean(read.csv(file.path(out, "cv_performance.csv"))$auc_ensemble, na.rm = TRUE), 0.6)
  vi <- read.csv(file.path(out, "variable_importance.csv"))
  expect_true("driver" %in% vi$variable)
})
