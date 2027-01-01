# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real scripts of population-viability-analysis on populations with a known answer.
library(testthat)

pva_scripts <- file.path(normalizePath(if (dir.exists("tests/data")) getwd() else file.path(getwd(), "..", "..")),
                         "skills/population-viability-analysis/scripts")
stages <- data.frame(year = 2000:2004, a_1_2 = c(1.4, 0.9, 1.6, 1.1, 1), a_2_1 = c(0.35, 0.25, 0.4, 0.3, 0.3), a_2_2 = c(0.7, 0.55, 0.75, 0.6, 0.65))
# Runs a script; returns its tables and its log, or only the log when it stops
# 'rates' is a data frame, or the lines of the CSV
run_pva <- function(script, rates, ...) {
  dir <- tempfile("pva_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old))
  if (is.data.frame(rates)) write.csv(rates, "rates.csv", row.names = FALSE) else writeLines(rates, "rates.csv", useBytes = TRUE)
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(file.path(pva_scripts, script), "rates.csv", "out", ...)), stdout = TRUE, stderr = TRUE))
  stopped <- !is.null(attr(log, "status")); log <- paste(log, collapse = "\n")
  if (stopped) return(log)
  files <- list.files("out", "csv$"); c(log = log, setNames(lapply(file.path("out", files), read.csv), sub(".csv", "", files, fixed = TRUE)))
}
value <- function(table, name) table$value[table$metric == name]

test_that("growth rate, sensitivity, elasticity and generation time are right", {
  out <- run_pva("matrix_pva.R", stages)
  f <- mean(stages$a_1_2); s <- mean(stages$a_2_1); a <- mean(stages$a_2_2)
  growth <- function(f, s, a) (a + sqrt(a^2 + 4 * f * s)) / 2      # root of x^2 - a x - f s
  x <- growth(f, s, a); h <- 1e-5
  expect_equal(value(out$lambda_summary, "lambda"), x, tolerance = 1e-5)
  age <- 2:400                                                     # breeds from age 2
  expect_equal(value(out$lambda_summary, "generation_time_yr"), sum(age * f * s * a^(age - 2) / x^age), tolerance = 1e-4)
  slope <- c((growth(f, s + h, a) - x) / h, (growth(f + h, s, a) - x) / h, (growth(f, s, a + h) - x) / h)
  se <- out$sensitivity_elasticity                                 # cells 1_1, 2_1, 1_2, 2_2
  expect_equal(se$sensitivity[2:4], slope, tolerance = 1e-4)
  expect_equal(se$elasticity, c(0, slope * c(s, f, a) / x), tolerance = 1e-4)
  w <- c(f, x) / (f + x)
  expect_equal(out$stable_stage$proportion, w, tolerance = 1e-4)
  expect_equal(out$stable_stage$repro_value, c(1, x / s), tolerance = 1e-4)
})

test_that("risk and stochastic growth of lognormal growth are right", {
  g <- c(1.5, 0.6, 1.3, 0.7, 1, 0.65)
  out <- run_pva("stochastic_pva.R", data.frame(a_1_1 = g), "500", "60", "4000", "50", "--gen_time", "4")
  s2 <- log1p(var(g) / mean(g)^2); m <- log(mean(g)) - s2 / 2
  res <- setNames(out$stochastic_pva_results$value, out$stochastic_pva_results$metric)
  expect_equal(as.numeric(res[["lambda_s"]]), exp(m), tolerance = 0.01)
  set.seed(1); low <- 0; x <- 0; risk <- numeric(60)
  for (t in 1:60) { x <- x + rnorm(40000, m, sqrt(s2)); low <- pmin(low, x); risk[t] <- mean(low <= log(0.1)) }
  expect_lt(max(abs(out$extinction_curve$p_extinction - risk)), 0.03)
})

test_that("Criterion E uses the generation time and 100 simulated years", {
  rates <- data.frame(a_1_1 = rep(0.9, 3), N = 1000)               # below 50 in year 29, without chance
  out <- run_pva("stochastic_pva.R", rates, "NA", "20", "50", "50", "--gen_time", "4")
  expect_equal(out$iucn_criterion_e$time_horizon, c(12, 20, 100)); expect_equal(out$iucn_criterion_e$p_extinction, c(0, 0, 1))
  out <- run_pva("stochastic_pva.R", rates, "NA", "20", "50", "50", "--gen_time", "10")
  expect_equal(out$iucn_criterion_e$qualifies, c(TRUE, TRUE, TRUE))
})

test_that("chance among individuals gives the exact risk of a branching process", {
  f <- 0.5; s0 <- 0.4; s <- 0.75
  rates <- data.frame(a_1_2 = rep(f, 2), a_2_1 = s0, a_2_2 = s)
  out <- run_pva("stochastic_pva.R", rates, "10", "100", "4000", "0", "--demographic")
  lambda <- (s + sqrt(s^2 + 4 * f * s0)) / 2; w <- c(f, lambda) / (f + lambda); q <- c(0, 0); risk <- numeric(100)
  for (t in 1:100) { q <- c(1 - s0 + s0 * q[2], (1 - s + s * q[2]) * exp(f * (q[1] - 1))); risk[t] <- sum(w * q)^10 }
  expect_lt(max(abs(out$extinction_curve$p_extinction - risk)), 0.03)
})

test_that("survival draws match an independent simulation", {
  X <- cbind(c(0.3, 0.6, 0.4, 0.7, 0.2), c(0.6, 0.35, 0.5, 0.2, 0.7), c(0.9, 0.3, 0.7, 0.2, 0.8)); f <- 0.25; n <- 20000
  out <- run_pva("stochastic_pva.R", data.frame(a_1_1 = X[, 1], a_1_2 = f, a_2_1 = X[, 2], a_2_2 = X[, 3]), "300", "40", "6000")
  m <- colMeans(X); size <- m * (1 - m) / apply(X, 2, var) - 1
  w <- c(1, 1); for (i in 1:200) w <- c(m[1] * w[1] + f * w[2], m[2] * w[1] + m[3] * w[2]) / sum(w)
  set.seed(3); a <- rep(300 * w[1] / sum(w), n); b <- rep(300 * w[2] / sum(w), n); low <- logical(n); risk <- numeric(40)
  for (t in 1:40) {
    s <- sapply(1:3, function(i) rbeta(n, m[i] * size[i], (1 - m[i]) * size[i]))
    s[, 1:2] <- s[, 1:2] / pmax(1, s[, 1] + s[, 2])                # survival out of stage 1 cannot be above 1
    a2 <- s[, 1] * a + f * b; b <- s[, 2] * a + s[, 3] * b; a <- a2
    low <- low | a + b <= 50; risk[t] <- mean(low)
  }
  expect_lt(max(abs(out$extinction_curve$p_extinction - risk)), 0.03)
})

clean <- c("year,a_1_2,a_2_1,a_2_2,N", "1,1.4,0.25,0.7,900", "2,0.5,0.1,0.4,800", "3,1.6,0.4,0.75,700")
test_that("an untidy table gives the same result, and the start size comes from the latest count", {
  untidy <- c("Year, a_1_2,a_2_1, a_2_2 ,population_N,N", "3,1.6,0.4,0.75, 700,1", "4,1.1, N/A,0.6,null,1", "1, 1.4,0.25,0.7,900,1", ",,,,,", "2,0.5,0.1,0.4,800,1")
  a <- run_pva("stochastic_pva.R", untidy, "NA", "100", "200"); b <- run_pva("stochastic_pva.R", clean, "NA", "100", "200")
  expect_identical(a[-1], b[-1])                                   # the seed is fixed
  expect_gt(max(a$extinction_curve$p_extinction), 0)
  expect_equal(as.numeric(value(a$stochastic_pva_results, "n_init")), 700)
  expect_match(a$log, "from year 3, but the table ends in year 4")
})

test_that("the fecundity messages give the full list", {                       # both runs stop: survival above 1
  leslie <- data.frame(year = 1:3, a_1_1 = c(0.1, 0.15, 0.12), a_1_2 = c(0.35, 0.4, 0.38), a_2_1 = c(0.5, 0.6, 1.5), a_2_2 = c(0.55, 0.5, 0.52))
  expect_match(run_pva("matrix_pva.R", leslie), "use --fecundity a_1_1,a_1_2", fixed = TRUE)
  expect_match(run_pva("matrix_pva.R", leslie, "--fecundity", "a_1_1"), "a_1_2 not in --fecundity", fixed = TRUE)
})

test_that("both scripts read the table with the same code", {
  shared <- lapply(c("matrix_pva.R", "stochastic_pva.R"), function(f) {
    x <- readLines(file.path(pva_scripts, f)); x[grep("^# ── Shared", x):grep("^  numbers\\(vr, name\\)\\[i\\]", x)] })
  expect_identical(shared[[1]], shared[[2]])
})

test_that("whole years keep the correlation between rates", {
  c <- c(0.5, 0.8, 1.2, 1.3)                                       # the matrix is c times a fixed one
  out <- run_pva("stochastic_pva.R", data.frame(a_1_2 = 0.9 * c, a_2_1 = 0.3 * c, a_2_2 = 0.45 * c, N = 900), "NA", "--method", "years")
  res <- setNames(out$stochastic_pva_results$value, out$stochastic_pva_results$metric)
  expect_equal(as.numeric(res[["lambda_s"]]), exp(mean(log(c))) * (0.45 + sqrt(0.45^2 + 4 * 0.27)) / 2, tolerance = 0.005)
})

test_that("bad input stops with advice", {
  high <- stages; high$a_2_2[2] <- 1.2
  old <- data.frame(a_1_2 = 0.3, a_2_1 = 0.3, a_2_2 = 0.5, a_3_2 = 0.1, a_3_3 = 0.95)      # stage 3 does not reproduce
  cases <- list(
    list("above 1", "matrix_pva.R", high),
    list("No initial population size", "stochastic_pva.R", stages),
    list("already happened", "stochastic_pva.R", stages, "40"),
    list("at least 2", "stochastic_pva.R", stages[1, ], "500"),
    list("Unknown option", "stochastic_pva.R", stages, "500", "--typo", "1"),
    list("dominates lambda", "stochastic_pva.R", old, "500"),
    list("look like rates", "matrix_pva.R", sub("a_2_2", "A_2_2", clean)),
    list("'Mean'", "matrix_pva.R", c(clean, "Mean,1.2,0.25,0.6,800")),
    list("different year", "matrix_pva.R", c(clean, clean[4])),
    list("Column N is not numeric", "matrix_pva.R", sub("700", '"1,700"', clean)),
    list("Save the file as CSV UTF-8", "matrix_pva.R", c("year,a_1_2,a_2_1,a_2_2,N\xe3o", clean[-1])))
  logs <- parallel::mclapply(cases, function(x) do.call(run_pva, x[-1]), mc.cores = if (.Platform$OS.type == "windows") 1 else 2)
  for (i in seq_along(cases)) expect_match(logs[[i]], cases[[i]][[1]], fixed = TRUE)
})
