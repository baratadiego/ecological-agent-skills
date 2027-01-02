---
name: ecological-data-foundation
description: "Cleans, validates, and standardizes ecological occurrence records and downloads biodiversity data from global repositories. Use this skill when the user needs data cleaning, coordinate validation, duplicate removal, outlier detection, taxonomic harmonization, or downloads from GBIF, iNaturalist, eBird, OBIS, or IUCN Red List. Also triggers for Darwin Core formatting, data quality reports, flagged records, biodiversity data preparation, data provenance, decision logs, checksums, and packaging a finished analysis so that others can reproduce it."
skill_version: 2.0.0
maturity: core
---

# Skill: ecological-data-foundation

**Domain:** Data ingestion · QA · Schema · Metadata  
**Phase:** 1 — Foundation  
**Used by:** All workflows

---

## Purpose

This skill guides the agent through the first mandatory step of any quantitative ecology project: getting raw data into a clean, well-documented, analysis-ready state. It covers ingestion of heterogeneous sources, structural validation, duplicate and outlier detection, schema standardisation, and metadata generation. At the other end of the project, it packs the finished analysis so that another person can run it again and check the numbers.

---

## When to Invoke

- A new dataset arrives (CSV, XLSX, GDB, Shapefile, database export, API pull)
- Before any spatial operation, statistical test, or model fitting
- When the user asks to "clean", "validate", "check", or "prepare" ecological data
- When merging datasets from different sources or institutions
- When the user asks about provenance, a decision log or checksums
- When an analysis is finished and must be reproducible: before a report, a submission or a hand-over

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Raw occurrence or survey data | CSV, XLSX, TSV, GDB | Yes |
| Data dictionary or field protocol | PDF, DOCX, TXT | Recommended |
| Environmental layers (if applicable) | GeoTIFF, NetCDF | Optional |
| Existing metadata record | EML, JSON, YAML | Optional |
| Commands of a finished analysis, and its results folder | Shell script (bash), directory | To export the analysis |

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
| `data_provenance.md` | Source, version, date, licence, DOI and checksum of each dataset |
| `decision_log.md` | Decisions that could change a result, with the reason |
| `analysis.Rmd` | Runs a finished analysis again and fails if a number is not confirmed; comes with `commands.sh`, `metadata.csv`, `packages.bib`, `checksums.csv`, `checksums.md5` and `recorded/` |
| `rerun_check.csv` | Written when `analysis.Rmd` is rendered: each result is `same`, `DIFFERENT`, `NOT RECOMPUTED` or `not compared` |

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

### 9. Provenance and Decision Log
Use `resources/provenance-and-decision-log-template.md`.
- `data_provenance.md`, when the data arrive: source, version or query, date obtained, licence, DOI, MD5 of the raw file
- `decision_log.md`, after each step: what was decided and its value, the reason, the alternatives, the files affected
- Do not guess a licence, DOI or date: write "unknown" and ask the user

### 10. Export the Finished Analysis
- Save the commands that were really run in `commands.sh`, with a comment above each. Keep inputs out of the results folder, and create folders with `mkdir -p`
- Run `export_session.R`, then `Rscript -e 'rmarkdown::render("<report_dir>/analysis.Rmd")'`. This repeats the whole analysis, with an empty results folder, and puts the original results back at the end, also when it fails
- Report the analysis as reproduced only if the rendering succeeds. Name the files marked `not compared`: their content was not confirmed
- `md5sum -c <report_dir>/checksums.md5`, from the project root, tells whether the results, and the files named in the commands or in `run_metadata.json`, are still the recorded ones

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `python scripts/clean_occurrences.py <input_csv> <output_dir> [--thin-km KM] [--thin-reps 10] [--seed 42]` | Removes missing, invalid and repeated records; thins by distance in km if asked | `data_clean.csv`, `flagged_records.csv`, `thinned_records.csv`, `qa_report.md` |
| `Rscript scripts/clean_occurrences.R <raw_occurrences_csv> <output_dir> [thin_km] [seed]` | Same, plus the CoordinateCleaner tests (capitals, centroids, institutions) | `data_clean.csv`, `flagged_records.csv`, `thinned_records.csv`, `qa_report.md` |
| `Rscript scripts/download_from_gbif.R <species_name_or_list_csv> <output_dir> [country_code] [year_from] [year_to] [--doi]`<br>`python scripts/download_from_gbif.py <species_name_or_list_csv> <output_dir> [country_code] [year_from] [year_to] [--doi]` | GBIF records. `--doi` gives a citable DOI for any number of records (needs GBIF credentials); without it, only above 50,000 | `occurrences_raw_GBIF_{species}_{date}.csv`, `download_metadata_{species}.txt` |
| `Rscript scripts/download_from_inat.R <species_name_or_list_csv> <output_dir> [year_from] [year_to] [quality_grade]`<br>`python scripts/download_from_inat.py <species_name_or_list_csv> <output_dir> [year_from] [year_to] [quality_grade]` | iNaturalist records | `occurrences_raw_iNat_{species}_{date}.csv`, `download_metadata_iNat_{species}.txt` |
| `Rscript scripts/download_from_obis.R <species_name_or_list_csv> <output_dir> [year_from] [year_to] [wkt_geometry]`<br>`python scripts/download_from_obis.py <species_name_or_list_csv> <output_dir> [year_from] [year_to] [wkt_geometry]` | OBIS marine records | `occurrences_raw_OBIS_{species}_{date}.csv`, `download_metadata_OBIS_{species}.txt` |
| `Rscript scripts/download_from_ebird.R <ebd_file> <species_name_or_list_csv> <output_dir> [year_from] [year_to] [country_code]`<br>`python scripts/download_from_ebird.py <ebd_file> <species_name_or_list_csv> <output_dir> [year_from] [year_to] [country_code]` | Records from an eBird Basic Dataset file already on disk | `occurrences_raw_eBird_{species}_{date}.csv`, `download_metadata_eBird_{species}.txt` |
| `Rscript scripts/download_from_iucn.R <species_name_or_list_csv> <output_dir> [include_range_maps]`<br>`python scripts/download_from_iucn.py <species_name_or_list_csv> <output_dir> [include_range_maps]` | IUCN Red List status; needs an API key. Uses version 3 of the IUCN API, which was retired: expect it to fail (`KNOWN_ISSUES.md`) | `iucn_status_{species}.csv`, `iucn_habitats_{species}.csv`, `download_metadata_IUCN_{species}.txt` |
| `Rscript scripts/export_session.R <commands_file> <results_dir> <report_dir> [title]` | Packs a finished analysis so that anyone can run it again and compare the numbers. Reads the `run_metadata.json` of the SDM and occupancy scripts | `analysis.Rmd`, `commands.sh`, `metadata.csv`, `packages.bib`, `checksums.csv`, `checksums.md5`, `recorded/` |

The download scripts end with exit code 1 when no species was downloaded; with a list, the log names the species without
records. The GBIF scripts remove records with uncertainty above 10 km and keep those that state none.

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|-----------|-----------|-------------------|
| n_records_clean < 30 | Few records for an SDM (recommended 30, minimum 10) | Warn user; suggest removing country/taxon filters. Below 10 do not fit an SDM; from 10 to 29 proceed only with explicit user confirmation |
| Duplicate records > 20% of raw dataset | Strong collection bias or data ingestion error | Investigate source before proceeding; document deduplication method in `qa_report.md` |
| Coordinate uncertainty > threshold (e.g., > 10 km) | Spatial precision too low for fine-scale analysis | Flag records; exclude from spatial modelling; keep for range-map validation only |
| Most GBIF records state no uncertainty (counts in `download_metadata_*.txt`; `coordinateUncertaintyStated` is `False`) | Precision unknown, not proved good | Tell the user the three counts; ask whether to keep these records; log the decision |
| `completeness: PARTIAL` in `download_metadata_*.txt` | The service has more records than the download gave, and those obtained are not a random sample | Split the download by country or years, or use `--doi` for GBIF; do not report the number as the total |
| Taxonomic name match fails (0 results from backbone) | Synonym or spelling error in species name | Resolve synonym via GBIF backbone; halt if species identity cannot be confirmed |
| `rerun_check.csv` has `NOT RECOMPUTED` | File made by hand or by a command that is not in `commands.sh` | Add the command, or move the file out of the results folder; export again |
| `rerun_check.csv` has `DIFFERENT` | Input changed (see the files table of the rendering), random numbers without a seed, or other package versions | Find the cause and log it; do not raise the tolerance or edit the recorded tables |

---

## Key Decisions to Document

- Duplicate resolution strategy
- Coordinate uncertainty threshold for exclusion
- Temporal precision requirement
- Missing value threshold per field
- Taxonomy backbone version used

---

## Tools and Libraries

**Scripts:** `dplyr`, `readr`, `janitor`, `CoordinateCleaner`, `rgbif`, `rinat`, `robis`, `auk`, `rredlist`; `jsonlite`, `knitr`, `rmarkdown` (with pandoc) to export (R); `pandas`, `scipy`, `requests`, `pygbif`, `pyinaturalist` (Python)  
**Other steps (agent):** `taxize`, `EML` (R)  
**CLI:** `bash`, `md5sum`

---

## Resources

- `resources/darwin-core-glossary.md` — Darwin Core field reference
- `resources/qa-checklist.md` — printable QA checklist
- `resources/coordinate-cleaning-flags.md` — flag code reference
- `resources/data-citation-guide.md`, `resources/gbif-data-citation-guide.md` — how to cite each source
- `resources/provenance-and-decision-log-template.md` — blank provenance table and decision entry
- `examples/` — example prompt invocations

---

## Notes

- Always preserve the original raw file; never overwrite it
- Record the exact software versions used for reproducibility
- Rasters are prepared after this step, with `stack_and_extract` in the `species-distribution-modeling` skill
