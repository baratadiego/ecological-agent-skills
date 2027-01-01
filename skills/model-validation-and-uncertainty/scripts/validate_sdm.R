# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript validate_sdm.R <predictions_csv> <output_dir>
# Compute AUC, TSS, Boyce index and calibration for SDM predictions
# Same formulas as validation_common.py. Requires: dplyr, ggplot2

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "model-validation-and-uncertainty"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

suppressPackageStartupMessages({
  library(dplyr)
  library(ggplot2)
})

args       <- commandArgs(trailingOnly = TRUE)
pred_file  <- ifelse(length(args) >= 1, args[1], "outputs/predictions.csv")
output_dir <- ifelse(length(args) >= 2, args[2], "outputs/validation")

log_step(1, "Validate inputs")
if (!file.exists(pred_file)) {
  log_error(
    "Failed in validate inputs: predictions file not found: %s\nProbable cause: incorrect path or model has not yet generated predictions\nCheck: the predictions_csv argument and that the model has been fitted\nPrevious skill: species-distribution-modelling",
    pred_file
  )
  stop("Predictions file not found.")
}

dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)

log_step(2, "Load predictions data")
tryCatch({
  dat <- read.csv(pred_file)
}, error = function(e) {
  log_error(
    "Failed in load data: %s\nProbable cause: CSV malformado ou insufficient permissions\nCheck: encoding e estrutura do arquivo de predicoes\nPrevious skill: species-distribution-modelling",
    conditionMessage(e)
  )
  stop(e)
})

if (!all(c("observed", "predicted") %in% names(dat))) {
  log_error(
    "Failed in validate columns: required columns missing. Esperado: 'observed', 'predicted'. Encontrado: %s\nProbable cause: CSV header nao padronizado\nCheck: que o arquivo tem colunas 'observed' (0/1) e 'predicted' (probabilidade)\nPrevious skill: species-distribution-modelling",
    paste(names(dat), collapse = ", ")
  )
  stop("Required columns 'observed' and 'predicted' not found.")
}

complete <- !is.na(dat$observed) & !is.na(dat$predicted)
if (!all(complete)) {
  log_warn("%d rows with missing values were left out.", sum(!complete))
  dat <- dat[complete, ]
}
if (!all(dat$observed %in% c(0, 1))) stop("Column 'observed' must hold only 0 and 1.")
p <- as.numeric(dat$predicted)
p1 <- p[dat$observed == 1]; p0 <- p[dat$observed == 0]
if (length(p1) == 0 || length(p0) == 0) stop("Both presences (1) and absences or background (0) are needed.")
log_info("Presences: %d | Absences or background: %d", length(p1), length(p0))
if (min(length(p1), length(p0)) < 10) log_warn("Fewer than 10 records in one class: the metrics are very uncertain.")

log_step(3, "Compute metrics")
log_decision("threshold_method", "MaxTSS", "maximises sensitivity + specificity")

# AUC: chance that a presence gets a higher value than an absence; ties count half
auc <- (sum(rank(p)[dat$observed == 1]) - length(p1) * (length(p1) + 1) / 2) / (length(p1) * length(p0))

# TSS at every cut-off (value >= cut-off = presence)
cuts <- sort(unique(p))
tss <- findInterval(cuts, sort(p0), left.open = TRUE) / length(p0) - findInterval(cuts, sort(p1), left.open = TRUE) / length(p1)
best_tss <- max(tss); best_thresh <- cuts[which.max(tss)]

# Continuous Boyce index (Hirzel et al. 2006): 101 windows, each a tenth of the range wide
boyce <- NA_real_
width <- diff(range(p)) / 10
if (width > 0) {
  start <- seq(min(p), min(p) + 9 * width, length.out = 101)
  share <- function(v) vapply(start, function(s) mean(v >= s & v <= s + width), numeric(1))
  f1 <- share(p1); f0 <- share(p0); ok <- f0 > 0
  ratio <- f1[ok] / f0[ok]; keep <- c(TRUE, diff(ratio) != 0)
  if (sum(keep) >= 3) boyce <- suppressWarnings(cor(ratio[keep], start[ok][keep], method = "spearman"))
}

# Slope and intercept of logit(observed) on logit(predicted): 1 and 0 when the probabilities are right
slope <- intercept <- NA_real_
if (any(p < 0 | p > 1)) {
  log_warn("Predictions outside [0, 1] are not probabilities: calibration was not computed.")
} else if (width > 0) {
  x <- qlogis(pmin(pmax(p, 1e-6), 1 - 1e-6))
  m <- suppressWarnings(glm(dat$observed ~ x, family = binomial(), control = glm.control(maxit = 100)))
  separated <- min(tapply(x, dat$observed, max)) < max(tapply(x, dat$observed, min))
  if (m$converged && !separated) { intercept <- coef(m)[[1]]; slope <- coef(m)[[2]] }
}
log_info("AUC %.4f | maximum TSS %.4f at %.4g | Boyce %.3f | calibration slope %.3f, intercept %.3f",
         auc, best_tss, best_thresh, boyce, slope, intercept)
if (auc < 0.7) log_warn("AUC = %.3f is below 0.70: poor discrimination.", auc)
log_info("The maximum TSS was chosen on these same data, so it is optimistic. If the zeros are background points, calibration has no meaning: prefer the Boyce index.")

log_step(4, "Save performance metrics")
metrics <- data.frame(
  metric = c("AUC-ROC", "MaxTSS", "Threshold_MaxTSS", "Boyce", "Calibration_slope", "Calibration_intercept"),
  value  = c(round(c(auc, best_tss), 4), signif(best_thresh, 6), round(c(boyce, slope, intercept), 4))
)
write.csv(metrics, file.path(output_dir, "performance_metrics.csv"), row.names = FALSE)

log_step(5, "Generate calibration plot")
tryCatch({
  dat$bin <- cut(dat$predicted, breaks = seq(0, 1, by = 0.1), include.lowest = TRUE)
  cal <- dat |>
    filter(!is.na(bin)) |>
    group_by(bin) |>
    summarise(mean_pred = mean(predicted), obs_rate = mean(observed), n = n(), .groups = "drop")

  p_cal <- ggplot(cal, aes(x = mean_pred, y = obs_rate)) +
    geom_abline(slope = 1, intercept = 0, linetype = "dashed", colour = "grey50") +
    geom_point(aes(size = n), colour = "#2166ac") +
    geom_line(colour = "#2166ac") +
    scale_size_area(max_size = 8) +
    labs(title = "Calibration Plot", x = "Mean Predicted Probability", y = "Observed Rate",
         size = "n") +
    theme_bw()
  ggsave(file.path(output_dir, "calibration_plot.png"), p_cal, width = 6, height = 5, dpi = 150)
  log_info("Calibration plot written.")
}, error = function(e) {
  log_error(
    "Failed in calibration plot: %s\nProbable cause: insufficient data por bin ou valores extremos de predicao\nCheck: distribuicao dos valores preditos e number oe registros\nPrevious skill: model-validation-and-uncertainty (metrics computation)",
    conditionMessage(e)
  )
  stop(e)
})
