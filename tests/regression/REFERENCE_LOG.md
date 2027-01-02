# Reference Output Log

Tracks when reference outputs were created or updated.

| Date | Script | Action | Reason |
|------|--------|--------|--------|
| 2026-03-06 | (initial) | Created | Initial regression infrastructure setup |
| 2026-04-20 | ecological-data-foundation/clean_occurrences.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | environmental-time-series/trend_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | model-validation-and-uncertainty/validate_model.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | ecological-data-foundation/clean_occurrences.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | environmental-time-series/trend_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | environmental-time-series/recovery_trajectory.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | model-validation-and-uncertainty/validate_model.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | occupancy-and-detection/occupancy_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | population-viability-analysis/pva_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | ecosystem-services-assessment/compute_es.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | predictive-modeling-best-practices/spatial_cv.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | ecological-impact-assessment/fragmentation_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | ecological-data-foundation/clean_occurrences.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | biostatistics-workbench/glm_pipeline.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | environmental-time-series/trend_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | environmental-time-series/recovery_trajectory.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | model-validation-and-uncertainty/validate_model.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | occupancy-and-detection/occupancy_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | population-viability-analysis/pva_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | ecosystem-services-assessment/compute_es.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | predictive-modeling-best-practices/spatial_cv.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | landscape-connectivity/connectivity_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-04-20 | ecological-impact-assessment/fragmentation_analysis.py | Updated | Reference regenerated via update_references.sh |
| 2026-12-31 | biostatistics-workbench/glm_pipeline.py | Updated | Now fitted with --predictors bio1,bio12,NDVI and a Binomial family; the old reference held only the null model |
| 2026-12-31 | landscape-connectivity/connectivity_analysis.py | Updated | dIIC/dPC now use a fixed landscape area (old values could be negative) |
| 2026-12-31 | ecological-data-foundation/clean_occurrences.py | Updated | qa_report.md is now written in UTF-8; same text (the old file was in Windows encoding) |
| 2027-01-01 | ecological-impact-assessment/fragmentation_analysis.py | Updated | Two new rows, total edge and edge density; the other values are unchanged |
| 2027-01-01 | model-validation-and-uncertainty/validate_model.py | Updated | New rows: Boyce index, calibration slope and intercept. The maximum TSS is now searched over the predicted values |
| 2027-01-01 | biostatistics-workbench/glm_pipeline.py | Updated | AICc, n and logLik columns; weights now from AICc; new effect_sizes.csv, vif.csv and diagnostics.csv. AIC and deviance are unchanged |
| 2027-01-01 | community-ecology-ordination/community_analysis.py | Added | First reference: the script no longer needs scikit-bio |
| 2027-01-01 | population-viability-analysis/pva_analysis.py | Updated | Fixed seed; start size read from column N (240, was 1000); Criterion E horizons from the generation time; new rows and columns. Lambda is unchanged |
| 2027-01-01 | predictive-modeling-best-practices/spatial_cv.py | Updated | Block width follows the latitude, and every fold holds presences and absences; new column cv_block |
| 2027-01-01 | environmental-time-series, ecosystem-services-assessment, landscape-connectivity | Removed | The skills were removed; their references went with them |
| 2027-01-01 | biostatistics-workbench/trend_analysis.py | Added | First reference of the new script, on ndvi_monthly_series.csv (monthly, corrected for autocorrelation) |
| 2027-01-01 | species-distribution-modeling/stack_and_extract.py | Added | First reference, on tests/data/rasters with raster_points.csv and raster_study_area.geojson |
| 2027-01-01 | ecological-data-foundation/clean_occurrences.py | Updated | qa_report.md counts the raw records before duplicates are removed (85, was 84), the duplicates (1) and the unreadable dates (0). The data files are unchanged |
| 2027-01-02 | biostatistics-workbench/trend_analysis.py | Updated | The correction no longer weakens near an AR(1) of 1: inflation 22.2 (was 20.9), corrected p 0.0038 (was 0.0028), CI 0.0028 to 0.0128 (was 0.0030 to 0.0126), and a note for AR(1) of 0.9 or more. Slope, tau and anomalies.csv are unchanged |
