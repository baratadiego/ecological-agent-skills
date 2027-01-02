# Known Issues

Problems encountered with packages or configurations that may affect users of this repository. Entries are maintained as issues are discovered and resolved.

---

## Issue: blockCV fails with geographic CRS on large extents

- **Skill affected:** predictive-modeling-best-practices
- **Package/version:** blockCV >= 3.0.0 with sf >= 1.0.0
- **Symptom:** `spatialBlock()` throws error "st_buffer does not work correctly for longitude/latitude data" when input occurrences use EPSG:4326 (WGS84 geographic) and study area spans > 50 degrees longitude.
- **Cause:** sf >= 1.0 uses S2 spherical geometry by default. `st_buffer()` on geographic coordinates creates invalid geometries at large spatial extents.
- **Solution:** Either (a) project to an appropriate equal-area CRS before calling `spatialBlock()`, or (b) temporarily disable S2 with `sf::sf_use_s2(FALSE)` before the blockCV call and re-enable after.
- **Reported:** 2026-01-15
- **Status:** Open — documented in `skills/predictive-modeling-best-practices/resources/sampling-bias-correction.md`

---

## Issue: ENMeval 2.x incompatible with terra < 1.6

- **Skill affected:** species-distribution-modeling
- **Package/version:** ENMeval >= 2.0.0 requires terra >= 1.6.0
- **Symptom:** `ENMevaluate()` fails with "Error in .check_ext_xy" or "formal argument 'ext' matched by multiple actual arguments" when terra is version 1.5.x or older.
- **Cause:** ENMeval 2.x uses terra's updated extent API (`ext()` class changed in terra 1.6). Older terra versions have a different method signature.
- **Solution:** Upgrade terra to >= 1.7.0: `install.packages("terra")`. If using renv, run `renv::update("terra")`.
- **Reported:** 2026-02-10
- **Status:** Open — `renv.lock` pins terra >= 1.7.0, but users with local renv caches may have older versions.

---

## Issue: IUCN Red List download uses a retired API

- **Skill affected:** ecological-data-foundation
- **Scripts:** `download_from_iucn.R`, `download_from_iucn.py`
- **Symptom:** the request fails, or the R script stops because `rl_search()` does not exist in `rredlist` 1.0 or later.
- **Cause:** both scripts call version 3 of the IUCN API, which was replaced by version 4. Not tested against the live service.
- **Solution:** look the species up at <https://www.iucnredlist.org>, or write the request with `rredlist` 1.0 or later and a version 4 key.
- **Reported:** 2027-01-01
- **Status:** Open

---

## Issue: GBIF downloads use a taxonomy that GBIF no longer updates

- **Skill affected:** ecological-data-foundation
- **Scripts:** `download_from_gbif.R`, `download_from_gbif.py`
- **Symptom:** a name published or changed recently is not found, or is treated as another species.
- **Cause:** both scripts ask for the GBIF Backbone Taxonomy. GBIF is moving to the Catalogue of Life, which `rgbif` 3.9 and `pygbif` 0.7 use by default, but there many records still come without a name in the column `species` (47% of 300 records of *Lontra longicaudis*), and the next scripts need it.
- **Solution:** check the line `Name in GBIF` in `download_metadata_*.txt`. For a new name, download with the earlier accepted name.
- **Reported:** 2027-01-02
- **Status:** Open
