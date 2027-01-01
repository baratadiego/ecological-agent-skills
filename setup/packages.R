# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later
#
# packages.R -- CRAN packages that the R scripts of each skill load.
# Read by check_packages.R and install_packages.R; not run directly.
# tests/python/test_package_lists.py compares this list with the scripts.

SKILL_PACKAGES <- list(

  # ── Phase 1: Foundation ──────────────────────────────────────────────────
  `ecological-data-foundation` = list(
    phase = 1, display = "Ecological Data Foundation",
    packages = c("dplyr", "readr", "janitor", "CoordinateCleaner",
                 "rgbif", "rinat", "auk", "robis", "rredlist",
                 "jsonlite", "knitr", "rmarkdown")
  ),
  `biostatistics-workbench` = list(
    phase = 1, display = "Biostatistics Workbench",
    packages = c("MASS", "glmmTMB")
  ),
  `predictive-modeling-best-practices` = list(
    phase = 1, display = "Predictive Modeling Best Practices",
    packages = character(0)
  ),

  # ── Phase 2: Modeling ────────────────────────────────────────────────────
  `species-distribution-modeling` = list(
    phase = 2, display = "Species Distribution Modeling",
    packages = c("terra", "sf", "ggplot2", "yaml", "jsonlite", "maxnet",
                 "gbm", "randomForest", "ENMeval", "blockCV")
  ),
  `model-validation-and-uncertainty` = list(
    phase = 2, display = "Model Validation & Uncertainty",
    packages = c("terra", "dplyr", "ggplot2")
  ),
  `ecological-impact-assessment` = list(
    phase = 2, display = "Ecological Impact Assessment",
    packages = c("dplyr", "ggplot2", "glmmTMB", "pwr", "patchwork", "scales",
                 "sf", "units")
  ),

  # ── Phase 3: Specialist ──────────────────────────────────────────────────
  `occupancy-and-detection` = list(
    phase = 3, display = "Occupancy & Detection",
    packages = c("unmarked", "jsonlite")
  ),
  `community-ecology-ordination` = list(
    phase = 3, display = "Community Ecology Ordination",
    packages = c("ggplot2", "vegan")
  ),

  `population-viability-analysis` = list(
    phase = 3, display = "Population Viability Analysis",
    packages = c("ggplot2")
  )
)
