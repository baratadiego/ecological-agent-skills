---
name: ecological-data-foundation
description: "Cleans, validates, and standardizes ecological occurrence records and downloads biodiversity data from global repositories. Use this skill when the user needs data cleaning, coordinate validation, duplicate removal, outlier detection, taxonomic harmonization, or downloads from GBIF, iNaturalist, eBird, OBIS, or IUCN Red List. Also triggers for Darwin Core formatting, data quality reports, flagged records, and biodiversity data preparation."
skill_version: 1.0.0
maturity: core
---

# Skill: ecological-data-foundation

**Domain:** Data ingestion · QA · Schema · Metadata  
**Phase:** 1 — Foundation  
**Used by:** All workflows

---

## Purpose

This skill guides the agent through the first mandatory step of any quantitative ecology project: getting raw data into a clean, well-documented, analysis-ready state. It covers ingestion of heterogeneous sources, structural validation, duplicate and outlier detection, schema standardisation, and metadata generation.

---

## When to Invoke

- A new dataset arrives (CSV, XLSX, GDB, Shapefile, database export, API pull)
- Before any spatial operation, statistical test, or model fitting
- When the user asks to "clean", "validate", "check", or "prepare" ecological data
- When merging datasets from different sources or institutions

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Raw occurrence or survey data | CSV, XLSX, TSV, GDB | Yes |
| Data dictionary or field protocol | PDF, DOCX, TXT | Recommended |
| Environmental layers (if applicable) | GeoTIFF, NetCDF | Optional |
| Existing metadata record | EML, JSON, YAML | Optional |

---

## Outputs

| Output | Description |
|--------|-------------|
| `data_clean.csv` | Validated, deduplicated, standardised dataset |
| `qa_report.md` | Summary of issues found and actions taken |
| `thinned_records.csv` | Records removed by spatial thinning, when asked for |
| `schema.yaml` | Field definitions, types, valid ranges, units |
| `metadata.xml` | EML or Dublin Core metadata record |
| `flagged_records.csv` | Records removed or flagged, with reason codes |

---

## Steps

### 1. Ingest and Inspect
- Load all source files; report file sizes, row counts, column names, and data types
- Identify encoding issues, BOM characters, delimiter inconsistencies
- Document source provenance (institution, date, version, license)

### 2. Schema Standardisation
- Map field names to a canonical schema (Darwin Core preferred for biodiversity)
- Enforce consistent data types (dates as ISO-8601, coordinates as decimal degrees WGS84)
- Flag or convert non-standard units

### 3. Duplicate Detection
- Identify exact duplicates (all fields identical)
- Identify spatial-temporal near-duplicates (same species, same coordinates, same date ± N days)
- Document resolution strategy (keep first, keep most complete, remove all)

### 4. Coordinate and Spatial QA
- Check coordinate ranges (latitude: −90 to 90; longitude: −180 to 180)
- Flag records with coordinates at country centroids, capital cities, or institution headquarters (likely georeferencing errors)
- Flag records with zero coordinates (0,0)
- Validate records fall within the stated country/region polygon

### 5. Taxonomic QA
- Check species names against a reference taxonomy (GBIF Backbone, Catalogue of Life)
- Flag synonyms, misspellings, and higher-rank-only identifications
- Resolve to accepted name + authorship

### 6. Temporal QA
- Check for dates in the future or before plausible survey era
- Flag records with only year-level precision when finer precision is needed

### 7. Attribute QA
- Check numeric fields for out-of-range values (e.g., abundance < 0, DBH > 500 cm)
- Check categorical fields for invalid entries
- Assess missing value rates per field; flag fields above threshold (default 20%)

### 8. Generate Outputs
- Write `data_clean.csv` with action codes in an appended `QA_status` column
- Write `qa_report.md` summarising each issue category, count, and resolution
- Write `schema.yaml` with field definitions
- Write `metadata.xml` in EML format

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `python scripts/clean_occurrences.py <input_csv> <output_dir> [--thin-km KM] [--thin-reps 10] [--seed 42]` | Removes missing, invalid and repeated records; thins by distance in km if asked | `data_clean.csv`, `flagged_records.csv`, `thinned_records.csv`, `qa_report.md` |
| `Rscript scripts/clean_occurrences.R <raw_occurrences_csv> <output_dir> [thin_km] [seed]` | Same, plus the CoordinateCleaner tests (capitals, centroids, institutions) | `data_clean.csv`, `flagged_records.csv`, `thinned_records.csv`, `qa_report.md` |
| `Rscript scripts/download_from_gbif.R <species_name_or_list_csv> <output_dir> [country_code] [year_from] [year_to]`<br>`python scripts/download_from_gbif.py <species_name_or_list_csv> <output_dir> [country_code] [year_from] [year_to]` | GBIF records | `occurrences_raw_GBIF_{species}_{date}.csv`, `download_metadata_{species}.txt` |
| `Rscript scripts/download_from_inat.R <species_name_or_list_csv> <output_dir> [year_from] [year_to] [quality_grade]`<br>`python scripts/download_from_inat.py <species_name_or_list_csv> <output_dir> [year_from] [year_to] [quality_grade]` | iNaturalist records | `occurrences_raw_iNat_{species}_{date}.csv`, `download_metadata_iNat_{species}.txt` |
| `Rscript scripts/download_from_obis.R <species_name_or_list_csv> <output_dir> [year_from] [year_to] [wkt_geometry]`<br>`python scripts/download_from_obis.py <species_name_or_list_csv> <output_dir> [year_from] [year_to] [wkt_geometry]` | OBIS marine records | `occurrences_raw_OBIS_{species}_{date}.csv`, `download_metadata_OBIS_{species}.txt` |
| `Rscript scripts/download_from_ebird.R <ebd_file> <species_name_or_list_csv> <output_dir> [year_from] [year_to] [country_code]`<br>`python scripts/download_from_ebird.py <ebd_file> <species_name_or_list_csv> <output_dir> [year_from] [year_to] [country_code]` | Records from an eBird Basic Dataset file already on disk | `occurrences_raw_eBird_{species}_{date}.csv`, `download_metadata_eBird_{species}.txt` |
| `Rscript scripts/download_from_iucn.R <species_name_or_list_csv> <output_dir> [include_range_maps]`<br>`python scripts/download_from_iucn.py <species_name_or_list_csv> <output_dir> [include_range_maps]` | IUCN Red List status; needs an API key | `iucn_status_{species}.csv`, `iucn_habitats_{species}.csv`, `download_metadata_IUCN_{species}.txt` |

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|-----------|-----------|-------------------|
| n_records_clean < 30 | Insufficient records for SDM or occupancy modelling | Warn user; suggest removing country/taxon filters; proceed only with explicit user confirmation |
| Duplicate records > 20% of raw dataset | Strong collection bias or data ingestion error | Investigate source before proceeding; document deduplication method in `qa_report.md` |
| Coordinate uncertainty > threshold (e.g., > 10 km) | Spatial precision too low for fine-scale analysis | Flag records; exclude from spatial modelling; keep for range-map validation only |
| Taxonomic name match fails (0 results from backbone) | Synonym or spelling error in species name | Resolve synonym via GBIF backbone; halt if species identity cannot be confirmed |

---

## Key Decisions to Document

- Duplicate resolution strategy
- Coordinate uncertainty threshold for exclusion
- Temporal precision requirement
- Missing value threshold per field
- Taxonomy backbone version used

---

## Tools and Libraries

**R:** `dplyr`, `readr`, `janitor`, `CoordinateCleaner`, `taxize`, `EML`  
**Python:** `pandas`, `pyjanitor`, `geopy`, `pycountry`, `dwca-reader`  
**CLI:** `csvkit`, `miller (mlr)`

---

## Resources

- `resources/darwin-core-glossary.md` — Darwin Core field reference
- `resources/qa-checklist.md` — printable QA checklist
- `resources/coordinate-cleaning-flags.md` — flag code reference
- `examples/` — example prompt invocations

---

## Notes

- Always preserve the original raw file; never overwrite it
- Record the exact software versions used for reproducibility
- Large raster datasets should be handled by the `geoprocessing-for-ecology` skill after this step
