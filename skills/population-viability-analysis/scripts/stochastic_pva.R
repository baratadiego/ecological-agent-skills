# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript stochastic_pva.R <vital_rates_csv> <output_dir> [n_init] [t_max] [n_sim] [quasi_ext] [--gen_time G] [--seed 42] [--fecundity a_1_2,a_1_3] [--method draws] [--demographic]
#
# Stochastic population viability analysis (time step: one year), same method as pva_analysis.py.
#
#   vital_rates_csv  one row per year, columns a_i_j (rate from stage j to stage i), year, and optional N (or population_N);
#                    CSV UTF-8 with commas
#   n_init           start size (default: N of the latest year that has one)
#   quasi_ext        an event is the first year with N <= this value (default 50)
#   --gen_time       generation time in years (default: from the mean matrix)
#   --fecundity      full list of the elements that are reproduction; all others are survival/growth
#                    (default: row 1 without a_1_1, because a_1_1 is stasis in a stage model)
#   --method         draws = independent Beta (survival) and lognormal (fecundity) draws;
#                    years = resample whole observed years, which keeps the correlations
#   --demographic    add chance in the fate of each individual (binomial, Poisson)
#
# Outputs: stochastic_pva_results.csv, extinction_curve.csv, iucn_criterion_e.csv,
#          trajectory_plot.png, extinction_curve.png

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "population-viability-analysis"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

# Positional arguments come before the --options; write NA to keep a default
args <- commandArgs(trailingOnly = TRUE)
usage <- "Usage: Rscript stochastic_pva.R <vital_rates_csv> <output_dir> [n_init] [t_max] [n_sim] [quasi_ext] [--gen_time G] [--seed 42] [--fecundity a_1_2,a_1_3] [--method draws] [--demographic]"
opt <- list()
while (length(i <- grep("^--", args)) > 0) {
  i <- i[1]; key <- sub("^--", "", args[i])
  if (!key %in% c("gen_time", "seed", "fecundity", "method", "demographic")) stop("Unknown option --", key, "\n", usage)
  if (key == "demographic") { opt[[key]] <- TRUE; args <- args[-i]; next }
  if (i == length(args)) stop("--", key, " needs a value")
  opt[[key]] <- args[i + 1]; args <- args[-c(i, i + 1)]
}
if (length(args) < 2) { cat(usage, "\n"); quit(status = 1) }
num <- function(text, default, name, min, whole = FALSE) {
  if (is.null(text) || is.na(text) || text == "NA") return(default)
  x <- suppressWarnings(as.numeric(text))
  if (!is.finite(x) || x < min || (whole && x %% 1 != 0)) stop(name, " must be a ", if (whole) "whole ", "number >= ", min, ", not '", text, "'")
  x
}

# ── Shared with the other R script of this skill: keep both copies equal ──────
# Read a comma-separated CSV as trimmed text, with the missing-value codes as NA and without empty rows
read_table <- function(path) {
  if (!file.exists(path)) stop("Input not found: ", path, ". Give the path of the vital rates CSV.")
  lines <- suppressWarnings(readLines(path))
  if (!all(validUTF8(lines))) stop(path, " is not UTF-8. Save the file as CSV UTF-8.")
  Encoding(lines) <- "UTF-8"; lines[1] <- sub("^\ufeff", "", lines[1])
  if (grepl(";", lines[1])) stop(path, " uses ; between columns. Use commas between columns and a point for decimals.")
  raw <- tryCatch(read.csv(text = lines, header = FALSE, colClasses = "character", na.strings = character(), fill = FALSE, encoding = "UTF-8"),
                  error = function(e) stop(path, " needs a header and rows of data, all with the same number of columns (", conditionMessage(e), "). Correct the file."))
  raw[] <- lapply(raw, trimws, whitespace = "[\\h\\v]")
  col_names <- unlist(raw[1, ])
  twice <- col_names[duplicated(col_names) & col_names != ""]
  if (length(twice) > 0) stop("Column ", twice[1], " appears twice. Keep one.")
  vr <- raw[-1, , drop = FALSE]; names(vr) <- col_names
  vr[] <- lapply(vr, function(x) replace(x, x %in% c("", "NA", "N/A", "NaN", "nan", "NULL", "null"), NA))
  vr <- vr[rowSums(!is.na(vr)) > 0, , drop = FALSE]
  if (nrow(vr) == 0) stop(path, " needs a header and rows of data. Correct the file.")
  vr
}
# One column as numbers; text that is not a number stops the run
numbers <- function(vr, name) {
  x <- suppressWarnings(as.numeric(vr[[name]]))
  bad <- vr[[name]][!is.na(vr[[name]]) & !is.finite(x)]
  if (length(bad) > 0) stop("Column ", name, " is not numeric: '", bad[1], "'. ",
                            if (tolower(name) == "year") "For an interval such as 2001-2002, write the year of the second census. ",
                            "Use a decimal point, no thousands separator, and no summary rows.")
  x
}
# Table in order of year, rates X (years x elements), row and column index, fecundity flag, number of stages
load_rates <- function(path, fecundity) {
  vr <- read_table(path)
  cols <- grep("^a_[1-9][0-9]*_[1-9][0-9]*$", names(vr), value = TRUE)
  odd <- setdiff(grep("^a[^a-z0-9]*[0-9]+[^a-z0-9]*[0-9]+[^a-z0-9]*$", names(vr), value = TRUE, ignore.case = TRUE), cols)
  if (length(odd) > 0) stop("These columns look like rates but are not named a_i_j: ", paste(odd, collapse = ", "), ". Rename them, for example a_2_1.")
  if (length(cols) == 0) stop("No a_i_j column found. Name the rate from stage j to stage i as a_i_j, for example a_2_1.")
  log_decision("elements", paste(cols, collapse = ", "), "All other elements of the matrix are 0")
  year <- which(tolower(names(vr)) == "year")
  if (length(year) > 0) {
    y <- numbers(vr, names(vr)[year[1]])
    if (length(year) > 1 || anyNA(y) || anyDuplicated(y)) stop("Give one column year, with a different year in every row.")
    rownames(vr) <- paste("year", y); vr <- vr[order(y), , drop = FALSE]
  } else {
    log_warn("No column named year: each row counts as one year and the rows are taken in file order, the last one as the latest.")
    rownames(vr) <- paste("row", seq_len(nrow(vr)))
  }
  row <- as.integer(sub("^a_([0-9]+)_.*", "\\1", cols)); col <- as.integer(sub(".*_", "", cols))
  k <- max(row, col)
  if (!setequal(c(row, col), seq_len(k))) stop("Stages must be numbered 1 to ", k, " without gaps. Check the a_i_j column names.")
  X <- matrix(unlist(lapply(cols, numbers, vr = vr)), nrow(vr), dimnames = list(NULL, cols))
  gaps <- rowSums(is.na(X)) > 0
  if (any(gaps)) log_warn("%d of %d years have a missing rate and are left out of the rates.", sum(gaps), nrow(X))
  X <- X[!gaps, , drop = FALSE]
  if (nrow(X) == 0 || any(X < 0)) stop("Rates must be >= 0, with at least one complete year. Correct the a_i_j columns.")
  first_row <- row == 1 & (col > 1 | k == 1)
  if (!is.null(fecundity)) {
    given <- trimws(strsplit(fecundity, ",")[[1]])
    if (!all(given %in% cols)) stop("--fecundity names columns that do not exist: ", paste(setdiff(given, cols), collapse = ", "))
    fec <- cols %in% given
    left_out <- cols[first_row & !fec & colSums(X) > 0]
    if (length(left_out) > 0) log_warn("%s not in --fecundity, so taken as survival back to stage 1. --fecundity replaces the default list: if they are reproduction, give the full list.", paste(left_out, collapse = ", "))
  } else {
    fec <- first_row
    if (k > 1 && any(X[, row == 1 & col == 1] > 0)) log_warn("a_1_1 is taken as stasis (survival). If it is reproduction, use --fecundity %s", paste(c("a_1_1", cols[fec]), collapse = ","))
  }
  log_decision("fecundity", paste(cols[fec], collapse = ", "), "All other elements are survival or growth")
  for (j in seq_len(k)) {
    total <- rowSums(X[, col == j & !fec, drop = FALSE])
    if (any(total > 1 + 1e-6)) stop(sprintf("Survival out of stage %d sums to %.3f in one year, above 1. Correct the rates, or list all the elements that are reproduction in --fecundity.", j, max(total)))
  }
  list(vr = vr, X = X, row = row, col = col, fec = fec, k = k)
}
to_matrix <- function(values, d) { A <- matrix(0, d$k, d$k); A[cbind(d$row, d$col)] <- values; A }
growth_rate <- function(A) max(Re(eigen(A, only.values = TRUE)$values))
# Growth rate, stable stage w, reproductive value v, sensitivity, elasticity, and
# generation time (mean age of parents at the stable stage) from the fecundity part F
eigen_analysis <- function(A, F) {
  dominant <- function(M) { e <- eigen(M); x <- abs(Re(e$vectors[, which.max(Re(e$values))])); x / sum(x) }
  lam <- growth_rate(A); w <- dominant(A); v <- dominant(t(A))
  if (lam < 1e-12 || sum(v * w) < 1e-12) stop("The mean matrix has no single growth rate. Check that every stage leads to reproduction or survival.")
  apart <- which(v < 1e-12 | w < 1e-12)
  if (length(apart) > 0) log_warn("The life cycle is not connected: stage %s has no reproductive value or no share in the stable stage distribution, so lambda describes only a part of it. Leave out a post-reproductive stage.", paste(apart, collapse = ", "))
  S <- outer(v, w) / sum(v * w); births <- sum(v * (F %*% w))
  list(lambda = lam, w = w, v = v / (if (v[1] > 1e-12) v[1] else max(v)), S = S, E = S * A / lam,
       gen_time = if (births > 1e-12 && nrow(A) > 1) lam * sum(v * w) / births else NA_real_)
}
# Latest count in population_N or N; NA when the table has none
last_count <- function(vr) {
  name <- intersect(c("population_N", "N"), names(vr))[1]
  i <- if (is.na(name)) integer(0) else which(!is.na(numbers(vr, name)))
  if (length(i) == 0) return(NA_real_)
  i <- max(i); log_info("Latest count: column %s, %s", name, rownames(vr)[i])
  if (i < nrow(vr)) log_warn("The latest count is from %s, but the table ends in %s. Give n_init if the size has changed.", rownames(vr)[i], rownames(vr)[nrow(vr)])
  numbers(vr, name)[i]
}

# n random years (n x elements) and how many had survival rescaled to a sum of 1
draw_rates <- function(d, method, n) {
  if (method == "years") return(list(R = d$X[sample.int(nrow(d$X), n, replace = TRUE), , drop = FALSE], over = 0))
  R <- matrix(colMeans(d$X), n, ncol(d$X), byrow = TRUE)
  for (i in seq_len(ncol(R))) {
    mu <- R[1, i]; v <- var(d$X[, i])
    if (v < 1e-15) next
    if (d$fec[i]) {
      s2 <- log1p(v / mu^2)
      R[, i] <- rlnorm(n, log(mu) - s2 / 2, sqrt(s2))
    } else {
      phi <- mu * (1 - mu) / min(v, 0.95 * mu * (1 - mu)) - 1
      R[, i] <- rbeta(n, mu * phi, (1 - mu) * phi)
    }
  }
  over <- logical(n)
  for (j in unique(d$col)) {
    cells <- d$col == j & !d$fec
    total <- rowSums(R[, cells, drop = FALSE])
    over <- over | total > 1
    R[, cells] <- R[, cells] / pmax(total, 1)
  }
  list(R = R, over = sum(over))
}
# One year for all runs (n: runs x stages)
advance <- function(n, R, d, demographic) {
  new <- 0 * n
  big <- 1e6                         # above this, chance among individuals is negligible
  left <- n; p_left <- n * 0 + 1     # individuals, and probability, not yet given a fate
  for (e in seq_len(ncol(R))) {
    i <- d$row[e]; j <- d$col[e]
    if (!demographic) {
      m <- R[, e] * n[, j]
    } else if (d$fec[e]) {
      mean <- R[, e] * n[, j]
      m <- ifelse(mean > big, round(mean), rpois(nrow(n), pmin(mean, big)))
    } else {
      p <- pmin(pmax(R[, e] / pmax(p_left[, j], 1e-12), 0), 1)
      m <- ifelse(left[, j] > big, round(left[, j] * p), rbinom(nrow(n), pmin(left[, j], big), p))
      left[, j] <- left[, j] - m; p_left[, j] <- p_left[, j] - R[, e]
    }
    new[, i] <- new[, i] + m
  }
  new
}

tryCatch({
  out_dir     <- args[2]
  n0          <- num(args[3], NA_real_, "n_init", 1, whole = TRUE)
  t_max       <- num(args[4], 100, "t_max", 1, whole = TRUE)
  n_sim       <- num(args[5], 1000, "n_sim", 1, whole = TRUE)
  quasi_ext   <- num(args[6], 50, "quasi_ext", 0)
  gen         <- num(opt$gen_time, NA_real_, "--gen_time", 1e-6)
  seed        <- num(opt$seed, 42, "--seed", 0, whole = TRUE)
  method      <- if (is.null(opt$method)) "draws" else opt$method
  demographic <- isTRUE(opt$demographic)
  if (!method %in% c("draws", "years")) stop("--method must be draws or years")
  if (quasi_ext < 1 && !demographic) stop("Without --demographic N is not a whole number and never reaches 0. Use quasi_ext = 1 or add --demographic.")
  set.seed(seed)
  log_decision("seed", seed, "Same seed and input give the same result")

  log_step(1, "Load vital rates")
  d <- load_rates(args[1], opt$fecundity)
  suppressPackageStartupMessages(library(ggplot2))
  log_info("%d complete years, %d stages", nrow(d$X), d$k)

  log_step(2, "Mean matrix, initial population size and generation time")
  mu <- colMeans(d$X)
  e  <- eigen_analysis(to_matrix(mu, d), to_matrix(mu * d$fec, d))
  given <- !is.na(n0)
  if (!given) n0 <- last_count(d$vr)
  if (is.na(n0)) stop("No initial population size. Give n_init, or a column N or population_N in the table.")
  log_decision("n0", format(n0), if (given) "Given as n_init" else "Latest count in the table")
  if (!is.finite(n0) || n0 <= quasi_ext) stop(sprintf("The start size (%g) is not above the quasi-extinction threshold (%g): the event has already happened. Use a lower quasi_ext.", n0, quasi_ext))
  from_matrix <- is.na(gen)
  if (from_matrix) gen <- e$gen_time
  if (is.na(gen)) stop("The generation time cannot be computed (one stage, no fecundity, or a stage without reproduction that dominates lambda: leave it out). Give --gen_time in years.")
  log_decision("gen_time", round(gen, 3), if (!from_matrix) "Given as --gen_time" else
    "Mean age of parents at the stable stage: lambda * v'w / (v'Fw); give --gen_time if it is known")
  if (nrow(d$X) < 2) stop("Variation between years needs at least 2 complete years. Use matrix_pva.R for a single matrix.")
  if (nrow(d$X) < 5) log_warn("Only %d years: the variance between years is very uncertain.", nrow(d$X))
  v <- apply(d$X, 2, var)
  if (method == "draws" && any(!d$fec & v > 0.95 * mu * (1 - mu) & v > 1e-15))
    log_warn("Some survival rates vary more than a Beta distribution allows; their variance is reduced. Consider --method years.")
  dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

  log_step(3, "Stochastic simulation")
  horizon <- max(t_max, 100)
  log_decision("method", method, sprintf("%d runs of %d years (Criterion E needs up to 100), demographic = %s", as.integer(n_sim), as.integer(horizon), demographic))
  n <- if (demographic) t(matrix(rmultinom(n_sim, round(n0), e$w), d$k)) else matrix(n0 * e$w, n_sim, d$k, byrow = TRUE)
  N <- matrix(0, n_sim, horizon + 1); N[, 1] <- rowSums(n); rescaled <- 0
  for (t in seq_len(horizon)) {
    x <- draw_rates(d, method, n_sim)
    n <- advance(n, x$R, d, demographic)
    N[, t + 1] <- rowSums(n); rescaled <- rescaled + x$over
  }
  if (rescaled > 0) log_warn("In %.1f%% of the simulated years the survival out of a stage was above 1 and was rescaled to 1, which lowers mean survival. --method years avoids this.", 100 * rescaled / (n_sim * horizon))
  below <- N[, -1, drop = FALSE] <= quasi_ext
  first <- max.col(below, "first"); first[rowSums(below) == 0] <- NA               # first year at or below the threshold
  curve <- vapply(seq_len(horizon), function(t) mean(!is.na(first) & first <= t), 0)

  log_step(4, "Stochastic growth rate from a separate run without threshold")
  n <- matrix(e$w, 1000, d$k, byrow = TRUE); logs <- numeric(250)
  for (t in seq_along(logs)) {
    n <- advance(n, draw_rates(d, method, 1000)$R, d, FALSE)
    g <- rowSums(n); n <- n / ifelse(g > 0, g, 1); logs[t] <- mean(log(g))
  }
  lambda_s <- exp(mean(logs[-(1:50)]))

  log_step(5, "Extinction curve and IUCN Criterion E")
  event <- if (quasi_ext > 1) sprintf("quasi-extinction (N <= %g): upper limit of the extinction risk in this model", quasi_ext) else sprintf("extinction (N <= %g)", quasi_ext)
  if (quasi_ext > 1) log_warn("Criterion E is about extinction. Quasi-extinction at N <= %g is more likely than extinction, so the category may be too high. Use quasi_ext = 1 with --demographic for Criterion E.", quasi_ext)
  if (quasi_ext < 20 && !demographic) log_warn("Without chance among individuals the risk of very small populations is too low. Add --demographic.")
  ext_df <- data.frame(time = seq_len(t_max), p_extinction = round(curve[seq_len(t_max)], 4))
  write.csv(ext_df, file.path(out_dir, "extinction_curve.csv"), row.names = FALSE)
  years <- round(c(min(100, max(10, 3 * gen)), min(100, max(20, 5 * gen)), 100))
  iucn <- data.frame(category = c("CR", "EN", "VU"), threshold = c(0.5, 0.2, 0.1), time_horizon = years, p_extinction = round(curve[years], 4))
  iucn$qualifies <- iucn$p_extinction >= iucn$threshold
  iucn$p_se <- round(sqrt(iucn$p_extinction * (1 - iucn$p_extinction) / n_sim), 4)
  iucn$event <- event
  write.csv(iucn, file.path(out_dir, "iucn_criterion_e.csv"), row.names = FALSE)
  for (i in which(abs(iucn$p_extinction - iucn$threshold) < 2 * iucn$p_se))
    log_warn("P = %.3f is within simulation error of the %s limit. Increase n_sim.", iucn$p_extinction[i], iucn$category[i])
  risk_cat <- c(iucn$category[iucn$qualifies], "Not met")[1]

  log_step(6, "Write results")
  hit <- first[!is.na(first) & first <= t_max]
  q <- if (length(hit) >= 10) quantile(hit, c(0.5, 0.025, 0.975)) else rep(NA, 3)
  results <- c(n_simulations = n_sim, n_init = n0, quasi_ext_threshold = quasi_ext, t_max = t_max, p_extinction = round(curve[t_max], 4),
    mte_mean_yr = if (length(hit) > 0) round(mean(hit), 1) else NA, mte_CI_2.5 = round(q[[2]], 1), mte_CI_97.5 = round(q[[3]], 1),
    lambda_s = round(lambda_s, 4), iucn_category = risk_cat, mte_median_yr = round(q[[1]], 1), mte_runs_used = length(hit),
    median_time_all_runs_yr = which(curve[seq_len(t_max)] >= 0.5)[1], generation_time_yr = round(gen, 2), seed = seed,
    method = method, demographic = demographic, event = event)
  write.csv(data.frame(metric = names(results), value = unname(results)), file.path(out_dir, "stochastic_pva_results.csv"), row.names = FALSE)
  log_info("P(N <= %g within %d years) = %.4f; lambda_s = %.4f; Criterion E: %s", quasi_ext, as.integer(t_max), curve[t_max], lambda_s, risk_cat)
  log_info("Mean and median time use only the %d of %d runs that reached the threshold within %d years.", length(hit), as.integer(n_sim), as.integer(t_max))

  log_step(7, "Plots")
  shown <- pmax(N[, seq_len(t_max + 1), drop = FALSE], 0.1); some <- seq_len(min(200, n_sim))
  p <- ggplot(data.frame(time = rep(0:t_max, each = length(some)), N = c(shown[some, ]), run = some), aes(time, N)) +
    geom_line(aes(group = run), alpha = 0.1, colour = "#2166AC", linewidth = 0.4) +
    geom_line(data = data.frame(time = 0:t_max, N = apply(shown, 2, median)), colour = "darkblue", linewidth = 1.5) +
    geom_hline(yintercept = max(quasi_ext, 0.1), linetype = "dashed", colour = "red") + scale_y_log10() +
    labs(x = "Time (years)", y = "N (log scale)", title = sprintf("%g runs, N0 = %g, threshold = %g", n_sim, n0, quasi_ext),
         subtitle = "Thick line: median of all runs") + theme_minimal(base_size = 11)
  ggsave(file.path(out_dir, "trajectory_plot.png"), p, width = 9, height = 5, dpi = 150)
  p <- ggplot(ext_df, aes(time, p_extinction)) + geom_line(linewidth = 1.2, colour = "#D73027") +
    geom_point(data = iucn, aes(time_horizon, threshold), size = 2) +
    geom_text(data = iucn, aes(time_horizon, threshold, label = category), vjust = -1) +
    coord_cartesian(ylim = c(0, 1)) +
    labs(x = "Time (years)", y = sprintf("P(N <= %g)", quasi_ext), title = "Cumulative probability and the limits of Criterion E") + theme_minimal(base_size = 11)
  ggsave(file.path(out_dir, "extinction_curve.png"), p, width = 8, height = 5, dpi = 150)
  log_info("Stochastic PVA complete: %s", out_dir)
}, error = function(err) {
  log_error("stochastic_pva.R failed: %s", conditionMessage(err))
  quit(status = 1)
})
