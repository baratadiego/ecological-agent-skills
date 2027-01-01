# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript community_analysis.R <species_matrix_csv> <metadata_csv> <output_dir>
# Alpha diversity, Bray-Curtis dissimilarity, NMDS, clustering (UPGMA), PERMANOVA and PERMDISP
# Requires: vegan, ggplot2
#
# Both files have the site id in the first column; rows are matched by it, in any order.
# The tests need a 'group' column in the metadata (or in the species matrix).

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "community-ecology-ordination"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

suppressPackageStartupMessages({
  library(vegan)
  library(ggplot2)
})

if (!l10n_info()$`UTF-8`) invisible(suppressWarnings(Sys.setlocale("LC_CTYPE", "C.UTF-8")))   # accents in the output
SEED  <- 42
NPERM <- 999
NUMBER <- "^[+-]?([0-9]+\\.?[0-9]*|\\.[0-9]+)([eE][+-]?[0-9]+)?$"      # the same rule as in community_analysis.py
TEST_FILES <- c("permanova_results.csv", "permanova_results.txt", "permdisp_results.csv", "permdisp_distances.csv")
fail  <- function(...) stop(sprintf(...), call. = FALSE)
some  <- function(x) paste(head(x, 5), collapse = ", ")

# Read a CSV as text, with the site id (first column) as row names. Only blank and NA are missing.
read_table <- function(path) {
  if (!file.exists(path)) fail("file not found: %s. Check the path and the working directory.", path)
  lines <- readLines(path, warn = FALSE, encoding = "UTF-8")
  if (!all(validUTF8(lines))) fail("%s is not in UTF-8. Save the file as CSV UTF-8.", path)
  bad_table <- function(e) fail("%s is not a valid comma-separated table: %s", path, conditionMessage(e))
  raw <- tryCatch(read.csv(text = sub("^\ufeff", "", lines), header = FALSE, colClasses = "character", na.strings = character(),
                           fill = FALSE, encoding = "UTF-8"), warning = bad_table, error = bad_table)
  if (ncol(raw) < 2) fail("only one column found in %s. The file must be comma-separated, with a decimal point.", path)
  raw[] <- lapply(raw, trimws, whitespace = "[\\h\\v]")     # also inside quotes, which strip.white does not do
  raw[raw == "" | raw == "NA"] <- NA
  cols <- unlist(raw[1, -1]); cols[is.na(cols)] <- "(no name)"
  tab <- raw[-1, , drop = FALSE]
  if (anyNA(tab[[1]])) fail("%s has %d row(s) without a site id in the first column.", path, sum(is.na(tab[[1]])))
  for (what in c("site id", "column name")) {
    x <- if (what == "site id") tab[[1]] else cols
    if (anyDuplicated(x)) fail("%s has a repeated %s: %s. Merge or rename.", path, what, some(unique(x[duplicated(x)])))
  }
  out <- tab[, -1, drop = FALSE]; dimnames(out) <- list(tab[[1]], cols)
  out
}

# Return the numeric species matrix and the group of each site (NULL without a 'group' column).
load_data <- function(sp_file, meta_file) {
  sp <- read_table(sp_file); meta <- read_table(meta_file)
  missing <- setdiff(rownames(sp), rownames(meta))
  if (length(missing)) fail("%d of %d sites have no metadata: %s. Add them to the metadata or remove them from the species matrix; the first column of both files must be the site id.",
                            length(missing), nrow(sp), some(missing))
  if (nrow(meta) > nrow(sp)) log_warn("%d metadata site(s) are not in the species matrix and are not used.", nrow(meta) - nrow(sp))
  meta <- meta[match(rownames(sp), rownames(meta)), , drop = FALSE]

  group <- if ("group" %in% names(meta)) meta[["group"]]
  if ("group" %in% names(sp)) {
    log_warn("Dropping non-numeric columns from species matrix: group (it is a site label, not a species)")
    own <- sp[["group"]]; sp <- sp[names(sp) != "group"]
    if (is.null(group)) group <- own
    differ <- sum(ifelse(is.na(own), "", own) != ifelse(is.na(group), "", group))
    if (differ) fail("the 'group' column differs between the two files for %d site(s). Correct it or keep it only in the metadata.", differ)
  }
  shared <- intersect(names(sp), names(meta))
  if (length(shared)) fail("column(s) %s are in both files. Keep only species in the species matrix.", paste(shared, collapse = ", "))
  num <- vapply(sp, function(x) as.numeric(ifelse(grepl(NUMBER, x), x, NA)), numeric(nrow(sp)))
  num <- matrix(num, nrow(sp), dimnames = dimnames(sp))
  text <- names(sp)[colSums(is.na(num) & !is.na(sp)) > 0]
  if (length(text)) fail("species matrix has text in column(s) %s. Remove label columns and use numbers only.", some(text))
  if (anyNA(num)) fail("species matrix has %d empty or NA cell(s). Write 0 for species that were looked for and not found; remove sites or species that were not surveyed.", sum(is.na(num)))
  if (nrow(num) < 5 || ncol(num) < 2) fail("found %d site(s) and %d species; at least 5 sites (rows) and 2 species (columns) are needed. Check that the file is comma-separated with sites in rows.", nrow(num), ncol(num))
  if (any(num < 0 | is.infinite(num))) fail("species matrix has negative or infinite values. Bray-Curtis and the diversity indices need abundances >= 0.")
  empty <- rownames(num)[rowSums(num) == 0]
  if (length(empty)) fail("%d site(s) have no individuals: %s. Bray-Curtis is undefined between empty sites. Remove them from the species matrix and report how many were removed.",
                          length(empty), some(empty))
  if (!is.null(group)) {
    if (anyNA(group)) fail("%d site(s) have no group: %s. Fill in the 'group' column or remove these sites.", sum(is.na(group)), some(rownames(num)[is.na(group)]))
    size <- table(group)
    if (length(size) < 2 || min(size) < 3) fail("group sizes are %s; the tests need at least 2 groups with 3 sites each. Merge or remove small groups, or remove the 'group' column to run without tests.",
                                                paste(names(size), size, sep = ": ", collapse = ", "))
    if (min(size) < 5) log_warn("The smallest group has %d sites. With fewer than 5 per group, treat the tests as descriptive.", min(size))
    log_info("Group sizes: %s", paste(names(size), size, sep = ": ", collapse = ", "))
    group <- factor(group)     # a group coded 1, 2, 3 must not be read as a number
  }
  list(sp = num, group = group)
}

# PERMANOVA with adonis2. F and p are taken from w, the share of the variation within groups. With identical sites in each
# group w is zero plus or minus rounding noise, for which adonis2 alone gives a huge negative F and p = 1.
permanova <- function(d, group) {
  perm <- adonis2(d ~ group, permutations = NPERM)
  share <- function(f) 1 / (1 + f * perm$Df[1] / perm$Df[2])
  w <- share(perm$F[1])
  if (w < 1e-12) { perm$F[1] <- Inf; perm$SumOfSqs[2] <- 0 }
  perm[["Pr(>F)"]][1] <- mean(c(TRUE, share(permustats(perm)$permutations) <= w * (1 + 1e-9) + 1e-12))
  perm
}

# PERMDISP with betadisper and permutest. F and p are NA when the distances do not vary within groups.
permdisp <- function(d, group) {
  disp <- betadisper(d, group, bias.adjust = TRUE)     # distances to the median of a small group are too short
  disp$distances[disp$distances < 1e-7] <- 0           # rounding noise
  test <- suppressWarnings(permutest(disp, permutations = NPERM))
  if (test$tab[["Sum Sq"]][2] <= 1e-8 * sum(disp$distances^2)) {
    log_warn("PERMDISP is not defined: distances to the median do not vary within groups.")
    test$tab[1, c("F", "Pr(>F)")] <- NA
  }
  list(distances = disp$distances, test = test)
}

main <- function(args) {
  if (length(args) != 3) fail("usage: Rscript community_analysis.R <species_matrix_csv> <metadata_csv> <output_dir>")
  output_dir <- args[3]
  save_csv <- function(x, file) write.csv(x, file.path(output_dir, file), row.names = FALSE)

  log_step(1, "Load and check the species matrix and metadata")
  data <- load_data(args[1], args[2]); sp <- data$sp; group <- data$group
  dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
  unlink(file.path(output_dir, TEST_FILES))     # results of an earlier run must not pass for results of this one
  log_info("Sites: %d | Species: %d (%d absent from all sites)", nrow(sp), ncol(sp), sum(colSums(sp) == 0))
  log_decision("random_seed", SEED, "makes the NMDS starts and permutation tests repeatable")

  log_step(2, "Alpha diversity")
  div <- data.frame(site = rownames(sp), richness = specnumber(sp), shannon = diversity(sp, "shannon"), simpson = diversity(sp, "simpson"))
  save_csv(div, "diversity_metrics.csv")
  log_info("Mean richness: %.1f | Mean Shannon (natural log): %.2f", mean(div$richness), mean(div$shannon))

  log_step(3, "Bray-Curtis dissimilarity")
  log_decision("distance_metric", "bray-curtis", "abundances as given, no transformation; used in every step below")
  d <- vegdist(sp, method = "bray")
  if (max(d) < 1e-12) fail("all sites have the same composition, so there is nothing to ordinate or test.")
  save_csv(data.frame(site = rownames(sp), as.matrix(d), check.names = FALSE), "bray_curtis_matrix.csv")

  log_step(4, "NMDS ordination (k = 2)")
  set.seed(SEED)
  # A distance matrix, not the species table, so that metaMDS cannot transform the data by itself
  nmds <- withCallingHandlers(metaMDS(d, k = 2, trymax = 50, trace = 0), warning = function(w) {
    log_warn("metaMDS: %s", conditionMessage(w)); invokeRestart("muffleWarning")
  })
  log_info("NMDS stress: %.4f | starts that reached the best solution: %d", nmds$stress, as.integer(nmds$converged))
  if (nmds$stress > 0.2) log_warn("NMDS stress above 0.20: the plot distorts the distances. Use k = 3 or PCoA (community_analysis.py).")
  if (nmds$stress < 0.01) log_warn("NMDS stress near zero: too few sites or fully separated groups; distances in the plot are not reliable.")
  if (!nmds$converged) log_warn("The best NMDS solution was not repeated; treat the plot with caution.")
  xy <- data.frame(site = rownames(sp), nmds$points); names(xy)[2:3] <- c("NMDS1", "NMDS2")
  xy$group <- group
  save_csv(cbind(xy, stress = nmds$stress), "nmds_scores.csv")
  p <- ggplot(xy, aes(NMDS1, NMDS2)) +
    (if (is.null(group)) geom_point(size = 3) else geom_point(aes(colour = group), size = 3)) +
    annotate("text", x = Inf, y = -Inf, label = paste("Stress =", round(nmds$stress, 3)), hjust = 1.1, vjust = -0.5, size = 3.5) +
    coord_equal() + theme_bw() + labs(title = "NMDS (Bray-Curtis)")
  ggsave(file.path(output_dir, "ordination_plot.png"), p, width = 7, height = 6, dpi = 150)

  log_step(5, "PERMANOVA and PERMDISP")
  if (is.null(group)) {
    log_warn("No 'group' column, so PERMANOVA and PERMDISP are skipped. To run them, name the grouping column 'group'.")
  } else {
    set.seed(SEED)
    perm <- permanova(d, group)
    disp <- permdisp(d, group); tab <- disp$test$tab
    # vegan uses all the permutations when there are fewer than NPERM
    log_decision("permutations", tab$N.Perm[1], "free permutation of sites; not valid for paired, nested or repeated sites")
    writeLines(capture.output(perm, disp$test), file.path(output_dir, "permanova_results.txt"))
    row <- function(f, pval, df, ss, ...) data.frame(statistic = f, p_value = pval, ..., df_between = df[1], df_within = df[2],
                                                     ss_between = ss[1], ss_within = ss[2], permutations = tab$N.Perm[1], seed = SEED)
    save_csv(row(perm$F[1], perm[["Pr(>F)"]][1], perm$Df, perm$SumOfSqs, r2 = perm$R2[1]), "permanova_results.csv")
    save_csv(row(tab$F[1], tab[["Pr(>F)"]][1], tab$Df, tab[["Sum Sq"]]), "permdisp_results.csv")
    save_csv(data.frame(site = rownames(sp), group, distance_to_median = disp$distances), "permdisp_distances.csv")
    log_info("PERMANOVA: F = %.3f | R2 = %.3f | p = %.4f", perm$F[1], perm$R2[1], perm[["Pr(>F)"]][1])
    log_info("PERMDISP: F = %.3f | p = %.4f | mean distance to median: %s", tab$F[1], tab[["Pr(>F)"]][1],
             paste(levels(group), sprintf("%.3f", tapply(disp$distances, group, mean)), collapse = ", "))
    if (isTRUE(tab[["Pr(>F)"]][1] < 0.05)) log_warn("Dispersion differs between groups: a low PERMANOVA p-value may come from spread, not from composition.")
  }

  log_step(6, "Hierarchical clustering")
  log_decision("linkage_method", "average (UPGMA)", "valid for Bray-Curtis; Ward assumes Euclidean distances")
  tree <- hclust(d, method = "average")
  r <- cor(d, cophenetic(tree))
  log_info("Cophenetic correlation: %.3f", r)
  if (isTRUE(r < 0.7)) log_warn("Cophenetic correlation below 0.70: the dendrogram represents the distances poorly.")
  png(file.path(output_dir, "cluster_dendrogram.png"), width = min(max(8, nrow(sp) / 3), 60), height = 5, units = "in", res = 150)
  plot(tree, hang = -1, cex = 0.7, xlab = "", sub = "", ylab = "Bray-Curtis", main = sprintf("UPGMA clustering (Bray-Curtis) | cophenetic r = %.3f", r))
  invisible(dev.off())
  log_info("Outputs written to: %s", output_dir)
}

tryCatch(main(commandArgs(trailingOnly = TRUE)), error = function(e) {
  log_error("Stopped: %s", conditionMessage(e))
  quit(status = 1)
})
