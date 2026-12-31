# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real connectivity_metrics.R script on isolated patches, where
# dI_k = 100 * a_k^2 / sum(a_i^2) when landscape area is held constant.
library(testthat)

test_that("connectivity_metrics.R patch importance matches the hand calculation", {
  for (pkg in c("sf", "igraph", "ggplot2", "dplyr")) skip_if_not_installed(pkg)
  root <- if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", "..")
  root <- normalizePath(root)
  areas <- c(10, 20, 30)
  squares <- lapply(seq_along(areas), function(i) {
    x <- 400000 + i * 50000
    s <- sqrt(areas[i] * 10000)
    sf::st_polygon(list(rbind(c(x, 0), c(x + s, 0), c(x + s, s), c(x, s), c(x, 0))))
  })
  shp <- tempfile(fileext = ".gpkg")
  sf::st_write(sf::st_sf(area_ha = areas, geometry = sf::st_sfc(squares, crs = 32722)),
               shp, quiet = TRUE)
  out <- tempfile("connectivity_")
  log <- suppressWarnings(system2(
    file.path(R.home("bin"), "Rscript"),
    shQuote(c(file.path(root, "skills/landscape-connectivity/scripts/connectivity_metrics.R"),
              shp, out, "1000")), stdout = TRUE, stderr = TRUE))
  expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
  csvs <- lapply(list.files(out, "\\.csv$", full.names = TRUE), read.csv)
  tab <- Filter(function(d) all(c("dIIC", "dPC") %in% sub("_pct$", "", names(d))), csvs)[[1]]
  names(tab) <- sub("_pct$", "", names(tab))
  tab <- tab[order(tab$area_ha), ]
  expect_equal(tab$dIIC, 100 * areas^2 / sum(areas^2), tolerance = 1e-3)
  expect_equal(tab$dPC,  100 * areas^2 / sum(areas^2), tolerance = 1e-3)
})
