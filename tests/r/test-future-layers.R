# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# prepare_future_layers.R against answers worked out by hand: a class layer keeps its classes, a plane stays a plane.
library(testthat)

fl_root   <- normalizePath(if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", ".."))
fl_script <- file.path(fl_root, "skills/species-distribution-modeling/scripts/prepare_future_layers.R")
fl_run <- function(...) {
  suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(fl_script, ...)), stdout = TRUE, stderr = TRUE))
}
fl_plane <- function(r) { xy <- terra::crds(r); terra::setValues(r, 2 * xy[, 1] + 3 * xy[, 2]) }

# Current stack: 10 x 10 cells of 0.1 degree, layers bio1 and land. Study area: its columns 1 to 8 (from 0), all rows.
# Future files on one grid of 0.05 degree, wider than the stack. Each stack cell holds 2 x 2 of its cells.
fl_setup <- function(env = parent.frame()) {
  d <- tempfile("future "); dir.create(file.path(d, "future"), recursive = TRUE)
  old <- setwd(d)
  do.call(on.exit, list(bquote(setwd(.(old))), add = TRUE), envir = env)
  now <- terra::rast(nrows = 10, ncols = 10, xmin = -50, xmax = -49, ymin = -1, ymax = 0, crs = "EPSG:4326")
  terra::writeRaster(c(setNames(terra::setValues(now, 1:100), "bio1"), setNames(terra::setValues(now, 3), "land")), "now.tif")
  terra::writeVector(terra::as.polygons(terra::ext(-49.9, -49.1, -1, 0), crs = "EPSG:4326"), "area.gpkg")
  fine <- terra::rast(nrows = 24, ncols = 24, xmin = -50.1, xmax = -48.9, ymin = -1.1, ymax = .1, crs = "EPSG:4326")
  terra::writeRaster(setNames(fl_plane(fine), "bio1"), "future/bio1_2050.tif")
  # Class 33 in the cells of odd row and column (from 0) and class 3 in the others. The centre of a stack cell is the
  # corner of four cells and takes the one right and below, which is odd in both: 33. Bilinear: (3 + 3 + 3 + 33) / 4.
  odd <- terra::rowFromCell(fine, 1:576) %% 2 == 0 & terra::colFromCell(fine, 1:576) %% 2 == 0
  terra::writeRaster(setNames(terra::setValues(fine, ifelse(odd, 33, 3)), "land"), "future/land_2050.tif", datatype = "INT1U")
}
fl_inside <- rep(rep(c(FALSE, TRUE, FALSE), c(1, 8, 1)), 10)

test_that("a declared class layer takes the cell at the centre and a continuous one is interpolated", {
  for (pkg in c("terra", "sf")) skip_if_not_installed(pkg)
  fl_setup()
  log <- fl_run("now.tif", "future", "area.gpkg", "out", "ssp585", "2070", "land")
  expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
  expect_equal(list.files("out"), "future_stack_ssp585_2070.tif")
  s <- terra::rast("out/future_stack_ssp585_2070.tif")
  expect_equal(names(s), c("bio1", "land"))
  expect_true(terra::compareGeom(s, terra::rast("now.tif"), stopOnError = FALSE))
  expect_equal(terra::values(s[["land"]])[, 1], ifelse(fl_inside, 33, NA))
  truth <- terra::values(fl_plane(terra::rast(s, nlyrs = 1)))[, 1]
  expect_equal(is.na(terra::values(s[["bio1"]])[, 1]), !fl_inside)
  # Cells at the border of the area too: the area masks the result, not the source
  expect_lt(max(abs(terra::values(s[["bio1"]])[, 1] - truth)[fl_inside]), 2e-5)
})

test_that("files may have different grids, and a layer that is not declared is interpolated", {
  for (pkg in c("terra", "sf")) skip_if_not_installed(pkg)
  fl_setup()
  # Cells of 0.02 degree, 5 x 5 in each stack cell: the centre falls in the middle one
  tiny <- terra::rast(nrows = 50, ncols = 50, xmin = -50, xmax = -49, ymin = -1, ymax = 0, crs = "EPSG:4326")
  mid  <- terra::rowFromCell(tiny, 1:2500) %% 5 == 3 & terra::colFromCell(tiny, 1:2500) %% 5 == 3
  terra::writeRaster(setNames(terra::setValues(tiny, ifelse(mid, 7, 200)), "land"), "future/land_2050.tif",
                     datatype = "INT1U", overwrite = TRUE)
  log <- fl_run("now.tif", "future", "area.gpkg", "out", "ssp245", "2050", "land")
  expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
  expect_equal(terra::values(terra::rast("out/future_stack_ssp245_2050.tif")[["land"]])[, 1], ifelse(fl_inside, 7, NA))

  fl_setup()
  log <- fl_run("now.tif", "future", "area.gpkg", "out")
  expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
  land <- terra::values(terra::rast("out/future_stack_ssp245_2050.tif")[["land"]])[, 1]
  expect_equal(land, ifelse(fl_inside, 10.5, NA), tolerance = 1e-5)
  expect_true(any(grepl("land: bilinear | continuous; declare it in categorical_layers", log, fixed = TRUE)))
})

test_that("a class layer that is not in the current stack stops the script", {
  for (pkg in c("terra", "sf")) skip_if_not_installed(pkg)
  fl_setup()
  log <- fl_run("now.tif", "future", "area.gpkg", "out", "ssp245", "2050", "landcover")
  expect_equal(attr(log, "status"), 1L)
  expect_true(any(grepl("Not a layer of the calibration stack: landcover. Layers: bio1, land", log, fixed = TRUE)))
  expect_false(file.exists("out/future_stack_ssp245_2050.tif"))
})

# Layers bio1 to bio12, each with one value: its number
fl_bioclim <- function(names_now, names_future) {
  fl_setup(parent.frame())
  unlink("future", recursive = TRUE); dir.create("future")
  r <- terra::rast("now.tif", lyrs = 1)
  s <- terra::rast(lapply(1:12, function(i) terra::setValues(r, i)))
  by_name <- order(names_now, method = "radix")                   # bio_1, bio_10, bio_11, bio_12, bio_2: as list.files() gives them
  terra::writeRaster(setNames(s, names_now)[[by_name]], "now12.tif")
  if (length(names_future) == 1) return(terra::writeRaster(setNames(s, rep("", 12)), file.path("future", names_future)))
  for (i in 1:12) terra::writeRaster(setNames(s[[i]], names_future[i]), sprintf("future/%s.tif", names_future[i]))
}

test_that("bioclimatic layers are matched by number, never by position", {
  for (pkg in c("terra", "sf")) skip_if_not_installed(pkg)
  now <- list(sprintf("bio%d", 1:12), sprintf("wc2.1_10m_bio_%d", 1:12))
  future <- list(sprintf("bio%02d", 1:12), sprintf("CHELSA_bio%02d_2041-2070_V.2.1", 1:12),
                 "wc2.1_10m_bioc_ACCESS-CM2_ssp245_2041-2060.tif")          # one file of 12 bands without names
  for (n in now) for (f in future) {
    fl_bioclim(n, f)
    log <- fl_run("now12.tif", "future", "area.gpkg", "out")
    expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
    s <- terra::rast("out/future_stack_ssp245_2050.tif")
    expect_equal(names(s), names(terra::rast("now12.tif")))
    expect_equal(unlist(terra::values(s)[2, ])[n], setNames(1:12, n), info = paste(n[1], f[1]))
  }
})

test_that("a study area larger than the calibration stack gives a warning", {
  for (pkg in c("terra", "sf")) skip_if_not_installed(pkg)
  fl_setup()
  expect_false(any(grepl("outside the calibration stack", fl_run("now.tif", "future", "area.gpkg", "out"))))
  terra::writeVector(terra::as.polygons(terra::ext(-49.9, -47.9, -1, 0), crs = "EPSG:4326"), "wide.gpkg")
  log <- fl_run("now.tif", "future", "wide.gpkg", "out")
  expect_true(any(grepl("55% of the study area is outside the calibration stack", log)), info = paste(log, collapse = "\n"))
})
