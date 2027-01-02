# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript download_from_gbif.R <species_name_or_list_csv> <output_dir> [country_code] [year_from] [year_to] [--doi]

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "ecological-data-foundation"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

#
# Arguments:
#   species_name_or_list_csv : Either a species name (e.g., "Panthera onca") or
#                              path to a CSV file with column "scientificName"
#   output_dir               : Directory to write outputs (created if absent)
#   country_code             : ISO 3166-1 alpha-2 country code to restrict records (optional)
#   year_from                : Minimum year of occurrence records (optional, default: 1950)
#   year_to                  : Maximum year of occurrence records (optional, default: current year)
#   --doi                    : Use the asynchronous download, which has a DOI, for any number of records
#                              (needs GBIF_USER, GBIF_PWD and GBIF_EMAIL). Without it, only species
#                              above 50,000 records use that download
#
# Outputs (per species):
#   occurrences_raw_GBIF_{species}_{date}.csv  — occurrence records
#   download_metadata_{species}.txt            — download info including DOI for citation
#
# Coordinate uncertainty: records above 10 km are removed. Records that do not state it are kept,
# with FALSE in the column coordinateUncertaintyStated. The metadata file has the three counts.
# Exit code 1 when no species was downloaded.

suppressPackageStartupMessages(library(rgbif))
suppressPackageStartupMessages(library(dplyr))
suppressPackageStartupMessages(library(readr))

LARGE_DATASET_THRESHOLD <- 50000L
SEARCH_LIMIT            <- 100000L   # most records the occurrence search downloads for one species
MAX_OFFSET              <- 10000L    # from this offset on, GBIF sends so slowly that a page takes minutes
COORD_UNCERTAINTY_MAX   <- 10000L    # metres
# GBIF Backbone Taxonomy, as in the Python script. rgbif 3.9 and later use the Catalogue of Life by default, and then
# many records come without a value in the column species. Earlier versions only know the backbone.
BACKBONE <- "d7dddbf4-2cf0-4f39-9b2a-bb099caae36c"
backbone_for <- function(f) if ("checklistKey" %in% names(formals(f))) list(checklistKey = BACKBONE)

# ── 1. Parse arguments ──────────────────────────────────────────────────────
log_step(1, "Parse command-line arguments")
args <- commandArgs(trailingOnly = TRUE)
force_doi <- "--doi" %in% args
args <- args[args != "--doi"]

if (length(args) < 2) {
  species_input <- "Panthera onca"
  output_dir    <- "output/gbif"
  country_code  <- NULL
  year_from     <- 1950
  year_to       <- as.integer(format(Sys.Date(), "%Y"))
  log_warn("Fewer than 2 arguments provided. Using default values for testing.")
} else {
  species_input <- args[1]
  output_dir    <- args[2]
  country_code  <- if (length(args) >= 3 && args[3] != "") toupper(args[3]) else NULL
  year_from     <- if (length(args) >= 4) as.integer(args[4]) else 1950
  year_to       <- if (length(args) >= 5) as.integer(args[5]) else as.integer(format(Sys.Date(), "%Y"))
}

log_info("Script: download_from_gbif.R | Skill: %s", SKILL_NAME)
log_info("Species input : %s", species_input)
log_info("Output dir   : %s", output_dir)
log_info("Country code : %s", ifelse(is.null(country_code), "none", country_code))
log_info("Year range   : %d - %d", year_from, year_to)

log_decision("year_from", year_from, "lower bound of record period; 1950 = post-modern era")
log_decision("year_to",   year_to,   "upper bound of record period; current year by default")
log_decision(
  "coord_uncertainty_max_m", sprintf("%d", COORD_UNCERTAINTY_MAX),
  "remove records above 10 km; keep and mark those without a stated value"
)

# Credentials from the environment or from the rgbif options (gbif_user, gbif_pwd, gbif_email)
has_credentials <- all(vapply(c("GBIF_USER", "GBIF_PWD", "GBIF_EMAIL"),
                              function(v) nzchar(getOption(tolower(v), Sys.getenv(v))), NA))
if (!has_credentials) {
  log_warn("GBIF credentials not set (GBIF_USER, GBIF_PWD, GBIF_EMAIL): no download with DOI. See docs/GBIF_SETUP.md.")
  if (force_doi) stop("--doi needs GBIF credentials. See docs/GBIF_SETUP.md, or run without --doi.")
}

# ── 2. Create output directory ───────────────────────────────────────────────
log_step(2, "Create output directory")
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
log_info("Output directory ready: %s", output_dir)

# ── 3. Build species list ────────────────────────────────────────────────────
log_step(3, "Build species list")
# If input is a CSV file, read the scientificName column; otherwise treat as species name
if (grepl("\\.csv$", species_input, ignore.case = TRUE) && file.exists(species_input)) {
  tryCatch({
    species_df   <- read_csv(species_input, show_col_types = FALSE)
    if (!"scientificName" %in% names(species_df)) {
      log_error(
        "Coluna 'scientificName' nao encontrada em: %s\nProbable cause: CSV de lista de especies mal formatado.\nCheck o cabecalho do arquivo.\nPrevious skill: ecological-data-foundation",
        species_input
      )
      stop("Missing column 'scientificName' in: ", species_input)
    }
    species_list <- unique(trimws(species_df$scientificName))
    log_info("Batch mode: %d species loaded from %s", length(species_list), species_input)
    log_decision("mode", "batch", "argument is a valid CSV with scientificName column")
  }, error = function(e) {
    log_error(
      "Failed to read lista de especies: %s\nProbable cause: CSV file invalido ou missing.\nCheck: %s\nPrevious skill: ecological-data-foundation",
      conditionMessage(e), species_input
    )
    stop(e)
  })
} else {
  species_list <- trimws(species_input)
  log_info("Modo especie unica: %s", species_list)
  log_decision("mode", "single_species", "argument is not an existing CSV file")
}

# ── 4. Default filters ───────────────────────────────────────────────────────
log_step(4, "Define default download filters")
# Applied to all downloads regardless of species:
# - hasCoordinate=TRUE: only georeferenced records
# - occurrenceStatus=PRESENT: no absence records
# - basisOfRecord: only field/specimen observations (no literature, fossils)
# Coordinate uncertainty is checked after the download: as a request filter, GBIF also leaves out
# every record that does not state it.

basis_of_record_values <- c(
  "HUMAN_OBSERVATION",
  "MACHINE_OBSERVATION",
  "PRESERVED_SPECIMEN"
)
log_decision(
  "basis_of_record",
  paste(basis_of_record_values, collapse = ","),
  "apenas observacoes de campo/especimes; exclui literatura e fosseis"
)

# Columns of the search result ("minimal" has no species or eventDate, needed by clean_occurrences)
search_fields <- c(
  "key", "species", "scientificName", "decimalLatitude", "decimalLongitude", "eventDate", "year",
  "countryCode", "stateProvince", "locality", "basisOfRecord", "coordinateUncertaintyInMeters",
  "datasetKey", "datasetName", "occurrenceID", "institutionCode", "recordedBy", "license", "issues"
)

# Splits a search by years, and large years by month, into parts of up to MAX_OFFSET records.
# Newest years first. A month above MAX_OFFSET stays as one part and is cut there.
split_search <- function(search_args, n_found) {
  if (n_found <= MAX_OFFSET) return(list(search_args))
  count_by <- function(field, args) {
    d <- do.call(occ_search, c(args, list(limit = 0, facet = field, facetLimit = 1000)))$facets[[field]]
    d$name <- as.integer(d$name)
    d[order(-d$name), ]
  }
  years <- count_by("year", search_args)
  parts <- list()
  block <- integer(0)
  add_block <- function() {
    if (length(block)) parts[[length(parts) + 1]] <<- modifyList(search_args, list(year = paste(range(block), collapse = ",")))
    block <<- integer(0)
  }
  for (i in seq_len(nrow(years))) {
    if (sum(years$count[years$name %in% c(block, years$name[i])]) > MAX_OFFSET) add_block()
    if (years$count[i] > MAX_OFFSET) {
      one_year <- modifyList(search_args, list(year = as.character(years$name[i])))
      for (m in count_by("month", one_year)$name) parts[[length(parts) + 1]] <- c(one_year, list(month = m))
    } else {
      block <- c(block, years$name[i])
    }
  }
  add_block()
  parts
}

# ── 5. Download function (single species) ────────────────────────────────────
download_species <- function(sp_name) {
  log_info("--- Iniciando download: %s ---", sp_name)
  today_str <- format(Sys.Date(), "%Y%m%d")
  safe_name <- gsub(" ", "_", sp_name)

  # Lookup GBIF taxon key (backbone match)
  taxon_match <- tryCatch(
    do.call(name_backbone, c(list(name = sp_name, rank = "SPECIES"), backbone_for(name_backbone))),
    error = function(e) {
      log_error(
        "Failed to fetch taxon key from GBIF backbone for '%s': %s\nProbable cause: no internet connection or GBIF API unavailable.\nCheck your connection and try again.\nPrevious skill: ecological-data-foundation",
        sp_name, conditionMessage(e)
      )
      stop(e)
    }
  )

  if (identical(taxon_match$matchType, "HIGHERRANK")) {   # e.g. a misspelled name matches "Animalia"
    log_warn("GBIF has no species '%s', only the %s %s. Check the spelling.",
             sp_name, taxon_match$rank, taxon_match$scientificName)
    return(invisible(NULL))
  }
  if (is.null(taxon_match[["usageKey"]])) {
    log_warn("GBIF taxon key not found for '%s'. Skipping.", sp_name)
    return(invisible(NULL))
  }
  matched <- taxon_match[["canonicalName"]]
  if (!identical(taxon_match$matchType, "EXACT") && !is.null(matched)) {   # a small spelling error
    log_warn("GBIF has no '%s'. Downloading the closest name, %s: check that this is the species you want.", sp_name, matched)
    safe_name <- gsub(" ", "_", matched)                                    # one file per species, whatever the spelling
  }
  if (identical(taxon_match$status, "SYNONYM")) {
    log_warn("'%s' is a synonym of %s in GBIF. This download may hold only a small part of the records: use the accepted name.",
             sp_name, if (is.null(taxon_match$species)) "another name" else taxon_match$species)
  }
  taxon_key <- taxon_match$usageKey
  log_info("GBIF taxon key: %s for '%s'", taxon_key, sp_name)

  # Build predicates for occ_download
  preds <- list(
    pred("taxonKey",       taxon_key),
    pred("hasCoordinate",  TRUE),
    pred("occurrenceStatus", "PRESENT"),
    pred_in("basisOfRecord", basis_of_record_values),
    pred_gte("year", year_from),
    pred_lte("year", year_to)
  )
  if (!is.null(country_code)) {
    preds <- c(preds, list(pred("country", country_code)))
    log_info("Country filter applied: %s", country_code)
  }

  # Decide between occ_search (quick, no DOI) and occ_download (DOI, reproducible)
  # Several values go in one text with ";": a vector makes rgbif run one search per value
  search_args <- list(
    taxonKey         = taxon_key,
    hasCoordinate    = TRUE,
    occurrenceStatus = "PRESENT",
    basisOfRecord    = paste(basis_of_record_values, collapse = ";"),
    year             = paste(year_from, year_to, sep = ",")
  )
  search_args <- c(search_args, backbone_for(occ_search))
  if (!is.null(country_code)) search_args$country <- country_code
  n_found <- do.call(occ_search, c(search_args, list(limit = 0)))$meta$count
  log_info("Records in GBIF with these filters: %d", n_found)
  large <- n_found > LARGE_DATASET_THRESHOLD

  if (force_doi || (large && has_credentials)) {
    log_decision(
      "download_method", "occ_download",
      sprintf("%d records, --doi %s -> asynchronous download with DOI", n_found,
              if (force_doi) "given" else "not given")
    )

    dl_key <- tryCatch(
      do.call(occ_download, c(preds, list(format = "SIMPLE_CSV"), backbone_for(occ_download))),
      error = function(e) {
        log_error(
          "Failed to start occ_download for '%s': %s\nProbable cause: GBIF credentials invalid (GBIF_USER, GBIF_PWD, GBIF_EMAIL) or API unavailable.\nCheck: usethis::edit_r_environ() and the GBIF variables.\nPrevious skill: ecological-data-foundation",
          sp_name, conditionMessage(e)
        )
        stop(e)
      }
    )

    log_info("Download iniciado. Aguardando conclusao (verificacao a cada 30s)...")
    occ_download_wait(dl_key, status_ping = 30)

    # Retrieve DOI from metadata
    meta <- occ_download_meta(dl_key)
    if (!identical(toupper(meta$status), "SUCCEEDED")) stop("GBIF download ended with status: ", meta$status)
    doi  <- if (is.null(meta$doi)) NA_character_ else meta$doi
    if (!is.null(meta$totalRecords)) n_found <- meta$totalRecords
    log_info("DOI gerado: %s", ifelse(is.na(doi), "N/D", doi))

    # Import data
    occ_raw <- tryCatch({
      occ_download_get(dl_key, path = tempdir()) |>
        occ_download_import()
    }, error = function(e) {
      log_error(
        "Failed to import GBIF download for '%s': %s\nProbable cause: corrupted or expired download file.\nCheck status at: https://www.gbif.org/user/download\nPrevious skill: ecological-data-foundation",
        sp_name, conditionMessage(e)
      )
      stop(e)
    })

  } else {
    if (large) {
      log_warn(
        "Dataset is large (%d records) but GBIF credentials are missing: using occ_search instead (no DOI, at most %d records).",
        n_found, SEARCH_LIMIT
      )
    }
    log_decision(
      "download_method", "occ_search",
      sprintf("%d records, %s -> occ_search; no DOI", n_found,
              if (large) "no credentials" else "small dataset")
    )
    log_warn("occ_search does not generate a DOI. For publications, use --doi.")
    doi <- NA_character_
    dl_key <- NA_character_

    occ_raw <- tryCatch({
      parts <- split_search(search_args, n_found)
      if (length(parts) > 1) log_info("Search split into %d parts by year or month", length(parts))
      found <- list()
      n_got <- 0
      for (part in parts) {
        if (n_got >= SEARCH_LIMIT) break
        found[[length(found) + 1]] <- do.call(
          occ_search, c(part, list(limit = min(MAX_OFFSET, SEARCH_LIMIT - n_got), fields = search_fields)))$data
        n_got <- sum(vapply(found, NROW, 0L))
        log_info("  Fetched %d records", n_got)
      }
      bind_rows(found)
    }, error = function(e) {
      log_error(
        "Failed in occ_search for '%s': %s\nProbable cause: no internet connection or GBIF API unavailable.\nCheck your connection and try again.\nPrevious skill: ecological-data-foundation",
        sp_name, conditionMessage(e)
      )
      stop(e)
    })
  }

  occ_raw <- if (is.null(occ_raw)) data.frame() else as.data.frame(occ_raw)
  completeness <- "all the records found"
  if (nrow(occ_raw) < n_found) {
    completeness <- sprintf("PARTIAL: %d of %d records", nrow(occ_raw), n_found)
    log_warn(
      "%s. The records obtained are not a random sample. Use --doi with GBIF credentials, or split the download by country or years.",
      completeness
    )
  }

  # A column that is empty in every record is missing from the search result
  for (col in setdiff(if (is.na(dl_key)) search_fields, names(occ_raw))) occ_raw[[col]] <- rep(NA, nrow(occ_raw))

  # Remove records above the uncertainty limit; keep and mark those that state no value
  uncertainty <- suppressWarnings(as.numeric(occ_raw$coordinateUncertaintyInMeters))
  above <- !is.na(uncertainty) & uncertainty > COORD_UNCERTAINTY_MAX
  n_within <- sum(!is.na(uncertainty) & !above)
  n_not_stated <- sum(is.na(uncertainty))
  occ_raw$coordinateUncertaintyStated <- !is.na(uncertainty)
  occ_raw <- occ_raw[!above, , drop = FALSE]
  log_info(
    "Coordinate uncertainty: %d records within %d m (kept), %d without a stated value (kept), %d above the limit (removed)",
    n_within, COORD_UNCERTAINTY_MAX, n_not_stated, sum(above)
  )

  n_raw <- nrow(occ_raw)
  log_info("Records kept: %d", n_raw)

  if (n_raw < 30) {
    log_warn(
      "Insufficient records for reliable SDM (n = %d). Consider: (1) relaxing filters, (2) expanding geographic scope, (3) using additional data sources.",
      n_raw
    )
  }

  # ── Save occurrence CSV ───────────────────────────────────────────────────
  csv_name <- file.path(output_dir,
                         paste0("occurrences_raw_GBIF_", safe_name, "_", today_str, ".csv"))
  tryCatch({
    if (n_raw > 0) {
      write_csv(occ_raw, csv_name)
      log_info("Written: %s", csv_name)
    } else {
      log_warn("No records to write for '%s'.", sp_name)
    }
  }, error = function(e) {
    log_error(
      "Failed to gravar CSV de ocorrencias para '%s': %s\nProbable cause: sem permissao de escrita em '%s'.\nPrevious skill: ecological-data-foundation",
      sp_name, conditionMessage(e), output_dir
    )
    stop(e)
  })

  # ── Save metadata (including DOI for citation) ────────────────────────────
  meta_text <- c(
    paste("Species:", sp_name),
    paste0("Name in GBIF: ", if (is.null(matched)) "not given" else matched, " (match: ", taxon_match$matchType, ")"),
    paste("GBIF taxon key:", taxon_key, "(GBIF Backbone Taxonomy)"),
    paste("Download key:", dl_key),
    paste("DOI:", ifelse(is.na(doi), "NOT AVAILABLE (used occ_search)", doi)),
    paste("Citation:",
          ifelse(!is.na(doi),
                 paste0("GBIF.org (", format(Sys.Date(), "%Y"), ") GBIF Occurrence Download. ",
                        "https://doi.org/", doi, " Accessed on ", Sys.Date()),
                 "occ_search used — no citable DOI. Run again with --doi for publication.")),
    paste("Download date:", Sys.Date()),
    paste("n_records:", n_raw),
    paste("completeness:", completeness),
    paste("year_from:", year_from),
    paste("year_to:", year_to),
    paste("country_filter:", ifelse(is.null(country_code), "none", country_code)),
    paste("basisOfRecord:", paste(basis_of_record_values, collapse = ", ")),
    paste("coordinateUncertainty_max_m:", COORD_UNCERTAINTY_MAX),
    paste("n_uncertainty_within_limit (kept):", n_within),
    paste("n_uncertainty_not_stated (kept):", n_not_stated),
    paste("n_uncertainty_above_limit (removed):", sum(above))
  )

  meta_path <- file.path(output_dir, paste0("download_metadata_", safe_name, ".txt"))
  tryCatch({
    writeLines(meta_text, meta_path)
    log_info("Written: %s", meta_path)
  }, error = function(e) {
    log_error(
      "Failed to save metadata for '%s': %s\nProbable cause: sem permissao de escrita em '%s'.\nPrevious skill: ecological-data-foundation",
      sp_name, conditionMessage(e), output_dir
    )
    stop(e)
  })

  return(invisible(if (n_raw > 0) csv_name))
}

# ── 6. Run for all species ───────────────────────────────────────────────────
log_step(5, "Run download for all species")
missing_species <- character(0)
for (sp in species_list) {
  csv_written <- tryCatch(
    download_species(sp),
    error = function(e) {
      log_error(
        "Failed to download '%s': %s\nProbable cause: network error, taxon not found, or invalid GBIF credentials.\nCheck logs above for details.\nPrevious skill: ecological-data-foundation",
        sp, conditionMessage(e)
      )
      NULL
    }
  )
  if (is.null(csv_written)) missing_species <- c(missing_species, sp)
}

if (length(missing_species) > 0) {
  log_warn("No records downloaded for %d of %d species: %s",
           length(missing_species), length(species_list), paste(missing_species, collapse = ", "))
}
if (length(missing_species) == length(species_list)) {
  log_error("Nothing was downloaded.")
  quit(status = 1)
}
log_info("Downloads completed. Check: %s", output_dir)
