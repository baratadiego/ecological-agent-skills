# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real community_analysis.R on data with a known answer.
library(testthat)

com_root <- normalizePath(if (dir.exists("tests/data")) getwd() else file.path(getwd(), "..", ".."))
com_script <- file.path(com_root, "skills/community-ecology-ordination/scripts/community_analysis.R")
com_data <- function() read.csv(file.path(com_root, "tests/data/species_site_matrix.csv"), row.names = 1)

# Returns the output folder, or NULL when the script stops (attribute "log" in both cases)
run_com <- function(sp, meta, write = write.csv, before = NULL) {
  dir <- tempfile("com_"); dir.create(dir); old <- setwd(dir); on.exit(setwd(old))
  write(sp, "sp.csv"); write(meta, "meta.csv")
  if (!is.null(before)) { dir.create("out"); file.create(file.path("out", before)) }
  log <- suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(com_script, "sp.csv", "meta.csv", "out")), stdout = TRUE, stderr = TRUE))
  list(out = if (is.null(attr(log, "status"))) file.path(dir, "out"), log = paste(log, collapse = "\n"), wrote = dir.exists(file.path(dir, "out")))
}
read_out <- function(run, name) {
  expect_false(is.null(run$out), info = run$log)
  read.csv(file.path(run$out, paste0(name, ".csv")), check.names = FALSE)
}

test_that("row order of the metadata and the coding of groups do not matter", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  df <- com_data(); sp <- df[-1]; meta <- df["group"]
  set.seed(3)
  a <- run_com(sp, meta)
  b <- run_com(sp, rbind(meta, site_999 = "bog")[sample(31), , drop = FALSE])
  # Same data with site ids such as 001 and groups coded 1, 2, 3
  sp2 <- sp; coded <- data.frame(group = as.integer(factor(meta$group)))
  rownames(sp2) <- rownames(coded) <- sprintf("%03d", 1:30)
  c <- run_com(sp2, coded[30:1, , drop = FALSE])
  # Values of adonis2, betadisper and permutest of vegan 2.7-5
  perm <- read_out(a, "permanova_results"); disp <- read_out(a, "permdisp_results")
  expect_equal(c(perm$statistic, perm$r2), c(103.70785385, 0.88482001), tolerance = 1e-8)
  expect_equal(disp$statistic, 10.23482243, tolerance = 1e-6)
  expect_equal(c(perm$p_value, perm$df_between, perm$df_within, perm$permutations, perm$seed), c(0.001, 2, 27, 999, 42))
  for (name in c("permanova_results", "permdisp_results")) {
    expect_equal(read_out(b, name), read_out(a, name)); expect_equal(read_out(c, name), read_out(a, name))
  }
  # The NMDS uses the same untransformed Bray-Curtis as the tests
  nmds <- read_out(a, "nmds_scores")
  expect_equal(nmds$group, meta$group)
  d <- as.matrix(read_out(a, "bray_curtis_matrix")[-1])
  expect_equal(unname(d), unname(as.matrix(vegan::vegdist(sp, "bray"))), tolerance = 1e-12)
  set.seed(1); ref <- vegan::metaMDS(sp, autotransform = FALSE, k = 2, trymax = 50, trace = 0)
  expect_equal(nmds$stress[1], ref$stress, tolerance = 0.02)
  expect_true(all(file.exists(file.path(a$out, c("ordination_plot.png", "cluster_dendrogram.png", "permanova_results.txt")))))
})

test_that("PERMDISP uses the small-sample correction", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  df <- com_data()[c(1:4, 11:17, 21:30), ]
  ref <- anova(vegan::betadisper(vegan::vegdist(df[-1]), df$group, bias.adjust = TRUE))
  expect_equal(read_out(run_com(df[-1], df["group"]), "permdisp_results")$statistic, ref$F[1], tolerance = 1e-6)
})

test_that("identical sites within groups give an infinite F and a small p", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  two_types <- function(n1, n2) {
    sp <- as.data.frame(rbind(matrix(c(1, 1, 0, 0, 0), n1, 5, byrow = TRUE), matrix(c(0, 1, 1, 1, 0), n2, 5, byrow = TRUE)))
    rownames(sp) <- paste0("p", seq_len(n1 + n2))
    run_com(sp, data.frame(group = rep(c("A", "B"), c(n1, n2)), row.names = rownames(sp)))
  }
  for (r in list(two_types(6, 6), two_types(6, 9))) {
    perm <- read_out(r, "permanova_results"); disp <- read_out(r, "permdisp_results")
    expect_equal(c(perm$statistic, perm$r2), c(Inf, 1)); expect_lt(perm$p_value, 0.02)
    expect_true(is.na(disp$statistic) && is.na(disp$p_value))
    expect_false(any(grepl("-[0-9.]+e\\+", readLines(file.path(r$out, "permanova_results.txt")))))
  }
  # With 3 + 3 sites vegan uses all 719 permutations, and 72 of the 720 arrangements separate the groups
  tiny <- two_types(3, 3)
  expect_equal(unlist(read_out(tiny, "permanova_results")[c("p_value", "permutations")], use.names = FALSE), c(0.1, 719))
  expect_match(tiny$log, "permutations = 719")
})

test_that("spaces inside quotes do not matter", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  df <- com_data(); pad <- rep(c("", " "), 15)
  meta <- data.frame("group " = paste0(df$group, pad), row.names = paste0(rownames(df), " "), check.names = FALSE)
  expect_equal(read_out(run_com(df[-1], meta), "permanova_results"), read_out(run_com(df[-1], df["group"]), "permanova_results"))
})

test_that("a file in Latin-1 or with semicolons stops", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  df <- com_data(); rownames(df)[21] <- "@gua"
  latin <- function(x, file) {                     # "@" becomes the Latin-1 byte of an accented A
    write.csv(x, file, quote = FALSE); b <- readBin(file, "raw", 1e6); b[b == as.raw(0x40)] <- as.raw(0xc1); writeBin(b, file)
  }
  r <- run_com(df[-1], df["group"], latin); expect_null(r$out); expect_match(r$log, "Save the file as CSV UTF-8")
  r <- run_com(df[-1], df["group"], function(x, file) write.table(x, file, sep = ";", col.names = NA))
  expect_null(r$out); expect_match(r$log, "only one column")
})

test_that("without groups the test results of an earlier run are removed", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  df <- com_data(); old <- c("permanova_results.csv", "permanova_results.txt", "permdisp_results.csv", "permdisp_distances.csv")
  r <- run_com(df[-1], setNames(df["group"], "habitat"), before = old)
  expect_false(is.null(r$out), info = r$log); expect_false(any(file.exists(file.path(r$out, old))))
})

test_that("hand-computed diversity and PERMANOVA are right", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  x <- c(4, 3, 2, 1, 0, 0)
  r <- run_com(data.frame(x, y = 4 - x, row.names = letters[1:6]), data.frame(group = rep(c("A", "B"), each = 3), row.names = letters[1:6]))
  div <- read_out(r, "diversity_metrics"); perm <- read_out(r, "permanova_results")
  expect_equal(div$richness, c(1, 2, 2, 2, 1, 1))
  expect_equal(div$shannon[1:3], c(0, -(0.75 * log(0.75) + 0.25 * log(0.25)), log(2))); expect_equal(div$simpson[c(1, 3)], c(0, 0.5))
  # Bray-Curtis is |difference in x| / 4, so the sums of squares are those of x / 4
  within <- (2 + 2 / 3) / 16; total <- (30 - 100 / 6) / 16
  expect_equal(perm$ss_within, within); expect_equal(perm$statistic, (total - within) / (within / 4))
})

test_that("equal centroids with different spread are found by PERMDISP", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  set.seed(4); noise <- matrix(runif(120, -1, 1), 12)
  sp <- as.data.frame(rbind(50 + 2 * noise, 50 - 2 * noise, 50 + 40 * noise, 50 - 40 * noise)); rownames(sp) <- paste0("s", 1:48)
  r <- run_com(sp, data.frame(group = rep(c("even", "varied"), each = 24), row.names = rownames(sp)))
  expect_equal(read_out(r, "permdisp_results")$p_value, 0.001)
  expect_lt(read_out(r, "permanova_results")$r2, 0.1)
  m <- tapply(read_out(r, "permdisp_distances")$distance_to_median, rep(1:2, each = 24), mean)
  expect_gt(m[[2]], 5 * m[[1]])
})

test_that("bad input stops with a message and writes nothing", {
  for (pkg in c("vegan", "ggplot2")) skip_if_not_installed(pkg)
  df <- com_data(); sp <- df[-1]; meta <- df["group"]
  change <- function(x, i, j, value) { x[i, j] <- value; x }
  bad <- list("no metadata: site_000" = list(sp, meta[-1, , drop = FALSE]), "empty or NA" = list(change(sp, 1, 1, NA), meta),
              "no individuals: site_002" = list(change(sp, 3, 1:20, 0), meta), "negative" = list(change(sp, 1, 2, -3), meta),
              "no group: site_004" = list(sp, change(meta, 5, 1, NA)), "column differs" = list(change(df, 1, "group", "pasture"), meta),
              "text in column" = list(change(sp, 1, 1, "<5"), meta), "text in column\\(s\\) Species_B" = list(change(sp, 1, 2, "0x1A"), meta), "both files" = list(cbind(sp, elevation = 5), cbind(meta, elevation = 5)),
              "group sizes" = list(sp, change(meta, 1:30, 1, "forest")), "at least 5 sites" = list(sp[1:4, ], meta))
  for (message in names(bad)) {
    r <- run_com(bad[[message]][[1]], bad[[message]][[2]])
    expect_null(r$out, info = message); expect_match(r$log, message); expect_false(r$wrote, info = message)
  }
})
