# Installation Guide — ecological-agent-skills

## Choose your install profile

| Profile | Command | Time | Covers |
|---------|---------|------|--------|
| **pip-only** | `pip install -r requirements.txt` | ~2 min | All Python skills |
| **Python + conda** | `conda env create -f environment-python.yaml` | ~5 min | All Python skills (geospatial included) |
| **Full (Python + R)** | `conda env create -f environment.yaml` | ~15–25 min | All 9 skills including R-based analyses |

> **Which should I use?**
> - Start with **pip-only** if you just need GBIF download, raster preparation, SDM, or trend analysis.
> - Use **Python + conda** if pip gives errors about GDAL/GEOS/PROJ (common on Windows/macOS).
> - Use **Full** only if you need R skills: maxnet, vegan, occupancy models, connectivity, packaging of a finished analysis. R 4+ is enough (4.1 or newer, because some scripts use the `|>` pipe).

---

## Profile 1 — pip-only (~2 min)

```bash
pip install -r requirements.txt
```

**Requirements:** Python 3.11 to 3.13. System libraries GDAL, GEOS, and PROJ must be installed separately on Linux/macOS. On Windows, binary wheels from PyPI usually work without system libs.

Check system deps:
```bash
bash setup/check_system_deps.sh
```

---

## Profile 2 — Python + conda (~5 min)

```bash
conda env create -f environment-python.yaml
conda activate ecological-agent-skills-py
```

This installs all Python packages plus GDAL/GEOS/PROJ native libraries via conda-forge. No R is included.

---

## Profile 3 — Full Python + R (~15–25 min)

```bash
conda env create -f environment.yaml
conda activate ecological-agent-skills
```

Then install the R packages that are not on conda-forge:
```bash
Rscript -e "install.packages(c('CoordinateCleaner', 'blockCV', 'rinat', 'auk'), repos = 'https://cloud.r-project.org')"
```

---

## R-only packages (installed from CRAN)

These packages are not in `environment.yaml`, because conda-forge does not have them. The command above, or `Rscript setup/install_packages.R --missing` in a clone, installs them:

- CoordinateCleaner, blockCV, rinat, auk

Without conda, `renv.lock` has the exact versions of all R packages: run `install.packages("renv")`, then `renv::restore()`, in the folder of that file.

---

## GBIF credentials (optional but recommended)

A free GBIF account is needed for downloads with a citable DOI: more than 50,000 records, or any size with `--doi`. Without one, the scripts use the search, which is slower and stops at 100,000 records.

See [docs/GBIF_SETUP.md](docs/GBIF_SETUP.md) for step-by-step instructions.

Without credentials, the script falls back to `occ.search` (no DOI, max ~100,000 records).

---

## Python version compatibility

| Python | Status |
|--------|--------|
| 3.11 – 3.13 | Supported — full install and test suite pass |
| 3.14+ | Not supported yet — 3.14 is not tested; the test suite crashes on 3.15 |

---

## Verify installation

```bash
python setup/check_packages.py
```

```r
source("setup/check_packages.R")
```
