# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Download occurrence records from GBIF via pygbif.

Usage: python download_from_gbif.py <species_name_or_list_csv> <output_dir> [country_code] [year_from] [year_to] [--doi]

Arguments:
    species_name_or_list_csv : Species name (e.g., "Panthera onca") or path to CSV
                               with column 'scientificName'
    output_dir               : Directory for outputs (created if absent)
    country_code             : ISO 3166-1 alpha-2 code to restrict records (optional)
    year_from                : Minimum occurrence year (default: 1950)
    year_to                  : Maximum occurrence year (default: current year)
    --doi                    : Use the asynchronous download, which has a DOI, for any number of
                               records (needs GBIF_USER, GBIF_PWD and GBIF_EMAIL). Without it,
                               only species above 50,000 records use that download

Coordinate uncertainty: records above 10 km are removed. Records that do not state it are kept,
with False in the column coordinateUncertaintyStated. The metadata file has the three counts.
Exit code 1 when no species was downloaded.

Outputs (per species):
    occurrences_raw_GBIF_{species}_{date}.csv — occurrence records
    download_metadata_{species}.txt            — download info including GBIF DOI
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


import csv
import json
import os
import time
from datetime import date

try:
    import pandas as pd
    import requests
    import pygbif.occurrences as occ
    import pygbif.species as spp
except ImportError as e:
    logger.error(
        "Dependencia missing: %s\n  Instale com: pip install pygbif pandas requests\n  Previous skill: ecological-data-foundation",
        e,
    )
    sys.exit(1)


# ── Credential check ─────────────────────────────────────────────────────────

def check_gbif_credentials() -> bool:
    """Return True if GBIF_USER / GBIF_PWD / GBIF_EMAIL are all set."""
    missing = [v for v in ("GBIF_USER", "GBIF_PWD", "GBIF_EMAIL") if not os.getenv(v)]
    if missing:
        logger.warning(
            "GBIF async download requires environment variables: %s\n"
            "  These are NOT set — large datasets (>%d records) will fall back to "
            "the occurrence search, which has no citable DOI.\n"
            "  To enable async download set them before running:\n"
            "    export GBIF_USER=your_username   # Linux/Mac\n"
            "    export GBIF_PWD=your_password\n"
            "    export GBIF_EMAIL=your@email.com\n"
            "    setx GBIF_USER your_username     # Windows (then reopen terminal)",
            ", ".join(missing), LARGE_DATASET_THRESHOLD,
        )
        return False
    logger.info("GBIF credentials: OK (GBIF_USER=%s)", os.getenv("GBIF_USER"))
    return True


# ── Constants ─────────────────────────────────────────────────────────────────
BASIS_OF_RECORD = [
    "HUMAN_OBSERVATION",
    "MACHINE_OBSERVATION",
    "PRESERVED_SPECIMEN",
]
COORD_UNCERTAINTY_MAX = 10000  # metres
POLL_INTERVAL = 30             # seconds between status checks for async downloads
SEARCH_LIMIT = 100000          # most records the occurrence search downloads for one species
MAX_OFFSET = 10000             # from this offset on, GBIF sends so slowly that a page takes minutes
PAGE_SIZE = 300                # the search API returns at most this many per request
MAX_TRIES = 4                  # attempts for each request
GBIF_API = "https://api.gbif.org/v1"
LARGE_DATASET_THRESHOLD = 50000


# ── Helper functions ──────────────────────────────────────────────────────────

def get_taxon_key(species_name: str) -> int | None:
    """Look up GBIF backbone taxon key for a species name.

    Tries the current pygbif API first; if the keyword-argument interface
    changed (older/newer versions pass ``name`` through to requests.Session
    and fail), falls back to a direct HTTP call to the GBIF Backbone Match API.
    """
    # --- attempt 1: pygbif wrapper ---
    try:
        result = spp.name_backbone(name=species_name, rank="SPECIES")
    except TypeError as e:
        # pygbif version mismatch: "Session.request() got an unexpected
        # keyword argument 'name'" — fall back to direct HTTP call.
        logger.warning(
            "pygbif.species.name_backbone() raised TypeError (%s). "
            "Falling back to direct GBIF API call.", e,
        )
        result = _name_backbone_http(species_name)
    except Exception as e:
        logger.error(
            "Failed to query GBIF backbone for '%s': %s\n"
            "  Probable cause: no internet connection, GBIF API unavailable, "
            "or pygbif version incompatibility.\n"
            "  Check: pip install --upgrade pygbif\n"
            "  Previous skill: ecological-data-foundation",
            species_name, e,
        )
        raise

    if result is None:
        return None
    key = result.get("usageKey")
    if result.get("matchType") == "HIGHERRANK":   # e.g. a misspelled name matches "Animalia"
        logger.warning("GBIF has no species '%s', only the %s %s. Check the spelling.",
                       species_name, result.get("rank"), result.get("scientificName"))
        return None
    if key is None:
        logger.warning("No GBIF taxon key found for '%s'", species_name)
    elif result.get("status") == "SYNONYM":
        logger.warning("'%s' is a synonym of %s in GBIF. This download may hold only a small part of the records: "
                       "use the accepted name.", species_name, result.get("species"))
    return key


def _name_backbone_http(species_name: str) -> dict | None:
    """Direct HTTP fallback for GBIF Backbone Taxonomy match API."""
    url = f"{GBIF_API}/species/match"
    try:
        resp = requests.get(url, params={"name": species_name, "rank": "SPECIES"},
                        timeout=30)
        resp.raise_for_status()
        return resp.json()
    except requests.RequestException as e:
        logger.error(
            "Direct GBIF backbone API call failed for '%s': %s\n"
            "  Probable cause: no internet connection or GBIF API unavailable.\n"
            "  Previous skill: ecological-data-foundation",
            species_name, e,
        )
        return None


def search_filters(taxon_key: int, country_code: str | None,
                   year_from: int, year_to: int) -> list[tuple]:
    """Query parameters shared by the count and the search."""
    params = [
        ("taxonKey",         taxon_key),
        ("hasCoordinate",    "true"),
        ("occurrenceStatus", "PRESENT"),
        ("year",             f"{year_from},{year_to}"),
    ] + [("basisOfRecord", b) for b in BASIS_OF_RECORD]   # repeated, not comma-joined
    if country_code:
        params.append(("country", country_code))
    return params


def search_page(params: list[tuple]) -> dict:
    """One request to the GBIF occurrence search. Tries again, then raises."""
    for attempt in range(1, MAX_TRIES + 1):
        try:
            resp = requests.get(f"{GBIF_API}/occurrence/search", params=params, timeout=60)
            resp.raise_for_status()
            return resp.json()
        except (requests.RequestException, ValueError) as e:
            status = getattr(getattr(e, "response", None), "status_code", None)
            refused = status is not None and 400 <= status < 500 and status != 429
            if refused or attempt == MAX_TRIES:
                raise
            logger.warning("GBIF request failed (%s). Attempt %d of %d.", e, attempt, MAX_TRIES)
            time.sleep(5 * attempt)


def count_records(taxon_key: int, country_code: str | None,
                  year_from: int, year_to: int) -> int:
    """Number of records the download will find, with the same filters."""
    filters = search_filters(taxon_key, country_code, year_from, year_to)
    return int(search_page(filters + [("limit", 0)])["count"])


def split_search(filters: list[tuple], n_found: int) -> list[list[tuple]]:
    """Split a search by years, and large years by month, into parts of up to MAX_OFFSET records.

    Newest years first. A month above MAX_OFFSET stays as one part and is cut there."""
    if n_found <= MAX_OFFSET:
        return [filters]

    def count_by(field: str, params: list[tuple]) -> list[tuple[int, int]]:
        data = search_page(params + [("limit", 0), ("facet", field), ("facetLimit", 1000)])
        return sorted(((int(c["name"]), c["count"]) for c in data["facets"][0]["counts"]), reverse=True)

    other = [p for p in filters if p[0] != "year"]
    parts, block, size = [], [], 0          # block = [last year, first year]
    for year, n in count_by("year", filters):
        if block and size + n > MAX_OFFSET:
            parts.append(other + [("year", f"{block[1]},{block[0]}")])
            block, size = [], 0
        if n > MAX_OFFSET:
            one_year = other + [("year", year)]
            parts += [one_year + [("month", m)] for m, _ in count_by("month", one_year)]
        else:
            block, size = [block[0] if block else year, year], size + n
    if block:
        parts.append(other + [("year", f"{block[1]},{block[0]}")])
    return parts


def search_download(taxon_key: int, country_code: str | None,
                    year_from: int, year_to: int, n_found: int) -> list[dict]:
    """Download page by page via the occurrence search, up to SEARCH_LIMIT records. No DOI."""
    filters = search_filters(taxon_key, country_code, year_from, year_to)
    parts = split_search(filters, n_found)
    if len(parts) > 1:
        logger.info("Search split into %d parts by year or month", len(parts))
    records: list[dict] = []
    for part in parts:
        fetch_part(part, records)
    return records


def fetch_part(filters: list[tuple], records: list[dict]) -> None:
    """Add the records of one search to `records`."""
    offset = 0
    while offset < MAX_OFFSET and len(records) < SEARCH_LIMIT:
        limit = min(PAGE_SIZE, MAX_OFFSET - offset, SEARCH_LIMIT - len(records))
        data = search_page(filters + [("limit", limit), ("offset", offset)])
        # Leave out the nested blocks (media, extensions): large, and of no use in a CSV
        records.extend(
            {k: v for k, v in rec.items()
             if not isinstance(v, dict) and not (isinstance(v, list) and v and isinstance(v[0], dict))}
            for rec in data.get("results", [])
        )
        logger.info("  Fetched %d records (this search: %d, offset=%d)",
                    len(records), data.get("count", 0), offset)
        if data.get("endOfRecords", True):
            break
        offset += limit


def drop_uncertain(df: "pd.DataFrame") -> tuple["pd.DataFrame", dict]:
    """Remove records above COORD_UNCERTAINTY_MAX; keep and mark those that state no value."""
    col = "coordinateUncertaintyInMeters"
    if col not in df.columns:
        df[col] = float("nan")
    value = pd.to_numeric(df[col], errors="coerce")
    above = value > COORD_UNCERTAINTY_MAX
    df["coordinateUncertaintyStated"] = value.notna()
    counts = {
        "within_limit": int((value <= COORD_UNCERTAINTY_MAX).sum()),
        "not_stated":   int(value.isna().sum()),
        "above_limit":  int(above.sum()),
    }
    return df[~above], counts


def async_download(taxon_key: int, country_code: str | None,
                   year_from: int, year_to: int) -> tuple["pd.DataFrame", str, str, int | None]:
    """Download via occ.download (reproducible, with DOI).

    Returns the records, the DOI, the download key and the number of records GBIF reports."""
    predicates = [
        f"taxonKey = {taxon_key}",
        "hasCoordinate = TRUE",
        "occurrenceStatus = PRESENT",
        f"basisOfRecord in {json.dumps(BASIS_OF_RECORD)}",
        f"year >= {year_from}",
        f"year <= {year_to}",
    ]
    if country_code:
        predicates.append(f"country = {country_code}")

    logger.info("Starting asynchronous download (DOI will be generated)...")
    try:
        dl_result = occ.download(predicates)
    except Exception as e:
        logger.error(
            "Failed to start occ.download (taxon_key=%d): %s\n  Probable cause: GBIF credentials missing or invalid (GBIF_USER, GBIF_PWD, GBIF_EMAIL).\n  Configure via: export GBIF_USER=... (Linux/Mac) or setx GBIF_USER ... (Windows).\n  Previous skill: ecological-data-foundation",
            taxon_key, e,
        )
        raise

    dl_key = dl_result[0]
    logger.info("Download key: %s", dl_key)
    logger.info("Waiting for GBIF to prepare download...")

    # Poll until complete
    while True:
        try:
            meta = occ.download_meta(dl_key)
        except Exception as e:
            logger.error(
                "Failed to consultar status do download '%s': %s\n  Probable cause: no internet connection.\n  Previous skill: ecological-data-foundation",
                dl_key, e,
            )
            raise
        status = meta.get("status", "UNKNOWN")
        logger.info("Download status: %s", status)
        if status == "SUCCEEDED":
            break
        elif status in ("FAILED", "KILLED", "CANCELLED"):
            logger.error(
                "Download GBIF falhou com status '%s' (key=%s)\n  Probable cause: predicados invalidos ou erro interno do GBIF.\n  Check em: https://www.gbif.org/user/download\n  Previous skill: ecological-data-foundation",
                status, dl_key,
            )
            raise RuntimeError(f"GBIF download failed with status: {status}")
        time.sleep(POLL_INTERVAL)

    doi = meta.get("doi", "")
    logger.info("DOI gerado: %s", doi)

    # Get download URL and fetch via pandas
    download_url = meta.get("downloadLink", "")
    logger.info("Buscando dados de: %s", download_url)
    try:
        # GBIF does not quote this file, so a quotation mark is plain text
        df = pd.read_csv(download_url, sep="\t", quoting=csv.QUOTE_NONE,
                         on_bad_lines="warn", low_memory=False)
    except Exception as e:
        logger.error(
            "Failed to importar dados do download GBIF (url=%s): %s\n  Probable cause: corrupted file ou link expirado.\n  Previous skill: ecological-data-foundation",
            download_url, e,
        )
        raise
    return df, doi, dl_key, meta.get("totalRecords")


def save_metadata(output_dir: Path, species_name: str, taxon_key: int,
                  dl_key: str | None, doi: str | None,
                  n_records: int, country_code: str | None,
                  year_from: int, year_to: int,
                  uncertainty: dict, partial: str | None) -> None:
    """Write download_metadata.txt with citation information."""
    safe_name = species_name.replace(" ", "_")
    meta_path = output_dir / f"download_metadata_{safe_name}.txt"

    today = date.today().isoformat()
    year  = date.today().year

    if doi:
        citation = (f"GBIF.org ({year}) GBIF Occurrence Download. "
                    f"https://doi.org/{doi} Accessed on {today}")
    else:
        citation = ("Occurrence search used — no citable DOI. "
                    "Run again with --doi for publication.")

    lines = [
        f"Species: {species_name}",
        f"GBIF taxon key: {taxon_key}",
        f"Download key: {dl_key or 'N/A (occurrence search used)'}",
        f"DOI: {doi or 'NOT AVAILABLE'}",
        f"Citation: {citation}",
        f"Download date: {today}",
        f"n_records: {n_records}",
        f"completeness: {partial or 'all the records found'}",
        f"year_from: {year_from}",
        f"year_to: {year_to}",
        f"country_filter: {country_code or 'none'}",
        f"basisOfRecord: {', '.join(BASIS_OF_RECORD)}",
        f"coordinateUncertainty_max_m: {COORD_UNCERTAINTY_MAX}",
        f"n_uncertainty_within_limit (kept): {uncertainty['within_limit']}",
        f"n_uncertainty_not_stated (kept): {uncertainty['not_stated']}",
        f"n_uncertainty_above_limit (removed): {uncertainty['above_limit']}",
    ]

    try:
        meta_path.write_text("\n".join(lines), encoding="utf-8")
        logger.info("Metadata saved: %s", meta_path)
    except OSError as e:
        logger.error(
            "Failed to gravar metadados em '%s': %s\n  Probable cause: sem permissao de escrita no directory.\n  Previous skill: ecological-data-foundation",
            meta_path, e,
        )
        raise


# ── Main download logic (single species) ──────────────────────────────────────

def download_species(species_name: str, output_dir: Path,
                     country_code: str | None,
                     year_from: int, year_to: int,
                     has_credentials: bool = True, force_doi: bool = False) -> bool:
    """Download one species. Returns True if a file with records was written."""
    logger.info("--- Iniciando download: %s ---", species_name)
    today_str = date.today().strftime("%Y%m%d")
    safe_name = species_name.replace(" ", "_")

    # Lookup taxon key
    log_step(1, f"Fetch GBIF taxon key for '{species_name}'")
    taxon_key = get_taxon_key(species_name)
    if taxon_key is None:
        logger.warning("Skipping '%s' — no GBIF taxon key found.", species_name)
        return False

    logger.info("Taxon key GBIF: %s", taxon_key)

    # Count the records to decide the download method
    log_step(2, "Count the records for download method selection")
    n_found = count_records(taxon_key, country_code, year_from, year_to)
    logger.info("Records in GBIF with these filters: %d", n_found)

    large = n_found > LARGE_DATASET_THRESHOLD
    if force_doi or (large and has_credentials):
        log_decision(
            "download_method", "async_download",
            f"{n_found} records, --doi {'given' if force_doi else 'not given'} — asynchronous download with DOI",
        )
        log_step(3, "Run asynchronous download (occ.download) with DOI")
        df, doi, dl_key, n_found_dl = async_download(taxon_key, country_code, year_from, year_to)
        n_found = n_found_dl if n_found_dl is not None else n_found
    else:
        if large:
            logger.warning(
                "Dataset is large (%d records) but GBIF credentials are missing — "
                "using the occurrence search instead (no DOI, at most %d records).",
                n_found, SEARCH_LIMIT,
            )
        log_decision(
            "download_method", "search_download",
            f"{n_found} records, {'no credentials' if large else 'small dataset'} — occurrence search; no DOI",
        )
        logger.warning("The occurrence search does not generate a DOI. For publications, use --doi.")
        log_step(3, "Download via the occurrence search")
        df = pd.DataFrame(search_download(taxon_key, country_code, year_from, year_to, n_found))
        doi = dl_key = None

    partial = None
    if len(df) < n_found:
        partial = f"PARTIAL: {len(df)} of {n_found} records"
        logger.warning(
            "%s. The records obtained are not a random sample. Use --doi with GBIF credentials, "
            "or split the download by country or years.", partial,
        )

    df, uncertainty = drop_uncertain(df)
    n_records = len(df)
    logger.info(
        "Coordinate uncertainty: %d records within %d m (kept), %d without a stated value (kept), "
        "%d above the limit (removed)",
        uncertainty["within_limit"], COORD_UNCERTAINTY_MAX,
        uncertainty["not_stated"], uncertainty["above_limit"],
    )
    logger.info("Records kept: %d", n_records)

    if n_records < 30:
        geo_tip = (
            f" Try downloading without a country filter (omit country_code='{country_code}')"
            f" and filtering geographically after cleaning."
            if country_code else
            " Consider broadening the year range or using additional data sources (iNaturalist, VertNet)."
        )
        logger.warning(
            "Insufficient records for reliable SDM (n = %d).%s",
            n_records, geo_tip,
        )

    # Save occurrence CSV
    log_step(4, "Write occurrences CSV")
    csv_path = output_dir / f"occurrences_raw_GBIF_{safe_name}_{today_str}.csv"
    if n_records:
        try:
            df.to_csv(csv_path, index=False)
            logger.info("Written: %s", csv_path)
        except OSError as e:
            logger.error(
                "Failed to write occurrence CSV for '%s': %s\n  Probable cause: no write permission in '%s'.\n  Previous skill: ecological-data-foundation",
                species_name, e, output_dir,
            )
            raise
    else:
        logger.warning("No records to write for '%s'.", species_name)

    # Save metadata
    log_step(5, "Save download metadata")
    save_metadata(output_dir, species_name, taxon_key, dl_key, doi,
                  n_records, country_code, year_from, year_to, uncertainty, partial)
    return n_records > 0


# ── Entry point ───────────────────────────────────────────────────────────────

def main():
    logger.info("Script: download_from_gbif.py | Skill: %s", SKILL_NAME)

    force_doi = "--doi" in sys.argv[1:]
    argv = [a for a in sys.argv[1:] if a != "--doi"]

    if len(argv) < 2:
        species_input = "Panthera onca"
        output_dir    = Path("output/gbif")
        country_code  = None
        year_from     = 1950
        year_to       = date.today().year
        logger.warning("Fewer than 2 arguments provided. Using default values for testing.")
    else:
        species_input = argv[0]
        output_dir    = Path(argv[1])
        country_code  = argv[2] if len(argv) >= 3 and argv[2] else None
        year_from     = int(argv[3]) if len(argv) >= 4 else 1950
        year_to       = int(argv[4]) if len(argv) >= 5 else date.today().year

    logger.info("Species input : %s", species_input)
    logger.info("Output dir   : %s", output_dir)
    logger.info("Country code : %s", country_code or "none")
    logger.info("Year range   : %d - %d", year_from, year_to)

    log_decision("year_from", year_from, "lower bound of period; 1950 = post-modern era")
    log_decision("year_to",   year_to,   "upper bound of period; current year by default")
    log_decision(
        "coord_uncertainty_max_m", COORD_UNCERTAINTY_MAX,
        "remove records above 10 km; keep and mark those without a stated value",
    )
    log_decision(
        "basis_of_record",
        BASIS_OF_RECORD,
        "apenas observacoes de campo/especimes; exclui literatura e fosseis",
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Output directory ready: %s", output_dir)

    # Validate GBIF credentials upfront so the user knows before any download starts
    _has_credentials = check_gbif_credentials()
    if force_doi and not _has_credentials:
        logger.error("--doi needs GBIF credentials. See docs/GBIF_SETUP.md, or run without --doi.")
        sys.exit(1)

    # Build species list
    log_step(0, "Build species list")
    if species_input.endswith(".csv") and Path(species_input).exists():
        try:
            df_species   = pd.read_csv(species_input)
            if "scientificName" not in df_species.columns:
                logger.error(
                    "Coluna 'scientificName' nao encontrada em: %s\n  Probable cause: CSV de lista de especies mal formatado.\n  Previous skill: ecological-data-foundation",
                    species_input,
                )
                sys.exit(1)
            species_list = df_species["scientificName"].dropna().unique().tolist()
            logger.info("Batch mode: %d species loaded from %s", len(species_list), species_input)
            log_decision("mode", "batch", "argument is a valid CSV with scientificName column")
        except Exception as e:
            logger.error(
                "Failed to read lista de especies '%s': %s\n  Probable cause: CSV file invalido.\n  Previous skill: ecological-data-foundation",
                species_input, e,
            )
            sys.exit(1)
    else:
        species_list = [species_input.strip()]
        logger.info("Modo especie unica: %s", species_list[0])
        log_decision("mode", "single_species", "argument is not an existing CSV file")

    # Download each species
    missing = []
    for sp in species_list:
        done = False
        try:
            done = download_species(sp, output_dir, country_code, year_from, year_to,
                                    has_credentials=_has_credentials, force_doi=force_doi)
        except FileNotFoundError as e:
            logger.error(
                "Input file not found ao processar '%s': %s\n  Esperado como saida de: ecological-data-foundation\n  Check se o passo anterior foi completed.",
                sp, e,
            )
        except Exception as e:
            logger.error(
                "Failed to download '%s': %s\n  Probable cause: network error, taxon not found, or invalid GBIF credentials.\n  Previous skill: ecological-data-foundation",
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
    logger.info("Downloads completed. Check: %s", output_dir)


if __name__ == "__main__":
    main()
