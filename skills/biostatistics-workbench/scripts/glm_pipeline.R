# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript glm_pipeline.R <data_csv> <response_var> <output_dir> [--predictors a,b,c] [--candidates nested|all] [--family auto|gaussian] [--random group]
# Fit candidate GLMs to the same rows, rank them by AICc, report effects with 95% CI, and check residuals.
# Same rules, files and numbers as glm_pipeline.py. Parameters counted in AIC: coefficients, plus 1 for the
# NB or Gaussian dispersion, plus 1 for the random-intercept variance.
# --family gaussian is for measurements in whole numbers (such as mass in grams), which look like counts.
# --random adds a random intercept for one grouping column (glmmTMB, maximum likelihood).
#   It gives no deviance, Pearson dispersion or Cook's distance. Gaussian CI: Student t with the df of nlme.
# Writes model_selection.csv, effect_sizes.csv, vif.csv, diagnostics.csv, best_model_summary.txt, diagnostics_{model}.png
# Requires: MASS; glmmTMB only with --random

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "biostatistics-workbench"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)

DEFAULT_PREDICTORS <- c("group", "elevation", "forest_cover")
MISSING <- c("", "NA", "N/A", "NaN", "nan", "NULL", "null")   # "None" is kept: it can be a real category
ALPHA_RANGE <- c(1e-6, 1e3)
fail <- function(...) stop(sprintf(...), call. = FALSE)
comma <- function(x) paste(x, collapse = ", ")

# Every cell is read as text and trimmed; each column is then numeric, True/False, or text. Same rules in Python
read_table <- function(path) {
  lines <- readLines(path, encoding = "UTF-8", warn = FALSE)
  if (!all(validUTF8(lines))) fail("%s has characters that are not UTF-8. Save the file as CSV UTF-8.", path)
  lines[1] <- sub("^\ufeff", "", lines[1])
  n <- na.omit(count.fields(textConnection(lines), sep = ",", quote = "\"", comment.char = ""))
  if (any(n > n[1])) fail("%s: the rows have more values than the header. Correct the commas.", path)   # the names would shift
  data <- read.csv(text = lines, check.names = FALSE, colClasses = "character", na.strings = character())
  trim <- function(x) trimws(x, whitespace = "[\\h\\v]")
  names(data) <- trim(names(data))
  data[] <- lapply(data, function(x) {
    x <- trim(x); x[x %in% MISSING] <- NA; known <- x[!is.na(x)]
    if (!anyNA(suppressWarnings(as.numeric(known)))) as.numeric(x)
    else if (all(known %in% c("TRUE", "True", "true", "FALSE", "False", "false"))) as.logical(x)
    else x
  })
  data
}

# Stop when a column mixes numbers and text: it would become a category with one level per value
check_text <- function(x, name) {
  known <- x[!is.na(x)]
  if (!is.character(x) || !length(known)) return(invisible())
  number <- function(v) !is.na(suppressWarnings(as.numeric(v)))
  if (mean(number(gsub(",", ".", known, fixed = TRUE))) > 0.5)
    fail("Column '%s' mixes numbers and text, such as %s. Correct those cells (decimals need a point) or leave them empty.",
         name, comma(head(unique(known[!number(known)]), 5)))
}

# Complete rows only. Returns y, the design columns of each predictor, and the group
prepare <- function(data, response, predictors, random = NULL) {
  columns <- c(response, predictors, random)
  unknown <- setdiff(columns, names(data))
  if (length(unknown) || anyDuplicated(columns))
    fail("Columns not in the data: %s; each name can be used once. Available columns: %s",
         if (length(unknown)) comma(unknown) else "none", comma(names(data)))
  for (v in c(response, predictors)) check_text(data[[v]], v)
  missing <- is.na(data[columns]); k <- colSums(missing); drop <- rowSums(missing) > 0
  if (any(drop)) log_warn("%d of %d rows have missing values and were dropped from all models. Missing per column: %s",
                          sum(drop), nrow(data), comma(paste(columns, k, sep = " = ")[k > 0]))
  data <- data[!drop, columns, drop = FALSE]
  if (!is.numeric(data[[response]]) && !is.logical(data[[response]]))
    fail("The response '%s' is text. Code it as numbers (0/1 for presence or absence).", response)
  y <- as.numeric(data[[response]])
  if (!all(is.finite(y)) || length(unique(y)) < 2)
    fail("The response '%s' has infinite values, or fewer than 2 different values.", response)

  blocks <- list()
  for (p in predictors) {
    x <- data[[p]]
    if (is.numeric(x)) {
      if (!all(is.finite(x))) fail("Predictor '%s' has infinite values. Correct them or leave them empty.", p)
      n_values <- length(unique(x)); blocks[[p]] <- matrix(as.numeric(x), dimnames = list(NULL, p))
      log_info("Predictor %s: numeric, linear effect (if it holds codes, turn them into text)", p)
    } else {
      x <- if (is.logical(x)) ifelse(x, "True", "False") else as.character(x)
      levels <- sort(unique(x), method = "radix"); n_values <- length(levels)   # same order in every locale
      if (n_values > max(2, length(x) / 3) && mean(table(x) == 1) > 0.5)   # most levels occur once
        fail("Predictor '%s' is text with %d levels in %d rows. Is it an identifier, or a number that was read as text?",
             p, n_values, length(x))
      if (n_values > 1)
        blocks[[p]] <- matrix(as.numeric(outer(x, levels[-1], "==")), length(x), dimnames = list(NULL, sprintf("%s[%s]", p, levels[-1])))
      log_info("Predictor %s: categorical, %d levels, reference = %s", p, n_values, levels[1])
    }
    if (n_values < 2) fail("Predictor '%s' has the same value in all %d complete rows. Remove it from --predictors.", p, length(x))
  }
  full <- do.call(cbind, blocks)
  sv <- svd(scale(full), nu = 0, nv = 0)$d
  if (length(y) <= ncol(full) || min(sv) < 1e-7 * max(sv))
    fail("Some predictors are an exact combination of the others, so their effects cannot be separated (or there are more columns than rows). Remove one of them.")

  group <- NULL
  if (!is.null(random)) {
    group <- factor(data[[random]])
    if (nlevels(group) < 2 || nlevels(group) == length(y))
      fail("--random %s has %d groups in %d rows. It needs at least 2 groups, with repeated rows.", random, nlevels(group), length(y))
    log_info("Random intercept: %s, %d groups", random, nlevels(group))
    if (nlevels(group) < 10) log_warn("Only %d groups: the group variance is uncertain and the intervals can be too narrow.", nlevels(group))
  }
  list(y = y, blocks = blocks, group = group)
}

choose_family <- function(y, choice = "auto") {
  if (choice == "gaussian") return(c("Gaussian", "given with --family"))
  values <- sort(unique(y))
  if (all(values %in% 0:1)) return(c("Binomial", "response is binary (0/1)"))
  if (length(values) == 2) fail("The response has only the two values %s. Recode it to 0 and 1.", comma(values))
  if (any(y < 0 | y %% 1 != 0)) {
    if (all(y >= 0 & y <= 1))
      log_warn("The response looks like a proportion. A Gaussian model can predict values outside 0-1 and assumes equal variance. Use a binomial model of the counts, or beta regression.")
    return(c("Gaussian", "response is not a count (negative or decimal values)"))
  }
  c("NegativeBinomial", "count response (whole numbers; use --family gaussian if it is a measurement)")
}

build_candidates <- function(predictors, kind = "nested") {
  n <- length(predictors)
  if (kind == "nested") {
    sets <- lapply(seq_len(n), function(i) predictors[seq_len(i)])
    if (n > 1) log_warn("Nested candidates follow the order of --predictors: %s is never tried without %s. Use --candidates all if the order has no meaning.",
                        predictors[n], predictors[1])
  } else if (n > 8) fail("--candidates all allows at most 8 predictors. Choose them by hypothesis.")
  else sets <- unlist(lapply(seq_len(n), function(i) combn(n, i, function(j) predictors[j], simplify = FALSE)), recursive = FALSE)
  c(list(null = character()), setNames(sets, paste0("model", seq_along(sets))))
}

# NB coefficients, linear predictor and log-likelihood for a fixed alpha. The likelihood has one maximum, and Newton steps
# that are halved until it increases always reach it. The usual GLM iterations can oscillate when alpha is large.
fit_nb <- function(y, X, alpha) {
  Q <- qr.Q(qr(X, tol = 0))                                              # well scaled columns, also for year + year^2
  loglik <- function(g) sum(dnbinom(y, size = 1 / alpha, mu = exp(drop(Q %*% g)), log = TRUE))
  g <- crossprod(Q, rep(log(mean(y)), length(y))); ll <- loglik(g)
  repeat {
    mu <- exp(drop(Q %*% g)); weight <- mu * (1 + alpha * y) / (1 + alpha * mu)^2
    step <- solve(crossprod(Q, weight * Q), crossprod(Q, (y - mu) / (1 + alpha * mu)), tol = 0)
    step <- step * min(1, 5 / max(abs(Q %*% step)))                      # or a group of zeros gets a mean of exactly 0
    while (!isTRUE((new <- suppressWarnings(loglik(g + step))) >= ll) && max(abs(step)) > 1e-12) step <- step / 2
    gain <- if (isTRUE(new >= ll)) new - ll else 0
    if (gain > 0) { g <- g + step; ll <- new }
    if (gain <= 1e-9) return(list(eta = drop(Q %*% g), logLik = ll))
  }
}

# Coefficients without a finite estimate (separation). Rows fitted as exactly 0 (or 1, for 0/1 data) only say
# "as far as possible"; a coefficient is finite when the other rows determine it.
infinite_terms <- function(X, mu, family) {
  inside <- family == "Gaussian" | (mu > 1e-6 & (family != "Binomial" | mu < 1 - 1e-6))
  if (all(inside) || !any(inside)) return(rep(!any(inside), ncol(X)))
  q <- qr(X, tol = 0); s <- svd(qr.Q(q)[inside, , drop = FALSE], nu = 0, nv = ncol(X)); open <- seq_len(ncol(X)) > sum(s$d > 1e-8)
  free <- backsolve(qr.R(q), s$v[, open, drop = FALSE])                  # directions that those rows leave open
  rowSums(abs(free) * sqrt(colSums(X^2)) > 1e-6) > 0
}

# Maximum-likelihood fit: coefficients, standard errors, likelihood and fitted values
fit_model <- function(y, X, family) {
  n <- length(y)
  glm_fit <- function(fam, ...) suppressWarnings(glm(y ~ X - 1, family = fam, control = glm.control(epsilon = 1e-12, maxit = 100), ...))
  alpha <- NULL
  if (family == "NegativeBinomial") {
    alpha <- exp(optimize(function(a) fit_nb(y, X, exp(a))$logLik, log(ALPHA_RANGE), maximum = TRUE, tol = 1e-4)$maximum)
    nb <- fit_nb(y, X, alpha); loglik <- nb$logLik
    m <- glm_fit(MASS::negative.binomial(1 / alpha), etastart = nb$eta); m$converged <- TRUE      # fit_nb() found the maximum
  } else {
    m <- glm_fit(if (family == "Gaussian") gaussian() else binomial()); loglik <- as.numeric(logLik(m))
    if (family == "Gaussian" && deviance(m) < 1e-12 * sum((y - mean(y))^2))
      fail("The predictors give the response exactly. Is one of them computed from it?")
  }
  scale <- if (family == "Gaussian") deviance(m) / m$df.residual else 1
  V <- summary(m, dispersion = scale)$cov.scaled
  list(model = m, b = unname(coef(m)), se = unname(sqrt(diag(V))), converged = m$converged, alpha = alpha, logLik = loglik,
       deviance = deviance(m), df_resid = m$df.residual, df_t = m$df.residual, scale = scale, mu = unname(fitted(m)),
       infinite = infinite_terms(X, fitted(m), family))
}

# The same with a random intercept. Starts from fit_model(), which is also the answer when the group variance is zero
fit_mixed <- function(y, X, family, group) {
  f <- fit_model(y, X, family); f$df_resid <- length(y) - ncol(X) - (family != "Binomial") - 1; f$deviance <- NA
  d <- data.frame(y = y, group = group)
  tmb <- function(fam) suppressWarnings(glmmTMB::glmmTMB(y ~ X - 1 + (1 | group), data = d, family = fam))
  m <- tmb(switch(family, Binomial = binomial(), Gaussian = gaussian(), glmmTMB::nbinom2()))
  alpha <- if (family == "NegativeBinomial") 1 / sigma(m)
  ok <- function(m) isTRUE(m$sdr$pdHess) && m$fit$convergence == 0
  if (!ok(m) && family == "NegativeBinomial" && alpha < 1e-3) { m <- tmb(poisson()); alpha <- ALPHA_RANGE[1] }   # the limit without overdispersion
  ll <- -m$fit$objective; gain <- ll - f$logLik
  f$converged <- is.finite(gain) && gain > -0.01 && (ok(m) || gain < 0.01)
  if (!f$converged) return(f)
  if (!ok(m) || gain < 1e-6) {
    log_warn("  The variance between groups is estimated as zero: same coefficients as without --random")
    f$random_sd <- 0
    return(f)
  }
  # df for Student t, as in nlme: predictors that are constant within the groups have only the groups as replicates
  between <- apply(X, 2, function(x) all(tapply(x, group, function(v) all(v == v[1])))); G <- nlevels(group)
  df_t <- pmax(1, ifelse(between, G - sum(between), length(y) - G - sum(!between)))
  list(model = m, b = unname(glmmTMB::fixef(m)$cond), se = unname(sqrt(diag(vcov(m)$cond))), converged = TRUE, alpha = alpha, logLik = ll,
       deviance = NA, df_resid = f$df_resid, df_t = df_t, infinite = f$infinite, scale = if (family == "Gaussian") sigma(m)^2 else 1, mu = unname(fitted(m)),
       random_sd = sqrt(c(glmmTMB::VarCorr(m)$cond$group)))
}

fit_candidates <- function(y, blocks, candidates, family, response, group = NULL) {
  n <- length(y)
  lapply(setNames(nm = names(candidates)), function(label) {
    names <- candidates[[label]]
    X <- do.call(cbind, c(list(matrix(1, n, 1, dimnames = list(NULL, "Intercept"))), unname(blocks[names])))
    k <- ncol(X) + (family != "Binomial") + !is.null(group)
    if (n - k - 1 < 1) fail("%d complete rows are too few for %d parameters (%s). Use fewer predictors.", n, k, label)
    f <- if (is.null(group)) fit_model(y, X, family) else fit_mixed(y, X, family, group)
    if (!f$converged) fail("%s did not converge. Rescale the predictors or remove some.", label)
    aic <- -2 * f$logLik + 2 * k
    row <- data.frame(label, formula = paste(response, "~", if (length(names)) paste(names, collapse = " + ") else "1"), AIC = aic,
                      deviance = f$deviance, df_resid = f$df_resid)
    if (!is.null(f$alpha)) row$alpha <- f$alpha
    row <- cbind(row, n = n, n_params = k, logLik = f$logLik, AICc = aic + 2 * k * (k + 1) / (n - k - 1))
    if (!is.null(group)) row$random_sd <- f$random_sd
    log_info("  %s: AIC = %.2f, AICc = %.2f%s", label, aic, row$AICc, if (is.null(f$alpha)) "" else sprintf(", alpha = %.3g", f$alpha))
    if (!is.null(f$alpha) && f$alpha < 1e-5) log_info("  %s: no overdispersion, so this is the same as a Poisson model", label)
    c(f, list(label = label, row = row, X = X))
  })
}

# Ranked by AICc, which is close to AIC in large samples. weight is the Akaike weight from AICc
model_selection_table <- function(results) {
  tbl <- do.call(rbind, lapply(results, `[[`, "row"))
  tbl <- tbl[order(tbl$AICc), ]
  tbl$deltaAIC <- tbl$AIC - min(tbl$AIC); tbl$deltaAICc <- tbl$AICc - min(tbl$AICc)
  tbl$weight <- exp(-0.5 * tbl$deltaAICc); tbl$weight <- tbl$weight / sum(tbl$weight)
  tbl
}

# Coefficients of every model on the link scale, with Wald 95% CI, and their effect sizes
effect_table <- function(results, family, best, y) {
  do.call(rbind, lapply(unname(results), function(r) {
    X <- r$X; gaussian <- family == "Gaussian"; intercept <- colnames(X) == "Intercept"
    df <- if (gaussian) r$df_t else Inf; z <- r$b / r$se; q <- qt(0.975, df)      # Inf gives the normal distribution
    low <- r$b - q * r$se; high <- r$b + q * r$se
    # one SD for a numeric predictor; for a category the contrast with the reference stays as it is
    scale <- apply(X, 2, function(x) if (all(x %in% 0:1)) 1 else sd(x))
    size <- if (gaussian) function(v) v * scale / sd(y) else exp
    t <- data.frame(label = r$label, best = r$label == best, term = colnames(X), estimate = r$b, std_error = r$se, statistic = z,
                    p_value = 2 * pt(-abs(z), df), ci_low = low, ci_high = high,
                    estimate_per_sd = r$b * scale,
                    effect_type = switch(family, Gaussian = "standardised_coefficient", Binomial = "odds_ratio", "rate_ratio"),
                    effect_size = size(r$b), effect_low = size(low), effect_high = size(high), note = "", row.names = NULL)
    t[intercept, c("estimate_per_sd", "effect_type", "effect_size", "effect_low", "effect_high")] <- NA
    infinite <- r$infinite
    if (any(infinite)) {
      t$note[infinite] <- ifelse(r$b[infinite] > 0, "separation: +infinity", "separation: -infinity")
      t[infinite, setdiff(names(t), c("label", "best", "term", "effect_type", "note"))] <- NA
      log_warn("%s: no finite estimate for %s: a predictor separates zeros from the rest exactly. Its AICc is valid, its coefficients are not. Merge levels or use a penalised (Firth) model.",
               r$label, comma(t$term[infinite]))
    }
    t
  }))
}

# VIF of each predictor; for a category, the generalised VIF to the power 1/df, on the same scale
vif_table <- function(blocks) {
  full <- do.call(cbind, unname(blocks))
  do.call(rbind, lapply(names(blocks), function(p) {
    b <- blocks[[p]]; other <- full[, !colnames(full) %in% colnames(b), drop = FALSE]
    gvif <- if (ncol(other)) det(cor(b)) * det(cor(other)) / det(cor(full)) else 1
    data.frame(predictor = p, df = ncol(b), VIF = gvif^(1 / ncol(b)))
  }))
}

# Randomised quantile residuals: standard normal when the model is right, for every family
quantile_residuals <- function(y, mu, family, alpha, scale) {
  if (family == "Gaussian") return((y - mu) / sqrt(scale))
  cdf <- if (family == "Binomial") function(q) pbinom(q, 1, mu) else function(q) pnbinom(q, size = 1 / alpha, mu = mu)
  low <- cdf(y - 1); set.seed(1)
  qnorm(pmin(pmax(low + runif(length(y)) * (cdf(y) - low), 1e-12), 1 - 1e-12))
}

diagnostics <- function(r, family, y, output_dir) {
  mu <- r$mu; n <- length(y); resid <- quantile_residuals(y, mu, family, r$alpha, r$scale); out <- list(n = n)
  variance <- switch(family, Gaussian = 1, Binomial = mu * (1 - mu), mu + r$alpha * mu^2)
  if (family == "NegativeBinomial") {
    p0 <- (1 + r$alpha * mu)^(-1 / r$alpha)
    if (is.null(r$random_sd)) {       # the fitted group effects absorb residual variation: below 1 even in a right mixed model
      out$pearson_dispersion <- sum((y - mu)^2 / variance) / r$df_resid
      if (abs(out$pearson_dispersion - 1) > max(0.3, 3 * sqrt(2 / r$df_resid)))
        log_warn("Pearson dispersion is %.2f, not near 1: below 1 the intervals are too wide (underdispersion), above 1 they are too narrow.", out$pearson_dispersion)
    }
    out$observed_zeros <- sum(y == 0); out$expected_zeros <- sum(p0)
    if (out$observed_zeros - sum(p0) > 3 * sqrt(sum(p0 * (1 - p0))))
      log_warn("%d zeros observed, %.1f expected: consider a zero-inflated model.", out$observed_zeros, sum(p0))
  }
  if (inherits(r$model, "glm")) {
    h <- hatvalues(r$model); cook <- (y - mu)^2 / variance * h / (ncol(r$X) * r$scale * (1 - h)^2)
    out$max_cooks_distance <- max(cook, na.rm = TRUE)
    if (out$max_cooks_distance > 1)
      log_warn("Row %d of the complete rows drives the fit (Cook's distance %.1f). Check it.", which.max(cook), out$max_cooks_distance)
  }
  out$normality_p <- if (n <= 5000) shapiro.test(resid)$p.value else NA
  out$spread_vs_fitted_p <- if (diff(range(mu)) > 1e-8) cor.test(abs(resid), mu, method = "spearman", exact = FALSE)$p.value else NA
  problem <- c(normality_p = "do not follow the chosen distribution", spread_vs_fitted_p = "change in spread with the fitted value")
  for (p in names(problem)) if (isTRUE(out[[p]] < 0.01))
    log_warn("Residuals %s (p = %.2g). See diagnostics_%s.png.", problem[[p]], out[[p]], r$label)

  png(file.path(output_dir, sprintf("diagnostics_%s.png", r$label)), width = 1500, height = 600, res = 150)
  on.exit(dev.off())
  par(mfrow = c(1, 2), oma = c(0, 0, 1.5, 0))
  plot(mu, resid, xlab = "Fitted values", ylab = "Quantile residuals", main = "Residuals vs fitted"); abline(h = 0, col = "red", lty = 2)
  qqnorm(resid, main = "Normal QQ plot", xlab = "Normal quantiles", ylab = "Quantile residuals"); abline(0, 1, col = "red", lty = 2)   # where a right model falls
  mtext(paste("Diagnostics:", r$label), outer = TRUE)
  data.frame(metric = names(out), value = unlist(out))
}

main <- function() {
  if (!l10n_info()$`UTF-8`) suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8"))   # accents in names and levels
  args <- commandArgs(trailingOnly = TRUE)
  opt <- list(predictors = NULL, candidates = "nested", family = "auto", random = NULL); pos <- character()
  args <- unlist(lapply(args, function(a) if (grepl("^--[a-z]+=", a)) c(sub("=.*", "", a), sub("^[^=]*=", "", a)) else a))
  while (length(args)) {
    if (startsWith(args[1], "--")) {
      name <- substring(args[1], 3)
      if (!name %in% c("predictors", "candidates", "family", "random") || length(args) < 2) fail("Unknown option, or option without a value: %s", args[1])
      opt[[name]] <- args[2]; args <- args[-(1:2)]
    } else { pos <- c(pos, args[1]); args <- args[-1] }
  }
  if (length(pos) != 3 || !opt$candidates %in% c("nested", "all") || !opt$family %in% c("auto", "gaussian"))
    fail("Usage: Rscript glm_pipeline.R <data_csv> <response_var> <output_dir> [--predictors a,b,c] [--candidates nested|all] [--family auto|gaussian] [--random group]")
  response <- pos[2]; output_dir <- pos[3]
  for (p in c("MASS", if (!is.null(opt$random)) "glmmTMB"))
    if (!suppressPackageStartupMessages(requireNamespace(p, quietly = TRUE))) fail("Package '%s' is not installed. Run: install.packages(\"%s\")", p, p)

  log_step(1, "Validate inputs and load data")
  if (!file.exists(pos[1])) fail("Input file not found: %s", pos[1])
  data <- read_table(pos[1])
  log_info("Loaded %d rows. Response: %s", nrow(data), response)
  if (is.null(opt$predictors)) {
    predictors <- setdiff(intersect(DEFAULT_PREDICTORS, names(data)), response); why <- "default predictors found in the data"
  } else {
    predictors <- trimws(strsplit(opt$predictors, ",")[[1]]); predictors <- predictors[nzchar(predictors)]; why <- "given with --predictors"
  }
  if (!length(predictors)) fail("No predictors. Pass --predictors with names from: %s", comma(names(data)))
  log_decision("predictors", comma(predictors), why)
  d <- prepare(data, response, predictors, opt$random); y <- d$y

  log_step(2, "Define candidate models and family")
  fam <- choose_family(y, opt$family); family <- fam[1]
  log_decision("family", family, fam[2])
  candidates <- build_candidates(predictors, opt$candidates)
  log_decision("n_candidates", length(candidates), sprintf("null + %s models", opt$candidates))
  per_term <- min(sum(y), sum(1 - y)) / sum(vapply(d$blocks, ncol, 1L))
  if (family == "Binomial" && per_term < 10) log_warn("Only %.1f events per coefficient in the full model (10 or more advised).", per_term)
  vif <- vif_table(d$blocks)
  for (i in which(vif$VIF > 5)) log_warn("VIF of %s is %.1f: its effect cannot be told apart well from the other predictors. For x and x^2, subtract the mean of x first.", vif$predictor[i], vif$VIF[i])

  log_step(3, "Fit candidate models")
  results <- fit_candidates(y, d$blocks, candidates, family, response, d$group)

  log_step(4, "Build model selection table")
  tbl <- model_selection_table(results); best <- results[[tbl$label[1]]]
  log_info("Model selection table:\n%s", paste(capture.output(print(tbl[c("label", "AIC", "AICc", "deltaAICc", "weight")], row.names = FALSE)), collapse = "\n"))
  log_decision("best_model", best$label, "lowest AICc")
  close <- tbl$label[tbl$deltaAICc < 2][-1]
  if (length(close)) log_warn("Within 2 AICc units of the best model, so about equally supported: %s", comma(close))
  effects <- effect_table(results, family, best$label, y)

  log_step(5, "Summarise best model and save diagnostics")
  dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
  diag <- diagnostics(best, family, y, output_dir)
  tables <- list(model_selection = tbl, effect_sizes = effects, vif = vif, diagnostics = diag)
  for (name in names(tables)) write.csv(tables[[name]], file.path(output_dir, paste0(name, ".csv")), row.names = FALSE, na = "")
  text <- c(sprintf("Model: %s\nFamily: %s", best$row$formula, family),
            capture.output(print(if (inherits(best$model, "glm")) summary(best$model, dispersion = if (family == "Gaussian") NULL else 1) else summary(best$model))))
  # coefficient names without the matrix name; the AIC of glm() does not count the NB dispersion, and its null model has no intercept
  text <- sub("^X([^ ]+)", "\\1", text[!grepl("^AIC: |Null deviance", text)])
  log_info("Best model: %s\n%s", best$label, paste(text, collapse = "\n"))
  writeLines(text, file.path(output_dir, "best_model_summary.txt"))
  log_info("Outputs written to: %s", output_dir)
}

# Run only as a command, so that source() gives the functions
if (sys.nframe() == 0L) tryCatch(main(), error = function(e) { log_error("%s", conditionMessage(e)); quit(status = 1) })
