# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# export_session.R: the package must run again, and must fail when a number differs.
library(testthat)

es_root <- normalizePath(if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", ".."))
rscript <- file.path(R.home("bin"), "Rscript")
export <- function(...) suppressWarnings(system2(rscript,
  shQuote(c(file.path(es_root, "skills/reproducible-ecology-pipeline/scripts/export_session.R"), ...)), stdout = TRUE, stderr = TRUE))
in_project <- function(code) {
  d <- tempfile("exp"); dir.create(d); old <- setwd(d); on.exit(setwd(old))
  writeLines(c("dir.create('out', showWarnings = FALSE)", "x <- read.csv('in.csv')$x",
               "write.csv(data.frame(mean = mean(x)), 'out/result.csv', row.names = FALSE)"), "step.R")
  write.csv(data.frame(x = 1:9), "in.csv", row.names = FALSE)
  writeLines(c("#!/usr/bin/env bash", "set -e", "", "# Average of the", "# values.", "Rscript step.R \\", "  in.csv"), "commands.sh")
  system2(rscript, "step.R")
  writeLines('{"script":"step.R","language":"R","parameters":{"a":{"b":0.5}},"inputs":{"x":"in.csv"},"packages":{"stats":"4.0.0"}}',
             "out/run_metadata.json")
  force(code)
}

test_that("commands, settings, citations and checksums are exported", {
  for (p in c("jsonlite", "knitr")) skip_if_not_installed(p)
  in_project({
    log <- export("commands.sh", "out", "deep/report", "My title")
    expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
    rmd <- readLines("deep/report/analysis.Rmd")
    expect_true(any(grepl('run("Rscript step.R in.csv")', rmd, fixed = TRUE)))
    expect_true("Average of the values." %in% rmd)
    expect_false(any(grepl("set -e", rmd)))
    m <- read.csv("deep/report/metadata.csv")
    expect_equal(m$value[m$parameter == "parameters.a.b"], "0.5")
    sums <- read.csv("deep/report/checksums.csv")
    expect_setequal(sums$file, c("step.R", "in.csv", "commands.sh", "out/result.csv"))
    expect_true(any(grepl("R-stats|R-base", readLines("deep/report/packages.bib"))))
    expect_true(file.exists("deep/report/recorded/result.csv"))
  })
})

test_that("a new run confirms the numbers, or stops when they differ", {
  for (p in c("jsonlite", "knitr", "rmarkdown")) skip_if_not_installed(p)
  skip_if_not(rmarkdown::pandoc_available())
  in_project({
    export("commands.sh", "out", "report")
    render <- function() suppressWarnings(system2(rscript, c("-e", shQuote("rmarkdown::render('report/analysis.Rmd', quiet = TRUE)")),
                                                  stdout = TRUE, stderr = TRUE))
    log <- render(); expect_null(attr(log, "status"), info = paste(log, collapse = "\n"))
    write.csv(data.frame(x = 2:10), "in.csv", row.names = FALSE)
    log <- render()
    expect_false(is.null(attr(log, "status")))
    expect_true(any(grepl("numbers differ", log)))
  })
})

test_that("bad input is refused", {
  for (p in c("jsonlite", "knitr")) skip_if_not_installed(p)
  in_project({
    expect_true(any(grepl("must be inside", export("commands.sh", "out", tempfile("outside")))))
    writeLines("# nothing here", "empty.sh")
    expect_true(any(grepl("No command found", export("empty.sh", "out", "report"))))
  })
})
