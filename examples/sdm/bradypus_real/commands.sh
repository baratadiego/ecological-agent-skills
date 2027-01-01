#!/usr/bin/env bash
# Run from this folder: bash commands.sh
set -euo pipefail

# Records, climate layers and calibration area from the package dismo.
Rscript get_data.R

# Remove duplicates and keep records at least 50 km apart (about one per raster cell).
python3 ../../../skills/ecological-data-foundation/scripts/clean_occurrences.py data/raw/occurrences.csv data/processed --thin-km 50

# Clip the layers to the calibration area and read them at the records.
Rscript ../../../skills/species-distribution-modeling/scripts/stack_and_extract.R data/raw/rasters data/processed/data_clean.csv data/raw/area.shp data/processed

# Drop collinear predictors.
python3 ../../../skills/predictive-modeling-best-practices/scripts/collinearity_check.py data/processed/env_matrix.csv outputs/predictors

# Fit, validate with spatial blocks, and map.
Rscript ../../../skills/species-distribution-modeling/scripts/run_ensemble_sdm.R params.yaml outputs/sdm

# Pack the analysis so that it can be run again.
Rscript ../../../skills/ecological-data-foundation/scripts/export_session.R commands.sh outputs report "Bradypus variegatus: distribution model"
