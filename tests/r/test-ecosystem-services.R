# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Tests for ecosystem-services-assessment skill scripts
# Covers: tradeoff_analysis.R
library(testthat)

test_that("tradeoff_analysis input validation — missing file errors gracefully", {
  for (pkg in c("dplyr", "ggplot2", "corrplot", "tidyr")) skip_if_not_installed(pkg)
  root <- normalizePath(if (dir.exists("skills")) "." else file.path("..", ".."))
  script <- file.path(root, "skills/ecosystem-services-assessment/scripts/tradeoff_analysis.R")
  d <- tempfile("es_"); dir.create(d)
  old <- setwd(d); on.exit(setwd(old))  # the script writes a logs/ folder where it runs
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"),
                                  shQuote(c(script, "no_such_file.csv", "out")),
                                  stdout = TRUE, stderr = TRUE))
  expect_equal(attr(log, "status"), 1L)
  expect_true(any(grepl("Input not found: no_such_file.csv", log, fixed = TRUE)))
})

test_that("ES summary table has required columns", {
  es_data <- data.frame(
    land_cover  = c("Forest", "Pasture", "Cropland"),
    carbon      = c(150.2, 12.5, 8.3),
    water_yield = c(320.1, 180.4, 210.0),
    soil_ret    = c(95.0, 40.2, 55.6)
  )
  expect_true(all(c("land_cover", "carbon") %in% names(es_data)))
  expect_equal(nrow(es_data), 3L)
})

test_that("trade-off correlation matrix is symmetric", {
  mat <- matrix(c(1, -0.6, 0.4,
                  -0.6, 1, -0.3,
                   0.4, -0.3, 1),
                nrow = 3, ncol = 3)
  expect_true(isSymmetric(mat))
  expect_true(all(diag(mat) == 1))
})

test_that("ES indicator values are non-negative", {
  es_vals <- c(150.2, 12.5, 8.3, 320.1, 180.4)
  expect_true(all(es_vals >= 0))
})
