# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript export_session.R <commands_file> <results_dir> <report_dir> [title]
#
# Turns a finished analysis into a package that another person can run again. Same idea as
# the "Reproduce" component of Wallace (Kass et al. 2018, doi:10.1111/2041-210X.12945).
#
#   commands_file  the commands of the analysis, one per line (a shell script works). A comment
#                  above a command becomes its description. Run this script from the folder
#                  where the commands were run.
#   results_dir    folder with the results, and with the run_metadata.json of the SDM and
#                  occupancy scripts
#   report_dir     folder for the package; must be inside the current folder
#
# Outputs: analysis.Rmd, metadata.csv, packages.bib, checksums.csv, recorded/
# To run the analysis again: Rscript -e 'rmarkdown::render("<report_dir>/analysis.Rmd")'
# Requires: jsonlite, knitr; rmarkdown and pandoc to render

SKILL_NAME <- "reproducible-ecology-pipeline"
.log_ts   <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info  <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn  <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error <- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
fail <- function(...) { log_error(...); stop(sprintf(...), call. = FALSE) }
suppressPackageStartupMessages({ library(jsonlite); library(knitr) })

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 3) fail("Usage: Rscript export_session.R <commands_file> <results_dir> <report_dir> [title]")
commands_file <- args[1]; results_dir <- sub("/+$", "", args[2]); report_dir <- sub("/+$", "", args[3])
title <- if (length(args) >= 4) args[4] else "Analysis"
if (!file.exists(commands_file)) fail("Commands file not found: %s", commands_file)
if (!dir.exists(results_dir)) fail("Results folder not found: %s. Run the analysis first.", results_dir)
dir.create(report_dir, recursive = TRUE, showWarnings = FALSE)
root <- normalizePath(".", "/"); full <- normalizePath(report_dir, "/")
if (!startsWith(full, paste0(root, "/"))) fail("report_dir must be inside the current folder: %s", report_dir)
up <- paste(rep("..", length(strsplit(substring(full, nchar(root) + 2), "/")[[1]])), collapse = "/")

# ── 1. Commands ───────────────────────────────────────────────────────────────
txt <- trimws(readLines(commands_file, warn = FALSE, encoding = "UTF-8"))
steps <- list(); note <- character(); part <- character()
for (l in txt) {
  if (length(part) == 0 && startsWith(l, "#!")) next
  if (length(part) == 0 && startsWith(l, "#")) { note <- c(note, trimws(sub("^#+", "", l))); next }
  if (length(part) == 0 && l == "") { note <- character(); next }
  if (endsWith(l, "\\")) { part <- c(part, trimws(sub("\\\\$", "", l))); next }
  cmd <- paste(c(part, l), collapse = " "); part <- character()
  if (!grepl("^(set|cd) |^export_session|export_session\\.R", cmd)) {
    steps[[length(steps) + 1]] <- list(note = paste(note[nzchar(note)], collapse = " "), cmd = cmd)
  }
  note <- character()
}
if (length(steps) == 0) fail("No command found in %s", commands_file)
if (any(grepl("^cd ", txt))) log_warn("'cd' lines are left out: the package runs every command from this folder.")
log_info("Commands: %d", length(steps))

# ── 2. Settings that the scripts recorded ─────────────────────────────────────
meta_files <- list.files(results_dir, "^run_metadata\\.json$", recursive = TRUE, full.names = TRUE)
if (length(meta_files) == 0) log_warn("No run_metadata.json in %s: metadata.csv will hold no script settings.", results_dir)
metas <- lapply(meta_files, function(f) tryCatch(fromJSON(f), error = function(e) {
  fail("Could not read %s: %s. Run the script that writes it again.", f, conditionMessage(e))
}))
flat <- function(x, prefix = "") {
  if (!is.list(x)) return(data.frame(parameter = prefix, value = paste(format(x, digits = 10, trim = TRUE), collapse = ", ")))
  do.call(rbind, lapply(names(x), function(n) flat(x[[n]], if (prefix == "") n else paste0(prefix, ".", n))))
}
metadata <- do.call(rbind, c(
  list(data.frame(script = character(), parameter = character(), value = character())),
  lapply(metas, function(m) cbind(script = m$script, flat(m[setdiff(names(m), c("script", "packages"))]))),
  lapply(metas, function(m) cbind(script = m$script, flat(list(package = as.list(m$packages)))))))
write.csv(metadata, file.path(report_dir, "metadata.csv"), row.names = FALSE)

# ── 3. Citations of the packages ──────────────────────────────────────────────
bib <- file.path(report_dir, "packages.bib")
of <- function(lang) unique(unlist(lapply(metas, function(m) if (identical(m$language, lang)) names(m$packages))))
r_pkgs <- of("R"); have <- vapply(r_pkgs, requireNamespace, NA, quietly = TRUE)
if (any(!have)) log_warn("Not installed here, so not cited: %s", paste(r_pkgs[!have], collapse = ", "))
suppressWarnings(write_bib(c("base", "knitr", r_pkgs[have]), bib))
for (m in metas) if (identical(m$language, "Python")) for (n in names(m$packages)) {
  key <- paste0("Python-", n)
  if (!any(grepl(paste0("{", key, ","), readLines(bib), fixed = TRUE))) {
    cat(sprintf("\n@Manual{%s,\n  title = {%s: Python package},\n  note = {Version %s},\n  url = {https://pypi.org/project/%s/},\n}\n",
                key, n, m$packages[[n]], n), file = bib, append = TRUE)
  }
}

# ── 4. Files: checksums, and a copy of the tables to compare with ─────────────
words <- gsub("^[\"']|[\"']$", "", unlist(strsplit(vapply(steps, `[[`, "", "cmd"), "[[:space:]]+")))
words <- sub("^--[^=]+=", "", words)
used  <- unique(c(words[file.exists(words) & !dir.exists(words)],
                  unlist(lapply(metas, function(m) unlist(m$inputs))), commands_file))
used  <- used[file.exists(used) & !startsWith(used, paste0(results_dir, "/"))]
out   <- setdiff(list.files(results_dir, recursive = TRUE, full.names = TRUE), meta_files)
out   <- out[!startsWith(normalizePath(out, "/"), paste0(full, "/"))]
write.csv(data.frame(role = rep(c("used", "result"), c(length(used), length(out))), file = c(used, out),
                     md5 = unname(tools::md5sum(c(used, out)))),
          file.path(report_dir, "checksums.csv"), row.names = FALSE)
tables <- out[grepl("\\.csv$", out)]
unlink(file.path(report_dir, "recorded"), recursive = TRUE)
for (f in tables) {
  to <- file.path(report_dir, "recorded", substring(f, nchar(results_dir) + 2))
  dir.create(dirname(to), recursive = TRUE, showWarnings = FALSE); file.copy(f, to)
}
log_info("Files used: %d | Results: %d, of which %d tables", length(used), length(out), length(tables))
if (length(tables) == 0) log_warn("No CSV in %s: running the package again cannot confirm the numbers.", results_dir)

# ── 5. R Markdown ─────────────────────────────────────────────────────────────
q <- function(x) encodeString(x, quote = '"')
writeLines(enc2utf8(c(
  "---", paste("title:", q(title)), "output: html_document", "bibliography: packages.bib", "nocite: '@*'", "---", "",
  "```{r setup, include=FALSE}",
  sprintf("knitr::opts_knit$set(root.dir = normalizePath(file.path(dirname(knitr::current_input(dir = TRUE)), %s)))", q(up)),
  "```", "",
  "```{r functions, include=FALSE}",
  sprintf("report_dir <- %s; results_dir <- %s", q(report_dir), q(results_dir)),
  "run <- function(cmd) {",
  "  log <- suppressWarnings(system(paste(cmd, '2>&1'), intern = TRUE))",
  "  if (!is.null(attr(log, 'status'))) stop('The command failed:\\n', paste(tail(log, 30), collapse = '\\n'))",
  "  cat(tail(log, 5), sep = '\\n')",
  "}",
  "```", "",
  "This file runs the analysis again, from the commands and settings that were recorded, and compares the new numbers",
  "with the recorded ones. It writes over the results folder.", "",
  "# Settings", "",
  "```{r settings, echo=FALSE}", "knitr::kable(read.csv(file.path(report_dir, 'metadata.csv')))", "```", "",
  "# Steps", "",
  unlist(lapply(seq_along(steps), function(i) c(
    sprintf("## Step %d", i), "", steps[[i]]$note, "",
    sprintf("```{r step-%d}", i), sprintf("run(%s)", q(steps[[i]]$cmd)), "```", ""))),
  "# Check", "",
  "Files used by the analysis. A file that changed explains a difference in the numbers.", "",
  "```{r files, echo=FALSE}",
  "f <- subset(read.csv(file.path(report_dir, 'checksums.csv')), role == 'used')",
  "now <- unname(tools::md5sum(f$file))",
  "f$status <- ifelse(is.na(now), 'MISSING', ifelse(now == f$md5, 'same', 'CHANGED'))",
  "knitr::kable(f[c('file', 'status')], row.names = FALSE)", "```", "",
  "Tables of results, against the recorded ones (relative tolerance 1e-6).", "",
  "```{r numbers, echo=FALSE}",
  "tabs <- list.files(file.path(report_dir, 'recorded'), recursive = TRUE)",
  "same <- vapply(tabs, function(t) {",
  "  new <- file.path(results_dir, t)",
  "  if (!file.exists(new)) return('MISSING')",
  "  eq <- all.equal(read.csv(file.path(report_dir, 'recorded', t)), read.csv(new), tolerance = 1e-6)",
  "  if (isTRUE(eq)) 'same' else paste('DIFFERENT:', eq[1])",
  "}, '')",
  "knitr::kable(data.frame(table = tabs, status = unname(same)))",
  "if (any(same != 'same')) stop('The numbers differ from the recorded ones: ', paste(tabs[same != 'same'], same[same != 'same'], collapse = '; '))",
  "```", "",
  "# Software", "",
  "```{r software, echo=FALSE}", "sessionInfo()", "```", "", "# References", "")),
  file.path(report_dir, "analysis.Rmd"), useBytes = TRUE)
log_info("Package written to: %s", report_dir)
log_info("To run it again: Rscript -e 'rmarkdown::render(\"%s/analysis.Rmd\")'", report_dir)
