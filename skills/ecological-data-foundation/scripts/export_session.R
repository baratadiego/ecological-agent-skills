# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript export_session.R <commands_file> <results_dir> <report_dir> [title]
#
# Turns a finished analysis into a package that another person can run again. Same idea as
# the "Reproduce" component of Wallace (Kass et al. 2018, doi:10.1111/2041-210X.12945).
#
#   commands_file  shell script with the commands of the analysis. It is run as one bash script, which
#                  stops at the first error, also inside a pipe. Lines that call export_session.R or
#                  render its analysis.Rmd are left out. Run this script from the folder where the commands were run.
#   results_dir    folder with the results, and with the run_metadata.json of the SDM and occupancy
#                  scripts. Only results: the new run starts with this folder empty.
#   report_dir     folder for the package; inside the current folder and outside results_dir
#
# Outputs: analysis.Rmd, commands.sh, metadata.csv, packages.bib, checksums.csv, checksums.md5, recorded/
# To run the analysis again: Rscript -e 'rmarkdown::render("<report_dir>/analysis.Rmd")'
#   It fails when a command fails, a result is not written again or a number differs. It adds
#   rerun_check.csv, rerun.log and rerun/ (new results) to report_dir; results_dir is left as it was.
# To check the files: md5sum -c <report_dir>/checksums.md5
# Requires: bash, jsonlite, knitr; rmarkdown and pandoc to render

SKILL_NAME <- "ecological-data-foundation"
.log_ts   <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info  <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn  <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error <- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
fail <- function(...) { log_error(...); stop(sprintf(...), call. = FALSE) }
suppressPackageStartupMessages({ library(jsonlite); library(knitr) })

if (!l10n_info()$`UTF-8`) invisible(suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8")))   # for file names with accents
args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 3) fail("Usage: Rscript export_session.R <commands_file> <results_dir> <report_dir> [title]")
commands_file <- args[1]; results_dir <- args[2]; report_dir <- sub("/+$", "", args[3])
title <- if (length(args) >= 4) args[4] else "Analysis"
root <- normalizePath(".", "/")
# Path as seen from the current folder, when the file is inside it
rel <- function(x) { x <- normalizePath(x, "/"); ifelse(startsWith(x, paste0(root, "/")), substring(x, nchar(root) + 2), x) }
if (!file.exists(commands_file)) fail("Commands file not found: %s", commands_file)
if (!dir.exists(results_dir)) fail("Results folder not found: %s. Run the analysis first.", results_dir)
results_full <- normalizePath(results_dir, "/"); results_dir <- sub("^(\\./+)+", "", sub("/+$", "", results_dir))
if (startsWith(results_dir, "/")) results_dir <- rel(results_dir)
if (startsWith(commands_file, "/")) commands_file <- rel(commands_file)
kept <- file.path(dirname(results_full), paste0(".", basename(results_full), ".original"))
if (dir.exists(kept)) fail("A new run was interrupted. The original results are in %s: move them back to %s first.", kept, results_dir)
dir.create(report_dir, recursive = TRUE, showWarnings = FALSE)
full <- normalizePath(report_dir, "/")
if (!startsWith(full, paste0(root, "/"))) fail("report_dir must be inside the current folder: %s", report_dir)
if (startsWith(paste0(full, "/"), paste0(results_full, "/"))) fail("report_dir must be outside results_dir: %s", report_dir)
report_dir <- rel(report_dir)
up <- paste(rep("..", length(strsplit(report_dir, "/")[[1]])), collapse = "/")

# ── 1. Commands ───────────────────────────────────────────────────────────────
txt <- sub("^\ufeff", "", readLines(commands_file, warn = FALSE, encoding = "UTF-8"))
is_note <- grepl("^[[:space:]]*#", txt)
group   <- cumsum(c(TRUE, !head(grepl("\\\\$", txt) & !is_note, -1)))[seq_along(txt)]   # lines joined by a final backslash
cmds    <- vapply(split(txt, group), function(x) trimws(paste(sub("\\\\$", "", x), collapse = " ")), "")
note    <- vapply(split(is_note, group), `[`, NA, 1)
own     <- c("export_session.R", file.path(report_dir, c("analysis.Rmd", "checksums.md5")))   # calls about the package itself
self    <- !note & Reduce(`|`, lapply(own, grepl, cmds, fixed = TRUE))
if (any(grepl("&&|;", gsub("\"[^\"]*\"|'[^']*'", "", cmds[self])))) fail("Put each call to export_session.R or analysis.Rmd on its own line in %s", commands_file)
drop <- self
for (i in which(self)) { j <- i - 1; while (j > 0 && note[j] && !startsWith(cmds[j], "#!")) { drop[j] <- TRUE; j <- j - 1 } }
code <- cmds[!note & !self & nzchar(cmds)]
if (!any(!grepl("^(set|cd) [^&;|]*$", code))) fail("No command found in %s", commands_file)
secret <- "(pwd|passw[a-z]*|token|secret|api[_-]?key)"
if (any(grepl(paste0("(", secret, "[A-Za-z_]*=|--[a-z_-]*", secret, " +)[\"']?[^$\"' -]"), code, ignore.case = TRUE))) {
  fail("%s holds a password or key, and the package is meant to be shared. Read it from an environment variable.", commands_file)
}
if (any(grepl("(^|[ =\"'])(/|~/|[A-Za-z]:[/\\\\])", code))) log_warn("The commands hold absolute paths: they will not work on another computer.")
sh <- file.path(report_dir, "commands.sh")
writeLines(enc2utf8(txt[!drop[match(group, names(cmds))]]), sh, useBytes = TRUE)
if (system2("bash", c("-n", shQuote(sh))) != 0) fail("%s is not a valid bash script without the calls to export_session.R and analysis.Rmd", commands_file)
if (startsWith(normalizePath(commands_file, "/"), paste0(results_full, "/"))) fail("%s must be outside results_dir, which a new run empties", commands_file)
log_info("Commands: %d", length(code))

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
rows <- function(m, x) { x <- flat(x); if (!is.null(x)) cbind(script = m$script, x) }
metadata <- do.call(rbind, c(
  list(data.frame(script = character(), parameter = character(), value = character())),
  lapply(metas, function(m) rows(m, m[setdiff(names(m), c("script", "packages"))])),
  lapply(metas, function(m) rows(m, list(package = as.list(m$packages))))))
hidden <- grepl(paste0(secret, "$"), metadata$parameter, ignore.case = TRUE) & !metadata$value %in% c("", "NULL", "NA")
if (any(hidden)) { metadata$value[hidden] <- "(not exported)"; log_warn("Passwords or keys left out of metadata.csv: %d", sum(hidden)) }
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
split_words <- function(x) tryCatch(scan(text = x, what = "", quote = "\"'", quiet = TRUE),
                                    error = function(e) strsplit(x, "[[:space:]]+")[[1]], warning = function(w) strsplit(x, "[[:space:]]+")[[1]])
words <- gsub("^[(\"']+|[);\"']+$", "", sub("^[A-Za-z_-]+=", "", unlist(lapply(code, split_words))))
words <- unique(words[nzchar(words)])
dirs  <- "."                                                  # folders that the commands enter with cd
for (l in regmatches(code, gregexpr("(^|[ (;&])cd +[^ ;&|)]+", code))) for (d in gsub("^.*cd +|[\"']", "", l)) {
  d <- file.path(dirs, d); dirs <- unique(c(dirs, d[dir.exists(d)]))
}
found <- c(words, as.vector(outer(dirs[-1], words, file.path)))
found <- found[file.exists(found) & !dir.exists(found)]
used  <- unique(c(found, unlist(lapply(metas, function(m) unlist(m$inputs))), commands_file))
used  <- used[file.exists(used)]
used  <- used[!duplicated(normalizePath(used, "/")) & !startsWith(normalizePath(used, "/"), paste0(results_full, "/"))]
inside <- startsWith(normalizePath(used, "/"), paste0(root, "/")); used[inside] <- rel(used[inside])
out   <- setdiff(list.files(results_dir, recursive = TRUE, full.names = TRUE), meta_files)
if (length(out) == 0) fail("No result in %s. Run the analysis first.", results_dir)
md5 <- unname(tools::md5sum(c(used, out)))
if (anyNA(md5)) fail("Could not read: %s", paste(c(used, out)[is.na(md5)], collapse = ", "))
write.csv(data.frame(role = rep(c("used", "result"), c(length(used), length(out))), file = c(used, out), md5 = md5),
          file.path(report_dir, "checksums.csv"), row.names = FALSE)
writeLines(enc2utf8(paste0(md5, "  ", c(used, out))), file.path(report_dir, "checksums.md5"), useBytes = TRUE)
tables <- out[grepl("\\.csv$", out, ignore.case = TRUE)]
unlink(file.path(report_dir, c("recorded", "rerun", "rerun_check.csv", "rerun.log")), recursive = TRUE)
for (f in tables) {
  to <- file.path(report_dir, "recorded", substring(f, nchar(results_dir) + 2))
  dir.create(dirname(to), recursive = TRUE, showWarnings = FALSE)
  if (!file.copy(f, to)) fail("Could not copy %s to %s", f, to)
}
log_info("Files used: %d | Results: %d, of which %d tables", length(used), length(out), length(tables))
if (length(tables) == 0) log_warn("No CSV in %s: running the package again cannot confirm the numbers.", results_dir)

# ── 5. R Markdown ─────────────────────────────────────────────────────────────
q <- function(x) encodeString(x, quote = '"')
rmd <- r"---(---
title: @TITLE@
output: html_document
bibliography: packages.bib
nocite: '@*'
---

```{r setup, include=FALSE}
if (!l10n_info()$`UTF-8`) invisible(suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8")))
knitr::opts_knit$set(root.dir = normalizePath(file.path(dirname(knitr::current_input(dir = TRUE)), @UP@)))
```

This file runs the analysis again, from the recorded commands, and compares the new results with the recorded ones.
The new run starts with an empty results folder, so that a result that no command writes is noticed. The original
results are then put back, and the new ones go to the folder `rerun` beside this file. Files that the commands write
outside the results folder are written over.

# Settings

```{r settings, echo=FALSE}
report_dir <- @REPORT@; results_dir <- @RESULTS@; commands_file <- @COMMANDS@
knitr::kable(read.csv(file.path(report_dir, "metadata.csv")))
```

# Commands

```{r commands, echo=FALSE, comment=NA}
cat(readLines(file.path(report_dir, "commands.sh"), encoding = "UTF-8"), sep = "\n")
```

# New run

```{r run}
files <- read.csv(file.path(report_dir, "checksums.csv"), encoding = "UTF-8")
log   <- file.path(report_dir, "rerun.log")
rerun <- file.path(report_dir, "rerun")
here  <- file.path(normalizePath(dirname(results_dir)), basename(results_dir))
if (dir.exists(here)) here <- normalizePath(here)
kept  <- file.path(dirname(here), paste0(".", basename(here), ".original"))
if (dir.exists(kept)) stop("A new run was interrupted. The original results are in ", kept, ": move them back to ", results_dir, " first.")
unlink(c(rerun, file.path(report_dir, "rerun_check.csv")), recursive = TRUE)

# The commands run from a copy beside the original file, so that they find their own folder
script <- file.path(dirname(commands_file), paste0(".rerun_", basename(commands_file)))
if (!file.copy(file.path(report_dir, "commands.sh"), script, overwrite = TRUE)) stop("Could not write ", script)
had_results <- dir.exists(here)
if (had_results && !file.rename(here, kept)) stop("Could not set the original results aside: ", here)
status <- tryCatch({
  dir.create(here)
  for (d in unique(dirname(files$file[files$role == "result"]))) dir.create(d, recursive = TRUE, showWarnings = FALSE)
  system2("bash", c("-e", "-o", "pipefail", shQuote(script)), stdout = log, stderr = log)
}, finally = {
  unlink(script)
  dir.create(rerun, recursive = TRUE, showWarnings = FALSE)
  if (dir.exists(here)) {
    moved <- file.copy(list.files(here, full.names = TRUE, all.files = TRUE, no.. = TRUE), rerun, recursive = TRUE)
    if (!all(moved)) warning("Some new results could not be copied to ", rerun)
    unlink(here, recursive = TRUE)
  }
  if (had_results && !file.rename(kept, here)) stop("The original results are safe in ", kept, ", but could not be moved back to ", results_dir)
})
tail_log <- if (file.exists(log)) tail(readLines(log, warn = FALSE), 30)
cat(tail_log, sep = "\n")
if (status != 0) stop("The command failed (exit code ", status, "). The results folder exists and is empty: keep input files elsewhere, and create folders with mkdir -p.\n",
                      paste(tail_log, collapse = "\n"))
```

# Check

Files used by the analysis. A file that changed explains a difference in the numbers.

```{r files, echo=FALSE}
used <- files[files$role == "used", ]
now  <- unname(tools::md5sum(used$file))
used$status <- ifelse(is.na(now), "MISSING", ifelse(now == used$md5, "same", "CHANGED"))
knitr::kable(used[c("file", "status")], row.names = FALSE)
```

Results, against the recorded ones. Each cell of a CSV table must be equal: text and whole numbers (counts, record
numbers) exactly, other numbers within a relative difference of 1e-6 (or 1e-15 in absolute value, for zeros). Other files are
only compared as a whole: "not compared" means that the file was written again with another content, and that nothing in
it was confirmed.

```{r numbers, echo=FALSE}
read_cells <- function(f) as.matrix(read.csv(f, colClasses = "character", na.strings = character(), check.names = FALSE, row.names = NULL))
compare <- function(old_file, new_file) {
  old <- read_cells(old_file); new <- read_cells(new_file)
  if (!identical(colnames(old), colnames(new))) return("the columns are not the same")
  if (nrow(old) != nrow(new)) return(sprintf("%d rows, recorded %d", nrow(new), nrow(old)))
  a <- suppressWarnings(as.numeric(old)); b <- suppressWarnings(as.numeric(new))
  whole <- grepl("^-?[0-9]+$", old) & grepl("^-?[0-9]+$", new)
  near <- !whole & is.finite(a) & is.finite(b) & abs(a - b) <= pmax(1e-6 * pmax(abs(a), abs(b)), 1e-15)
  bad <- which(!(old == new | near))
  if (length(bad) == 0) return("")
  i <- bad[1]
  sprintf("%d cells; first: column %s, row %d, recorded %s, now %s", length(bad), colnames(old)[col(old)[i]], row(old)[i], old[i], new[i])
}
results <- files[files$role == "result", ]
name    <- substring(results$file, nchar(results_dir) + 2)
check   <- do.call(rbind, lapply(seq_along(name), function(i) {
  new <- file.path(rerun, name[i]); detail <- ""
  status <- if (!file.exists(new)) {
    "NOT RECOMPUTED"
  } else if (identical(unname(tools::md5sum(new)), results$md5[i])) {
    "same"
  } else if (!grepl("\\.csv$", name[i], ignore.case = TRUE)) {
    "not compared"
  } else {
    detail <- tryCatch(compare(file.path(report_dir, "recorded", name[i]), new), error = conditionMessage)
    if (detail == "") "same" else "DIFFERENT"
  }
  data.frame(file = name[i], status = status, detail = detail)
}))
write.csv(check, file.path(report_dir, "rerun_check.csv"), row.names = FALSE)
knitr::kable(check)
say <- function(s) paste(trimws(paste(check$file, check$detail))[check$status == s], collapse = "; ")
problems <- c(
  if (any(check$status == "DIFFERENT")) paste("The numbers differ from the recorded ones:", say("DIFFERENT")),
  if (any(check$status == "NOT RECOMPUTED")) paste("Not recomputed, no command writes them:", say("NOT RECOMPUTED")),
  if (any(used$status == "MISSING")) paste("Files used by the analysis are missing:", paste(used$file[used$status == "MISSING"], collapse = "; ")))
if (length(problems)) stop(paste(problems, collapse = "\n"))
```

`r sum(grepl("\\.csv$", check$file, ignore.case = TRUE))` tables were computed again and have the recorded numbers.
`r sum(check$status == "not compared")` other files were not compared.

# Software

```{r software, echo=FALSE}
sessionInfo()
```

# References
)---"
for (v in list(c("@TITLE@", q(title)), c("@UP@", q(up)), c("@REPORT@", q(report_dir)), c("@RESULTS@", q(results_dir)),
               c("@COMMANDS@", q(commands_file)))) rmd <- sub(v[1], enc2utf8(v[2]), rmd, fixed = TRUE)
rmd <- strsplit(rmd, "\n")[[1]]
target <- file.path(report_dir, "analysis.Rmd")
if (file.exists(target) && !identical(readLines(target, warn = FALSE, encoding = "UTF-8"), rmd)) {
  old <- file.path(report_dir, format(Sys.time(), "analysis_before_%Y%m%d_%H%M%S.Rmd"))
  if (!file.rename(target, old)) fail("Could not keep the earlier %s", target)
  log_warn("analysis.Rmd was different (edited by hand, or made with other arguments): the earlier file is now %s", old)
}
writeLines(rmd, target, useBytes = TRUE)
log_info("Package written to: %s", report_dir)
log_info("To run it again: Rscript -e 'rmarkdown::render(\"%s/analysis.Rmd\")'", report_dir)
