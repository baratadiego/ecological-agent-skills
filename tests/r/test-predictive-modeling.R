# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs collinearity_check.R on data with a known answer. test_predictive_scripts.py compares it with the Python
# version and tests spatial_cv.py, which has no R version.
library(testthat)

pm_root <- normalizePath(if (dir.exists("tests/data")) getwd() else file.path(getwd(), "..", ".."))
check <- function(env, threshold = 5, row_names = FALSE) {
  dir <- tempfile("vif_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old))
  write.csv(env, "env.csv", row.names = row_names)
  script <- file.path(pm_root, "skills/predictive-modeling-best-practices/scripts/collinearity_check.R")
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(script, "env.csv", "out", threshold)),
                                  stdout = TRUE, stderr = TRUE))
  if (!is.null(attr(log, "status"))) return(list(failed = TRUE, log = paste(log, collapse = "\n")))
  list(failed = FALSE, selected = readLines("out/selected_predictors.txt"), vif = read.csv("out/vif_results.csv"),
       pairs = read.csv("out/high_correlation_pairs.csv"), log = paste(log, collapse = "\n"))
}
set.seed(1)
z <- matrix(rnorm(1200), 300); z <- qr.Q(qr(scale(z, scale = FALSE))) * sqrt(299)     # correlation exactly 0
env <- data.frame(temp = 300 + z[, 1], rain = 2000 + 20 * z[, 2], elev = 900 + 10 * z[, 3])

test_that("independent predictors with large means are all kept", {
  res <- check(env)
  expect_false(res$failed, info = res$log)
  expect_equal(res$selected, names(env)); expect_equal(res$vif$VIF, c(1, 1, 1), tolerance = 1e-3)
  expect_equal(nrow(res$pairs), 0)
})

test_that("a duplicated column is reported and one copy removed", {
  res <- check(data.frame(a = rep(1:8, 5), b = rep(c(1, 3, 2, 5, 4), 8), copy = rep(1:8, 5)))     # r is exactly 1
  expect_false(res$failed, info = res$log)
  expect_equal(unlist(res$pairs[1, ], use.names = FALSE), c("a", "copy", "1")); expect_equal(res$selected, c("a", "b"))
})

test_that("VIF equals 1 / (1 - R2) and the threshold is the highest value kept", {
  env$sum <- z[, 1] + z[, 2] + 0.5 * z[, 3]
  env$elev <- NULL
  r2 <- summary(lm(sum ~ temp + rain, env))$r.squared
  res <- check(env, 9.1)
  expect_equal(res$vif$VIF[res$vif$variable == "sum"], 1 / (1 - r2), tolerance = 1e-3); expect_equal(1 / (1 - r2), 9)
  expect_equal(check(env, 8.9)$selected, c("temp", "rain"))
})

test_that("coordinates, response, folds, text and constants are left out; the points table runs", {
  res <- check(read.csv(file.path(pm_root, "tests/data/points_with_env.csv")))
  expect_equal(res$selected, c("bio1", "bio4", "bio12", "bio15", "NDVI", "slope")); expect_match(res$log, "cv_fold")
  res <- check(cbind(env, species = "x", flat = 1))
  expect_equal(res$selected, names(env)); expect_match(res$log, "Left out, not numeric: species")
})

test_that("bad tables stop", {
  expect_true(check(env["temp"])$failed); expect_true(check(env, 1)$failed)
  env$rain[2] <- NA; env$elev <- as.character(env$elev); env$elev[3] <- "9,1"
  expect_match(check(env)$log, "mix numbers and text: elev")
})

test_that("row numbers are left out, repeated names stop, missing codes are read", {
  res <- check(cbind(env, site_id = 300:1), row_names = TRUE)
  expect_equal(res$selected, names(env)); expect_match(res$log, "no column name: 1"); expect_match(res$log, "site_id")
  twice <- cbind(env, temp = env$temp)
  expect_match(check(twice)$log, "repeated column names: temp")
  env$rain[1:2] <- c("N/A", " null ")
  res <- check(env)
  expect_equal(res$selected, names(env)); expect_match(res$log, "2 of 300 rows dropped")
})
