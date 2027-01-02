# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real scripts of ecological-impact-assessment on data with a known answer.
library(testthat)

impact_root <- normalizePath(if (dir.exists("tests/data")) getwd() else file.path(getwd(), "..", ".."))
run_impact <- function(script, ...) {
  suppressWarnings(system2(file.path(R.home("bin"), "Rscript"),
    shQuote(c(file.path(impact_root, "skills/ecological-impact-assessment/scripts", script), ...)), stdout = TRUE, stderr = TRUE))
}
run_baci <- function(dat, response = "abundance") {
  dir <- tempfile("baci_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old))
  write.csv(dat, "d.csv", row.names = FALSE)
  log <- run_impact("baci_analysis.R", "d.csv", response, "out")
  read <- function(f) if (file.exists(file.path("out", f))) read.csv(file.path("out", f))
  list(log = paste(log, collapse = "\n"), failed = !is.null(attr(log, "status")), res = read("baci_results.csv"),
       trends = read("parallel_trends.csv"))
}
baci_data <- function() read.csv(file.path(impact_root, "tests/data/baci_data.csv"), stringsAsFactors = FALSE)

test_that("the BACI test uses the sites as replicates", {
  skip_if_not_installed("glmmTMB")
  set.seed(3)
  dat <- expand.grid(survey = 1:4, period = c("before", "after"), site = 1:16, stringsAsFactors = FALSE)
  dat$treatment <- ifelse(dat$site > 8, "impact", "control")
  change <- rnorm(16, 0, 2)
  dat$y <- 50 + rnorm(16, 0, 5)[dat$site] + ifelse(dat$period == "after", change[dat$site], 0) + rnorm(nrow(dat))
  out <- run_baci(dat, "y")
  expect_false(out$failed, info = out$log)
  m <- tapply(dat$y, list(dat$site, dat$period), mean); d <- m[, "after"] - m[, "before"]
  by_hand <- t.test(d[9:16], d[1:8], var.equal = TRUE)
  expect_equal(out$res$estimate, mean(d[9:16]) - mean(d[1:8]), tolerance = 1e-4)
  expect_equal(out$res$df, 14)
  expect_equal(out$res$statistic, unname(by_hand$statistic), tolerance = 0.01)
  # With the site alone as random effect, the surveys would count as replicates
  naive <- coef(summary(glmmTMB::glmmTMB(y ~ factor(period, c("before", "after")) * treatment + (1 | site), dat)))$cond[4, 3]
  expect_gt(abs(naive), 1.3 * abs(out$res$statistic))
  expect_null(out$trends)
})

test_that("with one survey per site and period the result is the t-test on the changes", {
  skip_if_not_installed("glmmTMB")
  set.seed(11)
  level <- rnorm(10, 50, 5); impact <- rep(0:1, each = 5)
  dat <- data.frame(site = rep(paste0("s", 1:10), 2), treatment = rep(ifelse(impact == 1, "impact", "control"), 2),
                    period = rep(c("before", "after"), each = 10), y = c(level + rnorm(10), level - 2 * impact + rnorm(10)))
  out <- run_baci(dat, "y")
  expect_false(out$failed, info = out$log)
  d <- dat$y[11:20] - dat$y[1:10]
  by_hand <- t.test(d[impact == 1], d[impact == 0], var.equal = TRUE)
  expect_equal(out$res$std_error, by_hand$stderr, tolerance = 1e-3)
  expect_equal(out$res$p_value, by_hand$p.value, tolerance = 1e-3)
  expect_equal(c(out$res$ci_low, out$res$ci_high), as.numeric(by_hand$conf.int), tolerance = 1e-3)
})

test_that("a group without individuals gives NA and a warning, not a p-value", {
  skip_if_not_installed("glmmTMB")
  lost <- baci_data(); lost$abundance[lost$treatment == "impact" & lost$period == "after"] <- 0
  out <- run_baci(lost)
  expect_false(out$failed, info = out$log)
  expect_true(all(is.na(out$res[c("estimate", "std_error", "ci_low", "ci_high", "p_value", "ratio", "ratio_low", "ratio_high")])))
  expect_match(out$res$note, "impact/after")
  expect_match(out$log, "WARN.*No individuals in impact/after.*complete absence")
  expect_gt(out$trends$p_value, 0.05)                 # the trends before the impact can still be tested
  # One individual is enough for a finite effect
  lost$abundance[which(lost$treatment == "impact" & lost$period == "after")[1]] <- 1
  expect_lt(run_baci(lost)$res$p_value, 0.05)
})

test_that("the trend of a group is not tested without individuals in two years", {
  skip_if_not_installed("glmmTMB")
  before <- baci_data(); before <- before$treatment == "impact" & before$period == "before"
  dat <- baci_data(); dat$abundance[before] <- 0
  never <- run_baci(dat)
  expect_false(never$failed, info = never$log)
  expect_true(is.na(never$trends$p_value) && is.na(never$trends$estimate))
  expect_match(never$log, "WARN.*Parallel trends not tested.*impact/before")
  dat <- baci_data(); dat$abundance[before & dat$year > min(dat$year)] <- 0
  first <- run_baci(dat)
  expect_false(first$failed, info = first$log)
  expect_true(is.finite(first$res$p_value) && is.na(first$trends$p_value) && is.na(first$trends$estimate))
})

test_that("an empty site stops with its row, and spaces do not make a new site", {
  skip_if_not_installed("glmmTMB")
  dat <- baci_data(); low <- run_baci(dat)
  padded <- dat; padded$site[2] <- paste0(padded$site[2], " ")
  expect_equal(run_baci(padded)$res, low$res)
  numbers <- dat; numbers$site <- as.integer(factor(dat$site)); numbers$site[3] <- NA
  dat$site[c(3, 7)] <- c("", "  ")
  for (case in list(list(dat, "data rows 3, 7"), list(numbers, "data rows 3"))) {
    bad <- run_baci(case[[1]])
    expect_true(bad$failed); expect_match(bad$log, case[[2]]); expect_null(bad$res)
  }
})

test_that("the pressure index template gives a class to every cell", {
  skip_if_not_installed("terra")
  guide <- readLines(file.path(impact_root, "skills/ecological-impact-assessment/resources/pressure-index-template.md"), encoding = "UTF-8")
  fence <- grep("^```", guide); start <- grep("^```r$", guide)[1]
  code <- guide[(start + 1):(fence[fence > start][1] - 1)]
  dir <- tempfile("pressure_"); dir.create(file.path(dir, "outputs"), recursive = TRUE); old <- setwd(dir); on.exit(setwd(old))
  # Cells beyond the percentiles, the limits of the scale, and one cell inside each class
  r <- terra::rast(nrows = 2, ncols = 4, vals = c(-0.01, 0, 0.1, 0.3, 0.6, 0.8, 1, 1.02))
  for (f in regmatches(code, regexpr("[a-z_]+_norm[.]tif", code))) terra::writeRaster(r, f)
  eval(parse(text = code), new.env(parent = globalenv()))
  index <- terra::values(terra::rast("outputs/pressure_index.tif"))[, 1]
  expect_equal(range(index), c(0, 1))
  expect_equal(unname(terra::values(terra::rast("outputs/pressure_class.tif"))[, 1]), c(1, 1, 1, 2, 3, 4, 4, 4))
})

test_that("counts give the designed decline, whatever the case of the levels", {
  skip_if_not_installed("glmmTMB")
  dat <- baci_data(); low <- run_baci(dat)
  expect_false(low$failed, info = low$log)
  m <- tapply(dat$abundance, list(dat$treatment, dat$period), mean)
  expect_equal(low$res$ratio, m["impact", "after"] * m["control", "before"] / (m["impact", "before"] * m["control", "after"]), tolerance = 0.05)
  expect_lt(low$res$ratio_high, 1)
  expect_gt(low$trends$p_value, 0.05)
  dat$period <- paste0(" ", toupper(dat$period)); dat$treatment <- toupper(dat$treatment)
  expect_equal(run_baci(dat)$res$estimate, low$res$estimate)
})

test_that("unknown levels stop, and one impact site gives no p-value", {
  skip_if_not_installed("glmmTMB")
  dat <- baci_data()
  one <- run_baci(dat[dat$treatment == "control" | dat$site == dat$site[dat$treatment == "impact"][1], ])
  expect_false(one$failed, info = one$log)
  expect_true(is.na(one$res$p_value) && is.na(one$res$ci_low) && is.finite(one$res$estimate))
  dat$period[1] <- "antes"; bad <- run_baci(dat)
  expect_true(bad$failed); expect_match(bad$log, "antes"); expect_null(bad$res)
})

test_that("power equals the values checked by simulation in the Python tests", {
  skip_if_not_installed("pwr")
  dir <- tempfile("pow_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old))
  power <- function(...) {
    log <- run_impact("power_analysis_baci.R", "out", ...)
    expect_null(attr(log, "status"), info = paste(tail(log, 10), collapse = "\n"))
    tab <- read.csv("out/power_summary.csv"); setNames(as.numeric(tab$value), tab$parameter)
  }
  p <- power("0.5", "10", "4", "0.05", "1")
  expect_equal(p[["power_current"]], 0.185, tolerance = 0.005)
  expect_equal(p[["min_sites_power80"]], 64)
  p <- power("1.2", "8", "5", "0.05", "1", "0.5")
  expect_equal(p[["power_current"]], stats::power.t.test(8, 1.2, sqrt(0.5 + 1 / 2 + 1 / 3), strict = TRUE)$power, tolerance = 0.001)
})
