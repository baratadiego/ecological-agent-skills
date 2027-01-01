# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# export_session.R: the package must run again, and must fail when a number differs, when a result is
# not computed again or when a command fails. The original results must survive in every case.
library(testthat)

es_root <- normalizePath(if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", ".."))
rscript <- file.path(R.home("bin"), "Rscript")
ok <- function(log) is.null(attr(log, "status"))
export <- function(...) suppressWarnings(system2(rscript,
  shQuote(c(file.path(es_root, "skills/ecological-data-foundation/scripts/export_session.R"), ...)), stdout = TRUE, stderr = TRUE))
render <- function() suppressWarnings(system2(rscript,
  c("-e", shQuote("rmarkdown::render('report/analysis.Rmd', quiet = TRUE)")), stdout = TRUE, stderr = TRUE))
needs <- function(...) for (p in c(...)) skip_if_not_installed(p)
needs_render <- function() { needs("jsonlite", "knitr", "rmarkdown"); skip_if_not(rmarkdown::pandoc_available()) }
status_of <- function(file) { x <- read.csv("report/rerun_check.csv"); x$status[x$file == file] }

# A small project. step.sh copies its input, so that the recorded and the new numbers are known exactly.
in_project <- function(code, commands = "bash step.sh in.csv out/a.csv", run = commands) {
  d <- tempfile("exp"); dir.create(file.path(d, "out"), recursive = TRUE); old <- setwd(d); on.exit(setwd(old))
  writeLines(c("set -e", 'cp "$1" "$2"'), "step.sh")
  writeLines(c("metric,value", "mean,5", "sd,2.738613"), "in.csv")
  writeLines(commands, "commands.sh"); writeLines(run, "run.sh")
  expect_equal(system2("bash", c("-e", "run.sh")), 0)
  force(code)
}

test_that("commands, settings, citations and checksums are exported", {
  needs("jsonlite", "knitr")
  in_project(commands = c("#!/usr/bin/env bash", "set -e", "", "# Average of the", "# values.", "bash step.sh \\", "  in.csv out/a.csv", "",
                          "# Pack the analysis.", "Rscript x/export_session.R commands.sh out deep/report"), run = "bash step.sh in.csv out/a.csv", {
    writeLines('{"script":"step.R","language":"R","parameters":{"a":{"b":0.5},"gbif_pwd":"hunter2"},"inputs":{"x":"in.csv"},"packages":{"stats":"4.0.0"}}',
               "out/run_metadata.json")
    log <- export("commands.sh", "out/", "deep/report", "My \"title\"")
    expect_true(ok(log), info = paste(log, collapse = "\n"))
    expect_equal(readLines("deep/report/commands.sh"), readLines("commands.sh")[1:8])
    m <- read.csv("deep/report/metadata.csv")
    expect_equal(m$value[m$parameter == "parameters.a.b"], "0.5")
    expect_false(any(grepl("hunter2", m$value)))
    sums <- read.csv("deep/report/checksums.csv")
    expect_setequal(sums$file, c("step.sh", "in.csv", "commands.sh", "out/a.csv"))
    expect_true(any(grepl("R-stats|R-base", readLines("deep/report/packages.bib"))))
    expect_true(file.exists("deep/report/recorded/a.csv"))
  })
})

test_that("checksums.md5 is read by md5sum -c, with spaces and accents in names", {
  needs("jsonlite", "knitr"); skip_if(Sys.which("md5sum") == "")
  dir <- "dados \u00e7\u00e3o"; file <- file.path(dir, "esp\u00e9cie 1.csv")
  cmd <- enc2utf8(sprintf('bash step.sh "%s" out/a.csv', file))
  in_project(commands = cmd, run = c(sprintf('mkdir "%s"; cp in.csv "%s"', dir, file), cmd), {
    expect_true(ok(export("commands.sh", "out", "report")))
    expect_equal(nrow(read.csv("report/checksums.csv")), 4)
    expect_true(file %in% read.csv("report/checksums.csv", encoding = "UTF-8")$file)
    expect_equal(system2("md5sum", c("--strict", "-c", "report/checksums.md5"), stdout = FALSE), 0)
    cat("x", file = file, append = TRUE)
    expect_false(system2("md5sum", c("-c", "report/checksums.md5"), stdout = FALSE, stderr = FALSE) == 0)
  })
})

test_that("a new run confirms the numbers, or stops when they differ, and keeps the original results", {
  needs_render()
  in_project({
    export("commands.sh", "out", "report")
    log <- render(); expect_true(ok(log), info = paste(log, collapse = "\n"))
    expect_equal(status_of("a.csv"), "same")
    writeLines(c("metric,value", "mean,6", "sd,2.738613"), "in.csv")
    log <- render()
    expect_false(ok(log)); expect_true(any(grepl("numbers differ.*column value, row 1, recorded 5, now 6", log)))
    expect_equal(read.csv("out/a.csv")$value, c(5, 2.738613))
    expect_equal(read.csv("report/rerun/a.csv")$value, c(6, 2.738613))
    unlink("in.csv")                                                    # now the command fails
    log <- render()
    expect_false(ok(log)); expect_true(any(grepl("command failed", log)))
    expect_equal(read.csv("out/a.csv")$value, c(5, 2.738613))
    expect_false(dir.exists(".out.original"))
  })
})

test_that("a result that no command writes is not confirmed", {
  needs_render()
  in_project({
    writeLines(c("metric,value", "AUC,0.99"), "out/handmade.csv")
    export("commands.sh", "out", "report")
    log <- render()
    expect_false(ok(log)); expect_true(any(grepl("Not recomputed.*handmade.csv", log)))
    expect_equal(status_of("a.csv"), "same"); expect_equal(status_of("handmade.csv"), "NOT RECOMPUTED")
    expect_true(file.exists("out/handmade.csv"))
  })
})

test_that("the whole file is run: cd, variables, loops and its own folder", {
  needs_render()
  in_project(commands = c('cd "$(dirname "$0")"', "IN=in.csv", "for n in b c; do", "  bash step.sh $IN out/$n.csv", "done",
                          "cd an && bash ../step.sh data.csv ../out/a.csv"),
             run = c("mkdir an; echo 'mean,5' > an/data.csv", "cp in.csv out/b.csv; cp in.csv out/c.csv; cp an/data.csv out/a.csv"), {
    export("commands.sh", "out", "report")
    expect_true("an/data.csv" %in% read.csv("report/checksums.csv")$file)
    log <- render(); expect_true(ok(log), info = paste(log, collapse = "\n"))
    expect_equal(c(status_of("a.csv"), status_of("b.csv"), status_of("c.csv")), rep("same", 3))
    writeLines("mean,150", "an/data.csv")
    expect_false(ok(render()))
  })
})

test_that("an error inside a pipe stops, even when the table was already written", {
  needs_render()
  in_project(commands = "(bash step.sh in.csv out/a.csv; cat extra.txt) | tee run.log", run = c("touch extra.txt", "cp in.csv out/a.csv"), {
    export("commands.sh", "out", "report")
    unlink("extra.txt")
    log <- render()
    expect_false(ok(log)); expect_true(any(grepl("command failed", log)))
  })
})

test_that("cells are compared one by one, and other files are not confirmed", {
  needs_render()
  recorded <- c("metric,value", "abundance_m2,250000", "p_value,0.04", "none,NA", "zero,0")
  trial <- function(new) {
    writeLines(new, "in.csv"); log <- render()
    if (ok(log)) "same" else grep("numbers differ", log, value = TRUE)[1]
  }
  in_project(commands = c("bash step.sh in.csv out/a.csv", "date +%N > out/time.txt"), run = "true", {
    writeLines(recorded, "in.csv"); system2("bash", "commands.sh")
    export("commands.sh", "out", "report")
    expect_equal(trial(sub("250000", "250000.001", recorded)), "same")     # relative difference 4e-9
    expect_equal(status_of("time.txt"), "not compared")
    expect_match(trial(sub("0.04", "0.06", sub("250000", "250000.001", recorded))), "1 cells; first: column value, row 2, recorded 0.04, now 0.06")
    expect_match(trial(sub("250000", "250000.5", recorded)), "row 1")      # relative difference 2e-6
    expect_match(trial(sub("NA", "5", recorded)), "recorded NA, now 5")
    expect_match(trial(sub("0.04", "Inf", recorded)), "now Inf")
    expect_match(trial(recorded[c(1, 3, 2, 4, 5)]), "4 cells")
    expect_match(trial(recorded[-5]), "3 rows, recorded 4")
  })
})

test_that("an interrupted run is noticed", {
  needs_render()
  in_project({
    export("commands.sh", "out", "report")
    file.rename("out", ".out.original"); dir.create("out")                 # what a killed run leaves
    for (log in list(render(), export("commands.sh", "out", "report"))) {
      expect_false(ok(log)); expect_true(any(grepl("interrupted", log)))
    }
    expect_true(file.exists(".out.original/a.csv"))
  })
})

test_that("an edited analysis.Rmd is kept", {
  needs("jsonlite", "knitr")
  in_project({
    export("commands.sh", "out", "report"); export("commands.sh", "out", "report")
    expect_length(list.files("report", "^analysis"), 1)
    cat("MY DISCUSSION\n", file = "report/analysis.Rmd", append = TRUE)
    export("commands.sh", "out", "report")
    old <- list.files("report", "^analysis_before", full.names = TRUE)
    expect_length(old, 1); expect_true("MY DISCUSSION" %in% readLines(old))
  })
})

test_that("whole numbers are compared exactly", {
  needs_render()
  in_project(run = "true", {
    writeLines(c("gbifID,mass", "4512345678,0.5", "4512345999,0.7"), "in.csv"); system2("bash", "commands.sh")
    export("commands.sh", "out", "report")
    writeLines(c("gbifID,mass", "4512345679,0.5", "4512345999,0.7"), "in.csv")          # another record, 2e-10 away
    log <- render()
    expect_false(ok(log)); expect_true(any(grepl("recorded 4512345678, now 4512345679", log)))
  })
})

test_that("a commands file in a subfolder finds itself with BASH_SOURCE, and may render the package", {
  needs_render()
  in_project(commands = c('cd "$(dirname "${BASH_SOURCE[0]}")/.."', "bash step.sh in.csv out/a.csv", "Rscript export_session.R code/run.sh out report",
                          "Rscript -e 'rmarkdown::render(\"report/analysis.Rmd\")'", "md5sum -c report/checksums.md5"), run = "cp in.csv out/a.csv", {
    dir.create("code"); file.rename("commands.sh", "code/run.sh")
    export("code/run.sh", "out", "report")
    expect_length(readLines("report/commands.sh"), 2)
    log <- render(); expect_true(ok(log), info = paste(log, collapse = "\n"))
    expect_equal(list.files("code", all.files = TRUE, no.. = TRUE), "run.sh")
  })
})

test_that("accents work when the session has no UTF-8 locale", {
  needs_render(); skip_on_os(c("windows", "mac"))
  file <- "esp\u00e9cie 1.csv"; cmd <- enc2utf8(sprintf('bash step.sh "%s" out/a.csv', file))
  in_project(commands = cmd, run = c(sprintf('cp in.csv "%s"', file), cmd), {
    old <- Sys.getenv("LC_ALL", NA); Sys.setenv(LC_ALL = "C")
    on.exit(if (is.na(old)) Sys.unsetenv("LC_ALL") else Sys.setenv(LC_ALL = old))
    export("commands.sh", "out", "report", enc2utf8("T\u00edtulo"))
    expect_true(file %in% read.csv("report/checksums.csv", encoding = "UTF-8")$file)
    log <- render(); expect_true(ok(log), info = paste(log, collapse = "\n"))
  })
})

test_that("a run_metadata.json without packages is read", {
  needs("jsonlite", "knitr")
  in_project({
    writeLines('{"script":"a.py","language":"Python","parameters":{}}', "out/run_metadata.json")
    log <- export("commands.sh", "out", "report"); expect_true(ok(log), info = paste(log, collapse = "\n"))
    expect_equal(read.csv("report/metadata.csv")$value, "Python")
  })
})

test_that("bad input is refused", {
  needs("jsonlite", "knitr")
  in_project({
    refused <- function(pattern, commands = NULL, results = "out", report = "report") {
      if (!is.null(commands)) writeLines(commands, "bad.sh")
      log <- export(if (is.null(commands)) "commands.sh" else "bad.sh", results, report)
      expect_false(ok(log)); expect_true(any(grepl(pattern, log)), info = paste(log, collapse = "\n"))
    }
    refused("must be inside", report = tempfile("outside"))
    refused("must be outside results_dir", report = "out/report")
    refused("No command found", c("# nothing here", "set -e", "cd out"))
    refused("own line", "bash step.sh in.csv out/a.csv && Rscript export_session.R bad.sh out report")
    refused("not a valid bash script", c("for i in 1 2; do", "echo $i"))
    refused("password or key", "GBIF_PWD=hunter2 bash step.sh in.csv out/a.csv")
    refused("password or key", "bash step.sh in.csv out/a.csv --password hunter2")
    refused("password or key", "bash step.sh in.csv out/a.csv --api-key=ABC")
    writeLines("bash step.sh in.csv out/a.csv --api-key \"$KEY\" --max-tokens 5", "ok.sh"); expect_true(ok(export("ok.sh", "out", "report")))
    file.copy("commands.sh", "out/c.sh"); log <- export("out/c.sh", "out", "report")
    expect_false(ok(log)); expect_true(any(grepl("outside results_dir", log)))
    dir.create("empty"); refused("No result in", results = "empty")
  })
})
