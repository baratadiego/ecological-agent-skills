# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript occupancy_analysis.R <detection_history_csv> <site_covariates_csv> <output_dir> [candidate_models_csv] [--obs-covs=FILE] [--nsim=1000] [--seed=42]
#
# Single-season occupancy models (MacKenzie et al. 2002): model selection,
# goodness of fit, covariate effects and predictions from the best model.
#
#   detection_history.csv  first column = site ID, then one column per occasion (1, 0, empty = not surveyed)
#   site_covariates.csv    first column = site ID; sites are matched by ID, not by row order
#   candidate_models.csv   columns name, p_formula, psi_formula (e.g. habitat,~effort,~forest_cover).
#                          Without it, the script fits the null model plus one model per site
#                          covariate, which is exploratory, not a test of hypotheses.
#   --obs-covs             long table: site, occasion (column name or number), then covariates of detection
#   --nsim                 simulations for the goodness-of-fit test
#
# Outputs: model_selection_table.csv, covariate_effects.csv, occupancy_estimates.csv,
#          detection_estimates.csv, gof_report.md, run_metadata.json
# Requires: unmarked; jsonlite for run_metadata.json

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "occupancy-and-detection"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

fail <- function(...) {
  msg <- sprintf(...)
  log_error("%s\nPrevious skill: ecological-data-foundation", msg)
  stop(strsplit(msg, "\n")[[1]][1], call. = FALSE)
}

suppressPackageStartupMessages(library(unmarked))

# Settings really used, input checksums and versions, read by export_session.R
write_run_metadata <- function(output_dir, script, parameters, inputs, packages) {
  if (!requireNamespace("jsonlite", quietly = TRUE)) {
    log_warn("jsonlite is not installed: run_metadata.json was not written."); return(invisible())
  }
  inputs <- inputs[!vapply(inputs, is.null, NA)]
  jsonlite::write_json(list(
    script = script, language = "R", language_version = as.character(getRversion()),
    date = format(Sys.time(), "%Y-%m-%dT%H:%M:%S%z"), inputs = inputs,
    input_md5 = as.list(setNames(unname(tools::md5sum(unlist(inputs))), names(inputs))),
    parameters = parameters,
    packages = sapply(packages, function(p) as.character(utils::packageVersion(p)), simplify = FALSE)),
    file.path(output_dir, "run_metadata.json"), auto_unbox = TRUE, pretty = TRUE, digits = NA, null = "null")
  log_info("Written: run_metadata.json")
}

# ── Arguments ─────────────────────────────────────────────────────────────────
args  <- commandArgs(trailingOnly = TRUE)
flags <- args[startsWith(args, "--")]
args  <- args[!startsWith(args, "--")]
flag  <- function(name, default) {
  hit <- flags[startsWith(flags, paste0("--", name, "="))]
  if (length(hit)) sub("^--[^=]*=", "", hit[1]) else default
}
unknown <- setdiff(sub("^--([^=]*).*", "\\1", flags), c("obs-covs", "nsim", "seed"))
if (length(unknown)) fail("Unknown option: --%s", unknown[1])
dh_file    <- if (length(args) >= 1) args[1] else "data/detection_history.csv"
sc_file    <- if (length(args) >= 2) args[2] else "data/site_covariates.csv"
output_dir <- if (length(args) >= 3) args[3] else "outputs/occupancy"
cand_file  <- if (length(args) >= 4) args[4] else NULL
obs_file   <- flag("obs-covs", NULL)
nsim       <- as.integer(flag("nsim", "1000"))
seed       <- as.integer(flag("seed", "42"))
if (is.na(nsim) || nsim < 1 || is.na(seed)) fail("--nsim and --seed must be whole numbers, and --nsim at least 1.")

# ── 1. Load and match sites ───────────────────────────────────────────────────
log_step(1, "Load data and match sites by ID")
for (f in c(dh_file, sc_file, cand_file, obs_file)) if (!file.exists(f)) fail("Input file not found: %s", f)

read_by_site <- function(f) {
  d <- read.csv(f, check.names = FALSE, stringsAsFactors = TRUE)
  id <- as.character(d[[1]])
  if (anyDuplicated(id)) fail("Duplicated site ID in %s: %s", f, id[duplicated(id)][1])
  d <- d[, -1, drop = FALSE]; rownames(d) <- id; d
}
dh <- as.matrix(read_by_site(dh_file))
sc <- read_by_site(sc_file)
if (!is.numeric(dh) || any(!dh[!is.na(dh)] %in% c(0, 1))) {
  fail("Detection history must hold only 1, 0 or empty cells: %s", dh_file)
}
absent <- setdiff(rownames(dh), rownames(sc))
if (length(absent)) fail("Sites without covariates: %s\nCheck: site IDs in %s", paste(head(absent, 5), collapse = ", "), sc_file)
extra <- setdiff(rownames(sc), rownames(dh))
if (length(extra)) log_warn("%d sites have covariates but no detection history and are ignored.", length(extra))
sc <- sc[rownames(dh), , drop = FALSE]

obs <- list()
if (!is.null(obs_file)) {
  o <- read.csv(obs_file, stringsAsFactors = FALSE)
  if (!all(c("site", "occasion") %in% names(o))) fail("%s needs the columns site and occasion.", obs_file)
  row <- match(as.character(o$site), rownames(dh))
  col <- match(as.character(o$occasion), colnames(dh))
  col <- ifelse(is.na(col), match(as.character(o$occasion), as.character(seq_len(ncol(dh)))), col)
  if (anyNA(col)) fail("Occasion not found in the detection history: %s", o$occasion[is.na(col)][1])
  if (anyNA(row)) log_warn("%d rows of %s refer to unknown sites and are ignored.", sum(is.na(row)), obs_file)
  for (v in setdiff(names(o), c("site", "occasion"))) {
    if (!is.numeric(o[[v]])) fail("Detection covariate '%s' must be numeric.", v)
    m <- matrix(NA_real_, nrow(dh), ncol(dh)); ok <- !is.na(row); m[cbind(row, col)[ok, , drop = FALSE]] <- o[[v]][ok]
    obs[[v]] <- m
  }
}

# ── 2. Candidate models ───────────────────────────────────────────────────────
log_step(2, "Define candidate models")
exploratory <- is.null(cand_file)
if (exploratory) {
  log_warn("No candidate models given. Fitting the null model plus one model per site covariate. This is exploratory: define hypotheses beforehand and pass them as the 4th argument.")
  quoted <- vapply(names(sc), function(v) deparse(as.name(v), backtick = TRUE), "")
  cand <- data.frame(name = c("null", if (ncol(sc)) paste0("psi_", names(sc))), p_formula = "~1",
                     psi_formula = c("~1", if (ncol(sc)) paste0("~", quoted)))
} else {
  cand <- read.csv(cand_file, stringsAsFactors = FALSE, strip.white = TRUE)
  if (!all(c("name", "p_formula", "psi_formula") %in% names(cand))) {
    fail("%s needs the columns name, p_formula, psi_formula.", cand_file)
  }
  if (anyDuplicated(cand$name)) fail("Duplicated model name: %s", cand$name[duplicated(cand$name)][1])
}
as_rhs <- function(txt) {
  f <- tryCatch(as.formula(if (startsWith(txt, "~")) txt else paste("~", txt)),
                error = function(e) fail("Invalid formula: %s", txt))
  if (length(f) != 2) fail("Use a one-sided formula such as ~forest_cover, not: %s", txt)
  f
}
p_forms   <- lapply(cand$p_formula, as_rhs)
psi_forms <- lapply(cand$psi_formula, as_rhs)
psi_vars  <- unique(unlist(lapply(psi_forms, all.vars)))
p_vars    <- unique(unlist(lapply(p_forms, all.vars)))
bad <- c(setdiff(psi_vars, names(sc)), setdiff(p_vars, c(names(sc), names(obs))))
if (length(bad)) fail("Covariate in a candidate model but not in the data: %s", paste(bad, collapse = ", "))
if (!any(cand$p_formula %in% c("~1", "1") & cand$psi_formula %in% c("~1", "1"))) {
  log_warn("The candidate set has no null model (~1, ~1); it is the usual baseline.")
}

# AIC compares models only on the same data, so incomplete sites leave every model
used_sc <- intersect(union(psi_vars, p_vars), names(sc))
drop <- rowSums(!is.na(dh)) == 0 | !complete.cases(sc[, used_sc, drop = FALSE])
if (any(drop)) {
  log_warn("%d sites were never surveyed or lack a covariate and are left out of all models.", sum(drop))
  dh <- dh[!drop, , drop = FALSE]; sc <- sc[!drop, , drop = FALSE]; obs <- lapply(obs, function(m) m[!drop, , drop = FALSE])
}
for (v in intersect(p_vars, names(obs))) {
  lost <- !is.na(dh) & is.na(obs[[v]])
  if (any(lost)) { log_warn("%d surveys lack '%s' and are treated as not surveyed.", sum(lost), v); dh[lost] <- NA }
}
keep <- rowSums(!is.na(dh)) > 0
if (!all(keep)) { dh <- dh[keep, , drop = FALSE]; sc <- sc[keep, , drop = FALSE]; obs <- lapply(obs, function(m) m[keep, , drop = FALSE]) }

n_sites <- nrow(dh)
naive   <- mean(rowSums(dh, na.rm = TRUE) > 0)
log_info("Sites: %d | Occasions: %d | Naive occupancy: %.3f", n_sites, ncol(dh), naive)
if (naive == 0) fail("The species was never detected; occupancy cannot be estimated.")
if (naive < 0.05 || naive > 0.95) log_warn("Naive occupancy is extreme (%.3f); psi may be poorly estimated.", naive)
if (nrow(cand) > n_sites / 10) log_warn("%d candidate models for %d sites. Keep the set small (about n/10).", nrow(cand), n_sites)

# ── 3. Standardise covariates ─────────────────────────────────────────────────
log_step(3, "Standardise covariates")
scaling <- list()
zscore <- function(x, v) {
  s <- sd(x, na.rm = TRUE)
  if (is.na(s) || s == 0) fail("Covariate '%s' does not vary.", v)
  scaling[[v]] <<- c(mean = mean(x, na.rm = TRUE), sd = s)
  (x - mean(x, na.rm = TRUE)) / s
}
for (v in used_sc) if (is.numeric(sc[[v]])) sc[[v]] <- zscore(sc[[v]], v)
for (v in intersect(p_vars, names(obs))) obs[[v]] <- matrix(zscore(as.vector(obs[[v]]), v), nrow(dh))
log_decision("covariate_scaling", "z-score", "effects are per 1 SD and comparable across covariates")

make_umf <- function(y) unmarkedFrameOccu(y = y, siteCovs = if (ncol(sc)) sc else NULL, obsCovs = if (length(obs)) obs else NULL)
umf <- make_umf(dh)

# ── 4. Fit ────────────────────────────────────────────────────────────────────
log_step(4, "Fit candidate models")
fit_one <- function(i, data) {
  f <- as.formula(paste(paste(deparse(p_forms[[i]]), collapse = ""), paste(deparse(psi_forms[[i]]), collapse = "")))
  occu(f, data = data)
}
fits <- lapply(seq_len(nrow(cand)), function(i) {
  m <- tryCatch(suppressWarnings(fit_one(i, umf)), error = function(e) {
    log_warn("Model '%s' failed: %s", cand$name[i], conditionMessage(e)); NULL })
  if (is.null(m)) return(NULL)
  se <- suppressWarnings(tryCatch(sqrt(diag(vcov(m))), error = function(e) NA))
  if (m@opt$convergence != 0 || anyNA(se)) {
    log_warn("Model '%s' did not converge and is excluded.", cand$name[i]); return(NULL)
  }
  if (any(se > 10)) log_warn("Model '%s' has very large standard errors: an estimate lies at 0 or 1.", cand$name[i])
  m
})
names(fits) <- cand$name
ok <- !vapply(fits, is.null, NA)
if (!any(ok)) fail("No candidate model could be fitted.")
K  <- vapply(fits[ok], function(m) length(coef(m)), 0)
ll <- vapply(fits[ok], function(m) -m@negLogLike, 0)

# ── 5. Goodness of fit ────────────────────────────────────────────────────────
log_step(5, "Goodness of fit (MacKenzie and Bailey 2004)")
# Pearson chi-square over detection histories, by group of sites with the same missing visits
mb_chisq <- function(m, y) {
  psi <- predict(m, type = "state")$Predicted
  p   <- getP(m)
  miss <- apply(is.na(y), 1, function(r) paste(which(r), collapse = "-"))
  sum(vapply(split(seq_len(nrow(y)), miss), function(rows) {
    use <- !is.na(y[rows[1], ]); yy <- y[rows, use, drop = FALSE]; pp <- p[rows, use, drop = FALSE]
    seen <- table(apply(yy, 1, paste, collapse = ""))
    expected <- vapply(names(seen), function(h) {
      v <- as.integer(strsplit(h, "")[[1]])
      pr <- psi[rows] * exp(as.matrix(log(pp)) %*% v + as.matrix(log(1 - pp)) %*% (1 - v))
      sum(pr + if (all(v == 0)) 1 - psi[rows] else 0)
    }, 0)
    sum((as.numeric(seen) - expected)^2 / expected) + max(0, length(rows) - sum(expected))
  }, 0))
}
global_name <- names(which.max(K))       # fit is judged on the most complex model
global_i    <- match(global_name, cand$name)
global      <- fits[[global_name]]
chi_obs     <- mb_chisq(global, dh)
set.seed(seed)
psi_hat <- predict(global, type = "state")$Predicted; p_hat <- getP(global)
chi_sim <- vapply(seq_len(nsim), function(s) {
  z <- rbinom(n_sites, 1, psi_hat)
  # Visits not made have no detection probability; rbinom() warns about each and they stay NA.
  y <- suppressWarnings(matrix(rbinom(length(dh), 1, as.vector(z * p_hat)), n_sites, dimnames = dimnames(dh))); y[is.na(dh)] <- NA
  tryCatch(mb_chisq(suppressWarnings(fit_one(global_i, make_umf(y))), y), error = function(e) NA_real_)
}, 0)
n_ok <- sum(is.finite(chi_sim))
if (n_ok < nsim) log_warn("%d of %d simulations could not be fitted and are left out.", nsim - n_ok, nsim)
if (n_ok == 0) fail("The goodness-of-fit test failed in every simulation.")
chi_sim <- chi_sim[is.finite(chi_sim)]
c_hat   <- chi_obs / mean(chi_sim)
gof_p   <- mean(chi_sim >= chi_obs)
use_q   <- c_hat > 1.5
inflate <- if (use_q) sqrt(c_hat) else 1
log_info("Global model '%s': chi-square = %.2f, p = %.3f, c-hat = %.2f", global_name, chi_obs, gof_p, c_hat)
log_decision("criterion", if (use_q) "QAICc" else "AICc",
             if (use_q) "c-hat above 1.5: overdispersion; standard errors are inflated by sqrt(c-hat)" else "c-hat up to 1.5")
if (c_hat > 4) log_warn("c-hat = %.1f: the model structure does not describe the data. Do not rely on the estimates.", c_hat)

# ── 6. Model selection ────────────────────────────────────────────────────────
log_step(6, "Model selection")
small <- function(k) ifelse(n_sites - k - 1 > 0, 2 * k * (k + 1) / (n_sites - k - 1), Inf)
tab <- data.frame(cand[ok, c("name", "p_formula", "psi_formula")], K = K, logLik = ll, AIC = -2 * ll + 2 * K,
                  AICc = -2 * ll + 2 * K + small(K), row.names = NULL)
if (use_q) tab$QAICc <- -2 * ll / c_hat + 2 * (K + 1) + small(K + 1)
crit <- if (use_q) tab$QAICc else tab$AICc
if (all(is.infinite(crit))) fail("Too few sites (%d) for these models.", n_sites)
tab$delta  <- crit - min(crit)
tab$weight <- exp(-tab$delta / 2) / sum(exp(-tab$delta / 2))
tab <- tab[order(tab$delta), ]
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
write.csv(tab, file.path(output_dir, "model_selection_table.csv"), row.names = FALSE)
log_info("Model selection:\n%s", paste(capture.output(print(tab, digits = 4, row.names = FALSE)), collapse = "\n"))
best_name <- tab$name[1]; best <- fits[[best_name]]
rivals <- tab$name[tab$delta < 2][-1]
if (length(rivals)) log_warn("Models within 2 units of the best: %s. Do not report '%s' as the only supported model.", paste(rivals, collapse = ", "), best_name)

# ── 7. Effects and predictions from the best model ────────────────────────────
log_step(7, sprintf("Estimates from the best model: %s", best_name))
z <- qnorm(0.975)
effects <- do.call(rbind, lapply(c(occupancy = "state", detection = "det"), function(type) {
  b <- coef(best, type = type); se <- sqrt(diag(vcov(best, type = type))) * inflate
  term <- sub("^(psi|p)\\((.*)\\)$", "\\2", names(b))
  sc_of <- function(what) vapply(term, function(t) if (is.null(scaling[[t]])) NA_real_ else scaling[[t]][[what]], 0)
  data.frame(model = best_name, submodel = c(state = "occupancy", det = "detection")[[type]], term = term,
             estimate_logit = b, SE = se, lower95 = b - z * se, upper95 = b + z * se,
             odds_ratio = exp(b), odds_lower95 = exp(b - z * se), odds_upper95 = exp(b + z * se),
             covariate_mean = sc_of("mean"), covariate_sd = sc_of("sd"), row.names = NULL)
}))
write.csv(effects, file.path(output_dir, "covariate_effects.csv"), row.names = FALSE)

estimates <- function(type) {
  e <- predict(best, type = type)
  eta <- qlogis(e$Predicted); half <- z * inflate * e$SE / (e$Predicted * (1 - e$Predicted))   # delta method
  data.frame(Predicted = e$Predicted, SE = e$SE * inflate, lower = plogis(eta - half), upper = plogis(eta + half))
}
psi_tab <- cbind(site = rownames(dh), detected = as.integer(rowSums(dh, na.rm = TRUE) > 0), estimates("state"))
p_tab   <- cbind(site = rep(rownames(dh), each = ncol(dh)), occasion = rep(colnames(dh), n_sites), estimates("det"))
write.csv(psi_tab, file.path(output_dir, "occupancy_estimates.csv"), row.names = FALSE)
write.csv(p_tab,   file.path(output_dir, "detection_estimates.csv"), row.names = FALSE)
psi_mean <- mean(psi_tab$Predicted); p_mean <- mean(p_tab$Predicted, na.rm = TRUE)
visits   <- ceiling(log(0.05) / log(1 - p_mean))
log_info("Mean occupancy: %.3f (naive %.3f) | Mean detection: %.3f", psi_mean, naive, p_mean)

writeLines(enc2utf8(c(
  "# Occupancy goodness-of-fit report", "",
  sprintf("- Model tested: `%s` (the most complex candidate), p %s, psi %s", global_name, cand$p_formula[global_i], cand$psi_formula[global_i]),
  sprintf("- Test: MacKenzie and Bailey (2004), parametric bootstrap, %d simulations, seed %d", length(chi_sim), seed),
  sprintf("- Chi-square: %.2f; p = %.3f; c-hat = %.2f", chi_obs, gof_p, c_hat),
  sprintf("- Reading: %s", if (c_hat > 4) "the model does not describe the data; do not rely on the estimates" else
    if (use_q) "overdispersion; models ranked by QAICc and standard errors multiplied by sqrt(c-hat)" else
    if (gof_p < 0.05) "some lack of fit, but c-hat is at most 1.5, so AICc was kept" else "no evidence of lack of fit"),
  "", "## Best model", "",
  sprintf("- `%s` (weight %.2f)%s", best_name, tab$weight[1],
          if (length(rivals)) paste0("; also supported (delta < 2): ", paste0("`", rivals, "`", collapse = ", ")) else ""),
  if (exploratory) "- **Exploratory:** candidates were generated automatically, not from prior hypotheses",
  sprintf("- Mean occupancy %.3f (naive %.3f); mean detection per visit %.3f", psi_mean, naive, p_mean),
  sprintf("- Visits without detection needed for 95%% confidence of absence: %d", visits)
)), file.path(output_dir, "gof_report.md"), useBytes = TRUE)
write_run_metadata(output_dir, "occupancy_analysis.R",
  inputs = list(detection_history = dh_file, site_covariates = sc_file, candidate_models = cand_file, obs_covariates = obs_file),
  parameters = list(sites = n_sites, occasions = ncol(dh), candidate_models = as.list(setNames(paste(cand$p_formula, cand$psi_formula), cand$name)),
                    models_fitted = names(fits)[ok], scaling = lapply(scaling, as.list), criterion = if (use_q) "QAICc" else "AICc",
                    c_hat = c_hat, best_model = best_name, nsim = nsim, seed = seed),
  packages = "unmarked")
log_info("Outputs written to: %s", output_dir)
