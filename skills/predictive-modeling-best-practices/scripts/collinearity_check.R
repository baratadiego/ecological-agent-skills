# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript collinearity_check.R <env_matrix_csv> <output_dir> [vif_threshold]
# Correlated pairs (|r| > 0.7) and stepwise VIF. Same rules as collinearity_check.py.
# Requires: base R only

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "predictive-modeling-best-practices"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

suppressPackageStartupMessages(library(stats))     # no other package; tests/ci_check.sh asks for this call

R_LIMIT <- 0.7
NOT_PREDICTORS <- c("decimallongitude", "decimallatitude", "longitude", "latitude", "lon", "lat", "x", "y",
                    "pa", "presence", "cv_fold", "cv_block", "fold")
MISSING <- c("", "na", "n/a", "nan", "null")          # in any letter case
listed <- function(x) paste(x, collapse = ", ")

# Coordinates, response, folds and identifiers such as ID, site_id or siteID.
not_predictor <- function(name) {
  tolower(name) %in% NOT_PREDICTORS | grepl("(^|[_. ])(id|fid|objectid)$", tolower(name)) | grepl("[a-z]I[dD]$", name)
}

# Read a CSV, without the columns that have no name.
read_table <- function(path) {
  lines <- readLines(path, warn = FALSE, encoding = "UTF-8")
  if (!all(validUTF8(lines))) stop(path, " is not in UTF-8. Save the file as CSV UTF-8")
  if (length(lines) && !grepl(",", lines[1]) && grepl("[;\t]", lines[1])) {
    stop(path, " has one column. Save it with commas between columns and a decimal point")
  }
  raw <- read.csv(text = sub("^\ufeff", "", lines), header = FALSE, colClasses = "character",
                  na.strings = character(), fill = FALSE, encoding = "UTF-8")
  raw[] <- lapply(raw, trimws, whitespace = "[\\h\\v]")
  cols <- unlist(raw[1, ], use.names = FALSE); raw <- raw[-1, , drop = FALSE]
  if (!nrow(raw)) stop(path, " has no data rows")
  repeated <- unique(cols[duplicated(cols) & cols != ""])
  if (length(repeated)) stop("repeated column names: ", listed(repeated), ". Give each column its own name")
  if (any(cols == "")) log_warn("Left out, no column name: %d column(s), probably row numbers.", sum(cols == ""))
  names(raw) <- cols; raw <- raw[cols != ""]
  raw[] <- lapply(raw, function(x) {
    x[tolower(x) %in% MISSING] <- NA
    value <- suppressWarnings(as.numeric(x))
    if (all(is.na(x) | !is.na(value))) value else x
  })
  raw
}

# Numeric predictor columns, rows complete. Everything left out is logged.
load_predictors <- function(path) {
  env <- read_table(path)
  other <- names(env)[not_predictor(names(env))]
  if (length(other)) log_warn("Left out, not predictors: %s. Rename a column if it is a predictor.", listed(other))
  env <- env[setdiff(names(env), other)]
  blank <- vapply(env, function(x) all(is.na(x)), NA)
  if (any(blank)) stop("columns without any value: ", listed(names(env)[blank]), ". Remove them or extract them again")
  text <- names(env)[!vapply(env, is.numeric, NA)]
  mixed <- text[vapply(env[text], function(x) any(!is.na(suppressWarnings(as.numeric(x)))), NA)]
  if (length(mixed)) stop("columns that mix numbers and text: ", listed(mixed), ". Correct the text values")
  if (length(text)) log_warn("Left out, not numeric: %s", listed(text))
  env <- env[setdiff(names(env), text)]
  if (any(vapply(env, function(x) any(is.infinite(x)), NA))) {
    stop("infinite values in the table. Replace them with the true value or leave the cell empty")
  }
  n_na <- colSums(is.na(env)); n_all <- nrow(env)
  env <- env[complete.cases(env), , drop = FALSE]
  if (nrow(env) < n_all) {
    log_warn("%d of %d rows dropped for missing values (%s)", n_all - nrow(env), n_all,
             listed(paste0(names(env), ": ", n_na)[n_na > 0]))
  }
  if (ncol(env) < 2) stop(ncol(env), " numeric predictor found; at least 2 are needed")
  if (nrow(env) < ncol(env) + 2) {
    stop(nrow(env), " complete rows for ", ncol(env),
         " predictors. Use more rows, or remove the columns with most missing values")
  }
  env
}

# VIF = diagonal of the inverse correlation matrix; infinite for predictors in an exact linear relation.
vif <- function(cor_mat) {
  e <- eigen(cor_mat, symmetric = TRUE); exact <- e$values < 1e-10
  out <- drop(e$vectors[, !exact, drop = FALSE]^2 %*% (1 / e$values[!exact]))
  out[rowSums(e$vectors[, exact, drop = FALSE]^2 > 1e-12) > 0] <- Inf
  out
}

tryCatch({
  args       <- commandArgs(trailingOnly = TRUE)
  env_file   <- if (length(args) >= 1) args[1] else "data/processed/env_matrix.csv"
  output_dir <- if (length(args) >= 2) args[2] else "outputs"
  threshold  <- if (length(args) >= 3) suppressWarnings(as.numeric(args[3])) else 5
  if (!is.finite(threshold) || threshold <= 1) {
    stop("vif_threshold must be a number above 1 (usual values: 5 or 10), not ", args[3])
  }
  if (!file.exists(env_file)) {
    stop("input not found: ", env_file, ". Create it with stack_and_extract (skill species-distribution-modeling)")
  }
  log_decision("vif_threshold", threshold, "A predictor is removed while its VIF is above this value")

  log_step(1, "Load environmental predictor matrix")
  env <- load_predictors(env_file)
  constant <- names(env)[vapply(env, function(x) max(x) == min(x), NA)]
  if (length(constant)) log_warn("Removed, same value in every row: %s", listed(constant))
  env <- env[setdiff(names(env), constant)]; vars <- names(env)
  if (!length(vars)) stop("every predictor is constant")
  row_number <- vars[vapply(env, function(x) all(diff(sort(x)) == 1), NA)]
  if (length(row_number)) {
    log_warn("Looks like a row number, not a predictor: %s. Remove it from the table if so.", listed(row_number))
  }
  log_info("Predictors: %d | Rows: %d", length(vars), nrow(env))
  if (nrow(env) < 30) log_warn("Only %d rows: correlations and VIF are unstable below 30.", nrow(env))

  log_step(2, "Compute pairwise Pearson correlations")
  cor_mat <- cor(env)
  at <- which(t(upper.tri(cor_mat) & abs(cor_mat) > R_LIMIT), arr.ind = TRUE)     # row by row, as in Python
  pairs <- data.frame(var1 = vars[at[, 2]], var2 = vars[at[, 1]], r = round(cor_mat[at], 4))
  pairs <- pairs[order(-abs(pairs$r)), ]
  log_info("Pairs with |r| > %g: %d\n%s", R_LIMIT, nrow(pairs),
           if (nrow(pairs)) paste(capture.output(print(pairs, row.names = FALSE)), collapse = "\n") else "")

  log_step(3, "VIF stepwise predictor reduction")
  selected <- vars; step <- when_removed <- setNames(rep(NA_real_, length(vars)), vars)
  repeat {                                             # on a tie the later column goes
    v <- vif(cor_mat[selected, selected, drop = FALSE])
    if (max(v) <= threshold) break
    worst <- max(which(v >= max(v) * (1 - 1e-8)))
    step[selected[worst]] <- sum(!is.na(step)) + 1; when_removed[selected[worst]] <- v[worst]
    log_info("Removed %d: '%s' (VIF = %.4g)", as.integer(step[selected[worst]]), selected[worst], v[worst])
    selected <- selected[-worst]
  }
  log_decision("selected_predictors", listed(selected), sprintf("all VIF <= %g", threshold))
  if (any(!is.na(step))) log_warn("%d predictors removed by VIF. Check that none is ecologically important.", sum(!is.na(step)))
  left <- pairs[pairs$var1 %in% selected & pairs$var2 %in% selected, ]
  if (nrow(left)) {
    log_warn("Selected predictors that still have |r| > %g: %s. Keep one of each pair.", R_LIMIT,
             paste(left$var1, left$var2, sep = " ~ ", collapse = "; "))
  }

  log_step(4, "Write collinearity outputs")
  off <- abs(cor_mat); diag(off) <- 0
  report <- data.frame(variable = vars, VIF = round(vif(cor_mat), 4), max_abs_r = round(apply(off, 1, max), 4),
                       decision = ifelse(is.na(step), "keep", "remove"), step = step,
                       VIF_when_removed = round(when_removed, 4))
  if (length(constant)) {
    report <- rbind(report, data.frame(variable = constant, VIF = NA, max_abs_r = NA, decision = "remove (constant)",
                                       step = NA, VIF_when_removed = NA))
  }
  dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
  save_csv <- function(x, file) write.csv(x, file.path(output_dir, file), row.names = FALSE, na = "",
                                        fileEncoding = "UTF-8")
  save_csv(report, "collinearity_report.csv")
  save_csv(pairs, "high_correlation_pairs.csv")
  save_csv(data.frame(variable = selected, VIF = round(v, 4), Variables = selected), "vif_results.csv")
  writeLines(enc2utf8(selected), file.path(output_dir, "selected_predictors.txt"), useBytes = TRUE)
  log_info("Outputs written to: %s", output_dir)
}, error = function(e) {
  log_error("Collinearity check stopped: %s", conditionMessage(e))
  stop(e)
})
