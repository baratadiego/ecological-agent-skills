# Changelog

All notable changes to this repository are documented here.
Format: [version] — date — description

## [Unreleased]

### Added
- **`benchmark/simulated`** — Four tasks closer to practice (WorldClim files as delivered, Web Mercator, records with errors, impact with repeated surveys), repeats to measure how much an answer varies, and a plan with its decision rules, fixed before running. Not run yet.

## [4.0.0] — 2027-01-02 — Nine tested skills

**From 17 skills to 9, all tested against known answers.** Eight skills and three workflows were merged or removed (next section).
**Some scripts now give different numbers**: the SDM scripts (R and Python), `occupancy_analysis.R`,
connectivity indices, `stack_and_extract.py`, thinning in `clean_occurrences`, and every script of
`ecological-impact-assessment`, `model-validation-and-uncertainty`, `biostatistics-workbench`,
`predictive-modeling-best-practices`, `community-ecology-ordination` and `population-viability-analysis`.

**Upgrading:** reinstall with `npx ecological-agent-skills@4.0.0` and the flag of your agent. If you used one of the scripts above, compute its results again. Every `skill_version` is now 2.0.0.

### Changed — Presentation
- **`README.md`** — States the aim: tested, repeatable ecological analyses that an AI agent runs. Shorter, and says what the project does not do.

### Removed — From 17 skills to 9, from 14 workflows to 11
Each of the eight experimental skills was run on data with a known answer. None was ready. The useful part of five moved to a core skill, corrected; three were removed. `CATALOG.md` shows where each part went and names the usual tool for topics no longer covered.

| Skill | Now in | What stayed |
|---|---|---|
| `geoprocessing-for-ecology` | `species-distribution-modeling` | `stack_and_extract.{R,py}` |
| `landscape-connectivity` | `ecological-impact-assessment` | `connectivity_metrics.R` |
| `camera-trap-processing` | `occupancy-and-detection` | `camera_history.R` (new) |
| `environmental-time-series` | `biostatistics-workbench` | `trend_analysis.py` (new) |
| `reproducible-ecology-pipeline` | `ecological-data-foundation` | `export_session.R` |
| `ecosystem-services-assessment` | removed | use InVEST |
| `acoustic-monitoring` | removed | use BirdNET-Analyzer, scikit-maad |
| `spatial-prioritization` | removed | use prioritizr |

Also removed: workflows `assess-ecosystem-services`, `run-acoustic-monitoring` and `run-conservation-prioritization`; climate layer download, Google Earth Engine, resistance surfaces, activity patterns, breakpoints and recovery time; `init_project.sh`, which erased the decision log of an existing project.

### Fixed — Second review: thresholds, areas, future layers and trends
- **`run_ensemble_sdm.R`, `sdm_pipeline.py`** — **Binary maps were too small.** The threshold came from the presences used to fit the models, which random forest and BRT memorise. With 80 simulated records, the P10 map in R left out 68% of new presences and covered 6% of the area, where 29% was right. The threshold now comes from the presences left out of each fold: 21% left out, 23% of the area. **Binary maps and suitable areas change; the suitability map does not.**
- **`run_ensemble_sdm.R`** — `variable_importance.csv` mixed two measures that cannot be compared, and did not exist with MaxEnt alone. It now gives, for every algorithm, the loss of AUC when the predictor is shuffled, as in Python.
- **`prepare_future_layers.R`** — **Could put future layers under the wrong name**: with WorldClim files, 18 of 19 bioclimatic layers. They are now matched by number, never by position. Gives a warning when the study area is larger than the current stack, which cut the projection without notice.
- **`run_ensemble_sdm.R`, `tune_maxnet.R`, `predict_distribution.R`, `project_scenarios.R`** — Stopped with the original layer names of CHELSA, which have hyphens.
- **SDM scripts in Python** — Areas are true areas in any projection; in Web Mercator at 55° they were three times too large. A stack without a CRS takes the one of the points, with a warning, or stops; it gave areas of trillions of km².
- **`predict_distribution.{R,py}`, `project_scenarios.R`, `extrapolation_risk.{R,py}`** — The share outside the training range is a share of the area, not of the cells.
- **`download_from_gbif.{R,py}`** — With `rgbif` 3.9 or later, about half of the records of some species came without a species name. Both scripts now ask for the GBIF Backbone Taxonomy. The metadata gives the name that GBIF matched. Country codes can be in lower case.
- **`clean_occurrences.{R,py}`** — Thinning in R dropped every record without a species name. They are now kept as one group, with a warning. In Python, records without coordinates no longer count as duplicates of each other.
- **`power_analysis_baci.py`** — Designs with high power were reported as "nan% (INSUFFICIENT)", and the minimum number of sites could be too high. Same results as in R now.
- **`fragmentation_analysis.py`** — Projections that change areas, such as Web Mercator, stop the script: habitat area was 17% too large at 22° and three times at 55°. Those that only change lengths by 1 to 5% give a warning.
- **`glm_pipeline.{R,py}`** — A comma at the end of each row moved every column name by one, and the model used the wrong variables. Both now stop with the reason.
- **`run-multispecies-screening`** — One species that could not be modelled stopped all the others. The summary also gives the records used inside the study area.
- **`bin/install.mjs`** — Removes an example of a skill that no longer exists. `--path --claude` no longer creates a folder called `--claude`.
- **Guides** — Corrected after checking them against the sources or by running them: ExDet scale and R function (analogue conditions were labelled as novel); MaxEnt omission rate (a value well above 0.10 is the sign of overfitting); number of sites for occupancy, now with its formula; licences of WorldClim, CHELSA, OBIS and IUCN; limit for severe extrapolation, 30% in all files; future layers for an area larger than the calibration area; R examples that did not run; five wrong DOIs. The table of typical BACI effects was removed: its sources did not support it.

### Fixed — Downloads, BACI, species files and the installer
- **`download_from_gbif.{py,R}`** — **Dropped every record without a stated coordinate uncertainty** (for the jaguar in Brazil, 117 of 96,739 were left). They are now kept and marked in `coordinateUncertaintyStated`; only records above 10 km are removed, and the log gives the three counts. R failed with current `rgbif`; Python never reached the download with DOI and could save a partial file as complete. New `--doi` asks for a DOI at any size. Searches above 10,000 records are split by year and month. A synonym, or a name with a small spelling error, gives a warning; a name that GBIF does not have is skipped.
- **`download_from_inat.{py,R}`** — Returned no records. New column `obscured`.
- **`download_from_obis.py`** — Did not remove flagged records, and asked for pages in a way that OBIS does not use.
- **`download_from_ebird.py`** — Lost rows after a comment that starts with a quotation mark.
- **All download scripts** — Exit with code 1 when nothing was downloaded. GBIF, iNaturalist and OBIS in Python say in the metadata whether the download is complete.
- **`clean_occurrences.{py,R}`** — Python stopped on dates with a time zone and missed future dates in mixed formats. `qa_report.md` now gives the number of input rows and duplicates, and in Python also of unreadable dates. R works without `eventDate`.
- **`run_ensemble_sdm.R`, `sdm_pipeline.py`, `tune_maxnet.R`** — **Modelled all species of a file as one.** A file with several species now needs `species` in `params.yaml`; without it the scripts stop and list them.
- **`baci_analysis.{R,py}`** — When a whole group of counts was zero, R gave p near 1 and Python a falsely exact interval. Both now give NA and say why in the new column `note`. R fits models of values that are not counts by REML: **standard errors were too small with few sites** (11% with 5 + 5). An empty site name stops the script.
- **`study-design-guide.md`** — The BACI power table was two to four times too high: 10 sites per group give 19% for d = 0.5, not 74%.
- **`climate-scenario-preparation.md`, `glossary.md`, `threshold-selection-guide.md`, `pressure-index-template.md`, `baci-design-guide.md`, `fragmentation-metrics-reference.md`** — Corrected periods and scenarios of CHELSA, the definitions of TSS and MOP, the Max TSS code, a class left out of the map, and two wrong interpretations.
- **`bin/install.mjs`** — `--gemini` now installs in `~/.gemini/skills`, where Gemini CLI looks. `--path` no longer replaces files of the user with the same names.
- **`run_ensemble_sdm.R`, `tune_maxnet.R`, `sdm_pipeline.py`, `stack_and_extract.py`, `connectivity_metrics.R`** — No longer fetch datum grids from the internet, which `conda activate` and `terra` turn on. Without access to that server, points were lost or the script stopped.
- **CI** — Runs the regression suite. GitHub Actions on current versions, with read-only permissions.

### Changed — Merged scripts
- **`stack_and_extract.py`** — **Interpolated land-cover classes that do not exist** (18.6 instead of 33) and ignored scale and offset (2982 instead of 25.05 °C). R and Python now give the same values. New: `reference_layer` and `categorical_layers` align layers on different grids.
- **`stack_and_extract.R`, `prepare_future_layers.R`** — A cell belongs to the study area only when its centre is inside it.
- **`prepare_future_layers.R`** — Interpolated class layers too. New optional last argument `categorical_layers`.
- **`connectivity_metrics.R`** — Distances between patch edges, not centroids. The dispersal probability is explicit (`--probability`, 0.5 by default; it was 0.37). Touching patches are connected. Reports ECA. Missing areas and repeated ids stop.
- **`camera_history.R`** — New. Camera-trap records, stations and failures become detection histories, trap nights, independent events and RAI.
- **`trend_analysis.py`** — New. Seasonal Kendall test corrected for autocorrelation, Sen slope per year, one result per site. The old test found false trends in 44% of autocorrelated series without one. Very persistent series still give more than 5%; see `trend-rules.md`.
- **`export_session.R`** — Confirmed tables that were not recomputed, dropped lines starting with `cd` and ignored errors inside a pipe. Writes `checksums.md5`. The original results are kept when the new run fails.
- **`occupancy_analysis.R`** — Works when the site table has no covariates.
- **Workflows** — Give commands that were run, and promise only files that a script writes or that are marked as work of the agent. `build-fire-risk-map` gives a relative index, not a probability.
- **Installer** — Installing over an earlier version removes the eight old skills. Folders with files changed by the user are kept and listed.
- **Dependencies** — Only what the scripts load, in one list for R (`setup/packages.R`). geopandas 1.0 or later is required.
- **Guidance** — Population viability needs 2 years of data at least, 5 or more recommended; occupancy needs 15 camera stations. The documents disagreed.
- **Known issue** — The IUCN Red List download uses version 3 of the API, which was retired. See `KNOWN_ISSUES.md`.

### Changed — Statistics, predictors, communities and population viability are now core
The four skills were checked against known answers, and each fix was reviewed again with independent data. R and Python now give the same results. Results from older versions of these scripts should be computed again. All scripts need CSV files in UTF-8 with commas and a decimal point, and stop with a reason on input they cannot use.
- **`community_analysis.R`** — **Matched groups to sites by row order.** With metadata in another order, an R² of 0.94 (p = 0.001) became 0.005 (p = 0.72) without a warning. Both scripts now match by site name.
- **`community_analysis.{R,py}`** — NMDS uses the same Bray-Curtis as the tests. PERMDISP uses the small-sample correction and also exists in Python. Clusters use UPGMA instead of Ward. Results are also written as CSV. `scikit-bio` is no longer needed.
- **`pva_analysis.py`, `stochastic_pva.R`** — **Two equal runs could give different IUCN categories** (no seed), and the count column `N` was ignored in favour of 1000. The Criterion E horizons use the generation time, given or computed from the matrix, instead of a fifth of the simulated years. λ_s no longer counts only the populations that survived. New: `--gen_time`, `--fecundity`, `--method years`, `--demographic`, `--seed`. "LC/NT" is now "Not met".
- **`matrix_pva.R`** — Confidence interval of λ and generation time. `popbio` is no longer needed.
- **`glm_pipeline.R`** — A real command with the same results as the Python script, plus a random intercept (`--random`). It was a scaffold; `fit_and_check()` was removed.
- **`glm_pipeline.py`** — Ranks models by AICc. Writes coefficients and effect sizes with 95% CI, VIF and diagnostics. New: `--candidates`, `--family`. Reports separation, no longer reads the category `None` as missing, and fits strongly overdispersed counts.
- **`spatial_cv.py`** — Took any column with "lat" in its name, such as `population`, as latitude. Block width now follows the latitude, and every fold holds presences and absences. Rough check of the autocorrelation range.
- **`collinearity_check.{R,py}`** — R did not report exact duplicates. Same rule in both languages, without `usdm`; of two equal columns, the later one is removed.
- **`sdm_common.{R,py}`** (`species-distribution-modeling`) — With presences in one part of the study area, one spatial fold received about 90% of the background. Background is now shared evenly.
- **CI** — Runs the tests that compare R with Python; they were skipped where R is missing.

### Changed — Impact assessment and validation are now core
Both skills were checked against known answers. Results from older versions of these scripts should be computed again.
- **`power_analysis_baci.{R,py}`** — **Gave far too much power**: 0.60 for 10 sites per group, 4 surveys and an effect of 0.5, where simulated experiments give 0.18; its "16 sites for 80%" gives 0.28, and 64 are needed. The effect is a difference of differences, and surveys of one site are not replicates. New optional argument `change_variance`.
- **`baci_analysis.{R,py}`** — Counted repeated surveys as replicates: with no impact, 13% (R) and 19% (Python) of simulated studies were "significant". Now about 2%. New: confidence intervals, `ratio` for counts, `parallel_trends.csv`, no p-value with a single impact site. Unknown levels stop the script (R dropped those rows). R uses a Gaussian family for values that are not counts.
- **`fragmentation_analysis.py`** — Areas were 0 ha for rasters in degrees, and cells without data counted as landscape. New: total edge and edge density.
- **`validate_sdm.{R,py}`** — A model that predicts the same value everywhere could get AUC 1. Ties now count half.
- **`validate_sdm.{R,py}`, `validate_model.py`** — The maximum TSS is searched over the predicted values, not in steps of 0.01 (it was 0 for a perfect model on a small scale). New: Boyce index, calibration slope and intercept. Observed values other than 0 and 1 stop the script.
- **`extrapolation_risk.R`** — Always stopped: it called a function that does not exist.
- **`extrapolation_risk.{R,py}`** — MOP now follows Owens et al. (2013) and MESS Elith et al. (2010). The old MOP missed a third of the strict extrapolation in a test. Warnings use only the strict share, because MOP above 0 is relative to one projection.
- **Release process** — Now in `CONTRIBUTING.md`; the checklist file it pointed to is not in the repository.

### Added — Infrastructure
- **`tests/verify_env.sh`** + **`tests/verify_env.py`** + **`tests/verify_env.R`** — Functional geospatial smoke test covering imports, GDAL/GEOS/PROJ bindings, vector reprojection + GPKG round-trip, and rasterio/terra reproject against the `bio1.tif` fixture. Exit code 1 on any functional failure.
- **`Makefile`** — Thin wrapper exposing `verify-env`, `test`, `ci`, `lint`, `regression`, `regression-update`, `stats`, `stats-check`, `test-python`, `test-r`, and `clean` for users without `make` on Windows (each target forwards to the existing bash script).
- **`.github/workflows/ci.yml`** — New `verify-env` job that installs the Python + R geospatial stack on `ubuntu-latest` and runs `tests/verify_env.sh` on every push/PR.
- **Regression reference baseline** — `tests/regression/run_regression_tests.sh` now covers 35 checks (was 25). Added fixtures `tests/data/carbon_pools.csv` and `tests/data/patches.csv`; enabled previously-commented `landscape-connectivity`, `fragmentation_analysis`, and `ecological-impact-assessment` cases; stripped `Date:`/`Time:` from text diffs to eliminate statsmodels timestamp drift.
- **`tests/allowed_headings.json`** — Declarative synonym map for the SKILL.md linter (`Decision Points` / `Key Decisions` / `Key Decisions to Document`, etc.) to prevent regressions of the "Key Decisions to Document" false-positive class.
- **Badges in `README.md`** — CI (dynamic via GitHub Actions), version, skills, workflows.

### Added — Documentation
- **`sdm-decision-guide.md`** — Seven decisions of a species distribution model, each with why, how, references and the setting that controls it. The layout and most of the bibliography follow the guidance texts of Wallace (Kass et al. 2018). Every DOI was resolved at doi.org.
- **Claims corrected** — "validated scripts", "dual R+Python for every script", "the only repository", "enforced at runtime", hand-written check counts, the licence and the algorithms in the comparison table, and outputs that no script produces (partial ROC, SAC range, `pred_mat`). `theoretical-foundations.md` no longer cites scripts that do not exist.
- **`docs/theoretical-foundations.md` §11** — Rank-transformation as an opt-in complement to the AUC-weighted ensemble (references: Marmion 2009, Crimmins 2013, Hao 2019). Current default behavior is unchanged; implementation sketch provided for users who need discrimination-only aggregation.
- **`CLAUDE.md`** — Documented `make verify-env` as the recommended first step, the `LC_ALL=C.UTF-8` caveat for Git Bash on Windows, Python 3.14 skbio/biom limitation, and the fact that regression fixtures are synthetic.

### Changed — Versions
- **`requirements.txt`, `environment.yaml`, `environment-python.yaml`, CI, devcontainer** — Only minimum versions are required now (R 4+, i.e. 4.1 or newer; Python 3.11 to 3.13). `renv.lock` still records exact versions, as a lockfile must.

### Added — Analyses that run again
- **`export_session.R`** (`reproducible-ecology-pipeline`) — Turns a finished analysis into a package: `analysis.Rmd` that runs every command again and stops if a number differs, the settings used, the citations of the packages, and checksums. Same idea as the "Reproduce" component of Wallace.
- **`run_metadata.json`** — Written by `run_ensemble_sdm.R`, `sdm_pipeline.py` and `occupancy_analysis.R`: settings really used, seeds, versions and input checksums.
- **Two examples with real data** — `examples/sdm/bradypus_real` and `examples/occupancy/frogs_real`. `make examples` (also in CI) runs them from scratch, compares the results with `expected.csv` and runs the exported package. The 14 older examples keep their notice.

### Added — A test of whether the skills help
- **`benchmark/simulated/`** — An agent solves two analyses with known answers, with and without the skills, and code gives the score. Five tasks were run once each with Claude Opus. The skills did not improve the score, which was perfect without them too, and cost 1.2 to 2.7 times more. The workflow `benchmark.yml` runs it on GitHub, only when started by hand.

### Added — Agents find and use the scripts
- **All 17 `SKILL.md`** — New `## Scripts` section with the exact command, purpose and output files of every script. CI fails if a script is not cited, if a cited one does not exist, or if a command differs from the script's `Usage:` line. Several R headers held two `Usage:` lines that contradicted each other; the wrong ones are gone.
- **`maturity: core | experimental`** — In `SKILL.md`, `SKILL_INDEX.json` and `CATALOG.md`. Core: `ecological-data-foundation`, `species-distribution-modeling`, `occupancy-and-detection`, `ecological-impact-assessment`, `model-validation-and-uncertainty`, `biostatistics-workbench`, `predictive-modeling-best-practices`, `community-ecology-ordination`, `population-viability-analysis`. The others carried a notice at the top until they were merged or removed.
- **`run-sdm-study`, `run-occupancy-analysis`** — The command of each step and the file that links it to the next. New tests run the SDM chain from raw records to validation, in R and in Python.
- **`bin/install.mjs`** — `--claude` now installs each skill at `.claude/skills/<skill>/`, where Claude Code looks for it, and the shared files in `.claude/ecological-agent-skills/`. It keeps foreign skills of the same name, installs the files of its own package instead of cloning the default branch, and reports the right version (it printed 3.1.0).

### Changed — Core scripts
- **`run_ensemble_sdm.R`, `sdm_pipeline.py`** — Without `data.background` they sample `background_n` cells of the predictor stack; no script produced the background file they required. New output `cv_predictions.csv`, which `validate_sdm` reads.
- **`tune_maxnet.R`** — Rewritten, with **new arguments** `<occurrences_csv> <predictor_stack_tif> <output_dir>`. It could not run with ENMeval 2, invented the background from the presences, and indexed the final model in a reordered table. It now uses spatial blocks and real background cells, and no longer writes `best_maxnet.rds`: copy the settings into `params.yaml`.
- **`prepare_future_layers.R`** — Always stopped at its geometry check. It also renamed layers by position when names differed; it now matches names first (`bio1` is not `bio12`).
- **`project_scenarios.R`** — Accepts the file names that `prepare_future_layers.R` writes, and uses `current.tif` as the reference of the change map.
- **`stack_and_extract.{R,py}`** — Write `env_matrix.csv`, the input of `collinearity_check`. The Python version now also writes `predictors_stack.tif`, reprojects points and study area to the raster's CRS, and marks cells outside the study area as NoData (they became 0 when the raster declared none).
- **`clean_occurrences.R`** — Writes `decimalLongitude` and `decimalLatitude`, the names the next scripts read.
- **`run_ensemble_sdm.R`** — Obeys `threshold_method`, `ensemble_method`, `cv_method`, `cv_block_size_km` and the new `cv_blocks` from `params.yaml`, and stops on values it does not know. Without `blockCV` it builds its own spatial blocks instead of falling back to random folds. Ensemble weights used to score a fold come from the other folds only. Areas use the true size of each cell. Longitude/latitude points are reprojected to the raster's CRS. The report names the validation and weights really used.
- **`predict_distribution.R`, `project_scenarios.R`** — Use the thresholds of the fitted model (they used the 10th percentile of the projected map), match layers by name, and compute the full MESS of Elith et al. (2010). Both always ended with an error after writing their outputs.
- **`sdm_pipeline.py`** — Now a full counterpart of the R script: spatial block cross-validation (it always used random folds), paths from `params.yaml`, MaxEnt through `elapid` when installed, ensemble, maps, importance and report. `predict_distribution.py` projects the `ensemble_models.pkl` it writes.
- **`occupancy_analysis.R`** — Fitted only the null model. It now fits candidate models from a CSV, accepts detection covariates per visit, matches sites by ID, and writes AICc/QAICc weights, `covariate_effects.csv` and a goodness-of-fit report (MacKenzie and Bailey 2004). `occupancy_analysis.py` states that it computes naive occupancy only.
- **`clean_occurrences.{py,R}`** — Thinning uses real distances in km (`--thin-km` in Python, third argument in R), a fixed seed, and the largest of several random sets, as in spThin. Degrees still work in Python, with a warning. The Python version no longer merges two species recorded at the same place, and writes `qa_report.md` in UTF-8. The R report counted flagged records twice.
- **`glm_pipeline.py`** — Estimates the negative binomial dispersion for each model (it was fixed at 1), uses a Gaussian family for responses that are not counts, and fits all models to the same rows.
- **`params-yaml-template.yaml`** — Lists the input files and the accepted values. Defaults are now `P10` and `weighted_mean_AUC`.

### Fixed
- **`power_analysis_baci.R`** — Ended with an error after writing its outputs.
- **`test_download_sources.py`** — Left fake packages loaded, so CI skipped it. It now cleans up and runs with the other tests.
- **`run_ensemble_sdm.R`** — Silently dropped the first predictor before fitting, then stopped at the threshold step. It also ignored `random_forest`, failed on the lists used in the parameter template, and stopped during cross-validation whenever `blockCV` was installed. Do not use results from earlier versions.
- **`environment.yaml`, `environment-python.yaml`** — Were invalid YAML and asked for packages that conda-forge does not have (`soundfile`, `r-geodata`), so conda could not create either environment.
- **`validate_sdm.py`, `compute_acoustic_indices.py`, `community_analysis.py`** — Work with NumPy 2 and pandas 3.
- **`README.md`, `bin/install.mjs`** — Correct environment name in `conda activate`, and correct workflow and script counts.
- **`connectivity_analysis.py`, `connectivity_metrics.R`** — dIIC and dPC divided by the area left after removing each patch, so values were wrong and could be negative. Both now keep the landscape area fixed. Recompute any patch ranking made with earlier versions.
- **`connectivity_metrics.R`** — Stopped with an error on current `igraph` (`weighted = FALSE`, `algorithm = "bfs"`).
- **`glm_pipeline.py`** — Added `--predictors a,b,c`; a 0/1 response now uses a Binomial family. It exits 1 when no model with predictors can be fitted, instead of reporting the null model as a success.
- **`community_analysis.R`** — Drops non-numeric columns from the species matrix with a warning, as the Python version does. It used to stop on the repository's own fixture.
- **`sdm_pipeline.py`** — Exits 1 when input data are missing or invalid (was 0).
- **`requirements.txt`, `environment.yaml`, `environment-python.yaml`** — Required `elapid>=1.1`, which does not exist; now `>=1.0,<2.0`.
- **Worked examples** — All 14 examples and `docs/global-examples-index.md` now state that their numeric results are unverified (no archived data or outputs) and must not be cited. Placeholder GBIF DOIs are labelled as such, and the DOI in the wolf example was removed because it does not exist in GBIF, doi.org or DataCite.
- **Raster fixture gitignore hole** — `*.tif` rule was silently blocking `tests/data/rasters/{bio1,bio12,landcover}.tif` and the regression reference raster from being committed. Fresh clones had broken fixtures; added explicit whitelists.
- **`tests/lint_skill_md.sh`** — Replaced brittle exact-match heading check with synonym-aware matcher (reads `tests/allowed_headings.json`).
- **`tests/ci_check.sh` job name** — GitHub Actions job renamed from `Structural integrity (585 checks)` (stale) to `Structural integrity` (avoids re-drift as checks grow).
- **`skills/predictive-modeling-best-practices/scripts/spatial_cv.py`** — `collinearity_report` now constructs its DataFrame with explicit columns so `.sort_values('spearman_r')` works on empty results under Python 3.14's stricter semantics.
- **Example convention** — Renamed `examples/impact/ecosystem_services_atlantic_forest.md` → `ecosystem_services_atlantic_example.md` to match the `*_example.md` pattern; CI now correctly counts 14/14 examples (was 13/14 with one orphan).
- **`skills/community-ecology-ordination/scripts/community_analysis.py`** — Removed dead `beta_diversity` import from the `skbio` block; updated docstring to mark `scikit-bio` as optional and explain the graceful-skip path on Python versions without wheels.

### Changed
- Structural CI check count: 676 → 679 thresholds after adding new fixtures and the renamed example file (`Structure checks: 680/679 passed`).
- `README.md` total script count corrected (58 → 66) to match `ci_check.sh` output (34 R + 32 Python).
- `.gitignore` — Added whitelists for the rasters + regression reference trees, and explicit ignore for `analises_*.md`, `CLAUDE.local.md`, `logs/`, and regression temp directories.

---

## [3.2.1] — 2026-04-04 — DevContainer, SKILL.md linter, R/Python parity, scientific fixes

### Added — Infrastructure
- **`.devcontainer/`** — Full DevContainer with R 4.4 + Python 3.11 + geospatial stack (rocker/geospatial base, all CRAN + pip dependencies pre-installed). Eliminates environment setup friction.
- **`tests/lint_skill_md.sh`** — Validates 3 frontmatter fields and 9 required h2 sections across all SKILL.md files (204 checks). Integrated into `ci_check.sh`.
- **`tests/generate_stats.sh`** — Auto-generates `docs/repository-statistics.md` with `--check` mode for CI drift detection.
- **`tests/r/test-reproducible-ecology-pipeline.R`** — New R test file for reproducible-ecology-pipeline skill.

### Added — R/Python Parity (6 new scripts)
- **`ecosystem-services-assessment`** — `tradeoff_analysis.py` (Spearman correlation, heatmap, scatter plots)
- **`ecological-impact-assessment`** — `baci_analysis.py` (mixed-effects BACI via statsmodels), `power_analysis_baci.py` (power curves via scipy)
- **`model-validation-and-uncertainty`** — `extrapolation_risk.py` (MOP + MESS), `validate_sdm.py` (AUC, TSS, calibration)
- **`predictive-modeling-best-practices`** — `collinearity_check.py` (VIF stepwise reduction)

### Fixed — Scientific
- **`run_ensemble_sdm.R`** — Replaced naive `rowMeans` with AUC-weighted averaging for ensemble SDM (both CV folds and final raster prediction). Fixes mathematical inconsistency when combining cloglog/logistic/vote outputs from Maxnet, BRT, and RF. Saves `auc_weights` in `ensemble_models.rds` for use by `predict_distribution.R`.
- **`community_analysis.py`** — Fixed import typo `copshenetic` → `cophenet` (scipy.cluster.hierarchy).

### Fixed — CI & Documentation
- Renamed `## Key Decisions to Document` → `## Decision Points` in 5 SKILL.md files (biostatistics-workbench, ecological-impact-assessment, environmental-time-series, model-validation-and-uncertainty, occupancy-and-detection).
- Added `suppressPackageStartupMessages` in `check_packages.R`.
- Updated `tests/README.md` (12 → 17 skills, full test file tree).
- Updated `docs/repository-statistics.md` (R: 34, Python: 32, CI: 677).
- Updated `CITATION.cff` to v3.2.1 with ORCID and corrected counts (14 workflows, 66 scripts).
- Removed internal `ANALYSIS_AND_ROADMAP.md` and `RELEASE_CHECKLIST.md` from repository.

### Previous unreleased fixes (now included)
- **`README.md`** — Added missing `run-acoustic-monitoring` workflow to workflow table and updated count from 13 to 14.
- **`CATALOG.md`** — Added `run-acoustic-monitoring` row to Workflow × Skill Matrix; fixed `analyze-environmental-change` row; fixed `produce-technical-report` row.
- **`skills/SKILL_INDEX.json`** — Synchronized `called_by_workflows` field for 8 workflows.
- **`templates/SKILL_TEMPLATE.md`** — Added `name:` and `description:` to frontmatter; translated markers to English.
- **`.github/workflows/ci.yml`** — Removed `|| true` from pytest runs; added `r-tests` and `frontmatter-check` jobs.
- **7 SKILL.md files** — Added formal `## Decision Points` table to 7 skills.

---

## [3.2.0] — 2026-04-02 — Code quality, environment simplification, and documentation

### Fixed

- **`skills/species-distribution-modeling/scripts/sdm_pipeline.py`** — Translated ~28 Portuguese
  log/error strings to English; fixed `log_step(7, ...)` called with 3 arguments (accepts only 2).
- **`skills/geoprocessing-for-ecology/scripts/download_predictors.py`** — Translated 3 Portuguese
  strings in the ERA5-Land error block to English.
- **`skills/geoprocessing-for-ecology/scripts/stack_and_extract.py`** — Translated Portuguese
  `"Previous skill que deveria ter produzido este input"` to English (3 occurrences).
- **`skills/ecological-data-foundation/scripts/download_from_gbif.py`** — Translated
  `"Registros recuperados"` and `"Failed to gravar CSV"` to English; enhanced low-record
  warning with country-specific tip (suggests removing country filter when n < 30).

### Changed

- **`skills/geoprocessing-for-ecology/scripts/download_predictors.py`** — Changed default
  environmental data source from WorldClim to **CHELSA v2.1**; added automatic WorldClim
  fallback if CHELSA downloads return zero files.
- **`environment.yaml`** — Replaced exact version pins (`=1.26.4`) with compatible-release
  constraints (`~=1.26`) throughout; removed `pathlib2` (Python 2 backport, unused in 3.11+);
  relaxed `r-base` to `~=4.4`; updated `pygbif` to `>=0.6.3,<1` with minimum-version comment;
  added install-time estimate comment.
- **`requirements.txt`** — Updated header to document all 3 install profiles with time estimates.

### Added

- **`skills/ecological-data-foundation/scripts/clean_occurrences.py`** — Added `spatial_thin()`
  function and optional `thin_deg` argument (argv[3]); integrated as Step 6 in the main pipeline
  (runs only when `thin_deg` is provided). Updated docstring with parameter documentation.
- **`environment-python.yaml`** — New Python-only conda environment file (`ecological-agent-skills-py`);
  installs all Python packages without R; estimated install time ~5 min.
- **`INSTALL.md`** — New installation guide covering all 3 profiles (pip-only, Python+conda,
  Full Python+R); includes decision guidance, R-only renv packages, GBIF credentials reference,
  Python version compatibility table, and verification commands.
- **`docs/GBIF_SETUP.md`** — New step-by-step guide for GBIF credentials setup; covers Linux/macOS
  and Windows PowerShell (session and permanent); includes credential usage table and DOI citation format.
- **`docs/taxonomy-diagram.md`** — Mermaid dependency diagram for all 17 skills showing
  phase groupings, inter-skill dependencies, and workflow membership.
- **`docs/DECISION_TREE.md`** — Data-type to skill selection decision guide; covers 6 data
  branches (occurrence, spatial, tabular, time series, multimedia, model outputs) with disambiguation rules.
- **`docs/glossary.md`** — Trilingual glossary (English / Portuguese / Spanish) with 90+ entries
  across 11 thematic sections (occurrence data, SDM, predictors, validation, statistics,
  occupancy, acoustics, landscape, population, conservation, reproducibility).
- **`tests/python/test_integration.py`** — End-to-end integration tests covering:
  clean_occurrences.py output artefacts and schema, spatial thinning, collinearity filter logic,
  cross-validation splits, RF/BRT AUC on synthetic data, and full pipeline data flow validation.
- **`AGENT_CONTEXT.md` — Section 7** — New section documenting: CHELSA as default predictor source
  (URL pattern, license, fallback logic), Python version compatibility table, and spatial thinning
  usage with `clean_occurrences.py`.
- **`.github/workflows/ci.yml`** — Added `python-tests` job running pytest against
  `tests/python/` on Python 3.11; skips `test_download_sources.py` (requires network);
  runs integration tests as a separate step.

---

## [3.1.0] — 2026-03-28 — License migration, citation metadata, and catalog update

### Changed
- **LICENSE** — Replaced MIT license with GNU General Public License v3.0. The change aligns the repository license with GPL-licensed R dependencies used throughout the library (vegan, lme4, ggplot2, terra, prioritizr).
- All `.R` and `.py` scripts now carry SPDX `GPL-3.0-or-later` headers.
- `README.md` — Updated skill count (12 → 17), workflow count (9 → 13); added 4 Phase 4 workflows and `run-multispecies-screening` to workflow table; added Table of Contents, Start Here, Installation with npx; corrected repository structure diagram.
- `CONTRIBUTING.md` — Added GPL compatibility note for contributors.
- `environment.yaml` — Added license field.
- `CATALOG.md` — Added Phase 4 skills (13-17) to index table, Skill Details section, and Workflow × Skill Matrix (expanded to 17 columns).

### Added
- `CITATION.cff` — Machine-readable citation metadata (CFF v1.2.0).

---

## [3.0.0] — 2026-03-06 — Quality infrastructure and release process (all 6 phases complete)

### Added — Test Infrastructure
- `tests/regression/` — Regression test framework: `run_regression_tests.sh` (CSV/JSON/PNG comparison with tolerances), `update_references.sh` (--confirm-update safety gate), `REFERENCE_LOG.md`
- `tests/agent_smoke/smoke_test_cases.json` — 15 agent routing validation cases covering SDM, occupancy, community, impact, time series, prioritization, edge cases, and decision points
- `tests/agent_smoke/README.md` — Human validation protocol for smoke tests

### Added — CI Expansion (tests/ci_check.sh)
- Section 10: Global geographic coverage — verifies all 6 inhabited continents have examples
- Section 11: Example quality — checks data source documentation, species/system metadata, numeric results
- Section 12: Resource quality — checks for structured content (code blocks, tables, or checklists)
- Section 13: Script logging — verifies `log_` usage in R and `logging.` in Python scripts
- Section 14: Error handling — verifies `tryCatch` in R and `except` in Python scripts
- Section 15: Version consistency — checks skill_version field in all SKILL.md files
- Expanded CI report with date, version, script/example/resource counts, continent coverage

### Added — Release & Versioning
- `RELEASE_CHECKLIST.md` — Pre-release, release, and post-release checklist
- `KNOWN_ISSUES.md` — 3 known issues: blockCV with geographic CRS, ENMeval/terra compatibility, camtrapR Windows paths
- `docs/repository-statistics.md` — Complete content inventory: 17 skills, 9 workflows, 58 scripts, 14 examples, 53 resources, 585 CI checks

### Changed
- `CONTRIBUTING.md` — Added "Release Process" section
- `tests/ci_check.sh` — Expanded from 354 to 585 checks across 15 sections

## [2.3.0] — 2026-03-06 — Scientific documentation & global example coverage

### Added — Documentation
- `docs/theoretical-foundations.md` — Citable justifications for 10 methodological decisions (spatial CV, ensemble, partial ROC, calibration area, Bray-Curtis, MESH, IIC/PC, OR10, RM calibration, BACI random effects), with 17 primary references and consolidated bibliography
- `docs/global-examples-index.md` — Full inventory of 14 worked examples with geographic/taxonomic/thematic coverage analysis; all 6 inhabited continents represented
- `docs/comparison-with-alternatives.md` — Objective comparison vs. Wallace, SDMtoolbox, biomod2, kuenm, ENMTML, Zonation, Vortex across 12 criteria; includes honest limitations section

### Added — Global Examples (7 new, 14 total)
- `examples/sdm/wolf_recolonization_europe_example.md` — Grey wolf SDM + recolonization projection + livestock conflict analysis (Europe)
- `examples/sdm/koala_climate_change_example.md` — Koala SDM + SSP2-4.5 / SSP5-8.5 projection + MOP extrapolation (Australia)
- `examples/community/reef_fish_indopacific_example.md` — Reef fish beta diversity + depth gradient + PERMANOVA (Indo-Pacific)
- `examples/community/arctic_tundra_vegetation_example.md` — NDVI greening time series + BFAST + community shift (Arctic)
- `examples/occupancy/snow_leopard_himalayas_example.md` — Snow leopard single-season occupancy + camera trap detection (Himalayas)
- `examples/impact/forest_loss_borneo_timeseries_example.md` — BFAST + MESH fragmentation + BACI for oil palm expansion (Borneo)
- `examples/reproducible/whittaker_biome_sdm_example.md` — Fully reproducible red fox SDM with complete R code (Holarctic)

### Changed
- `README.md` — Added Documentation section linking to docs/ and Examples table with 14 entries
- `CATALOG.md` — Added Documentation (v2.3.0) and New Examples (v2.3.0) sections

---

## [2.2.0] — 2026-03-05 — Global occurrence download scripts and predictor data sources

### Added — Occurrence download scripts (Entregável 1)
Eight new scripts across four biodiversity data sources, each producing the **standard output schema**:
`species, decimalLatitude, decimalLongitude, eventDate, countryCode, basisOfRecord, coordinateUncertaintyInMeters, datasetName, occurrenceID, source, download_doi`

- **`skills/ecological-data-foundation/scripts/download_from_inat.R`** — rinat, quality_grade filter, captive=FALSE, year range, max 10 000 records
- **`skills/ecological-data-foundation/scripts/download_from_inat.py`** — pyinaturalist, auto-pagination, same schema + research-grade validation
- **`skills/ecological-data-foundation/scripts/download_from_ebird.R`** — auk EBD parser, Stationary+Traveling protocols, approved=TRUE; extra: `effort_distance_km, duration_minutes, observer_id`
- **`skills/ecological-data-foundation/scripts/download_from_ebird.py`** — pandas chunked EBD reader (500 k rows/chunk), same filters and schema
- **`skills/ecological-data-foundation/scripts/download_from_obis.R`** — robis, absence=FALSE, OBIS quality flags applied; extra: `depth, marine`
- **`skills/ecological-data-foundation/scripts/download_from_obis.py`** — requests OBIS REST API v3, pagination, same flags and schema
- **`skills/ecological-data-foundation/scripts/download_from_iucn.R`** — rredlist + IUCN API v3 (IUCN_REDLIST_KEY), country occurrences + habitats; extra: `rl_category, rl_criteria, population_trend, assessment_year`
- **`skills/ecological-data-foundation/scripts/download_from_iucn.py`** — requests IUCN API v3, same assessment data and schema

All scripts: globally generic (no hardcoded regions/taxa), inline logger, tryCatch/try-except error handling.

### Added — Global predictor data sources (Entregável 2)
- **`skills/geoprocessing-for-ecology/resources/global-predictor-sources.md`** — Reference table for 12 global data sources (WorldClim, CHELSA, TerraClimate, ERA5-Land, MODIS, Copernicus LC, SoilGrids, MERIT DEM, HydroSHEDS, GFW, ESA CCI LC, Human Footprint) with download code, resolution, DOI, and SDM guidance per source
- **`skills/geoprocessing-for-ecology/scripts/download_predictors.R`** — WorldClim v2.1 (geodata), CHELSA v2.1 (direct URL), MODIS placeholder; optional WKT clipping; outputs `predictor_metadata.csv`
- **`skills/geoprocessing-for-ecology/scripts/download_predictors.py`** — requests (WorldClim zip + CHELSA tiles), cdsapi (ERA5-Land), pystac placeholder; optional rasterio clipping; same metadata CSV

### Added — Data citation guide (Entregável 3)
- **`skills/ecological-data-foundation/resources/data-citation-guide.md`** — Citation formats for GBIF, iNaturalist, eBird, OBIS, IUCN, WorldClim/CHELSA; `occ_search` vs `occ_download` comparison table; CC licence compatibility matrix; data use policies; merge workflow

### Updated — Dependency files
- **`environment.yaml`**: Added `r-rgbif=3.7.9`, `r-geodata=0.6_2`, `requests=2.32.3`; pip: `pygbif==0.6.3`, `pyinaturalist==0.19.0`, `cdsapi==0.7.2`, `pystac-client==0.8.3`, `stackstac==0.5.1`, `planetary-computer==1.0.0`
- **`renv.lock`**: Added rinat, auk, robis, rredlist, geodata (R packages managed via renv)
- **`skills/SKILL_INDEX.json`**: Extended `primary_outputs` for `ecological-data-foundation` and `geoprocessing-for-ecology`; added 8 new trigger keywords for occurrence download

### Added — Tests
- **`tests/r/test-download-sources.R`** — 28 testthat tests: schema validation, coordinate filtering, OBIS quality flags, source column values, script file existence, Usage: line-1 compliance, suppressPackageStartupMessages, inline logger presence, resource file existence
- **`tests/python/test_download_sources.py`** — 23 pytest tests: iNat/OBIS/IUCN/eBird standardise_records schema, OBIS quality flags, eBird EBD parsing, metadata write functions, predictor URL format, SHA256 helper, save_metadata CSV

### CI
- All existing tests pass (334+ tests); new tests add schema + argument validation coverage with zero live API calls

---

## [2.1.0] — 2026-03-03 — Script quality: logging, error handling, new SDM and BACI scripts

### Added — Logging infrastructure
- **`templates/scripts/logger_setup.R`** — Reusable R logger template using futile.logger with dual console+file output, `log_step()`, `log_decision()`, `log_actionable_error()` wrappers
- **`templates/scripts/logger_setup.py`** — Python equivalent with `logging.basicConfig`, file rotation, same helper functions

### Added — Inline logger in ALL 43 skill scripts
Every script in `skills/*/scripts/` now contains an inline logger block (no external dependency) providing:
- `log_info()` / `log_warn()` / `log_error()` with ISO timestamp prefix
- `log_step(N, description)` to mark major processing stages
- `log_decision(variable, value, rationale)` to document analytical choices
- `dir.create("logs", ...)` auto-creates the log directory
- Log format: `[YYYY-MM-DD HH:MM:SS] [LEVEL]  message`

### Added — Actionable error handling in ALL 43 skill scripts
Every `tryCatch` / `try-except` block now emits a structured four-field error:
1. Failing step name
2. Probable cause
3. What to verify
4. Which upstream skill should have produced the missing input

Every script now validates all inputs before processing begins with `file.exists()` / `Path.exists()` guards.

### Added — SDM spatial prediction (Deliverable 3)
- **`skills/species-distribution-modeling/scripts/predict_distribution.R`**
  - Loads maxnet / gbm / randomForest / ensemble list models
  - Generates suitability [0,1], binary (MaxTSS/P10/MTP), uncertainty (ensemble SD), and MESS rasters
  - Warns if > 20% of area is in novel climate space
  - Outputs: `suitability_{scenario}.tif`, `binary_{scenario}.tif`, `uncertainty_{scenario}.tif`, `mess_{scenario}.tif`, `prediction_summary.csv`
- **`skills/species-distribution-modeling/scripts/predict_distribution.py`**
  - Sklearn equivalent: supports `predict_proba`, `decision_function`, and generic `predict`
  - Same outputs as R version; MESS computed from `training_ranges` stored in model dict
- **`skills/species-distribution-modeling/scripts/project_scenarios.R`**
  - Batch projection across all `.tif` stacks in `scenarios_dir` (SSP × year loop)
  - Auto-names outputs: `suitability_{ssp}_{year}.tif`
  - Outputs: `scenario_comparison.csv`, `scenario_change_map.tif`, `scenario_summary_plot.png`

### Added — BACI power analysis (Deliverable 4)
- **`skills/ecological-impact-assessment/scripts/power_analysis_baci.R`**
  - Three power curves: power × n_sites, power × n_surveys, power × effect_size
  - Minimum n for 80% and 90% power (searched over sites and surveys independently)
  - Outputs: `power_curves.png`, `power_summary.csv`, `minimum_n_recommendation.md`
  - Depends on: `pwr`, `ggplot2`, `patchwork`
- **`skills/ecological-impact-assessment/resources/study-design-guide.md`**
  - Recommended sites per group (≥5:5), surveys (≥3 before + 3 after)
  - Control site matching criteria and propensity-score matching example
  - Survey interval guidance by taxon, variance estimation methods
  - Effect size reference table by impact type (roads, dams, deforestation, mining, etc.)

### Added — Tests
- **`tests/r/test-logging-and-errors.R`** — 14 testthat tests covering:
  logger format, log_step/log_decision output, precondition check behaviour,
  predict_distribution binary map and MESS logic, power analysis monotonicity and plausible range,
  project_scenarios filename parsing and change map formula
- **`tests/python/test_logging_and_errors.py`** — 14 pytest tests covering the same areas

### Changed — CONTRIBUTING.md
- Versioning section expanded with per-skill `skill_version` policy (Patch/Minor/Major rules table)
- New "Logging Standards (v2.1.0+)" section documenting the mandatory inline logger pattern,
  log_step/log_decision conventions, and precondition check templates for R and Python

### Verified — skill_version
- All 17 SKILL.md files confirmed to have `skill_version: "1.0.0"` in YAML front-matter

---

## [2.0.0] — 2026-03-02 — Five advanced skills (Phase 2)

### Added — New skills (5)

- **`skills/camera-trap-processing/`** — Camera trap data pipeline:
  - `process_camtrap_data.R`: camtrapR record table, detection history, trap effort
  - `estimate_activity.R`: diel activity curves, Dhat4 bootstrap CI, circular statistics
  - `process_camtrap_data.py`: pure Python CSV summary and timeline
  - 3 resources: independence threshold guide, camtrapR workflow, activity patterns
  - 2 examples: 5 prompt scenarios + Leopard Serengeti full walkthrough

- **`skills/acoustic-monitoring/`** — Passive acoustic monitoring:
  - `compute_acoustic_indices.R`: ACI, BI, NDSI, H, ADI, AEI via soundecology + heatmap
  - `batch_species_detection.py`: BirdNET batch detection, confidence filtering, accumulation
  - `compute_acoustic_indices.py`: Python ACI/BI/NDSI/H from scratch via librosa
  - 3 resources: index reference, species-ID tools comparison, soundscape ecology guide
  - 2 examples: 5 prompt scenarios + Temperate Forest Birds full walkthrough

- **`skills/landscape-connectivity/`** — Graph-based connectivity metrics:
  - `connectivity_metrics.R`: IIC, PC, dIIC, dPC, betweenness centrality, network plot
  - `resistance_surface.R`: LC reclassification + slope + road-proximity resistance
  - `connectivity_analysis.py`: networkx IIC/PC/dPC, pairwise costs, matplotlib plot
  - 3 resources: graph theory guide, resistance surface guide, Circuitscape parameters
  - 2 examples: 5 prompt scenarios + Jaguar Mesoamerica Corridor full walkthrough

- **`skills/population-viability-analysis/`** — Matrix PVA and IUCN Criterion E:
  - `matrix_pva.R`: λ, sensitivity, elasticity heatmap, deterministic projection
  - `stochastic_pva.R`: Monte Carlo PVA, Beta/Lognormal draws, extinction curve, IUCN categories
  - `pva_analysis.py`: Python λ/sensitivity/elasticity + stochastic PVA
  - 3 resources: matrix model guide, extinction thresholds, sensitivity/elasticity reference
  - 2 examples: 5 prompt scenarios + African Elephant PVA full walkthrough

- **`skills/spatial-prioritization/`** — Systematic conservation prioritization:
  - `run_prioritization.R`: prioritizr min-set/max-coverage ILP, HiGHS solver, irreplaceability
  - `prioritization_sensitivity.R`: BLM calibration, target/cost sensitivity, portfolio frequency
  - 4 resources: prioritizr formulation, Marxan vs prioritizr, cost surface, representation targets
  - 2 examples: 5 prompt scenarios + Atlantic Forest 85-species full walkthrough

### Changed

- **`skills/SKILL_INDEX.json`**: Extended from 12 to 17 skills (added 5 new entries with
  trigger_keywords, min_inputs, primary_outputs, decision_points)
- **`CATALOG.md`**: Added "Advanced Skills (v2.0.0)" section documenting all files in 5 new skills
- **`README.md`**: Added 5-row "Advanced Skills" table; updated Implementation Roadmap with Phase 4
- **`renv.lock`**: Added camtrapR, overlap, soundecology, popbio, prioritizr, highs, igraph
- **`environment.yaml`**: Added librosa, soundfile, networkx, scikit-image
- **`tests/r/`**: Added 5 new testthat test files (≥3 tests each)
- **`tests/python/`**: Added 5 new pytest test files (≥3 tests each)

---

## [1.2.0] — 2026-03-01 — Agent navigation infrastructure (Phase 1)

### Added — Agent infrastructure

- **`AGENT_CONTEXT.md`** (root) — Primary entry-point document for AI agents.
  Written for LLM consumption. Contains: canonical skill invocation order by
  project type, disambiguation rules for overlapping skills, minimum sample-size
  table, scaling rules (simple → medium → complex projects), file and output
  naming conventions, and decision_log.md format.

- **`skills/SKILL_INDEX.json`** — Machine-readable index of all 12 skills.
  Each entry includes: `skill_id`, `display_name`, `version`, `domain`,
  `trigger_keywords`, `min_inputs`, `primary_outputs`, `depends_on_skills`,
  `called_by_workflows`, `decision_points`, and `skill_md_path`.
  Validated with `python -m json.tool`. Includes `_metadata` block.

- **`templates/SKILL_TEMPLATE.md`** — Blank template for new skills.
  Contains all mandatory SKILL.md sections with HTML comment guidance,
  `[OBRIGATÓRIO]` placeholders, and a pre-submission validation checklist.

- **`tests/ci_check.sh`** — Bash CI script for repository structural integrity.
  Checks: required root files, skill directory completeness, workflow presence,
  file size (no empty files), R/Python script quality standards,
  SKILL.md section coverage, SKILL_INDEX.json consistency, test coverage.
  Exit code 0 = all pass, 1 = any failure. Prints PASS/FAIL per check.

### Updated — All 12 SKILL.md files

- Added `skill_version: 1.0.0` YAML front-matter header to all 12 skill files:
  `biostatistics-workbench`, `community-ecology-ordination`,
  `ecological-data-foundation`, `ecological-impact-assessment`,
  `ecosystem-services-assessment`, `environmental-time-series`,
  `geoprocessing-for-ecology`, `model-validation-and-uncertainty`,
  `occupancy-and-detection`, `predictive-modeling-best-practices`,
  `reproducible-ecology-pipeline`, `species-distribution-modeling`.

### Updated — README.md

- Added **"For AI Agents"** section with links to `AGENT_CONTEXT.md`
  and `skills/SKILL_INDEX.json`.

---

## [1.1.0] — 2026-03-01 — Project rename + SDM expansion + Decision Points

### Breaking change
- **Project renamed** from `antigravity-eco-skills` to `ecological-agent-skills`.
  All internal references, file headers, and `environment.yaml` updated.
  The repository is now self-contained under the new name.

### Added — New resources

**skills/species-distribution-modeling:**
- `resources/maxent-calibration-guide.md` — Complete MaxEnt calibration reference:
  RM × FC effects, OR_AICc selection criterion, 35-model calibration grid,
  kuenm vs ENMeval comparison table, result interpretation, common pitfalls.
  References: Peterson et al. 2008, Warren & Seifert 2011, Kass et al. 2021.
- `resources/climate-scenario-preparation.md` — Future climate layer pipeline:
  CHELSA-Future, WorldClim, CMIP6 source comparison; SSP guide (SSP1-2.6 to SSP5-8.5);
  mandatory 5-step preparation pipeline with `terra::compareGeom()` verification.
- `scripts/tune_maxnet.R` — ENMeval grid search script: 35-model calibration,
  spatial block CV, OR_AICc selection, outputs calibration_results.csv,
  best_model_params.csv, calibration_plot.png, best_maxnet.rds.
- `scripts/prepare_future_layers.R` — Future layer preparation: reproject, crop/mask,
  resample, compareGeom, layer-name verification, clear error messages on failure.

**skills/predictive-modeling-best-practices:**
- `resources/sampling-bias-correction.md` — Sampling bias detection and correction:
  KDE bias map, KS environmental test, target-group background, kernel density
  weighting (MASS::kde2d), environmental filtering in PC space, decision table,
  ODMAP O4 reporting template. References: Phillips et al. 2009, Fourcade et al. 2014.

**skills/model-validation-and-uncertainty:**
- `resources/extrapolation-risk-guide.md` — MOP, ExDet (NT1/NT2), MESS comparison:
  concern thresholds, publication masking protocol, R implementations.
  References: Owens et al. 2013, Mesgaran et al. 2014, Elith et al. 2010.
- `scripts/extrapolation_risk.R` — MOP + MESS computation script: outputs
  mop_layer.tif, mess_layer.tif, extrapolation_summary.csv, extrapolation_plots.png;
  automatic severity warnings at MOP < 0.25 > 30% and MOP = 0 > 10%.

**skills/ecological-data-foundation:**
- `resources/gbif-data-citation-guide.md` — GBIF citation standards: DOI retrieval,
  occ_search vs occ_download decision guide, data_provenance.md template,
  R and Python code for saving download DOI.
- `scripts/download_from_gbif.R` — GBIF download script (R): single + batch species,
  occ_search for small datasets, occ_download with DOI for large/publication datasets,
  filters, metadata file, n < 30 warning.
- `scripts/download_from_gbif.py` — GBIF download script (Python, pygbif):
  equivalent functionality, async download with polling, same outputs.

### Added — New workflow

- `workflows/run-multispecies-screening/WORKFLOW.md` — 9th workflow:
  rapid multi-species SDM screening loop, priority classification (Alta/Média/Baixa),
  screening_summary.csv, parallelisation note (future::plan), Decision Points table.

### Added — Decision Points sections

Added `## Decision Points` table (Condition → Diagnosis → Recommended Action)
to all 9 workflows: run-sdm-study, run-occupancy-analysis, assess-ecological-impact,
analyze-community-structure, build-fire-risk-map, analyze-environmental-change,
assess-ecosystem-services, produce-technical-report, run-multispecies-screening.

### Updated
- `CATALOG.md` — added new resources index and updated Workflow × Skill matrix
  (run-multispecies-screening row added).
- `environment.yaml` — corrected `name:` field from `eco-skills` to
  `ecological-agent-skills`.

---

## [1.0.0] — 2025 — Initial release

### Added

**12 skills (full content):**
- `ecological-data-foundation` — Darwin Core schema, CoordinateCleaner QA, taxonomy validation
- `geoprocessing-for-ecology` — CRS management, raster stack, point extraction
- `biostatistics-workbench` — GLM/GLMM, DHARMa diagnostics, AIC model selection
- `predictive-modeling-best-practices` — Spatial CV (blockCV), VIF reduction, hyperparameter tuning
- `model-validation-and-uncertainty` — AUC/TSS/Boyce, calibration, sensitivity analysis
- `species-distribution-modeling` — MaxEnt/BRT/RF ensemble, MESS extrapolation, ODMAP checklist
- `occupancy-and-detection` — Single-season occupancy (unmarked), MacKenzie-Bailey GoF
- `community-ecology-ordination` — NMDS/PCoA, PERMANOVA, SIMPER, betapart
- `ecological-impact-assessment` — BACI mixed model, FRAGSTATS metrics, pressure index
- `environmental-time-series` — BFAST, Mann-Kendall, SPI/VCI anomaly indices
- `ecosystem-services-assessment` — InVEST integration, RUSLE C-factors, trade-off analysis
- `reproducible-ecology-pipeline` — params.yaml, decision log, reproducibility checklist

**8 workflows:**
- `run-sdm-study`, `assess-ecological-impact`, `analyze-community-structure`
- `build-fire-risk-map`, `run-occupancy-analysis`, `analyze-environmental-change`
- `assess-ecosystem-services`, `produce-technical-report`

**Per-skill resources:**
- Reference tables, decision guides, glossaries, and species-/biome-specific data

**Per-skill scripts (R + Python):**
- Production-ready and scaffold scripts for all 12 skills

**Templates:**
- `params.yaml` — project parameter manifest
- `invoke-skill.md`, `invoke-workflow.md` — prompt templates
- `pre-analysis-checklist.md`, `post-analysis-checklist.md`, `data-submission-checklist.md`
- `technical-report-template.md`
- `params_loader.R`, `params_loader.py`

**Worked examples:**
- Jaguar SDM (Amazon), Giant anteater SDM (Cerrado)
- BACI road impact (Atlantic Forest birds)
- Puma camera trap occupancy
- Bird community structure (Atlantic Forest)
- Phytoplankton community (Amazon reservoirs)
- Ecosystem services assessment (São Paulo Atlantic Forest)

---

## Roadmap

- [ ] v1.1: Add `landscape-connectivity` skill (IIC, PC, graph-based metrics)
- [ ] v1.1: Add `population-viability-analysis` skill
- [ ] v1.2: Add GEE (Google Earth Engine) script equivalents for raster workflows
- [ ] v1.2: Add `multispecies-occupancy` workflow (community occupancy models)
- [ ] v2.0: Add `deep-learning-for-ecology` skill (CNNs for camera trap, acoustic detection)
