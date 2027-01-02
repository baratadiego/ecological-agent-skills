# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# spatial_thin() taken from the real clean_occurrences.R (the full script needs CoordinateCleaner)
library(testthat)

thin_root <- if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", "..")
src  <- parse(file.path(thin_root, "skills/ecological-data-foundation/scripts/clean_occurrences.R"), encoding = "UTF-8")
is_f <- vapply(src, function(x) is.call(x) && identical(x[[1]], as.name("<-")) && identical(x[[2]], as.name("spatial_thin")), NA)
eval(src[is_f][[1]])
km <- function(lon, lat) {
  lo <- lon * pi / 180; la <- lat * pi / 180
  h <- outer(la, la, function(a, b) sin((a - b) / 2)^2 + cos(a) * cos(b) * 0) +
       outer(cos(la), cos(la)) * outer(lo, lo, function(a, b) sin((a - b) / 2)^2)
  d <- 2 * 6371.0088 * asin(pmin(1, sqrt(h))); d[upper.tri(d)]
}

test_that("no pair of kept records is closer than the distance", {
  for (at in list(c(0.05, 0.05), c(179.9, 10), c(-50, 65))) {
    set.seed(3)
    lon <- (at[1] + runif(300, -.4, .4) + 180) %% 360 - 180; lat <- at[2] + runif(300, -.4, .4)
    keep <- spatial_thin(lon, lat, 10)
    expect_gt(length(keep), 10)
    expect_gte(min(km(lon[keep], lat[keep])), 10)
  }
})

test_that("the largest set is kept and repeated places count once", {
  expect_equal(spatial_thin(10 + c(0, 8, 16) / 111.3, c(1, 1, 1), 10), c(1, 3))
  expect_length(spatial_thin(c(10, 10, 10), c(1, 1, 1), 10), 1)
})

test_that("clean_occurrences.R accepts a file without eventDate and reports the duplicates", {
  for (pkg in c("dplyr", "readr", "janitor", "CoordinateCleaner")) skip_if_not_installed(pkg)
  script <- normalizePath(file.path(thin_root, "skills/ecological-data-foundation/scripts/clean_occurrences.R"))
  d <- tempfile("clean"); dir.create(d)
  old <- setwd(d); on.exit(setwd(old))
  raw <- data.frame(species = "Aa bb", decimalLatitude = -10.5 - 1:5 / 10, decimalLongitude = -50.5)
  write.csv(raw[c(1:5, 1, 2), ], "raw.csv", row.names = FALSE)
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(script, "raw.csv", "out")), stdout = TRUE, stderr = TRUE))
  expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))
  expect_equal(nrow(read.csv("out/data_clean.csv")), 5)
  report <- readLines("out/qa_report.md", encoding = "UTF-8")
  expect_true("- Raw records: 7" %in% report); expect_true("- Exact duplicates removed: 2" %in% report)
})

test_that("records without a species name are thinned as a group and not lost", {
  for (pkg in c("dplyr", "readr", "janitor", "CoordinateCleaner")) skip_if_not_installed(pkg)
  script <- normalizePath(file.path(thin_root, "skills/ecological-data-foundation/scripts/clean_occurrences.R"))
  d <- tempfile("clean"); dir.create(d)
  old <- setwd(d); on.exit(setwd(old))
  write.csv(data.frame(species = rep(c("Aa bb", ""), c(4, 3)), decimalLatitude = -10.5 - 1:7 / 2, decimalLongitude = -50.5),
            "raw.csv", row.names = FALSE)                          # 55 km apart: thinning at 10 km removes none
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(script, "raw.csv", "out", "10")),
                                  stdout = TRUE, stderr = TRUE))
  expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))
  expect_equal(nrow(read.csv("out/data_clean.csv")), 7)
  expect_true(any(grepl("without a name in the column species: 3 of 7", log)))
})
