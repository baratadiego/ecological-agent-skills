# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Download occurrence records from iNaturalist via pyinaturalist.

Usage: python download_from_inat.py <species_name_or_list_csv> <output_dir> [year_from] [year_to] [quality_grade]

Arguments:
    species_name_or_list_csv : Species name (e.g., "Panthera onca") or path to CSV
                               with column 'scientificName'
    output_dir               : Directory for outputs (created if absent)
    year_from                : Minimum observation year (default: 2000)
    year_to                  : Maximum observation year (default: current year)
    quality_grade            : 'research' or 'any' (default: 'research')

Outputs (per species):
    occurrences_raw_iNat_{species}_{date}.csv  — standardised occurrence records
    download_metadata_iNat_{species}.txt        — download provenance and citation

Standard output schema:
    species, decimalLatitude, decimalLongitude, eventDate, countryCode,
    basisOfRecord, coordinateUncertaintyInMeters, datasetName, occurrenceID,
    source, download_doi
Extra iNaturalist column:
    obscured (True when iNaturalist hides the exact place; the uncertainty is then that of the public point)
Exit code 1 when no species was downloaded.
"""

import logging
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "ecological-data-foundation"
_LOG_DIR   = Path("logs")
_LOG_DIR.mkdir(parents=True, exist_ok=True)
_log_file  = _LOG_DIR / f"skill_{SKILL_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [" + SKILL_NAME + "] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(_log_file, encoding="utf-8"),
    ],
)
logger = logging.getLogger(SKILL_NAME)

def log_step(n: int, desc: str) -> None:
    logger.info("-- STEP %d: %s", n, desc)

def log_decision(var: str, val, why: str) -> None:
    logger.info("DECISION | %s = %s | %s", var, val, why)


from datetime import date

try:
    import pandas as pd
    import pyinaturalist
    from pyinaturalist import get_observations
except ImportError as e:
    logger.error(
        "Dependencia missing: %s\n  Instale com: pip install pyinaturalist pandas\n  Previous skill: ecological-data-foundation",
        e,
    )
    sys.exit(1)


# ── Constants ─────────────────────────────────────────────────────────────────
MAX_RESULTS_PER_PAGE = 200   # iNaturalist API page size limit
MAX_TOTAL_RESULTS    = 10000 # practical cap for single-species query


# ── Helper functions ──────────────────────────────────────────────────────────

def fetch_observations(taxon_name: str, year_from: int, year_to: int,
                        quality_grade: str) -> tuple[list[dict], int]:
    """Fetch the observations of a taxon page by page, and the total that iNaturalist reports."""
    all_results = []
    total_results = 0
    page = 1
    while True:
        try:
            response = get_observations(
                taxon_name=taxon_name,
                quality_grade=None if quality_grade == "any" else quality_grade,
                geo=True,
                captive=False,
                d1=f"{year_from}-01-01",
                d2=f"{year_to}-12-31",
                per_page=MAX_RESULTS_PER_PAGE,
                page=page,
                order="desc",
                order_by="created_at",
            )
        except Exception as e:
            logger.error(
                "Failed in get_observations (page=%d, taxon='%s'): %s\n  Probable cause: no internet connection or iNaturalist API unavailable.\n  Previous skill: ecological-data-foundation",
                page, taxon_name, e,
            )
            raise

        results = response.get("results", [])
        if not results:
            break
        all_results.extend(results)
        logger.info("Pagina %d: %d registros recuperados (total acumulado: %d)",
                    page, len(results), len(all_results))

        total_results = response.get("total_results") or len(all_results)
        if len(all_results) >= min(total_results, MAX_TOTAL_RESULTS):
            break
        if len(results) < MAX_RESULTS_PER_PAGE:
            break
        page += 1

    return all_results, total_results


def standardise_records(observations: list[dict], species_name: str) -> "pd.DataFrame":
    """Convert iNaturalist observation dicts to the standard occurrence schema."""
    rows = []
    for obs in observations:
        # pyinaturalist gives [lat, lon]; the raw API gives "lat,lon"
        loc = obs.get("location") or ""
        try:
            lat, lon = (float(v) for v in (loc.split(",") if isinstance(loc, str) else loc))
        except (TypeError, ValueError):
            lat, lon = None, None
        # For an obscured place the public accuracy is the real one (the point is moved by kilometres)
        accuracy = obs.get("public_positional_accuracy")
        if accuracy is None:
            accuracy = obs.get("positional_accuracy")

        taxon    = obs.get("taxon", {}) or {}
        place    = obs.get("place_guess", "")

        rows.append({
            "species":                       species_name,
            "decimalLatitude":               lat,
            "decimalLongitude":              lon,
            "eventDate":                     obs.get("observed_on", ""),
            "countryCode":                   place,
            "basisOfRecord":                 "HUMAN_OBSERVATION",
            "coordinateUncertaintyInMeters": accuracy,
            "datasetName":                   "iNaturalist",
            "occurrenceID":                  str(obs.get("id", "")),
            "source":                        "iNaturalist",
            "download_doi":                  None,
            "obscured":                      obs.get("obscured"),
        })
    df = pd.DataFrame(rows)
    # Drop records missing coordinates
    df = df.dropna(subset=["decimalLatitude", "decimalLongitude"])
    if rows and df.empty:
        raise ValueError(f"None of the {len(rows)} observations has readable coordinates")
    return df


def save_metadata(output_dir: Path, species_name: str, n_records: int,
                  year_from: int, year_to: int, quality_grade: str,
                  partial: str | None = None) -> None:
    safe_name = species_name.replace(" ", "_")
    today = date.today().isoformat()
    year  = date.today().year
    lines = [
        f"Species: {species_name}",
        f"Source: iNaturalist (https://www.inaturalist.org)",
        f"Quality grade: {quality_grade}",
        f"Year range: {year_from} - {year_to}",
        f"Captive excluded: True",
        f"Geo-referenced only: True",
        f"n_records: {n_records}",
        f"completeness: {partial or 'all the observations found'}",
        f"Download date: {today}",
        (f"Citation: iNaturalist contributors and the California Academy of Sciences ({year}). "
         f"iNaturalist Research-grade Observations. iNaturalist.org. Accessed {today}."),
        "License: CC BY-NC (individual records may vary; see iNaturalist for details)",
        "Note: iNaturalist does not issue download DOIs; record the access date for reproducibility.",
    ]
    meta_path = output_dir / f"download_metadata_iNat_{safe_name}.txt"
    try:
        meta_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("Metadata saved: %s", meta_path)
    except OSError as e:
        logger.error(
            "Failed to gravar metadados em '%s': %s\n  Probable cause: sem permissao de escrita.\n  Previous skill: ecological-data-foundation",
            meta_path, e,
        )
        raise


# ── Main download logic ────────────────────────────────────────────────────────

def download_species(species_name: str, output_dir: Path,
                     year_from: int, year_to: int, quality_grade: str) -> bool:
    """Download one species. Returns True if a file with records was written."""
    logger.info("--- Iniciando download iNaturalist: %s ---", species_name)
    today_str = date.today().strftime("%Y%m%d")
    safe_name = species_name.replace(" ", "_")

    log_step(1, f"Fetch iNaturalist observations for '{species_name}'")
    observations, n_found = fetch_observations(species_name, year_from, year_to, quality_grade)
    logger.info("Total observations retrieved: %d", len(observations))
    partial = None
    if len(observations) < n_found:
        partial = f"PARTIAL: {len(observations)} of {n_found} observations, the most recent ones"
        logger.warning("%s. Split the download by years to get the rest.", partial)

    if not observations:
        logger.warning("No records found for '%s'.", species_name)
        return False

    log_step(2, "Standardise records to output schema")
    df = standardise_records(observations, species_name)
    n_final = len(df)
    logger.info("Records with valid coordinates: %d", n_final)

    if n_final < 30:
        logger.warning(
            "Insufficient records for reliable SDM (n = %d). Consider: (1) extending date range, (2) using quality='any', (3) combining with GBIF.",
            n_final,
        )

    log_step(3, "Write occurrences CSV")
    csv_path = output_dir / f"occurrences_raw_iNat_{safe_name}_{today_str}.csv"
    try:
        df.to_csv(csv_path, index=False)
        logger.info("Written: %s (%d registros)", csv_path, n_final)
    except OSError as e:
        logger.error(
            "Failed to gravar CSV para '%s': %s\n  Probable cause: sem permissao de escrita em '%s'.\n  Previous skill: ecological-data-foundation",
            species_name, e, output_dir,
        )
        raise

    log_step(4, "Save download metadata")
    save_metadata(output_dir, species_name, n_final, year_from, year_to, quality_grade, partial)
    return True


# ── Entry point ────────────────────────────────────────────────────────────────

def main():
    logger.info("Script: download_from_inat.py | Skill: %s", SKILL_NAME)

    argv = sys.argv[1:]

    if len(argv) < 2:
        species_input = "Panthera onca"
        output_dir    = Path("output/inat")
        year_from     = 2000
        year_to       = date.today().year
        quality_grade = "research"
        logger.warning("Fewer than 2 arguments provided. Using default values for testing.")
    else:
        species_input = argv[0]
        output_dir    = Path(argv[1])
        year_from     = int(argv[2]) if len(argv) >= 3 else 2000
        year_to       = int(argv[3]) if len(argv) >= 4 else date.today().year
        quality_grade = argv[4] if len(argv) >= 5 else "research"

    logger.info("Species input  : %s", species_input)
    logger.info("Output dir     : %s", output_dir)
    logger.info("Year range     : %d - %d", year_from, year_to)
    logger.info("Quality grade  : %s", quality_grade)

    log_decision("quality_grade", quality_grade,
                 "research = comunidade validou ID + geo; recomendado para SDM")
    log_decision("captive", False,
                 "excluir organismos em cativeiro/cultivados")
    log_decision("year_from", year_from,
                 "filtro temporal; 2000 equilibra dataset e qualidade de GPS")

    output_dir.mkdir(parents=True, exist_ok=True)

    # Build species list
    log_step(0, "Build species list")
    if species_input.endswith(".csv") and Path(species_input).exists():
        try:
            df_sp = pd.read_csv(species_input)
            if "scientificName" not in df_sp.columns:
                logger.error(
                    "Coluna 'scientificName' nao encontrada em: %s\n  Probable cause: CSV mal formatado.\n  Previous skill: ecological-data-foundation",
                    species_input,
                )
                sys.exit(1)
            species_list = df_sp["scientificName"].dropna().unique().tolist()
            logger.info("Modo batch: %d especies carregadas", len(species_list))
            log_decision("mode", "batch", "valid CSV with scientificName column")
        except Exception as e:
            logger.error(
                "Failed to read lista de especies '%s': %s\n  Previous skill: ecological-data-foundation",
                species_input, e,
            )
            sys.exit(1)
    else:
        species_list = [species_input.strip()]
        logger.info("Modo especie unica: %s", species_list[0])
        log_decision("mode", "single_species", "argument is not a CSV file")

    missing = []
    for sp in species_list:
        done = False
        try:
            done = download_species(sp, output_dir, year_from, year_to, quality_grade)
        except FileNotFoundError as e:
            logger.error(
                "Input file not found ao processar '%s': %s\n  Esperado como saida de: ecological-data-foundation\n  Previous skill: ecological-data-foundation",
                sp, e,
            )
        except Exception as e:
            logger.error(
                "Failed to download '%s' from iNaturalist: %s\n  Probable cause: network error or species not found.\n  Previous skill: ecological-data-foundation",
                sp, e,
            )
        if not done:
            missing.append(sp)

    if missing:
        logger.warning("No records downloaded for %d of %d species: %s",
                       len(missing), len(species_list), ", ".join(missing))
    if len(missing) == len(species_list):
        logger.error("Nothing was downloaded.")
        sys.exit(1)
    logger.info("iNaturalist downloads completed. Check: %s", output_dir)


if __name__ == "__main__":
    main()
