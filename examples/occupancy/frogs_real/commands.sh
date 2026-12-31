#!/usr/bin/env bash
# Run from this folder: bash commands.sh
set -euo pipefail

# Detection histories and survey covariates from the package unmarked.
Rscript get_data.R

# Compare the five candidate models and test the fit.
Rscript ../../../skills/occupancy-and-detection/scripts/occupancy_analysis.R data/detection_history.csv data/site_covariates.csv outputs/occupancy candidate_models.csv --obs-covs=data/survey_covariates.csv --nsim=500 --seed=42

# Pack the analysis so that it can be run again.
Rscript ../../../skills/reproducible-ecology-pipeline/scripts/export_session.R commands.sh outputs report "Spring peeper: occupancy and detection"
