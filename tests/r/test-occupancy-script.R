# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real occupancy_analysis.R on simulated data with known parameters.
library(testthat)

occ_root   <- normalizePath(if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", ".."))
occ_script <- file.path(occ_root, "skills/occupancy-and-detection/scripts/occupancy_analysis.R")
run_occ <- function(dir, ...) {
  old <- setwd(dir); on.exit(setwd(old))
  suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(occ_script, "dh.csv", "sc.csv", "out", ...)),
                           stdout = TRUE, stderr = TRUE))
}
# logit(psi) = 0.3 + 1.5 * forest (per SD); logit(p) = -0.2 + 0.8 * effort; "noise" does nothing
simulate_occ <- function(n = 400, J = 5, het = 0) {
  d <- tempfile("occ_"); dir.create(d); set.seed(7)
  id <- sprintf("s%03d", seq_len(n)); f <- rnorm(n); noise <- rnorm(n)
  eff <- matrix(rnorm(n * J), n); z <- rbinom(n, 1, plogis(0.3 + 1.5 * f))
  p <- plogis(-0.2 + 0.8 * eff + rnorm(n, 0, het))
  y <- matrix(rbinom(n * J, 1, z * p), n, dimnames = list(NULL, paste0("v", 1:J)))
  y[sample(n * J, n * J / 20)] <- NA
  write.csv(data.frame(site = id, y), file.path(d, "dh.csv"), row.names = FALSE, na = "")
  sc <- data.frame(site = id, forest = 40 + 10 * f, noise = noise)
  write.csv(sc[sample(n), ], file.path(d, "sc.csv"), row.names = FALSE)        # shuffled on purpose
  write.csv(data.frame(site = rep(id, J), occasion = rep(paste0("v", 1:J), each = n), effort = as.vector(eff)),
            file.path(d, "obs.csv"), row.names = FALSE)
  writeLines(c("name,p_formula,psi_formula", "null,~1,~1", "effort,~effort,~1", "forest,~effort,~forest",
               "all,~effort,~forest + noise"), file.path(d, "cand.csv"))
  list(dir = d, true_psi = plogis(0.3 + 1.5 * f))
}

test_that("known occupancy, detection and effects are recovered with shuffled sites", {
  skip_if_not_installed("unmarked")
  sim <- simulate_occ()
  log <- run_occ(sim$dir, "cand.csv", "--obs-covs=obs.csv", "--nsim=30")
  expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))
  out <- function(f) read.csv(file.path(sim$dir, "out", f))
  tab <- out("model_selection_table.csv")
  expect_true(tab$name[1] %in% c("forest", "all"))
  expect_gt(tab$delta[tab$name == "null"], 10)
  expect_equal(sum(tab$weight), 1)
  e <- out("covariate_effects.csv")
  if (requireNamespace("jsonlite", quietly = TRUE)) {
    meta <- jsonlite::fromJSON(file.path(sim$dir, "out/run_metadata.json"))
    expect_equal(meta$parameters$best_model, e$model[1]); expect_true("unmarked" %in% names(meta$packages))
  }
  get <- function(s, t) e[e$submodel == s & e$term == t, ]
  for (x in list(list("occupancy", "forest", 1.5), list("detection", "effort", 0.8))) {
    r <- get(x[[1]], x[[2]]); expect_true(r$lower95 < x[[3]] && r$upper95 > x[[3]], info = x[[2]])
  }
  expect_gt(cor(out("occupancy_estimates.csv")$Predicted, sim$true_psi), 0.95)
  expect_equal(nrow(out("detection_estimates.csv")), 2000)
  expect_true(any(grepl("c-hat = (0\\.[5-9]|1\\.[0-4])", readLines(file.path(sim$dir, "out/gof_report.md")))))
})

test_that("without candidates every covariate is tried and the run is marked exploratory", {
  skip_if_not_installed("unmarked")
  sim <- simulate_occ(n = 150)
  log <- run_occ(sim$dir, "--nsim=5")
  expect_null(attr(log, "status"), info = paste(tail(log, 20), collapse = "\n"))
  tab <- read.csv(file.path(sim$dir, "out/model_selection_table.csv"))
  expect_setequal(tab$name, c("null", "psi_forest", "psi_noise"))
  expect_equal(tab$name[1], "psi_forest")
  expect_true(any(grepl("Exploratory", readLines(file.path(sim$dir, "out/gof_report.md")))))
})

test_that("wrong inputs stop with a clear message", {
  skip_if_not_installed("unmarked")
  sim <- simulate_occ(n = 60)
  sc <- read.csv(file.path(sim$dir, "sc.csv")); write.csv(sc[-1, ], file.path(sim$dir, "sc.csv"), row.names = FALSE)
  log <- run_occ(sim$dir, "--nsim=2")
  expect_false(is.null(attr(log, "status"))); expect_true(any(grepl("Sites without covariates", log)))
  write.csv(sc, file.path(sim$dir, "sc.csv"), row.names = FALSE)
  writeLines(c("name,p_formula,psi_formula", "m,~1,~missing"), file.path(sim$dir, "cand.csv"))
  log <- run_occ(sim$dir, "cand.csv", "--nsim=2")
  expect_true(any(grepl("not in the data: missing", log)))
})
