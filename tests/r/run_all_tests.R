#!/usr/bin/env Rscript
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# run_all_tests.R
# Run the full testthat suite from the project root.
# Usage: Rscript tests/r/run_all_tests.R [--no-optional]
#
# Packages tested:
#   Required: testthat, dplyr
#   Optional (skip if missing): vegan, unmarked, glmmTMB, terra, sf, ...

args <- commandArgs(trailingOnly = TRUE)
skip_optional <- "--no-optional" %in% args

# Must run from project root
if (!file.exists("tests/data/richness_data.csv")) {
  stop("Run from project root: Rscript tests/r/run_all_tests.R")
}

if (!requireNamespace("testthat", quietly = TRUE)) {
  install.packages("testthat", repos = "https://cloud.r-project.org")
}
library(testthat)
set_max_fails(Inf)  # otherwise testthat stops early and later files never run

test_files <- list.files("tests/r", pattern = "^test-.*\\.R$", full.names = TRUE)
cat("Running", length(test_files), "test files...\n\n")

results <- testthat::test_dir(
  "tests/r",
  reporter   = testthat::default_reporter(),
  stop_on_failure = FALSE
)

summary_df <- as.data.frame(results)
cat("\n=== SUMMARY ===\n")
cat("Tests:    ", sum(summary_df$nb), "\n")
cat("Passed:   ", sum(summary_df$passed), "\n")
cat("Failed:   ", sum(summary_df$failed), "\n")
cat("Errors:   ", sum(summary_df$error), "\n")
cat("Skipped:  ", sum(summary_df$skipped), "\n")
cat("Warnings: ", sum(summary_df$warning), "\n")

# a test that stops with an error has failed == 0, so count both
bad <- summary_df$failed > 0 | summary_df$error
if (any(bad)) {
  cat("\nFailed tests:\n")
  print(summary_df[bad, c("file","test","failed","error")])
  quit(status = 1)
} else {
  cat("\nAll tests passed!\n")
  quit(status = 0)
}
