# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real SDM scripts on a simulated species whose distribution depends
# only on the FIRST raster layer, so the right answer is known.
library(testthat)

sdm_root <- normalizePath(if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", ".."))
sdm_dir  <- file.path(sdm_root, "skills/species-distribution-modeling/scripts")

need_sdm_packages <- function() {
  for (pkg in c("terra", "sf", "maxnet", "gbm", "randomForest", "yaml", "ggplot2")) skip_if_not_installed(pkg)
}

run_script <- function(script, args, dir) {
  old <- setwd(dir); on.exit(setwd(old))
  suppressWarnings(system2(file.path(R.home("bin"), "Rscript"),
    shQuote(c(file.path(sdm_dir, script), args)), stdout = TRUE, stderr = TRUE))
}
expect_success <- function(log) expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))

# Simulated species; `crs` other than EPSG:4326 gives a projected raster in metres
simulate_species <- function(crs = "EPSG:4326") {
  d <- tempfile("sdm "); dir.create(d)          # the space in the name is deliberate
  set.seed(1)
  r <- if (crs == "EPSG:4326") {
    terra::rast(nrows = 60, ncols = 60, xmin = -55, xmax = -47, ymin = -15, ymax = -7, crs = crs)
  } else {
    terra::rast(nrows = 60, ncols = 60, xmin = 2e5, xmax = 8e5, ymin = 83e5, ymax = 89e5, crs = crs)
  }
  layer <- function() {
    x <- terra::focal(terra::setValues(r, rnorm(terra::ncell(r))), 15, mean, na.rm = TRUE)
    terra::setValues(r, as.numeric(scale(terra::values(x))))
  }
  s <- c(layer(), layer(), layer()); names(s) <- c("driver", "noise1", "noise2")
  truth <- plogis(3 * terra::values(s[["driver"]])[, 1] - 1)
  xy <- terra::crds(s)
  if (crs != "EPSG:4326") xy <- terra::project(xy, from = crs, to = "EPSG:4326")
  pts <- function(i, f) write.csv(data.frame(decimalLongitude = xy[i, 1], decimalLatitude = xy[i, 2]),
                                  file.path(d, f), row.names = FALSE)
  pts(sample(terra::ncell(s), 150, prob = truth), "occ.csv")
  pts(sample(terra::ncell(s), 600), "bg.csv")
  terra::writeRaster(s, file.path(d, "stack.tif"))
  # The repository's own parameter template, with only the input paths changed
  tpl <- file.path(sdm_root, "skills/species-distribution-modeling/resources/params-yaml-template.yaml")
  bytes <- readBin(tpl, "raw", file.size(tpl))
  p <- yaml::yaml.load(rawToChar(bytes[bytes < as.raw(0x80)]))  # ASCII only: works in any locale
  p$data[c("occurrences", "background", "predictors_stack")] <- file.path(d, c("occ.csv", "bg.csv", "stack.tif"))
  list(dir = d, params = p, truth = truth, stack = s)
}
fit <- function(sim, change = identity) {
  yaml::write_yaml(change(sim$params), file.path(sim$dir, "params.yaml"))
  out <- file.path(sim$dir, "out")
  list(log = run_script("run_ensemble_sdm.R", c(file.path(sim$dir, "params.yaml"), out), sim$dir), out = out)
}

test_that("fitting recovers the simulated distribution and projection reuses the fitted thresholds", {
  need_sdm_packages()
  sim <- simulate_species()
  res <- fit(sim)
  expect_success(res$log)
  expect_true(any(grepl("Final models fitted: maxent, brt, rf", res$log)))

  suit <- terra::rast(file.path(res$out, "suitability_current.tif"))
  expect_gt(cor(terra::values(suit)[, 1], sim$truth, method = "spearman"), 0.85)
  vi <- read.csv(file.path(res$out, "variable_importance.csv"))
  for (a in unique(vi$algorithm)) {
    v <- vi[vi$algorithm == a, ]; expect_equal(v$variable[which.max(v$importance)], "driver", info = a)
  }
  expect_setequal(vi$algorithm, c("MaxEnt", "BRT", "RandomForest"))       # one measure for all: loss of AUC
  expect_true(all(abs(vi$importance) < 1))
  expect_gt(mean(read.csv(file.path(res$out, "cv_performance.csv"))$auc_ensemble), 0.6)

  # About 773,000 km2 for 8 x 8 degrees at 7-15 S; ignoring latitude gives 793,000
  s1 <- read.csv(file.path(res$out, "prediction_summary.csv"))
  expect_equal(s1$total_area_km2, sum(terra::expanse(suit, unit = "km")$area), tolerance = 1e-4)
  expect_equal(s1$threshold_method, "P10")
  # From the presences left out of each fold: the models memorise the ones they were fitted to
  cv <- read.csv(file.path(res$out, "cv_predictions.csv"))
  expect_equal(s1$threshold_value, unname(quantile(cv$predicted[cv$observed == 1], 0.1)), tolerance = 1e-3)

  report <- readLines(file.path(res$out, "sdm_report.md"), encoding = "UTF-8")
  expect_true(any(grepl("Cross-validation:.*spatial block CV", report)))
  expect_true(any(grepl("Ensemble:.*weighted by cross-validated AUC", report)))

  # Projecting onto the same layers (in another order, plus one extra) must give the same map
  s2 <- sim$stack[[c("noise2", "driver", "noise1")]]; extra <- s2[[1]] * 0; names(extra) <- "extra"
  terra::writeRaster(c(extra, s2), file.path(sim$dir, "again.tif"))
  proj <- file.path(sim$dir, "proj")
  expect_success(run_script("predict_distribution.R",
    c(file.path(res$out, "ensemble_models.rds"), file.path(sim$dir, "again.tif"), proj), sim$dir))
  again <- read.csv(file.path(proj, "prediction_summary.csv"))
  expect_equal(again$threshold_value, s1$threshold_value)
  expect_equal(again$suitable_area_km2, s1$suitable_area_km2, tolerance = 1e-4)
  expect_gte(min(terra::values(terra::rast(file.path(proj, "mess_current.tif")))), -60)

  # A scenario far outside the training range must be flagged as novel
  dir.create(file.path(sim$dir, "scen"))
  terra::writeRaster(sim$stack, file.path(sim$dir, "scen", "a_current.tif"))
  warm <- sim$stack; warm[["driver"]] <- warm[["driver"]] + 20
  terra::writeRaster(warm, file.path(sim$dir, "scen", "ssp585_2070.tif"))
  north <- terra::init(warm[[1]], "y") > -11                  # half of the cells, but more than half of the area
  half <- sim$stack * 0; half[["driver"]] <- 20 * north
  terra::writeRaster(half, file.path(sim$dir, "scen", "ssp585_half.tif"))
  sc <- file.path(sim$dir, "scen_out")
  expect_success(run_script("project_scenarios.R",
    c(file.path(res$out, "ensemble_models.rds"), file.path(sim$dir, "scen"), sc), sim$dir))
  cmp <- read.csv(file.path(sc, "scenario_comparison.csv"))
  expect_equal(cmp$suitable_area_km2[1], s1$suitable_area_km2, tolerance = 1e-4)
  expect_equal(cmp$pct_novel_climate[cmp$scenario == "ssp585_2070"], 100)
  area <- terra::values(terra::cellSize(north, unit = "km"))[, 1]
  expect_equal(cmp$pct_novel_climate[cmp$scenario == "ssp585_half"],
               100 * sum(area[terra::values(north)[, 1] == 1]) / sum(area), tolerance = 1e-3)
})

test_that("a projected raster works with longitude/latitude points, and settings are obeyed", {
  need_sdm_packages()
  sim <- simulate_species("EPSG:32722")
  res <- fit(sim, function(p) {
    p$modeling$algorithms <- list("random_forest"); p$modeling$cv_method <- "random"
    p$modeling$threshold_method <- "MTP"; p })
  expect_success(res$log)
  s <- read.csv(file.path(res$out, "prediction_summary.csv"))
  expect_equal(s$total_area_km2, 360000, tolerance = 0.01)   # 600 km x 600 km
  expect_equal(s$threshold_method, "MTP")
  suit <- terra::rast(file.path(res$out, "suitability_current.tif"))
  expect_gt(cor(terra::values(suit)[, 1], sim$truth, method = "spearman"), 0.7)
  report <- readLines(file.path(res$out, "sdm_report.md"), encoding = "UTF-8")
  expect_true(any(grepl("random k-fold CV, not spatial", report)))
})

test_that("cv_blocks decides who makes the folds, whatever is installed", {
  need_sdm_packages()
  sim <- simulate_species()
  quick <- function(blocks) function(p) { p$modeling$algorithms <- list("random_forest"); p$modeling$cv_blocks <- blocks; p }
  res <- fit(sim, quick("internal"))
  expect_success(res$log)
  report <- readLines(file.path(res$out, "sdm_report.md"), encoding = "UTF-8")
  expect_true(any(grepl("km square blocks, presences balanced", report)))
  res <- fit(sim, quick("blockCV"))
  if (requireNamespace("blockCV", quietly = TRUE)) expect_success(res$log) else {
    expect_false(is.null(attr(res$log, "status")))
    expect_true(any(grepl("cv_blocks: blockCV", res$log)))
  }
})

test_that("only one species is modelled when the file has several", {
  need_sdm_packages()
  sim <- simulate_species()
  occ <- read.csv(file.path(sim$dir, "occ.csv")); other <- read.csv(file.path(sim$dir, "bg.csv"))[1:40, ]
  write.csv(rbind(cbind(occ, species = "Aa bb"), cbind(other, species = "Cc dd")), file.path(sim$dir, "two.csv"), row.names = FALSE)
  with_species <- function(name) function(p) {
    p$data$occurrences <- file.path(sim$dir, "two.csv"); p$species <- name
    p$modeling$algorithms <- list("random_forest"); p }
  res <- fit(sim, with_species("Aa bb"))
  expect_success(res$log)
  expect_true(any(grepl("150 rows used, 40 ignored", res$log)))
  report <- readLines(file.path(res$out, "sdm_report.md"), encoding = "UTF-8")
  expect_true(any(grepl("Occurrence records \\| 150 ", report)))
  for (name in list(NULL, "Ee ff")) {
    res <- fit(sim, with_species(name))
    expect_false(is.null(attr(res$log, "status")))
    expect_true(any(grepl("Aa bb.*Cc dd", res$log)))
  }
})

test_that("the species is chosen by the same rules as in Python", {
  h <- new.env(); sys.source(file.path(sdm_dir, "sdm_common.R"), h)
  h$log_info <- h$log_warn <- function(...) invisible(said <<- sprintf(...))
  rows <- function(names, wanted = NULL, column = "species") {
    d <- setNames(data.frame(names, seq_along(names)), c(column, "row"))
    h$select_species(d, wanted)$row
  }
  said <- ""
  sci <- c("Aa bb (L., 1758)", "Aa bb cc Author, 1900", "Aa bb", NA)
  expect_equal(rows(sci, column = "scientificName"), 1:4)
  expect_equal(rows(sci, "Aa bb cc", "scientificName"), 2)
  expect_error(rows(c("Aa sp. A", "Aa sp. B"), column = "scientificName"), "Aa sp. A")
  expect_equal(rows(c("Aa sp A", "Aa sp B"), "Aa sp A"), 1)
  expect_equal(rows(c("Aa bb", "Aa bbc"), "aa_bb"), 1)
  expect_error(rows(c("Aa bb", "Cc dd"), c("Aa bb", "Cc dd")), "one species")
  expect_error(rows(c("Aa bb", "Aa cc"), "Aa"), "not found")             # a genus would pool its species
  expect_equal(rows(c("Aa", "Aa bb"), "Aa"), 1)
  expect_equal(rows(c("Aa bb", "Cc dd"), list("Aa bb")), 1)
  for (column in c("Species", "scientific_name")) expect_equal(rows(c("Aa bb", "Cc dd"), "Aa bb", column), 1)
  expect_equal(rows(c("Aa bb", "Aa bb"), "Ee ff"), 1:2)                 # one species: used, with a warning
  expect_match(said, "is not the species of the file")
  expect_equal(nrow(h$select_species(data.frame(x = 1:3, y = 1), "Aa bb")), 3)   # no species column
})

test_that("an unknown threshold method stops the script", {
  need_sdm_packages()
  res <- fit(simulate_species(), function(p) { p$modeling$threshold_method <- "bogus"; p })
  expect_false(is.null(attr(res$log, "status")))
  expect_true(any(grepl("Unknown modeling.threshold_method", res$log)))
})

test_that("shared helpers follow their definitions", {
  h <- new.env(); sys.source(file.path(sdm_dir, "sdm_common.R"), h)
  expect_equal(h$compute_auc(c(3, 4), c(1, 2)), 1)
  expect_equal(h$compute_auc(c(1, 1), c(1, 1)), 0.5)
  expect_equal(unname(h$max_tss(c(3, 4), c(1, 2))), c(1, 3))
  ref <- data.frame(a = 0:10)
  # Elith et al. 2010: 0 at the limits, 100 near the median, negative outside the range
  expect_equal(h$mess_values(data.frame(a = c(0, 10, 12, -5)), ref)[c(1, 3, 4)], c(0, -20, -50))
  expect_gt(h$mess_values(data.frame(a = 5), ref), 80)
  x <- rep(seq(0, 900, 100), 10); y <- rep(seq(0, 900, 100), each = 10); pa <- rep(c(1, 0, 0, 0), 25)
  f <- h$own_spatial_blocks(x, y, pa, 5, 200)
  expect_true(all(tapply(pa, f, sum) > 0))
  expect_true(all(tapply(f, paste(x %/% 200, y %/% 200), function(v) length(unique(v))) == 1))
})

test_that("background is shared between folds when presences sit in one corner", {
  h <- new.env(); sys.source(file.path(sdm_dir, "sdm_common.R"), h)
  set.seed(1); x <- c(runif(100, 0, 900), runif(1000, 0, 3000)); y <- c(runif(100, 0, 900), runif(1000, 0, 3000))
  pa <- rep(1:0, c(100, 1000))
  n <- table(h$own_spatial_blocks(x, y, pa, 5, 300), pa)
  expect_gt(min(n[, "0"]), 120); expect_lt(max(n[, "0"]), 280); expect_gte(min(n[, "1"]), 10)
})

test_that("layer names that R formulas do not accept are changed in every script", {
  need_sdm_packages()
  sim <- simulate_species()
  names(sim$stack) <- c("CHELSA_bio1_1981-2010_V.2.1", "CHELSA_bio12_1981-2010_V.2.1", "2nd layer")
  terra::writeRaster(sim$stack, file.path(sim$dir, "stack.tif"), overwrite = TRUE)
  writeLines(names(sim$stack)[1:2], file.path(sim$dir, "sel.txt"))
  res <- fit(sim, function(p) {
    p$modeling$algorithms <- list("maxent"); p$data$selected_predictors <- file.path(sim$dir, "sel.txt"); p })
  expect_success(res$log)
  expect_true(any(grepl("CHELSA_bio1_1981-2010_V.2.1 -> CHELSA_bio1_1981.2010_V.2.1", res$log, fixed = TRUE)))
  # MaxEnt alone also gets a table of importance
  vi <- read.csv(file.path(res$out, "variable_importance.csv"))
  expect_equal(vi$variable[which.max(vi$importance)], "CHELSA_bio1_1981.2010_V.2.1")
  expect_success(run_script("predict_distribution.R",
    c(file.path(res$out, "ensemble_models.rds"), file.path(sim$dir, "stack.tif"), file.path(sim$dir, "proj")), sim$dir))
  expect_equal(read.csv(file.path(sim$dir, "proj/prediction_summary.csv"))$suitable_area_km2,
               read.csv(file.path(res$out, "prediction_summary.csv"))$suitable_area_km2, tolerance = 1e-4)
})
