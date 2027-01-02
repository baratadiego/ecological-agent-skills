# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real scripts of model-validation-and-uncertainty on data with a known answer.
library(testthat)

val_scripts <- file.path(normalizePath(if (dir.exists("tests/data")) getwd() else file.path(getwd(), "..", "..")),
                         "skills/model-validation-and-uncertainty/scripts")
run_val <- function(script, ...) {
  suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(file.path(val_scripts, script), ...)), stdout = TRUE, stderr = TRUE))
}
validate <- function(observed, predicted) {
  dir <- tempfile("val_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old))
  write.csv(data.frame(observed, predicted), "p.csv", row.names = FALSE)
  log <- run_val("validate_sdm.R", "p.csv", "out")
  if (!is.null(attr(log, "status"))) return(NULL)
  tab <- read.csv("out/performance_metrics.csv"); setNames(tab$value, tab$metric)
}

test_that("constant predictions are worth nothing and the scale does not matter", {
  m <- validate(rep(1:0, each = 20), rep(0.5, 40))
  expect_equal(m[["AUC-ROC"]], 0.5); expect_equal(m[["MaxTSS"]], 0)
  m <- validate(rep(0:1, each = 20), c(seq(1e-4, 2e-4, length.out = 20), seq(3e-4, 4e-4, length.out = 20)))
  expect_equal(m[["AUC-ROC"]], 1); expect_equal(m[["MaxTSS"]], 1); expect_equal(m[["Threshold_MaxTSS"]], 3e-4)
})

test_that("metrics of a known model are right", {
  set.seed(8); x <- rnorm(6000, -0.5, 1.2); y <- rbinom(6000, 1, plogis(x)); p <- round(plogis(x), 2)
  m <- validate(y, p)
  w <- suppressWarnings(wilcox.test(p[y == 1], p[y == 0]))$statistic / (sum(y) * sum(1 - y))
  tss <- max(vapply(unique(p), function(t) mean(p[y == 1] >= t) - mean(p[y == 0] >= t), 0))
  expect_equal(m[["AUC-ROC"]], unname(w), tolerance = 1e-3); expect_equal(m[["MaxTSS"]], tss, tolerance = 1e-3)
  expect_equal(m[["Calibration_slope"]], 1, tolerance = 0.1); expect_lt(abs(m[["Calibration_intercept"]]), 0.1)
  expect_gt(m[["Boyce"]], 0.95)
  m <- validate(y, plogis(2 * x + 1))       # too confident by a factor of 2, and shifted
  expect_equal(m[["Calibration_slope"]], 0.5, tolerance = 0.1); expect_equal(m[["Calibration_intercept"]], -0.5, tolerance = 0.2)
})

test_that("values other than 0 and 1 stop", {
  expect_null(validate(rep(1:2, 10), rep(0.5, 20)))
  expect_null(validate(rep(1, 20), rep(0.5, 20)))
})

test_that("extrapolation finds the cells out of range, with cells without data", {
  skip_if_not_installed("terra")
  dir <- tempfile("ext_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old)); set.seed(9)
  stack <- function(a, b, file) {
    r <- terra::rast(nrows = nrow(a), ncols = ncol(a), xmin = 0, xmax = ncol(a), ymin = 0, ymax = nrow(a), crs = "EPSG:31982")
    s <- c(terra::setValues(r, c(t(a))), terra::setValues(r, c(t(b)))); names(s) <- c("v1", "v2")
    terra::writeRaster(s, file); as.data.frame(terra::rast(file), na.rm = FALSE)
  }
  ref <- stack(matrix(runif(900), 30), matrix(runif(900, 10, 20), 30), "cal.tif")
  a <- matrix(runif(400, 0.2, 0.8), 20); b <- matrix(runif(400, 12, 18), 20)
  a[1:3, ] <- 2; b[18:20, ] <- 5; a[, 1] <- NA
  new <- stack(a, b, "new.tif")
  log <- run_val("extrapolation_risk.R", "cal.tif", "new.tif", "out")
  expect_null(attr(log, "status"), info = paste(tail(log, 15), collapse = "\n"))
  mop <- terra::values(terra::rast("out/mop_layer.tif"))[, 1]; mess <- terra::values(terra::rast("out/mess_layer.tif"))[, 1]
  data <- !is.na(new$v1); outside <- new$v1 > 1 | new$v2 < 10
  expect_equal(is.na(mop), !data)
  expect_equal((mop == 0)[data], outside[data]); expect_equal((mess < 0)[data], outside[data])
  expect_equal(read.csv("out/extrapolation_summary.csv")$value[c(1, 4)], rep(100 * 114 / 380, 2), tolerance = 1e-3)
  sdev <- sapply(ref, sd)
  d <- apply(new[data, ], 1, function(x) mean(sort(sqrt((x[1] - ref$v1)^2 / sdev[1]^2 + (x[2] - ref$v2)^2 / sdev[2]^2))[1:90]))
  expect_equal(mop[data][!outside[data]], unname(1 - d / max(d))[!outside[data]], tolerance = 1e-4)
  expect_equal(min(mess[1:20], na.rm = TRUE), 100 * (max(ref$v1) - 2) / diff(range(ref$v1)), tolerance = 1e-3)
})

test_that("the share outside the calibration range is of the area, not of the cells", {
  skip_if_not_installed("terra")
  dir <- tempfile("ext_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old))
  r <- terra::rast(nrows = 20, ncols = 20, xmin = 0, xmax = 20, ymin = 0, ymax = 80, crs = "EPSG:4326", names = "v1")
  set.seed(1); terra::writeRaster(terra::setValues(r, runif(400)), "cal.tif")
  terra::writeRaster(terra::setValues(r, rep(c(5, .5), each = 200)), "new.tif")          # north of 40 degrees
  log <- run_val("extrapolation_risk.R", "cal.tif", "new.tif", "out")
  expect_null(attr(log, "status"), info = paste(tail(log, 15), collapse = "\n"))
  s <- function(a) sin(a * pi / 180)
  expect_equal(read.csv("out/extrapolation_summary.csv")$value[c(1, 4)], rep(100 * (s(80) - s(40)) / s(80), 2), tolerance = 0.005)
})
