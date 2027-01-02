# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: not run directly; sourced by run_ensemble_sdm.R, predict_distribution.R
# and project_scenarios.R, so that fitting and projection use the same rules.

`%||%` <- function(a, b) if (!is.null(a)) a else b

THRESHOLD_METHODS <- c("P10", "MTP", "MaxTSS")

# 'Panthera_onca' and, without authorship, 'Panthera onca (Linnaeus, 1758)' -> 'panthera onca'
species_key <- function(name, authorship = TRUE) {
  name <- trimws(gsub("[_[:space:]]+", " ", ifelse(is.na(name), "", as.character(name))))
  if (authorship) name <- sub("^(\\S+ [^.]+?) (?:\\(|[A-Z][\\w.'-]).*$", "\\1", name, perl = TRUE)
  tolower(name)
}

# Rows of the species to model. Uses the column species, or else scientificName (also as
# scientific_name, in any case). If it has more than one species, keeps `wanted` with its subspecies,
# and stops if that is absent or not found. A genus alone does not select its species.
# Same rule as select_species() in sdm_common.py.
select_species <- function(occ, wanted = NULL) {
  wanted <- unlist(wanted)
  if (length(wanted) > 1) stop("only one species per run, not: ", paste(wanted, collapse = ", "), call. = FALSE)
  if (length(wanted) == 1 && (is.na(wanted) || wanted == "")) wanted <- NULL
  plain <- tolower(gsub("_", "", names(occ)))
  cols <- names(occ)[c(which(plain == "species"), which(plain == "scientificname"))]
  col <- Filter(function(v) any(!is.na(occ[[v]])), cols)[1]
  if (is.na(col)) return(occ)
  keys <- species_key(occ[[col]], tolower(col) != "species")
  found <- setdiff(unique(keys), ""); found <- found[order(nchar(found))]
  rows_of <- function(key) keys == key | (grepl(" ", key) & startsWith(keys, paste0(key, " ")))
  asked <- if (is.null(wanted)) character(0) else c(species_key(wanted, FALSE), species_key(wanted))
  chosen <- Filter(function(k) any(rows_of(k)), asked)
  if (length(found) < 2) {
    if (length(found) == 1 && length(asked) > 0 && length(chosen) == 0) {
      log_warn("'%s' in the parameters is not the species of the file ('%s')", wanted, occ[[col]][match(found, keys)])
    }
    return(occ)
  }
  if (length(chosen) == 0) {
    # One species and its subspecies need no choice
    if (is.null(wanted) && grepl(" ", found[1]) && all(rows_of(found[1]) | keys == "")) return(occ)
    listed <- sort(unique(as.character(occ[[col]][keys != ""])))
    msg <- sprintf("%s in a file with several: %s%s",
                   if (is.null(wanted)) "no species was chosen" else sprintf("'%s' was not found", wanted),
                   paste(utils::head(listed, 20), collapse = ", "), if (length(listed) > 20) ", ..." else "")
    stop(msg, call. = FALSE)
  }
  keep <- rows_of(chosen[1])
  log_info("species '%s': %d rows used, %d ignored (other species or no name)", wanted, sum(keep), sum(!keep))
  occ[keep, , drop = FALSE]
}

compute_auc <- function(pred_1, pred_0) {
  n1 <- length(pred_1); n0 <- length(pred_0)
  if (n1 == 0 || n0 == 0) return(NA_real_)
  r <- rank(c(pred_1, pred_0))
  (sum(r[seq_len(n1)]) - n1 * (n1 + 1) / 2) / (as.numeric(n1) * n0)
}

# Highest TSS over all cut-offs, and the cut-off that gives it (value >= cut-off = suitable)
max_tss <- function(pred_1, pred_0) {
  if (length(pred_1) == 0 || length(pred_0) == 0) return(c(tss = NA_real_, threshold = NA_real_))
  th  <- sort(unique(c(pred_1, pred_0)))
  tss <- (1 - ecdf(pred_1)(th) + vapply(th, function(t) mean(pred_1 == t), 0)) +
         (ecdf(pred_0)(th) - vapply(th, function(t) mean(pred_0 == t), 0)) - 1
  c(tss = max(tss), threshold = th[which.max(tss)])
}

# MTP: lowest suitability at a presence. P10: leaves out the lowest 10%. Give predictions for points that the model
# was not fitted to: BRT and RF memorise the training presences, so a threshold from them leaves out most new ones.
presence_thresholds <- function(pred_1, pred_0) {
  c(P10 = unname(quantile(pred_1, 0.10)), MTP = min(pred_1),
    MaxTSS = unname(max_tss(pred_1, pred_0)["threshold"]))
}

predict_algo <- function(model, newdata) {
  out <- if (inherits(model, "maxnet")) {
    requireNamespace("maxnet"); predict(model, newdata, type = "cloglog")
  } else if (inherits(model, "gbm")) {
    requireNamespace("gbm"); predict(model, newdata, n.trees = model$n.trees, type = "response")
  } else if (inherits(model, "randomForest")) {
    requireNamespace("randomForest"); predict(model, newdata, type = "prob")[, "1"]
  } else {
    stop("Unsupported model class: ", paste(class(model), collapse = "/"))
  }
  as.numeric(out)
}

# Loss of AUC when one predictor is shuffled, per algorithm: mean of 5 shuffles, as in sdm_pipeline.py.
permutation_importance <- function(models, df, n_repeats = 5) {
  auc <- function(m, d) { s <- predict_algo(m, d[, -1, drop = FALSE]); compute_auc(s[d$pa == 1], s[d$pa == 0]) }
  do.call(rbind, lapply(names(models), function(a) {
    full <- auc(models[[a]], df)
    data.frame(variable = names(df)[-1], algorithm = a, importance = vapply(names(df)[-1], function(v) {
      full - mean(replicate(n_repeats, { d <- df; d[[v]] <- sample(d[[v]]); auc(models[[a]], d) }))
    }, 0), row.names = NULL)
  }))
}

# Layer names that R formulas accept: CHELSA_bio1_1981-2010_V.2.1 has a hyphen.
valid_names <- function(x) {
  ok <- make.names(x, unique = TRUE)
  if (any(ok != x)) log_info("Layer names changed for R: %s", paste(x[ok != x], "->", ok[ok != x], collapse = "; "))
  ok
}

# Weighted mean across algorithms; weights are matched by name.
combine_predictions <- function(pred_mat, weights) {
  w <- weights[colnames(pred_mat)]
  as.numeric(pred_mat %*% (w / sum(w)))
}

predict_ensemble <- function(models, weights, newdata) {
  combine_predictions(vapply(models, predict_algo, numeric(nrow(newdata)), newdata = newdata) |>
                        matrix(ncol = length(models), dimnames = list(NULL, names(models))), weights)
}

# Suitability (weighted mean) and between-algorithm SD for a predictor stack.
predict_ensemble_raster <- function(models, weights, stk) {
  layers <- terra::rast(lapply(models, function(m) {
    terra::predict(stk, m, fun = function(model, data, ...) predict_algo(model, data), na.rm = TRUE)
  }))
  names(layers) <- names(models)
  w <- weights[names(models)]; w <- w / sum(w)
  mean_r <- sum(layers * w)
  list(mean = mean_r,
       sd = if (length(models) > 1) terra::app(layers, sd) else mean_r * 0)
}

# Area in km2 from the true area of each cell, whatever the CRS or latitude.
suitable_area <- function(suitability, binary) {
  cell <- terra::cellSize(suitability, unit = "km", mask = TRUE)
  total <- terra::global(cell, "sum", na.rm = TRUE)[1, 1]
  suit  <- terra::global(cell * binary, "sum", na.rm = TRUE)[1, 1]
  list(total_km2 = total, suitable_km2 = suit, pct = 100 * suit / total)
}

# MESS (Elith et al. 2010): below 0 = at least one predictor is outside the training range.
mess_values <- function(newdata, reference) {
  sim <- vapply(names(reference), function(v) {
    p <- newdata[[v]]; ref <- sort(reference[[v]]); lo <- ref[1]; hi <- ref[length(ref)]
    f <- 100 * findInterval(p, ref, left.open = TRUE) / length(ref)
    span <- max(hi - lo, .Machine$double.eps)
    ifelse(f == 0, 100 * (p - lo) / span,
           ifelse(f <= 50, 2 * f, ifelse(f < 100, 2 * (100 - f), 100 * (hi - p) / span)))
  }, numeric(nrow(newdata)))
  sim <- matrix(sim, nrow = nrow(newdata))
  do.call(pmin, as.data.frame(sim))
}

mess_raster <- function(stk, reference) {
  terra::predict(stk[[names(reference)]], list(ref = reference),
                 fun = function(model, data, ...) mess_values(as.data.frame(data), model$ref),
                 na.rm = TRUE)
}

# n random raster cells with data, as x/y. Cells are drawn in proportion to their true
# area, so a longitude/latitude grid does not get extra points at high latitudes.
sample_background <- function(stack, n) {
  ok <- which(stats::complete.cases(terra::values(stack)))
  if (length(ok) <= n) return(setNames(as.data.frame(terra::xyFromCell(stack, ok)), c("x", "y")))
  area <- terra::values(terra::cellSize(stack[[1]], unit = "km"))[ok]
  setNames(as.data.frame(terra::xyFromCell(stack, sample(ok, n, prob = area))), c("x", "y"))
}

# Square blocks assigned to folds so that presences, then background, are spread evenly.
# Same rule as spatial_blocks() in sdm_common.py.
own_spatial_blocks <- function(x_km, y_km, pa, k, size_km) {
  block <- paste(floor((x_km - min(x_km)) / size_km), floor((y_km - min(y_km)) / size_km))
  n_pres <- tapply(pa, block, sum); n_all <- tapply(pa, block, length)
  if (sum(n_pres > 0) < k) {
    stop(sprintf("only %d blocks of %.0f km hold presences; %d folds need at least %d",
                 sum(n_pres > 0), size_km, k, k))
  }
  ord <- order(-n_pres, -n_all, names(n_pres))
  fold_of <- setNames(integer(length(ord)), names(n_pres)[ord])
  pres <- tot <- numeric(k)
  for (b in names(fold_of)) {
    f <- if (n_pres[b] > 0) order(pres, tot)[1] else which.min(tot)
    fold_of[b] <- f; pres[f] <- pres[f] + n_pres[b]; tot[f] <- tot[f] + n_all[b]
  }
  unname(fold_of[block])
}

# Block size to use: the requested one, or a smaller one if it cannot give 2 blocks per fold.
usable_block_size <- function(x_km, y_km, k, requested_km) {
  n_blocks <- length(unique(paste(floor((x_km - min(x_km)) / requested_km),
                                  floor((y_km - min(y_km)) / requested_km))))
  if (n_blocks >= 2 * k) return(requested_km)
  sqrt(diff(range(x_km)) * diff(range(y_km)) / (4 * k))
}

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
