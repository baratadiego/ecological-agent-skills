# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript matrix_pva.R <vital_rates_csv> <output_dir> [n_init] [t_max] [quasi_ext] [--seed 42] [--fecundity a_1_2,a_1_3]
#
# Deterministic analysis of the mean stage-structured matrix (time step: one year).
#
#   vital_rates_csv  one row per year, columns a_i_j (rate from stage j to stage i), year, and optional N (or population_N);
#                    CSV UTF-8 with commas
#   n_init           start size of the projection (default: N of the latest year that has one)
#   quasi_ext        line drawn in the projection plot (default 50)
#   --seed           seed of the bootstrap
#   --fecundity      full list of the elements that are reproduction; all others are survival/growth
#                    (default: row 1 without a_1_1, because a_1_1 is stasis in a stage model)
#
# Outputs: lambda_summary.csv, stable_stage.csv, sensitivity_elasticity.csv, vital_rate_cv.csv,
#          pva_trajectories.png, elasticity_heatmap.png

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
usage <- "Usage: Rscript matrix_pva.R <vital_rates_csv> <output_dir> [n_init] [t_max] [quasi_ext] [--seed 42] [--fecundity a_1_2,a_1_3]"
opt <- list()
while (length(i <- grep("^--", args)) > 0) {
  i <- i[1]; key <- sub("^--", "", args[i])
  if (!key %in% c("seed", "fecundity")) stop("Unknown option --", key, "\n", usage)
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

tryCatch({
  out_dir   <- args[2]
  n_init    <- num(args[3], NA_real_, "n_init", 1)
  t_max     <- num(args[4], 100, "t_max", 1, whole = TRUE)
  quasi_ext <- num(args[5], 50, "quasi_ext", 0)
  set.seed(num(opt$seed, 42, "--seed", 0, whole = TRUE))

  log_step(1, "Load vital rates")
  d <- load_rates(args[1], opt$fecundity)
  suppressPackageStartupMessages(library(ggplot2))
  log_info("%d complete years, %d stages", nrow(d$X), d$k)
  dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

  log_step(2, "Growth rate, sensitivity and elasticity of the mean matrix")
  mu <- colMeans(d$X)
  A  <- to_matrix(mu, d)
  e  <- eigen_analysis(A, to_matrix(mu * d$fec, d))
  ny <- nrow(d$X)
  ci <- if (ny < 2) c(NA, NA) else
    quantile(replicate(1000, growth_rate(to_matrix(colMeans(d$X[sample.int(ny, replace = TRUE), , drop = FALSE]), d))), c(0.025, 0.975))
  log_info("lambda = %.4f (bootstrap of years, 95%% CI %.4f to %.4f)", e$lambda, ci[1], ci[2])
  r <- log(e$lambda)
  write.csv(data.frame(
    metric = c("lambda", "log_lambda", "doubling_time_yr", "halving_time_yr", "sum_elasticity", "lambda_CI_2.5", "lambda_CI_97.5", "generation_time_yr"),
    value  = round(c(e$lambda, r, if (r > 1e-9) log(2) / r else NA, if (r < -1e-9) -log(2) / r else NA, sum(e$E), ci, e$gen_time), 6)),
    file.path(out_dir, "lambda_summary.csv"), row.names = FALSE)
  write.csv(data.frame(stage = seq_len(d$k), proportion = round(e$w, 6), repro_value = round(e$v, 6)),
            file.path(out_dir, "stable_stage.csv"), row.names = FALSE)
  se <- data.frame(row_stage = c(row(A)), col_stage = c(col(A)), sensitivity = c(e$S), elasticity = c(e$E))
  write.csv(se, file.path(out_dir, "sensitivity_elasticity.csv"), row.names = FALSE)

  log_step(3, "Variation of each rate between years")
  sdev <- apply(d$X, 2, sd)
  cv <- data.frame(element = colnames(d$X), mean_val = mu, sd_val = sdev, CV = ifelse(mu > 0, sdev / mu, NA))
  write.csv(cv, file.path(out_dir, "vital_rate_cv.csv"), row.names = FALSE)
  high <- cv$element[!is.na(cv$CV) & cv$CV > 0.3]
  if (length(high) > 0) log_warn("CV above 0.30 in %s: run stochastic_pva.R too.", paste(high, collapse = ", "))

  log_step(4, "Deterministic projection from the stable stage distribution")
  n0 <- if (is.na(n_init)) last_count(d$vr) else n_init
  index <- is.na(n0)
  if (index) { n0 <- 100; log_warn("No n_init and no N or population_N column: the plot is an index that starts at 100, not a count.") }
  log_decision("n0", format(n0), if (index) "Index" else if (is.na(n_init)) "Latest count in the table" else "Given as n_init")
  p <- ggplot(data.frame(time = 0:t_max, N = n0 * e$lambda^(0:t_max)), aes(time, N)) +
    geom_line(linewidth = 1.2, colour = "#2166AC") + scale_y_log10() +
    labs(x = "Time (years)", y = if (index) "Index (start = 100, log scale)" else "N (log scale)",
         title = sprintf("Deterministic projection (lambda = %.4f)", e$lambda)) + theme_minimal(base_size = 11)
  if (!index && quasi_ext > 0) p <- p + geom_hline(yintercept = quasi_ext, linetype = "dashed", colour = "red")
  ggsave(file.path(out_dir, "pva_trajectories.png"), p, width = 8, height = 5, dpi = 150)

  log_step(5, "Elasticity heatmap")
  p <- ggplot(se, aes(factor(col_stage), factor(row_stage, levels = rev(seq_len(d$k))), fill = elasticity)) +
    geom_tile(colour = "white") + geom_text(aes(label = round(elasticity, 3)), size = 3) +
    scale_fill_gradient(low = "white", high = "steelblue") +
    labs(x = "From stage (column)", y = "To stage (row)", fill = "Elasticity") + theme_minimal(base_size = 10)
  ggsave(file.path(out_dir, "elasticity_heatmap.png"), p, width = 5, height = 4.5, dpi = 150)
  log_info("Matrix analysis complete: %s", out_dir)
}, error = function(err) {
  log_error("matrix_pva.R failed: %s", conditionMessage(err))
  quit(status = 1)
})
