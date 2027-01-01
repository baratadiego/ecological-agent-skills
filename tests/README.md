# Test Suite — ecological-agent-skills

Automated tests for all skills using **pytest** (Python) and **testthat** (R).

---

## Structure

```
tests/
├── ci_check.sh                   ← structure of the repository
├── lint_skill_md.sh              ← headings and fields of each SKILL.md
├── verify_env.sh                 ← geospatial libraries
├── run_examples.sh               ← examples with real data, compared with expected.csv
├── agent_smoke/                  ← prompts for a person to try on an agent
├── data/                         ← synthetic test datasets (see data/README.md)
├── regression/                   ← outputs compared with saved references
├── python/                       ← test_*.py (pytest), conftest.py, pytest.ini, run_all_tests.sh
└── r/                            ← test-*.R (testthat), run_all_tests.R
```

Most files are named after a skill or a script. These cover something else:

| File | Checks |
|------|--------|
| `python/test_data_integrity.py` | The test datasets themselves |
| `python/test_skill_docs.py` | Commands, files and skills named in the documents exist |
| `python/test_package_lists.py` | `setup/`, `requirements.txt`, `environment*.yaml` and `renv.lock` hold what the scripts load; `ci.yml` installs what the tests ask for |
| `python/test_installer.py` | `bin/install.mjs` |
| `python/test_integration.py`, `python/test_sdm_workflow.py`, `r/test-sdm-workflow.R` | Steps in sequence |
| `python/test_logging_and_errors.py`, `r/test-logging-and-errors.R` | Logs and error messages |
| `python/test_benchmark_simulated.py` | The benchmark |

---

## Running Tests

### Python (pytest)

```bash
# From project root — run all tests
bash tests/python/run_all_tests.sh

# Run a single file
pytest tests/python/test_data_integrity.py -v

# Skip slow/integration tests
pytest tests/python/ -m "not slow and not integration" -v

# Run with coverage (if pytest-cov installed)
pytest tests/python/ --cov=skills --cov-report=term-missing
```

### R (testthat)

```r
# From RStudio or R console — run from project root
Rscript tests/r/run_all_tests.R

# Run a single file
testthat::test_file("tests/r/test-community-ecology.R")

# Run with devtools (if using package structure)
devtools::test()
```

---

## Test Categories

### Unit tests
Each function is tested in isolation with known inputs and expected outputs.
Example: `test_shannon_zero_for_monoculture`, `test_tss_range`.

### Integration tests (marked `slow`)
Run the full script as a subprocess and verify output files.
Example: `test_clean_produces_output_files`.

### Data integrity tests
`test_data_integrity.py` runs before everything else and verifies:
- The test CSV files exist and are non-empty
- Known signals are present (breakpoint in NDVI, BACI effect, model AUC)
- Data types and ranges are valid

---

## Adding Tests

1. Write new test functions in the appropriate file (same skill = same file)
2. Use the fixtures from `conftest.py` for shared data
3. Mark slow tests with `@pytest.mark.slow`
4. Name the file after the skill or script; add it to the table above if it covers something else

---

## Dependencies

| Package | Required for |
|---------|-------------|
| `pytest` | All Python tests |
| `numpy`, `pandas`, `scipy` | All Python tests |
| `scikit-learn` | `test_model_validation.py`, `test_predictive_modeling.py` |
| `scikit-bio` | One comparison in `test_community_scripts.py` (optional — skipped if missing) |
| `rasterio`, `geopandas`, `shapely` | Raster tests, such as `test_stack_and_extract.py` (skipped if missing) |
| `testthat` | All R tests |
| `terra`, `sf` | `test-stack-and-extract.R`, `test-connectivity-metrics.R`, `test-sdm-*.R` (optional — skipped if missing) |
| `vegan` | `test-community-ecology.R`, `test-community-scripts.R` (optional — skipped if missing) |
| `unmarked` | `test-occupancy.R` (optional — skipped if missing) |
| `glmmTMB` | `test-baci-impact.R` (optional — skipped if missing) |
