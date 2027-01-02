# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Tests for v2.2.0 occurrence download scripts (schema + argument validation).
# No live API calls — all tests use mock data and pure logic.
# Run: Rscript tests/r/test-download-sources.R

library(testthat)
library(dplyr)
library(readr)

# ── Standard schema columns ───────────────────────────────────────────────────
STANDARD_SCHEMA <- c(
  "species", "decimalLatitude", "decimalLongitude", "eventDate",
  "countryCode", "basisOfRecord", "coordinateUncertaintyInMeters",
  "datasetName", "occurrenceID", "source", "download_doi"
)

# ── Helper: build a mock occurrence data.frame matching the standard schema ───
make_mock_occ <- function(n = 5, source = "GBIF") {
  data.frame(
    species                        = rep("Panthera onca", n),
    decimalLatitude                = runif(n, -10, 0),
    decimalLongitude               = runif(n, -70, -50),
    eventDate                      = paste0("2020-0", seq_len(n), "-01"),
    countryCode                    = "BR",
    basisOfRecord                  = "HUMAN_OBSERVATION",
    coordinateUncertaintyInMeters  = sample(100:5000, n, replace = TRUE),
    datasetName                    = paste0(source, " Dataset"),
    occurrenceID                   = paste0(source, ":", seq_len(n)),
    source                         = source,
    download_doi                   = NA_character_,
    stringsAsFactors               = FALSE
  )
}

# ─────────────────────────────────────────────────────────────────────────────
# 1. Standard schema column presence
# ─────────────────────────────────────────────────────────────────────────────

test_that("mock_occ has all standard schema columns", {
  df <- make_mock_occ()
  missing <- setdiff(STANDARD_SCHEMA, names(df))
  expect_equal(missing, character(0), info = paste("Missing:", paste(missing, collapse = ", ")))
})

test_that("iNaturalist schema includes all standard columns", {
  # Simulate output from download_from_inat.R standardisation block
  df <- data.frame(
    species                        = "Myrmecophaga tridactyla",
    decimalLatitude                = -5.0,
    decimalLongitude               = -55.0,
    eventDate                      = "2021-08-10",
    countryCode                    = "Brazil",
    basisOfRecord                  = "HUMAN_OBSERVATION",
    coordinateUncertaintyInMeters  = 10,
    datasetName                    = "iNaturalist",
    occurrenceID                   = "12345678",
    source                         = "iNaturalist",
    download_doi                   = NA_character_,
    stringsAsFactors               = FALSE
  )
  missing <- setdiff(STANDARD_SCHEMA, names(df))
  expect_equal(missing, character(0))
})

test_that("OBIS schema includes all standard columns plus depth and marine", {
  df <- data.frame(
    species                        = "Chelonia mydas",
    decimalLatitude                = -5.0,
    decimalLongitude               = -35.0,
    eventDate                      = "2019-03-01",
    countryCode                    = "BR",
    basisOfRecord                  = "HUMAN_OBSERVATION",
    coordinateUncertaintyInMeters  = NA_real_,
    datasetName                    = "OBIS Dataset",
    occurrenceID                   = "urn:obis:123",
    source                         = "OBIS",
    download_doi                   = NA_character_,
    depth                          = 0.0,
    marine                         = TRUE,
    stringsAsFactors               = FALSE
  )
  missing <- setdiff(STANDARD_SCHEMA, names(df))
  expect_equal(missing, character(0))
  expect_true("depth"  %in% names(df))
  expect_true("marine" %in% names(df))
})

test_that("IUCN schema includes standard columns plus rl_category", {
  df <- data.frame(
    species                        = "Panthera onca",
    decimalLatitude                = NA_real_,
    decimalLongitude               = NA_real_,
    eventDate                      = NA_character_,
    countryCode                    = "BR",
    basisOfRecord                  = "LITERATURE",
    coordinateUncertaintyInMeters  = NA_real_,
    datasetName                    = "IUCN Red List",
    occurrenceID                   = "IUCN:15951:BR",
    source                         = "IUCN",
    download_doi                   = NA_character_,
    rl_category                    = "NT",
    rl_criteria                    = "A2cd",
    population_trend               = "Decreasing",
    assessment_year                = 2018L,
    stringsAsFactors               = FALSE
  )
  missing <- setdiff(STANDARD_SCHEMA, names(df))
  expect_equal(missing, character(0))
  expect_true("rl_category"     %in% names(df))
  expect_true("assessment_year" %in% names(df))
})

test_that("eBird schema includes standard columns plus effort columns", {
  df <- data.frame(
    species                        = "Jabiru mycteria",
    decimalLatitude                = -10.0,
    decimalLongitude               = -55.0,
    eventDate                      = "2021-09-01",
    countryCode                    = "BR",
    basisOfRecord                  = "HUMAN_OBSERVATION",
    coordinateUncertaintyInMeters  = NA_real_,
    datasetName                    = "eBird Basic Dataset",
    occurrenceID                   = "S98765432",
    source                         = "eBird",
    download_doi                   = NA_character_,
    effort_distance_km             = 1.5,
    duration_minutes               = 60,
    observer_id                    = "obsr123",
    stringsAsFactors               = FALSE
  )
  missing <- setdiff(STANDARD_SCHEMA, names(df))
  expect_equal(missing, character(0))
  expect_true("effort_distance_km" %in% names(df))
  expect_true("duration_minutes"   %in% names(df))
  expect_true("observer_id"        %in% names(df))
})

# ─────────────────────────────────────────────────────────────────────────────
# 2. Coordinate validity checks
# ─────────────────────────────────────────────────────────────────────────────

test_that("records with missing lat are removed in schema filtering", {
  df <- make_mock_occ(5)
  df$decimalLatitude[2] <- NA
  df_clean <- df[!is.na(df$decimalLatitude) & !is.na(df$decimalLongitude), ]
  expect_equal(nrow(df_clean), 4)
})

test_that("records with missing lon are removed", {
  df <- make_mock_occ(3)
  df$decimalLongitude[1] <- NA
  df_clean <- df[!is.na(df$decimalLatitude) & !is.na(df$decimalLongitude), ]
  expect_equal(nrow(df_clean), 2)
})

test_that("valid coordinates are retained", {
  df <- make_mock_occ(10)
  df_clean <- df[!is.na(df$decimalLatitude) & !is.na(df$decimalLongitude), ]
  expect_equal(nrow(df_clean), 10)
})

# ─────────────────────────────────────────────────────────────────────────────
# 3. OBIS quality flag logic (pure R, no API)
# ─────────────────────────────────────────────────────────────────────────────

apply_obis_qflags <- function(df) {
  bad_flags <- c("NO_COORD", "ZERO_COORD", "ON_LAND", "DEPTH_EXCEEDS_BATH")
  if (!"flags" %in% names(df)) return(df)
  keep <- !grepl(paste(bad_flags, collapse = "|"), df$flags, ignore.case = TRUE)
  df[keep, , drop = FALSE]
}

test_that("NO_COORD flag removes record", {
  df <- data.frame(flags = c("NO_COORD", ""), stringsAsFactors = FALSE)
  result <- apply_obis_qflags(df)
  expect_equal(nrow(result), 1)
})

test_that("ON_LAND flag removes record", {
  df <- data.frame(flags = c("ON_LAND", "valid"), stringsAsFactors = FALSE)
  result <- apply_obis_qflags(df)
  expect_equal(nrow(result), 1)
})

test_that("clean records pass through quality filter", {
  df <- data.frame(flags = c("", "", ""), stringsAsFactors = FALSE)
  result <- apply_obis_qflags(df)
  expect_equal(nrow(result), 3)
})

test_that("DEPTH_EXCEEDS_BATH flag removes record", {
  df <- data.frame(flags = c("DEPTH_EXCEEDS_BATH"), stringsAsFactors = FALSE)
  result <- apply_obis_qflags(df)
  expect_equal(nrow(result), 0)
})

# ─────────────────────────────────────────────────────────────────────────────
# 4. Source column values
# ─────────────────────────────────────────────────────────────────────────────

test_that("source column for GBIF records is GBIF", {
  df <- make_mock_occ(n = 1, source = "GBIF")
  expect_equal(df$source, "GBIF")
})

test_that("source column for iNaturalist records is iNaturalist", {
  df <- make_mock_occ(n = 1, source = "iNaturalist")
  expect_equal(df$source, "iNaturalist")
})

test_that("source column for OBIS records is OBIS", {
  df <- make_mock_occ(n = 1, source = "OBIS")
  expect_equal(df$source, "OBIS")
})

# ─────────────────────────────────────────────────────────────────────────────
# 5. Script file existence checks
# ─────────────────────────────────────────────────────────────────────────────

# Works from the project root and from tests/r (where testthat runs)
ROOT <- if (dir.exists("skills")) "." else file.path("..", "..")
BASE_SCRIPTS <- file.path(
  ROOT,
  "skills", "ecological-data-foundation", "scripts"
)

test_that("download_from_gbif.R exists", {
  expect_true(file.exists(file.path(BASE_SCRIPTS, "download_from_gbif.R")))
})
test_that("download_from_inat.R exists", {
  expect_true(file.exists(file.path(BASE_SCRIPTS, "download_from_inat.R")))
})
test_that("download_from_ebird.R exists", {
  expect_true(file.exists(file.path(BASE_SCRIPTS, "download_from_ebird.R")))
})
test_that("download_from_obis.R exists", {
  expect_true(file.exists(file.path(BASE_SCRIPTS, "download_from_obis.R")))
})
test_that("download_from_iucn.R exists", {
  expect_true(file.exists(file.path(BASE_SCRIPTS, "download_from_iucn.R")))
})

# ─────────────────────────────────────────────────────────────────────────────
# 6. Script header compliance (Usage: right after the licence header)
# ─────────────────────────────────────────────────────────────────────────────

check_usage_first <- function(script_path) {
  lines <- readLines(script_path, n = 10, warn = FALSE)
  licence <- grepl("Copyright|SPDX-License-Identifier", lines) | !nzchar(lines)
  grepl("^# Usage:", lines[!licence][1])
}

test_that("download_from_inat.R has Usage: first after the licence header", {
  expect_true(check_usage_first(file.path(BASE_SCRIPTS, "download_from_inat.R")))
})
test_that("download_from_ebird.R has Usage: first after the licence header", {
  expect_true(check_usage_first(file.path(BASE_SCRIPTS, "download_from_ebird.R")))
})
test_that("download_from_obis.R has Usage: first after the licence header", {
  expect_true(check_usage_first(file.path(BASE_SCRIPTS, "download_from_obis.R")))
})
test_that("download_from_iucn.R has Usage: first after the licence header", {
  expect_true(check_usage_first(file.path(BASE_SCRIPTS, "download_from_iucn.R")))
})

# ─────────────────────────────────────────────────────────────────────────────
# 7. suppressPackageStartupMessages present in all new R scripts
# ─────────────────────────────────────────────────────────────────────────────

check_suppress <- function(script_path) {
  lines <- readLines(script_path, warn = FALSE)
  any(grepl("suppressPackageStartupMessages", lines))
}

test_that("download_from_inat.R uses suppressPackageStartupMessages", {
  expect_true(check_suppress(file.path(BASE_SCRIPTS, "download_from_inat.R")))
})
test_that("download_from_ebird.R uses suppressPackageStartupMessages", {
  expect_true(check_suppress(file.path(BASE_SCRIPTS, "download_from_ebird.R")))
})
test_that("download_from_obis.R uses suppressPackageStartupMessages", {
  expect_true(check_suppress(file.path(BASE_SCRIPTS, "download_from_obis.R")))
})
test_that("download_from_iucn.R uses suppressPackageStartupMessages", {
  expect_true(check_suppress(file.path(BASE_SCRIPTS, "download_from_iucn.R")))
})

# ─────────────────────────────────────────────────────────────────────────────
# 8. Inline logger present in all new R scripts
# ─────────────────────────────────────────────────────────────────────────────

check_logger <- function(script_path) {
  lines <- readLines(script_path, warn = FALSE)
  any(grepl("log_step", lines))
}

test_that("download_from_inat.R has log_step", {
  expect_true(check_logger(file.path(BASE_SCRIPTS, "download_from_inat.R")))
})
test_that("download_from_ebird.R has log_step", {
  expect_true(check_logger(file.path(BASE_SCRIPTS, "download_from_ebird.R")))
})
test_that("download_from_obis.R has log_step", {
  expect_true(check_logger(file.path(BASE_SCRIPTS, "download_from_obis.R")))
})
test_that("download_from_iucn.R has log_step", {
  expect_true(check_logger(file.path(BASE_SCRIPTS, "download_from_iucn.R")))
})

# ─────────────────────────────────────────────────────────────────────────────
# 9. Resource files exist
# ─────────────────────────────────────────────────────────────────────────────

BASE_RES <- file.path(
  ROOT,
  "skills", "ecological-data-foundation", "resources"
)

test_that("data-citation-guide.md exists", {
  expect_true(file.exists(file.path(BASE_RES, "data-citation-guide.md")))
})

# ─────────────────────────────────────────────────────────────────────────────
# 10. Complete runs of the scripts against stand-ins for the clients (no network)
# ─────────────────────────────────────────────────────────────────────────────

# Runs the real script in a new R process where `fakes` replaces the functions of one package
run_download <- function(script, fakes, args, env = character(0)) {
  dir <- tempfile("dl"); dir.create(dir)
  code <- c(
    "library <- function(package, ...) if (!as.character(substitute(package)) %in% c('rgbif', 'rinat', 'robis', 'auk')) base::library(as.character(substitute(package)), character.only = TRUE)",
    "`::` <- function(pkg, name) { p <- as.character(substitute(pkg)); n <- as.character(substitute(name)); if (p %in% c('rinat', 'robis')) get(n, globalenv()) else getExportedValue(p, n) }",
    fakes,
    sprintf("source(%s, encoding = 'UTF-8')", deparse(normalizePath(file.path(BASE_SCRIPTS, script))))
  )
  writeLines(code, file.path(dir, "run.R"), useBytes = TRUE)
  old <- setwd(dir); on.exit(setwd(old))
  log <- suppressWarnings(system2(
    file.path(R.home("bin"), "Rscript"), shQuote(c("run.R", args)), stdout = TRUE, stderr = TRUE,
    env = c("GBIF_USER=", "GBIF_PWD=", "GBIF_EMAIL=", env)))
  csv <- list.files("out", "\\.csv$", full.names = TRUE)
  list(status = if (is.null(attr(log, "status"))) 0L else attr(log, "status"), log = paste(log, collapse = "\n"),
       csv = if (length(csv)) read_csv(csv[1], show_col_types = FALSE),
       meta = unlist(lapply(list.files("out", "\\.txt$", full.names = TRUE), readLines)))
}

# rgbif as it answers: the key is text in 3.9 and a number in 3.8; several values in a vector give
# one search for each; `fields` chooses the columns; a column that is always empty is not returned
fake_rgbif <- function(key = "'4CGXQ'", n = 20) c(
  sprintf("N <- %d; KEY <- %s", n, key), '
name_backbone <- function(name, rank) {
  if (name == "Felis onca") return(data.frame(usageKey = KEY, scientificName = "Felis onca Linnaeus, 1758", rank = "SPECIES",
    matchType = "EXACT", status = "SYNONYM", species = "Panthera onca"))
  if (name == "Panthera oncca") return(data.frame(usageKey = KEY, canonicalName = "Panthera onca", rank = "SPECIES", matchType = "VARIANT"))
  if (name != "Panthera onca") return(data.frame(usageKey = 1, scientificName = "Animalia", rank = "KINGDOM", matchType = "HIGHERRANK"))
  data.frame(usageKey = KEY, scientificName = "Panthera onca (Linnaeus, 1758)", rank = "SPECIES", matchType = "EXACT")
}
records <- function(n) data.frame(
  key = as.character(seq_len(n)), year = ifelse(seq_len(n) <= 30000, 2020, 2019 - (seq_len(n) - 30001) %/% 4000),
  month = seq_len(n) %% 12 + 1, species = "Panthera onca", scientificName = "Panthera onca (Linnaeus, 1758)",
  decimalLatitude = -5, decimalLongitude = -55, eventDate = "2020-01-01",
  coordinateUncertaintyInMeters = rep_len(c(50000, 5, rep(NA, 8)), n), issues = "")
occ_count <- function(...) N
occ_search <- function(taxonKey, hasCoordinate, occurrenceStatus, basisOfRecord, year, country = NULL, limit = 500, fields = "all",
                       coordinateUncertaintyInMeters = NULL, month = NULL, facet = NULL, facetLimit = NULL) {
  cat("SEARCH", format(limit, scientific = FALSE), "country:", country, "\n")
  if (limit > 10000) stop("GBIF takes minutes for each page above 10000")
  if (length(basisOfRecord) > 1) return(stats::setNames(rep(list(list(data = records(1))), length(basisOfRecord)), basisOfRecord))
  d <- records(N)
  if (N > 10000) {
    years <- rep_len(as.integer(strsplit(year, ",")[[1]]), 2)
    d <- d[d$year >= years[1] & d$year <= years[2] & (is.null(month) | d$month %in% month), ]
  }
  if (limit == 0) return(list(meta = list(count = nrow(d)), data = NULL, facets = if (!is.null(facet))
    stats::setNames(list(stats::setNames(as.data.frame(table(d[[facet]]), stringsAsFactors = FALSE), c("name", "count"))), facet)))
  d <- head(d, limit)
  if (!is.null(coordinateUncertaintyInMeters)) d <- d[d$coordinateUncertaintyInMeters %in% 5, ]
  if (identical(fields, "minimal")) fields <- c("key", "scientificName", "decimalLatitude", "decimalLongitude", "issues")
  list(meta = list(count = N), data = if (N > 0) d[intersect(fields, names(d))])
}
pred <- pred_lt <- pred_gte <- pred_lte <- pred_in <- function(key, value) list(key = key, value = value)
occ_download <- function(..., format = "DWCA") { cat("PREDICATES", vapply(list(...), function(p) p$key, ""), "\n"); "0000001-270101" }
occ_download_wait <- function(...) NULL
occ_download_meta <- function(key) list(status = "SUCCEEDED", doi = "10.15468/dl.test", totalRecords = 10)
occ_download_get <- function(key, path) key
occ_download_import <- function(x) records(10)
')
# rgbif 3.9 and later: the Catalogue of Life is the default, and with it the column species is often empty
newer_rgbif <- c(fake_rgbif(), '
BACKBONE_KEY <- "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"
old_backbone <- name_backbone; old_search <- occ_search; old_download <- occ_download
name_backbone <- function(name, rank, checklistKey = "col") { stopifnot(checklistKey == BACKBONE_KEY); old_backbone(name, rank) }
occ_download <- function(..., format = "DWCA", checklistKey = "col") { stopifnot(checklistKey == BACKBONE_KEY); old_download(..., format = format) }
occ_search <- function(..., checklistKey = "col") {
  r <- old_search(...)
  if (checklistKey != BACKBONE_KEY && !is.null(r$data$species)) r$data$species <- NA_character_
  r
}')
credentials <- c("GBIF_USER=x", "GBIF_PWD=x", "GBIF_EMAIL=x")
n_uncertainty <- function(meta) as.integer(sub(".*: ", "", grep("^n_uncertainty", meta, value = TRUE)))

test_that("GBIF search works with the keys of both rgbif versions and keeps records without uncertainty", {
  for (key in c("'4CGXQ'", "5219426L")) {
    r <- run_download("download_from_gbif.R", fake_rgbif(key), c("Panthera onca", "out", "BR"))
    expect_equal(r$status, 0L, info = r$log)
    expect_true(all(c("species", "eventDate", "basisOfRecord") %in% names(r$csv)))
    expect_equal(nrow(r$csv), 18L)
    expect_equal(r$csv$coordinateUncertaintyStated, !is.na(r$csv$coordinateUncertaintyInMeters))
    expect_equal(n_uncertainty(r$meta), c(2L, 16L, 2L))   # within, not stated, above
    expect_match(r$log, "SEARCH 10000 country: BR")
  }
})

test_that("GBIF large species: search with a warning without credentials, download with DOI with them", {
  r <- run_download("download_from_gbif.R", fake_rgbif(n = 100500), c("Panthera onca", "out"))
  expect_equal(r$status, 0L, info = r$log)
  expect_match(r$log, "credentials are missing")
  expect_true("completeness: PARTIAL: 100000 of 100500 records" %in% r$meta)
  expect_match(r$log, "split into 21 parts")   # 12 months of 2020, 18 years two by two
  expect_equal(anyDuplicated(r$csv$key), 0L)
  expect_equal(nrow(r$csv), 90000L)

  r <- run_download("download_from_gbif.R", fake_rgbif(n = 50001), c("Panthera onca", "out"), credentials)
  expect_equal(r$status, 0L, info = r$log)
  expect_match(r$log, "PREDICATES taxonKey")
  expect_false(grepl("PREDICATES[^\n]*coordinateUncertainty", r$log))
  expect_equal(n_uncertainty(r$meta), c(1L, 8L, 1L))
  expect_true("DOI: 10.15468/dl.test" %in% r$meta)
})

test_that("GBIF --doi forces the download and needs credentials", {
  r <- run_download("download_from_gbif.R", fake_rgbif(), c("Panthera onca", "out", "", "2000", "--doi"), credentials)
  expect_equal(r$status, 0L, info = r$log)
  expect_true(all(c("DOI: 10.15468/dl.test", "year_from: 2000") %in% r$meta))
  r <- run_download("download_from_gbif.R", fake_rgbif(), c("Panthera onca", "out", "--doi"))
  expect_equal(r$status, 1L)
  expect_no_match(r$log, "SEARCH")
})

test_that("GBIF exit code is 1 when nothing was downloaded", {
  r <- run_download("download_from_gbif.R", fake_rgbif(), c("Felis onca", "out"))
  expect_match(paste(r$log, collapse = "\n"), "'Felis onca' is a synonym of Panthera onca", fixed = TRUE)
  r <- run_download("download_from_gbif.R", fake_rgbif(), c("Panthera onka", "out"))   # matches only "Animalia"
  expect_equal(r$status, 1L)
  expect_no_match(r$log, "SEARCH")
  expect_equal(run_download("download_from_gbif.R", fake_rgbif(n = 0), c("Panthera onca", "out"))$status, 1L)
})

# get_inat_obs() with the arguments of rinat 0.1.9 and columns of the iNaturalist CSV
fake_rinat <- function(captive = "c('false', 'true', 'false')", found = 3) c(sprintf("FOUND <- %d; CAPTIVE <- %s", found, captive), '
get_inat_obs <- function(query = NULL, taxon_name = NULL, taxon_id = NULL, place_id = NULL, quality = NULL, geo = NULL,
                         annotation = NULL, year = NULL, month = NULL, day = NULL, bounds = NULL, maxresults = 100, meta = FALSE) {
  if (!is.null(quality) && !quality %in% c("casual", "research")) stop("Please enter a valid quality flag")
  d <- data.frame(id = 1:3, observed_on = "2022-03-15", latitude = -1.5, longitude = -50.2, place_guess = "Para, BR",
                  positional_accuracy = 12, public_positional_accuracy = c(28000, 12, NA),
                  coordinates_obscured = c("true", "false", "false"), captive_cultivated = CAPTIVE)
  if (meta) list(meta = list(found = FOUND, returned = 3), data = d) else d
}')

test_that("iNaturalist run removes captive organisms and uses the public accuracy", {
  for (grade in c("research", "any")) {
    r <- run_download("download_from_inat.R", fake_rinat(), c("Panthera onca", "out", "2000", "2024", grade))
    expect_equal(r$status, 0L, info = r$log)
    expect_equal(r$csv$occurrenceID, c(1, 3))
    expect_equal(r$csv$coordinateUncertaintyInMeters, c(28000, 12))
    expect_equal(r$csv$obscured, c(TRUE, FALSE))
  }
  r <- run_download("download_from_inat.R", fake_rinat(c("c(FALSE, TRUE, FALSE)"), 12000), c("Panthera onca", "out"))
  expect_equal(nrow(r$csv), 2L)
  expect_true("completeness: PARTIAL: 3 of 12000 observations" %in% r$meta)
  expect_equal(run_download("download_from_inat.R", fake_rinat("'true'"), c("Panthera onca", "out"))$status, 1L)
})

test_that("OBIS run reports the flagged records and the exit code", {
  fake <- function(flags) sprintf("occurrence <- function(...) data.frame(id = c('a', 'b'), decimalLatitude = -5, decimalLongitude = -35, flags = c(%s))", flags)
  r <- run_download("download_from_obis.R", fake("'NO_DEPTH,ON_LAND', NA"), c("Chelonia mydas", "out"))
  expect_equal(r$status, 0L, info = r$log)
  expect_equal(nrow(r$csv), 1L)
  expect_true("n_flagged_removed: 1" %in% r$meta)
  expect_equal(run_download("download_from_obis.R", fake("'ON_LAND'"), c("Chelonia mydas", "out"))$status, 1L)
  expect_equal(run_download("download_from_obis.R", "occurrence <- function(...) stop('no network')",
                            c("Chelonia mydas", "out"))$status, 1L)
})

test_that("eBird exit code is 1 when no species has records", {
  fake <- "
auk_ebd <- function(x) x
auk_species <- auk_date <- auk_protocol <- auk_country <- function(x, ...) x
auk_complete <- function(x) x
auk_filter <- function(x, file, overwrite) file.create(file)
read_ebd <- function(x) data.frame(scientific_name = 'Jabiru mycteria', common_name = 'Jabiru', latitude = -5, longitude = -55,
  observation_date = '2021-06-15', country_code = 'BR', sampling_event_identifier = 'S1', effort_distance_km = 1, duration_minutes = 60, observer_id = 'o')"
  file.create(ebd <- tempfile(fileext = ".txt"))
  r <- run_download("download_from_ebird.R", fake, c(ebd, "Jabiru mycteria", "out"))
  expect_equal(r$status, 0L, info = r$log)
  expect_equal(nrow(r$csv), 1L)
  expect_equal(run_download("download_from_ebird.R", fake, c(ebd, "Ara ararauna", "out"))$status, 1L)
})

cat("\n✓ All download-sources tests completed.\n")

test_that("GBIF records come with the species name, whatever taxonomy rgbif uses by default", {
  for (env in list(character(), credentials)) {
    r <- run_download("download_from_gbif.R", newer_rgbif, c("Panthera onca", "out", "br", if (length(env)) c("1950", "2024", "--doi")), env)
    expect_equal(r$status, 0L, info = r$log)
    expect_false(anyNA(r$csv$species))
    expect_true("country_filter: BR" %in% r$meta || any(grepl("BR", r$meta)))
  }
})

test_that("GBIF: a name with a spelling error is downloaded with a warning, under the correct name", {
  r <- run_download("download_from_gbif.R", fake_rgbif(), c("Panthera oncca", "out"))
  expect_equal(r$status, 0L, info = r$log)
  expect_match(r$log, "GBIF has no 'Panthera oncca'. Downloading the closest name, Panthera onca")
  expect_true("Name in GBIF: Panthera onca (match: VARIANT)" %in% r$meta)
})
