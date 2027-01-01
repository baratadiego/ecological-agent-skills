# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# stack_and_extract.R against answers worked out by hand. test_stack_and_extract.py compares it with the Python version.
library(testthat)

sx_root   <- normalizePath(if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", ".."))
sx_script <- file.path(sx_root, "skills/species-distribution-modeling/scripts/stack_and_extract.R")
sx_run <- function(...) {
  suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(sx_script, ...)), stdout = TRUE, stderr = TRUE))
}
sx_has <- function(log, text) expect_true(any(grepl(text, log, fixed = TRUE)), info = paste(c(text, log), collapse = "\n"))

# 10 x 10 cells of 0.1 degree; the value tells row and column (from 0)
sx_grid <- function() terra::rast(nrows = 10, ncols = 10, xmin = -50, xmax = -49, ymin = -1, ymax = 0, crs = "EPSG:4326")
sx_code <- 10 * rep(0:9, each = 10) + rep(0:9, 10)
sx_setup <- function(env = parent.frame()) {
  d <- tempfile("stack "); dir.create(file.path(d, "rasters"), recursive = TRUE)
  old <- setwd(d)
  do.call(on.exit, list(bquote(setwd(.(old))), add = TRUE), envir = env)
  terra::writeRaster(setNames(terra::setValues(sx_grid(), sx_code), "code"), "rasters/code.tif")
  terra::writeVector(terra::as.polygons(terra::ext(-50, -49, -1, 0), crs = "EPSG:4326"), "area.gpkg")
  write.csv(data.frame(decimalLongitude = -49.61, decimalLatitude = -.29), "points.csv", row.names = FALSE)
}

test_that("values are those of the cell, and points without a value are counted", {
  skip_if_not_installed("terra")
  sx_setup()
  land <- rep(3, 100); land[24] <- 33                               # row 2, column 3
  terra::writeRaster(setNames(terra::setValues(sx_grid(), land), "lyr.1"), "rasters/land.tif", datatype = "INT1U")
  terra::writeRaster(setNames(terra::setValues(sx_grid(), land * 2), "lyr.1"), "rasters/twice.tif")
  write.csv(data.frame(id = c("007", "a", "b", "c", "d"), decimalLongitude = c("-49.61", "", "-48", "-49.92", "-49.5"),
                       decimalLatitude = c("-.29", "-.5", "-.5", "-.35", "-.5")), "points.csv", row.names = FALSE)
  terra::writeVector(terra::as.polygons(terra::ext(-49.93, -49.37, -.63, -.07), crs = "EPSG:4326"), "small.gpkg")
  log <- sx_run("rasters", "points.csv", "small.gpkg", "out")
  expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
  p <- read.csv("out/points_with_env.csv", colClasses = c(id = "character"))
  expect_equal(p$id[1], "007")
  expect_equal(p$code, c(23, NA, NA, NA, 55))
  expect_equal(p$land, c(33, NA, NA, NA, 3))                        # both files describe the band as lyr.1: file names used
  expect_equal(p$twice, c(66, NA, NA, NA, 6))
  sx_has(log, "1 point(s) kept with NA: without coordinates")
  sx_has(log, "1 point(s) kept with NA: outside the study area")
  sx_has(log, "1 point(s) kept with NA: inside the study area, but in an edge cell")
  s <- terra::rast("out/predictors_stack.tif")
  expect_equal(names(s), c("code", "land", "twice"))
  expect_equal(unname(terra::global(s[["code"]], "notNA")[1, 1]), 25)      # only cells whose centre is inside
  expect_equal(names(read.csv("out/env_matrix.csv")), names(s))
})

test_that("layers are aligned to the reference: a plane stays a plane, classes keep their codes", {
  for (pkg in c("terra", "sf")) skip_if_not_installed(pkg)
  sx_setup()
  plane <- function(r, name) {
    xy <- terra::crds(r)
    terra::writeRaster(setNames(terra::setValues(r, 2 * xy[, 1] + 3 * xy[, 2]), name), paste0("rasters/", name, ".tif"))
  }
  plane(terra::rast(xmin = -50.2, xmax = -48.8, ymin = -1.2, ymax = .2, resolution = .02, crs = "EPSG:4326"), "fine")
  plane(terra::rast(xmin = -52, xmax = -47, ymin = -3, ymax = 2, resolution = .25, crs = "EPSG:4326"), "coarse")
  half <- terra::disagg(terra::setValues(sx_grid(), sx_code), 2)
  quarter <- terra::rowFromCell(half, 1:400) %% 2 == 0 & terra::colFromCell(half, 1:400) %% 2 == 0
  half <- terra::setValues(half, terra::values(half)[, 1] + 100 * quarter)
  terra::writeRaster(setNames(half, "land"), "rasters/land.tif", datatype = "INT1U")
  log <- sx_run("rasters", "points.csv", "area.gpkg", "out", "code", "land")
  expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
  s  <- terra::rast("out/predictors_stack.tif")
  xy <- terra::crds(s)
  truth <- 2 * xy[, 1] + 3 * xy[, 2]
  expect_lt(max(abs(terra::values(s[["fine"]])[, 1] - truth)), 2e-5)
  expect_lt(max(abs(terra::values(s[["coarse"]])[, 1] - truth)), 2e-5)
  expect_equal(terra::values(s[["land"]])[, 1], sx_code + 100)     # a centre on a corner takes the cell right and below
  expect_equal(read.csv("out/env_matrix.csv")$land, 123)
})

test_that("unusable input stops with a reason and writes nothing", {
  skip_if_not_installed("terra")
  sx_setup()
  stops <- function(reason, points = "points.csv", area = "area.gpkg", ...) {
    log <- sx_run("rasters", points, area, "bad", ...)
    expect_equal(attr(log, "status"), 1L, info = reason)
    sx_has(log, reason)
    expect_false(dir.exists("bad"))
  }
  write.csv(data.frame(lon = -49.61, lat = -.29), "names.csv", row.names = FALSE)
  stops("Columns present: lon, lat", points = "names.csv")
  writeLines(c("decimalLongitude,decimalLatitude", "-49.61,-.29,"), "trailing.csv")
  stops("same number of fields in every line", points = "trailing.csv")
  writeLines(c("decimalLongitude,decimalLatitude,decimalLongitude", "-49.61,-.29,-49.1"), "twice.csv")
  stops("more than one column", points = "twice.csv")
  write.csv(data.frame(decimalLongitude = 665200, decimalLatitude = -.29), "metres.csv", row.names = FALSE)
  stops("not decimal degrees, for example '665200'", points = "metres.csv")
  write.csv(data.frame(decimalLongitude = -.29, decimalLatitude = -49.61), "swapped.csv", row.names = FALSE)
  stops("not swapped", points = "swapped.csv")
  write.csv(data.frame(decimalLongitude = -49.61, decimalLatitude = -.29, code = 1), "again.csv", row.names = FALSE)
  stops("name of a layer: code", points = "again.csv")
  suppressWarnings(terra::writeVector(terra::as.polygons(terra::ext(-50, -49, -1, 0), crs = ""), "nocrs.shp"))
  unlink("nocrs.prj")
  stops("Study area without CRS", area = "nocrs.shp")
  stops("Not a layer: cod. Layers: code", "points.csv", "area.gpkg", "cod")
  terra::writeRaster(terra::aggregate(terra::setValues(sx_grid(), 1), 2), "rasters/b.tif")
  stops("another CRS, extent or resolution than")
  skip_if_not_installed("sf")
  unlink("rasters/b.tif")
  sf::gdal_utils("translate", "rasters/code.tif", "rasters/b.tif", c("-b", "1", "-mask", "1"), quiet = TRUE)
  stops("Raster with a mask band: b.tif")
})
