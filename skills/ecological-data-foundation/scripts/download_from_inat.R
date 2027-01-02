# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript download_from_inat.R <species_name_or_list_csv> <output_dir> [year_from] [year_to] [quality_grade]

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
#   species_name_or_list_csv : Species name (e.g., "Panthera onca") or path to a
#                              CSV with column "scientificName"
#   output_dir               : Directory to write outputs (created if absent)
#   year_from                : Minimum year of observation (optional, default: 2000)
#   year_to                  : Maximum year of observation (optional, default: current year)
#   quality_grade            : iNaturalist quality grade: "research" or "any" (default: "research")
#
# Outputs (per species):
#   occurrences_raw_iNat_{species}_{date}.csv  — standardised occurrence records
#   download_metadata_iNat_{species}.txt        — download provenance and citation info
#
# Standard output schema:
#   species, decimalLatitude, decimalLongitude, eventDate, countryCode,
#   basisOfRecord, coordinateUncertaintyInMeters, datasetName, occurrenceID,
#   source, download_doi
# Extra iNaturalist column:
#   obscured (TRUE when iNaturalist hides the exact place; the uncertainty is then that of the public point)
# Exit code 1 when no species was downloaded.

suppressPackageStartupMessages(library(rinat))
suppressPackageStartupMessages(library(dplyr))
suppressPackageStartupMessages(library(readr))

# ── 1. Parse arguments ───────────────────────────────────────────────────────
log_step(1, "Parse command-line arguments")
args <- commandArgs(trailingOnly = TRUE)

if (length(args) < 2) {
  species_input <- "Panthera onca"
  output_dir    <- "output/inat"
  year_from     <- 2000
  year_to       <- as.integer(format(Sys.Date(), "%Y"))
  quality_grade <- "research"
  log_warn("Fewer than 2 arguments provided. Using default values for testing.")
} else {
  species_input <- args[1]
  output_dir    <- args[2]
  year_from     <- if (length(args) >= 3) as.integer(args[3]) else 2000
  year_to       <- if (length(args) >= 4) as.integer(args[4]) else as.integer(format(Sys.Date(), "%Y"))
  quality_grade <- if (length(args) >= 5) args[5] else "research"
}

log_info("Script: download_from_inat.R | Skill: %s", SKILL_NAME)
log_info("Species input  : %s", species_input)
log_info("Output dir     : %s", output_dir)
log_info("Year range     : %d - %d", year_from, year_to)
log_info("Quality grade  : %s", quality_grade)

log_decision("quality_grade", quality_grade,
             "research = comunidade validou ID + possui coordenadas; recomendado para SDM")
log_decision("year_from", year_from, "temporal filter; 2000 balances dataset size and quality")
log_decision("captive", "FALSE",
             "excluir organismos em cativeiro/cultivados (nao representam distribuicao selvagem)")

# ── 2. Create output directory ───────────────────────────────────────────────
log_step(2, "Create output directory")
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
log_info("Output directory ready: %s", output_dir)

# ── 3. Build species list ────────────────────────────────────────────────────
log_step(3, "Build species list")
if (grepl("\\.csv$", species_input, ignore.case = TRUE) && file.exists(species_input)) {
  tryCatch({
    species_df <- read_csv(species_input, show_col_types = FALSE)
    if (!"scientificName" %in% names(species_df)) {
      log_error(
        "Coluna 'scientificName' nao encontrada em: %s\nProbable cause: CSV mal formatado.\nCheck o cabecalho do arquivo.\nPrevious skill: ecological-data-foundation",
        species_input
      )
      stop("Missing column 'scientificName'")
    }
    species_list <- unique(trimws(species_df$scientificName))
    log_info("Batch mode: %d species loaded from %s", length(species_list), species_input)
    log_decision("mode", "batch", "argument is a valid CSV with scientificName column")
  }, error = function(e) {
    log_error(
      "Failed to read lista de especies: %s\nProbable cause: CSV file invalido.\nCheck: %s\nPrevious skill: ecological-data-foundation",
      conditionMessage(e), species_input
    )
    stop(e)
  })
} else {
  species_list <- trimws(species_input)
  log_info("Modo especie unica: %s", species_list)
  log_decision("mode", "single_species", "argument is not a CSV file")
}

# ── 4. Download function ─────────────────────────────────────────────────────
download_inat_species <- function(sp_name) {
  log_info("--- Iniciando download iNaturalist: %s ---", sp_name)
  today_str <- format(Sys.Date(), "%Y%m%d")
  safe_name <- gsub(" ", "_", sp_name)

  # Build date filters
  d_from <- paste0(year_from, "-01-01")
  d_to   <- paste0(year_to,   "-12-31")

  occ_raw <- tryCatch({
    rinat::get_inat_obs(
      taxon_name  = sp_name,
      quality     = if (quality_grade != "any") quality_grade,
      geo         = TRUE,
      maxresults  = 10000,
      meta        = TRUE
    )
  }, error = function(e) {
    log_error(
      "Failed in get_inat_obs for '%s': %s\nProbable cause: no internet connection or iNaturalist API unavailable.\nCheck your connection and try again.\nPrevious skill: ecological-data-foundation",
      sp_name, conditionMessage(e)
    )
    stop(e)
  })

  n_found <- occ_raw$meta$found
  occ_raw <- occ_raw$data
  if (is.null(occ_raw) || NROW(occ_raw) == 0 || !is.data.frame(occ_raw)) {
    log_warn("No records found for '%s' in iNaturalist.", sp_name)
    return(invisible(NULL))
  }

  n_raw <- nrow(occ_raw)
  log_info("Raw records recuperados: %d", n_raw)
  completeness <- "all the observations found"
  if (n_raw < n_found) {
    completeness <- sprintf("PARTIAL: %d of %d observations", n_raw, as.integer(n_found))
    log_warn("%s. rinat gives at most 10000, and the filters below come after that.", completeness)
  }

  # ── Remove captive and cultivated organisms ────────────────────────────────
  # get_inat_obs() has no argument for this; the answer has a column with "true" or "false"
  is_true <- function(x) tolower(as.character(x)) %in% "true"
  if (!"captive_cultivated" %in% names(occ_raw)) {
    stop("iNaturalist answer without the column 'captive_cultivated': captive organisms cannot be removed.")
  }
  occ_raw <- occ_raw[!is_true(occ_raw$captive_cultivated), ]
  log_info("Records after removing captive or cultivated: %d", nrow(occ_raw))

  # ── Filter by year range ───────────────────────────────────────────────────
  if ("observed_on" %in% names(occ_raw)) {
    occ_raw$obs_year <- as.integer(substr(occ_raw$observed_on, 1, 4))
    occ_raw <- occ_raw[!is.na(occ_raw$obs_year) &
                         occ_raw$obs_year >= year_from &
                         occ_raw$obs_year <= year_to, ]
    log_info("Records after year filter (%d-%d): %d", year_from, year_to, nrow(occ_raw))
  }

  if (nrow(occ_raw) == 0) {
    log_warn("No records left for '%s' after the filters.", sp_name)
    return(invisible(NULL))
  }

  # For an obscured place the public accuracy is the real one (the point is moved by kilometres)
  accuracy <- as.numeric(occ_raw$positional_accuracy)
  if ("public_positional_accuracy" %in% names(occ_raw)) {
    accuracy <- dplyr::coalesce(as.numeric(occ_raw$public_positional_accuracy), accuracy)
  }

  # ── Standardise to output schema ──────────────────────────────────────────
  std <- data.frame(
    species                        = sp_name,
    decimalLatitude                = as.numeric(occ_raw$latitude),
    decimalLongitude               = as.numeric(occ_raw$longitude),
    eventDate                      = as.character(occ_raw$observed_on),
    countryCode                    = as.character(occ_raw$place_guess),   # iNat has no ISO code
    basisOfRecord                  = "HUMAN_OBSERVATION",
    coordinateUncertaintyInMeters  = accuracy,
    datasetName                    = "iNaturalist",
    occurrenceID                   = as.character(occ_raw$id),
    source                         = "iNaturalist",
    download_doi                   = NA_character_,
    obscured                       = if ("coordinates_obscured" %in% names(occ_raw)) is_true(occ_raw$coordinates_obscured) else NA,
    stringsAsFactors               = FALSE
  )

  # Remove records with missing coordinates
  n_before <- nrow(std)
  std <- std[!is.na(std$decimalLatitude) & !is.na(std$decimalLongitude), ]
  n_removed <- n_before - nrow(std)
  if (n_removed > 0) {
    log_warn("%d registros removidos por coordenadas missing.", n_removed)
  }

  n_final <- nrow(std)
  if (n_final == 0) stop("None of the ", n_before, " observations has readable coordinates")
  log_info("Records with valid coordinates: %d", n_final)

  if (n_final < 30) {
    log_warn(
      "Insufficient records for reliable SDM (n = %d). Consider: (1) expanding the time period, (2) using quality='any', (3) combining with other data sources.",
      n_final
    )
  }

  # ── Save CSV ───────────────────────────────────────────────────────────────
  csv_path <- file.path(output_dir, paste0("occurrences_raw_iNat_", safe_name, "_", today_str, ".csv"))
  tryCatch({
    write_csv(std, csv_path)
    log_info("Written: %s (%d registros)", csv_path, n_final)
  }, error = function(e) {
    log_error(
      "Failed to gravar CSV para '%s': %s\nProbable cause: sem permissao de escrita em '%s'.\nPrevious skill: ecological-data-foundation",
      sp_name, conditionMessage(e), output_dir
    )
    stop(e)
  })

  # ── Save metadata ──────────────────────────────────────────────────────────
  meta_lines <- c(
    paste("Species:", sp_name),
    paste("Source: iNaturalist (https://www.inaturalist.org)"),
    paste("Quality grade:", quality_grade),
    paste("Year range:", year_from, "-", year_to),
    paste("Captive excluded: TRUE"),
    paste("Geo-referenced only: TRUE"),
    paste("n_records:", n_final),
    paste("completeness:", completeness),
    paste("Download date:", Sys.Date()),
    paste("Citation: iNaturalist contributors and the California Academy of Sciences (", format(Sys.Date(), "%Y"),
          "). iNaturalist Research-grade Observations. iNaturalist.org. Accessed ", Sys.Date(), ".", sep = ""),
    paste("License: CC BY-NC (individual records may vary; see iNaturalist for details)"),
    paste("Note: iNaturalist does not issue download DOIs; record the access date for reproducibility.")
  )
  meta_path <- file.path(output_dir, paste0("download_metadata_iNat_", safe_name, ".txt"))
  tryCatch({
    writeLines(meta_lines, meta_path)
    log_info("Written: %s", meta_path)
  }, error = function(e) {
    log_error(
      "Failed to save metadata for '%s': %s\nProbable cause: sem permissao de escrita.\nPrevious skill: ecological-data-foundation",
      sp_name, conditionMessage(e)
    )
    stop(e)
  })

  return(invisible(csv_path))
}

# ── 5. Run for all species ───────────────────────────────────────────────────
log_step(4, "Run iNaturalist download for all species")
missing_species <- character(0)
for (sp in species_list) {
  csv_written <- tryCatch(
    download_inat_species(sp),
    error = function(e) {
      log_error(
        "Failed to download '%s' from iNaturalist: %s\nProbable cause: network error or species not found.\nCheck logs above.\nPrevious skill: ecological-data-foundation",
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
log_info("iNaturalist downloads completed. Check: %s", output_dir)
