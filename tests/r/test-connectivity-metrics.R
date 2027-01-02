# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real connectivity_metrics.R. The expected values come from listing every path between every pair of patches.
library(testthat)
if (requireNamespace("sf", quietly = TRUE)) invisible(sf::sf_proj_network(FALSE))   # terra turns it on for the whole session

connectivity_root <- normalizePath(if (dir.exists("tests/data")) getwd() else file.path(getwd(), "..", ".."))
run_connectivity <- function(patches, ..., name = "p.gpkg") {
  dir <- tempfile("connectivity_"); dir.create(dir)
  sf::st_write(patches, file.path(dir, name), quiet = TRUE)
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(
    file.path(connectivity_root, "skills/ecological-impact-assessment/scripts/connectivity_metrics.R"),
    file.path(dir, name), file.path(dir, "out"), ...)), stdout = TRUE, stderr = TRUE))
  read <- function(f) if (file.exists(file.path(dir, "out", f))) read.csv(file.path(dir, "out", f), encoding = "UTF-8", stringsAsFactors = FALSE)
  m <- read("connectivity_metrics.csv")
  list(log = paste(log, collapse = "\n"), failed = !is.null(attr(log, "status")), note = setNames(m$note, m$metric),
       m = setNames(m$value, m$metric), p = read("patch_importance.csv"), out = file.path(dir, "out"))
}
# Squares with the left side at x and the given side, all starting at y
squares <- function(x, side, id = LETTERS[seq_along(x)], y = 9000000, crs = 32722) {
  box <- function(x, y, s) sf::st_polygon(list(cbind(x + c(0, s, s, 0, 0), y + c(0, 0, s, s, 0))))
  sf::st_sf(patch_id = id, geometry = sf::st_sfc(Map(box, x + 500000, y, side), crs = crs))
}
# Best path by brute force: every order of every subset of the other patches
all_paths <- function(from, to, others) {
  out <- list(c(from, to))
  for (k in others) out <- c(out, lapply(all_paths(k, to, setdiff(others, k)), function(p) c(from, p)))
  out
}
brute <- function(area, d, distance, p, landscape = sum(area)) {
  sums <- function(keep) {
    iic <- pc <- 0
    for (i in keep) for (j in keep) {
      if (i == j) { iic <- iic + area[i]^2; pc <- pc + area[i]^2; next }
      steps <- lapply(all_paths(i, j, setdiff(keep, c(i, j))), function(path) d[cbind(path[-length(path)], path[-1])])
      hops  <- min(c(Inf, unlist(lapply(steps, function(s) if (all(s <= distance)) length(s)))))
      iic <- iic + area[i] * area[j] / (1 + hops)
      pc  <- pc + area[i] * area[j] * max(sapply(steps, function(s) prod(p^(s / distance))))
    }
    c(iic, pc)
  }
  n <- seq_along(area); all <- sums(n)
  removed <- sapply(n, function(k) sums(setdiff(n, k)))
  list(IIC = all[1] / landscape^2, PC = all[2] / landscape^2, ECA = sqrt(all[2]),
       dIIC = 100 * (1 - removed[1, ] / all[1]), dPC = 100 * (1 - removed[2, ] / all[2]))
}
expect_brute <- function(out, b, ids) {
  expect_false(out$failed, info = out$log)
  expect_equal(unname(out$m[c("IIC", "PC", "ECA_ha")]), c(b$IIC, b$PC, b$ECA), tolerance = 1e-6)
  p <- out$p[match(ids, out$p$patch_id), ]
  expect_equal(p$dIIC_pct, b$dIIC, tolerance = 1e-5)
  expect_equal(p$dPC_pct, b$dPC, tolerance = 1e-5)
}

test_that("indices match every path by brute force, with stepping stones, and keep the patch names", {
  skip_if_not_installed("sf")
  x <- c(0, 500, 1400, 2500, 6000, 6700); side <- c(300, 400, 600, 200, 500, 350)
  ids <- c("C", "A\u00e7a\u00ed", "D", "B", "10", "2")
  gap <- outer(seq_along(x), seq_along(x), Vectorize(function(i, j) max(0, x[max(i, j)] - x[min(i, j)] - side[min(i, j)])))
  b <- brute(side^2 / 1e4, gap, 500, 0.5, landscape = 1000)
  out <- run_connectivity(squares(x, side, ids), "--distance", "500", "--landscape_area_ha", "1000")
  expect_brute(out, b, ids)
  expect_equal(unname(out$m[c("n_links", "n_components", "landscape_area_ha")]), c(4, 2, 1000))
  expect_false(is.unsorted(-out$p$dPC_pct))
  expect_gt(sum(out$p$dPC_pct), 100)
  # Another probability, a shapefile, and rows in another order
  b2 <- brute(side^2 / 1e4, gap, 500, 0.05)
  out2 <- run_connectivity(squares(x, side, ids)[c(4, 1, 6, 2, 5, 3), ], "--distance=500", "--probability=0.05", name = "p.shp")
  expect_brute(out2, b2, ids)
  expect_match(out2$note[["PC"]], "sum of patch areas")
  expect_equal(unname(out2$m["landscape_area_ha"]), sum(side^2) / 1e4)
})

test_that("random layouts in two dimensions match brute force", {
  skip_if_not_installed("sf")
  set.seed(4)
  for (n in 4:5) {
    x <- sample(0:3, n, TRUE) * 1000 + seq_len(n) * 37; y <- seq_len(n) * 900; side <- sample(seq(200, 800, 50), n)
    gap <- function(a, i, j) max(0, a[i] - a[j] - side[j], a[j] - a[i] - side[i])
    d <- outer(seq_len(n), seq_len(n), Vectorize(function(i, j) sqrt(gap(x, i, j)^2 + gap(y, i, j)^2)))
    out <- run_connectivity(squares(x, side, y = 9000000 + y), "--distance", "700")
    expect_brute(out, brute(side^2 / 1e4, d, 700, 0.5), LETTERS[seq_len(n)])
  }
})

test_that("distance goes from edge to edge, and is the link threshold", {
  skip_if_not_installed("sf")
  # Two squares of 5 km, 200 m apart: centroids are 5200 m apart
  p <- squares(c(0, 5200, 90000), c(5000, 5000, 316))
  out <- run_connectivity(p, "--distance", "200")
  expect_equal(unname(out$m[c("n_links", "n_components")]), c(1, 2))
  a <- c(2500, 2500, 9.9856)
  expect_equal(out$m[["IIC"]], (sum(a^2) + 2 * a[1] * a[2] / 2) / sum(a)^2, tolerance = 1e-6)
  expect_equal(out$m[["PC"]], (sum(a^2) + 2 * a[1] * a[2] * 0.5) / sum(a)^2, tolerance = 1e-6)
  expect_equal(unname(run_connectivity(p, "--distance", "199")$m["n_links"]), 0)
})

test_that("touching and nested patches are connected with probability 1", {
  skip_if_not_installed("sf")
  core <- squares(1000, 1000, y = 9001000)
  whole <- squares(0, 3000)
  ring <- sf::st_difference(sf::st_geometry(whole), sf::st_geometry(core))      # 800 ha around a core of 100 ha
  p <- sf::st_sf(patch_id = c("ring", "core", "side", "far"),
                 geometry = c(ring, sf::st_geometry(core), sf::st_geometry(squares(c(3000, 400000), 1000))))
  out <- run_connectivity(p, "--distance", "100")
  expect_equal(out$m[["PC"]], (1000^2 + 100^2) / 1100^2, tolerance = 1e-6)
  a <- c(800, 100, 100, 100)
  expect_equal(out$m[["IIC"]], (sum(a^2) + 2 * (80000 / 2 + 80000 / 2 + 10000 / 3)) / 1100^2, tolerance = 1e-6)
  expect_equal(out$p$dPC_pct[out$p$patch_id == "core"], 100 * (1000^2 - 900^2) / (1000^2 + 100^2), tolerance = 1e-5)
})

test_that("isolated patches: importance is the squared area", {
  skip_if_not_installed("sf")
  out <- run_connectivity(squares(c(0, 50000, 100000), 100 * sqrt(c(10, 20, 30))), "--distance", "1000")
  p <- out$p[match(c("A", "B", "C"), out$p$patch_id), ]
  expect_equal(p$dIIC_pct, 100 * c(10, 20, 30)^2 / 1400, tolerance = 1e-5)
  expect_equal(p$dPC_pct, p$dIIC_pct, tolerance = 1e-4)
  expect_equal(unname(out$m["n_components"]), 3)
})

test_that("degrees, Web Mercator and feet give the same result as metres", {
  skip_if_not_installed("sf")
  x <- c(0, 600, 1500, 5000); side <- c(316, 447, 548, 632)
  same <- function(p, crs) {
    metres <- run_connectivity(p, "--distance", "400")
    out <- run_connectivity(sf::st_transform(p, crs), "--distance", "400")
    expect_false(out$failed, info = out$log)
    expect_equal(out$m[["PC"]], metres$m[["PC"]], tolerance = 2e-3)
    expect_equal(out$m[["habitat_area_ha"]], metres$m[["habitat_area_ha"]], tolerance = 4e-3)
    expect_equal(out$p$patch_id, metres$p$patch_id)
  }
  south <- squares(x, side, y = 7400000)                                         # 23.5 S: Web Mercator is 9% too long
  same(south, 4326)
  same(south, 3857)
  same(squares(x, side, y = 3900000, crs = 32617), 2264)                         # North Carolina, in feet
})

test_that("coordinates do not depend on the internet connection", {
  skip_if_not_installed("sf")
  p <- sf::st_transform(squares(c(0, 600), 300, y = 3900000, crs = 32617), 2264)   # has a datum grid to download
  old <- Sys.getenv(c("PROJ_NETWORK", "PROJ_NETWORK_ENDPOINT"), NA)
  on.exit(for (v in names(old)) if (is.na(old[[v]])) Sys.unsetenv(v) else do.call(Sys.setenv, as.list(old[v])))
  Sys.setenv(PROJ_NETWORK = "ON", PROJ_NETWORK_ENDPOINT = "http://127.0.0.1:9")    # as conda sets it, with no access
  out <- run_connectivity(p, "--distance", "400")
  expect_false(out$failed, info = out$log)
})

test_that("input that cannot be used stops with the reason", {
  skip_if_not_installed("sf")
  p <- squares(c(0, 600, 1200), 300)
  stops <- function(p, reason, ...) {
    out <- run_connectivity(p, ...)
    expect_true(out$failed); expect_match(out$log, reason); expect_null(out$p)
  }
  with_area <- p; with_area$area_ha <- c(9, NA, 9)
  stops(with_area, "Area missing.*: B", "--distance", "500")
  twice <- p; twice$patch_id <- c("A", "B", "B")
  stops(twice, "Repeated values in patch_id: B", "--distance", "500")
  no_id <- p; names(no_id)[1] <- "name"; sf::st_geometry(no_id) <- "geometry"
  stops(no_id, "No column patch_id", "--distance", "500")
  stops(sf::st_set_crs(p, NA), "no CRS", "--distance", "500")
  stops(sf::st_sf(patch_id = 1:3, geometry = sf::st_centroid(sf::st_geometry(p))), "must be a polygon", "--distance", "500")
  stops(p, "--distance is needed")
  stops(p, "needs a number above 0", "--distance", "far")
  stops(p, "between 0 and 1", "--distance", "500", "--probability", "1")
  stops(p, "smaller than the sum", "--distance", "500", "--landscape_area_ha", "20")
  stops(p, "Unknown option", "--distance", "500", "--dmax", "3")
})

test_that("area_ha is used when present, and a wrong unit is reported", {
  skip_if_not_installed("sf")
  p <- squares(c(0, 50000), c(1000, 1000)); p$area_ha <- c(50, 100)
  out <- run_connectivity(p, "--distance", "500")
  expect_equal(out$m[["ECA_ha"]], sqrt(50^2 + 100^2), tolerance = 1e-6)
  expect_match(out$log, "differs by more than 5% from the polygon in patches: A\\.")
  expect_match(out$note[["habitat_area_ha"]], "column area_ha")
})

test_that("equal-area projections that stretch distances are corrected", {
  skip_if_not_installed("sf")
  # At 2 S, EPSG:6933 keeps areas but makes an east-west gap of 400 m 346 m long, and a north-south one 461 m
  p <- squares(c(0, 1000, 0, 1000), c(600, 600, 500, 400), y = 9780000 + c(0, 0, 1000, 1000))
  metres <- run_connectivity(p, "--distance", "420")
  expect_equal(metres$m[["n_links"]], 3)
  for (crs in c("EPSG:6933", "ESRI:54009")) {
    out <- run_connectivity(sf::st_transform(p, crs), "--distance", "420")
    expect_equal(out$m[c("n_links", "n_components")], metres$m[c("n_links", "n_components")], info = crs)
    expect_equal(out$m[["IIC"]], metres$m[["IIC"]], tolerance = 1e-3)
  }
})

test_that("degrees labelled as metres stop", {
  skip_if_not_installed("sf")
  p <- sf::st_set_crs(sf::st_set_crs(sf::st_transform(squares(c(0, 600, 1200), 300), 4326), NA), 32722)
  out <- run_connectivity(p, "--distance", "500")
  expect_true(out$failed); expect_match(out$log, "look like degrees"); expect_null(out$p)
})

test_that("numeric ids stay as they are, and a missing one stops", {
  skip_if_not_installed("sf")
  p <- squares(c(0, 600, 1200), 300, c(100000, 7, 123456789))
  out <- run_connectivity(p, "--distance", "500")
  ids <- read.csv(file.path(out$out, "patch_importance.csv"), colClasses = "character")$patch_id   # as text: "1e+05" is wrong
  expect_setequal(ids, c("100000", "7", "123456789"))
  p$patch_id[2] <- NA
  expect_match(run_connectivity(p, "--distance", "500")$log, "without a value in patch_id: rows 2")
})

test_that("an invalid polygon in degrees is repaired", {
  skip_if_not_installed("sf")
  p <- squares(c(0, 1000), 600)
  bow <- sf::st_polygon(list(cbind(500000 + c(0, 600, 600, 0, 0), 9000000 + c(0, 600, 0, 600, 0))))   # 18 ha
  sf::st_geometry(p)[1] <- sf::st_sfc(bow, crs = 32722)
  out <- run_connectivity(sf::st_transform(p, 4326), "--distance", "500")
  expect_false(out$failed, info = out$log)
  expect_match(out$log, "repaired with st_make_valid: A")
  expect_equal(out$p$area_ha[match(c("A", "B"), out$p$patch_id)], c(18, 36), tolerance = 2e-3)
})

test_that("a file with two layers stops instead of using the first", {
  skip_if_not_installed("sf")
  f <- tempfile(fileext = ".gpkg")
  for (year in c("y2001", "y2020")) sf::st_write(squares(c(0, 600), 300), f, year, quiet = TRUE, append = file.exists(f))
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(
    file.path(connectivity_root, "skills/ecological-impact-assessment/scripts/connectivity_metrics.R"), f, tempfile(), "--distance", "500")),
    stdout = TRUE, stderr = TRUE))
  expect_false(is.null(attr(log, "status")))
  expect_match(paste(log, collapse = " "), "2 layers: y2001, y2020")
})
