# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs glm_pipeline.R on data with a known answer.
# tests/python/test_biostatistics_workbench.py compares it with glm_pipeline.py.
library(testthat)

glm_root <- normalizePath(if (dir.exists("tests/data")) getwd() else file.path(getwd(), "..", ".."))
glm_script <- file.path(glm_root, "skills/biostatistics-workbench/scripts/glm_pipeline.R")

# Returns the log, and the tables when the script succeeded
run_glm <- function(data, response, ..., encoding = "UTF-8") {
  dir <- tempfile("glm_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old))
  if (is.data.frame(data)) write.csv(data, "d.csv", row.names = FALSE, fileEncoding = encoding) else file.copy(data, "d.csv")
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(glm_script, "d.csv", response, "out", ...)), stdout = TRUE, stderr = TRUE))
  out <- list(log = paste(log, collapse = "\n"), ok = is.null(attr(log, "status")))
  for (f in c("model_selection", "effect_sizes", "vif", "diagnostics"))
    if (file.exists(p <- file.path("out", paste0(f, ".csv")))) out[[f]] <- read.csv(p, encoding = "UTF-8")
  out$files <- list.files("out")
  out
}
row_of <- function(out, label, term) out$effect_sizes[out$effect_sizes$label == label & out$effect_sizes$term == term, ]

test_that("the count model of the example data equals MASS::glm.nb", {
  file <- file.path(glm_root, "tests/data/richness_data.csv")
  out <- run_glm(file, "richness")
  expect_true(out$ok, info = out$log)
  expect_setequal(out$model_selection$label, c("null", "model1", "model2", "model3"))
  expect_true(all(c("best_model_summary.txt", sprintf("diagnostics_%s.png", out$model_selection$label[1])) %in% out$files))
  d <- read.csv(file); d$group <- factor(d$group)
  m <- suppressWarnings(MASS::glm.nb(richness ~ group + elevation, d))
  row <- out$model_selection[out$model_selection$label == "model2", ]
  expect_equal(row$AIC, AIC(m), tolerance = 1e-4)
  expect_equal(row$AICc, AIC(m) + 2 * 5 * 6 / (nrow(d) - 6), tolerance = 1e-4)
  e <- out$effect_sizes[out$effect_sizes$label == "model2", ]
  expect_equal(e$term, c("Intercept", "group[pasture]", "group[savanna]", "elevation"))
  expect_equal(e$estimate, unname(coef(m)), tolerance = 1e-3)
  expect_equal(e$effect_size[-1], unname(exp(coef(m)))[-1], tolerance = 1e-3)
})

test_that("logistic and Gaussian models equal glm() and lm(), on the same complete rows", {
  set.seed(4); n <- 90
  d <- data.frame(x = rnorm(n), z = rnorm(n), g = sample(c("a", "b", "c"), n, TRUE))
  d$y <- rbinom(n, 1, plogis(0.8 * d$x)); d$v <- 1 + 0.5 * d$x + rnorm(n)
  d$z[c(3, 8)] <- NA; cc <- d[complete.cases(d), ]
  out <- run_glm(d, "y", "--predictors", "x,g,z")
  expect_true(out$ok, info = out$log); expect_match(out$log, "2 of 90 rows have missing values")
  m <- glm(y ~ x + g + z, binomial, cc)
  e <- out$effect_sizes[out$effect_sizes$label == "model3", ]
  expect_equal(e$estimate, unname(coef(m)), tolerance = 1e-5)
  expect_equal(unname(as.matrix(e[c("ci_low", "ci_high")])), unname(confint.default(m)), tolerance = 1e-4)
  expect_equal(out$model_selection$AIC[out$model_selection$label == "null"], AIC(glm(y ~ 1, binomial, cc)), tolerance = 1e-6)

  out <- run_glm(d, "v", "--predictors", "x,z")
  m <- lm(v ~ x + z, cc); e <- out$effect_sizes[out$effect_sizes$label == "model2", ]
  expect_equal(unname(as.matrix(e[c("ci_low", "ci_high")])), unname(confint(m)), tolerance = 1e-5)
  expect_equal(out$model_selection$AIC[out$model_selection$label == "model2"], AIC(m), tolerance = 1e-6)
  expect_equal(out$vif$VIF[1], 1 / (1 - cor(cc$x, cc$z)^2), tolerance = 1e-5)
  expect_equal(out$diagnostics$value[out$diagnostics$metric == "max_cooks_distance"],
               max(cooks.distance(if (out$model_selection$label[1] == "model2") m else if (out$model_selection$label[1] == "model1") lm(v ~ x, cc) else lm(v ~ 1, cc))), tolerance = 1e-5)
})

test_that("bad input stops with a reason", {
  set.seed(1); d <- data.frame(y = rpois(40, 3), x = rnorm(40), k = 1, g = rep(1:8, 5))
  for (case in list(list(d, "x,k", "same value"), list(transform(d, x2 = 2 * x + 1), "x,x2", "exact combination"),
                    list(transform(d, x = replace(as.character(x), 3, "n/d")), "x", "mixes numbers and text"),
                    list(transform(d, y = 1 + (x > 0)), "k,x", "same value"), list(d, "nope", "not in the data"))) {
    out <- run_glm(case[[1]], "y", "--predictors", case[[2]])
    expect_false(out$ok); expect_match(out$log, case[[3]]); expect_null(out$model_selection)
  }
})

test_that("rows with more values than the header stop, and shorter rows have missing values", {
  # A comma at the end of each row moved the names one column; a decimal comma in one row made two rows of it
  i <- 1:30; rows <- sprintf("%d,%d,%d", i %% 5, i, i %% 3); file <- tempfile(fileext = ".csv")
  for (long in list(paste0(rows, ","), c(rows, "2,1,84,1"))) {
    writeLines(c("y,x,z", long), file)
    out <- run_glm(file, "y", "--predictors", "x")
    expect_false(out$ok); expect_match(out$log, "more values than the header"); expect_null(out$model_selection)
  }
  writeLines(c("y,x,z", rows, "3,4", ""), file)
  out <- run_glm(file, "y", "--predictors", "x,z")
  expect_true(out$ok, info = out$log); expect_match(out$log, "1 of 31 rows have missing values")
})

test_that("year + year^2 is not reported as separation, and a group without presences is", {
  set.seed(4); d <- data.frame(year = rep(2000:2020, 6), g = rep(c("a", "b", "c"), 42)); d$year2 <- d$year^2; d$c <- d$year - 2010
  d$y <- rbinom(126, 1, plogis(1.5 - 0.03 * d$c^2)); d$n <- rnbinom(126, size = 2, mu = exp(1.5 - 0.03 * d$c^2))
  e <- row_of(run_glm(d, "y", "--predictors", "year,year2"), "model2", "year2")
  expect_equal(c(e$estimate, e$std_error), unname(coef(summary(glm(y ~ c + I(c^2), binomial, d)))[3, 1:2]), tolerance = 1e-3)
  e <- row_of(run_glm(d, "n", "--predictors", "year,year2"), "model2", "year2")
  expect_equal(e$estimate, unname(coef(MASS::glm.nb(n ~ c + I(c^2), d))[3]), tolerance = 1e-3)
  d$y[d$g == "b"] <- 0
  out <- run_glm(d, "y", "--predictors", "g")
  expect_equal(is.na(out$effect_sizes$estimate[out$effect_sizes$label == "model1"]), c(FALSE, TRUE, FALSE))
  expect_equal(row_of(out, "model1", "g[b]")$note, "separation: -infinity")
})

test_that("strongly overdispersed counts are fitted", {
  set.seed(83); d <- data.frame(x = rnorm(40), z = rnorm(40), g = sample(c("a", "b", "c"), 40, TRUE))
  e <- new.env(); sys.source(glm_script, e); X <- model.matrix(~ x + z + g, d)
  for (i in 1:12) {
    y <- rnbinom(40, size = 1 / 8, mu = exp(1.5 + 0.5 * d$x + (d$g == "b")))
    f <- e$fit_model(y, X, "NegativeBinomial")
    m <- optim(c(f$b, log(f$alpha)), function(p) -sum(dnbinom(y, size = exp(-p[6]), mu = exp(drop(X %*% p[1:5])), log = TRUE)), method = "BFGS")
    expect_equal(f$logLik, -m$value, tolerance = 1e-5)
  }
})

test_that("accents, spaces and an empty TRUE/FALSE cell are read, and another encoding is refused", {
  set.seed(2); d <- data.frame(y = rnorm(40), h = rep(c("v\u00e1rzea", "igap\u00f3", "v\u00e1rzea "), length.out = 40), burnt = rep(c(TRUE, FALSE, NA, TRUE), 10))
  names(d)[2] <- "h\u00e1bitat"
  out <- run_glm(d, "y", "--predictors", "h\u00e1bitat,burnt")
  expect_true(out$ok, info = out$log); expect_match(out$log, "10 of 40 rows have missing values")
  expect_equal(out$effect_sizes$term[out$effect_sizes$label == "model2"], c("Intercept", "h\u00e1bitat[v\u00e1rzea]", "burnt[True]"))
  out <- run_glm(d, "y", "--predictors", "burnt", encoding = "latin1")
  expect_false(out$ok); expect_match(out$log, "Save the file as CSV UTF-8")
})

test_that("two replicates per treatment are accepted", {
  set.seed(1); out <- run_glm(data.frame(y = rnorm(12), h = rep(LETTERS[1:6], 2)), "y", "--predictors", "h")
  expect_true(out$ok, info = out$log)
})

test_that("a right mixed count model gives no dispersion warning, and spaces do not split the groups", {
  skip_if_not_installed("glmmTMB")
  set.seed(8); site <- rep(1:80, each = 2); x <- rnorm(160)
  d <- data.frame(site = paste0("s", site, c("", " ")), x, y = rnbinom(160, size = 4, mu = exp(1 + 0.5 * x + rnorm(80)[site])))
  out <- run_glm(d, "y", "--predictors", "x", "--random", "site")
  expect_true(out$ok, info = out$log); expect_match(out$log, "80 groups"); expect_no_match(out$log, "dispersion is")
  expect_false("pearson_dispersion" %in% out$diagnostics$metric)
})

test_that("a random intercept recovers the group variance and honest intervals", {
  skip_if_not_installed("glmmTMB")
  set.seed(21); site <- rep(1:40, each = 10); w <- rnorm(40)[site]; x <- rnorm(400)
  eta <- 1 + 0.5 * x + rnorm(40, 0, 0.7)[site]                       # w has no effect; it varies only between sites
  d <- data.frame(site = paste0("s", site), x, w, count = rnbinom(400, size = 4, mu = exp(eta)), value = eta + rnorm(400))
  for (y in c("count", "value")) {
    mixed <- run_glm(d, y, "--predictors", "x,w", "--random", "site"); plain <- run_glm(d, y, "--predictors", "x,w")
    expect_true(mixed$ok, info = mixed$log)
    top <- mixed$model_selection[1, ]
    expect_equal(top$random_sd, 0.7, tolerance = 0.25)
    expect_equal(row_of(mixed, "model2", "x")$estimate, 0.5, tolerance = 0.2)
    expect_gt(row_of(mixed, "model2", "w")$std_error, 1.5 * row_of(plain, "model2", "w")$std_error)
    form <- if (y == "count") count ~ x + w + (1 | site) else value ~ x + w + (1 | site)
    m <- suppressWarnings(glmmTMB::glmmTMB(form, d, family = if (y == "count") glmmTMB::nbinom2() else gaussian()))
    expect_equal(mixed$model_selection$AIC[mixed$model_selection$label == "model2"], AIC(m), tolerance = 1e-4)
    if (y == "value") for (v in list(c("x", 400 - 40 - 1), c("w", 40 - 2))) {     # the df of nlme::lme
      e <- row_of(mixed, "model2", v[1]); expect_equal((e$ci_high - e$estimate) / e$std_error, qt(0.975, as.numeric(v[2])), tolerance = 1e-5)
    }
  }
})

test_that("without differences between groups, the random intercept changes nothing", {
  skip_if_not_installed("glmmTMB")
  set.seed(5); d <- data.frame(site = rep(letters[1:4], 4), x = rnorm(16)); e <- rnorm(16)
  d$value <- d$x + e - ave(e, d$site)
  mixed <- run_glm(d, "value", "--predictors", "x", "--random", "site"); plain <- run_glm(d, "value", "--predictors", "x")
  expect_true(mixed$ok, info = mixed$log); expect_match(mixed$log, "estimated as zero")
  for (v in c("estimate", "p_value", "ci_low", "ci_high"))
    expect_equal(row_of(mixed, "model1", "x")[[v]], row_of(plain, "model1", "x")[[v]], tolerance = 1e-4)
  expect_equal(mixed$model_selection$AIC, plain$model_selection$AIC + 2, tolerance = 1e-5)
})

test_that("counts with a category of only zeros are fitted, with and without a random intercept", {
  d <- data.frame(trat = rep(c("controle", "cerca", "herbicida"), each = 6),
                  y = c(5, 8, 3, 12, 7, 2, 9, 15, 6, 11, 4, 20, rep(0, 6)))
  out <- run_glm(d, "y", "--predictors", "trat")
  expect_true(out$ok, info = out$log)
  expect_equal(out$model_selection$logLik[out$model_selection$label == "model1"], -33.722, tolerance = 1e-4)   # MASS::glm.nb
  e <- out$effect_sizes[out$effect_sizes$label == "model1", ]
  expect_equal(e$estimate[e$term == "trat[controle]"], -0.5635, tolerance = 1e-3); expect_true(any(grepl("-infinity", e$note)))
  skip_if_not_installed("glmmTMB")
  set.seed(2); d <- expand.grid(trat = c("a", "b", "zero"), site = paste0("s", 1:12), visit = 1:2)
  d$y <- rnbinom(nrow(d), size = 2, mu = 30) * (d$trat != "zero")
  expect_true((out <- run_glm(d, "y", "--predictors", "trat", "--random", "site"))$ok, info = out$log)
})
