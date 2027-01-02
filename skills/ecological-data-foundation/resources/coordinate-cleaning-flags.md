# Coordinate Cleaning Flag Reference

Based on the `CoordinateCleaner` R package flag system.

## Flag Codes and Descriptions

| Flag | Description | Default threshold | Action |
|------|-------------|------------------|--------|
| `.val` | Missing coordinates, or outside the valid range | lat [-90,90], lon [-180,180] | Remove |
| `.zer` | Longitude or latitude equal to 0, or near (0, 0) | 0.5° around (0, 0) | Remove |
| `.gbf` | Coordinates at GBIF headquarters | 1 km | Remove |
| `.cap` | Coordinates at capital city | 10 km | Flag and investigate |
| `.cen` | Coordinates at country or province centroid | 1 km | Flag and investigate |
| `.inst` | Coordinates at known herbarium/museum | 100 m | Flag and investigate |
| `.sea` | Coordinates in the ocean (for terrestrial taxa) | — | Flag and investigate |
| `.equ` | Identical lat and lon values | — | Flag and investigate |
| `.otl` | Spatial outlier (far from the other records of the species) | `quantile` method, multiplier 5 | Flag and investigate |
| `.dpl` | Identical coordinates to another record (only with the test `duplicates`) | — | Flag; keep one |

Flags are `FALSE` for a suspect record. Defaults are those of `clean_coordinates()` in version 3.0.1.

## Recommended Workflow (R)

`clean_occurrences.R` sets apart every flagged record in `flagged_records.csv`: check that file before you discard them. By hand:

```r
library(CoordinateCleaner)

# Land polygon with a buffer, so that coastal records are not flagged
data("buffland", package = "CoordinateCleaner")
land <- terra::unwrap(buffland)

occ_df <- cc_val(occ_df)   # removes invalid coordinates: clean_coordinates() stops if there are any

flags <- clean_coordinates(
  x = occ_df,
  lon = "decimalLongitude",
  lat = "decimalLatitude",
  species = "species",
  tests = c("capitals", "centroids", "equal", "gbif",
            "institutions", "seas", "zeros"),
  seas_ref = land
)

# Remove the plain errors; look at the other flags one by one
summary(flags)
error     <- !flags$.zer | !flags$.gbf
to_review <- occ_df[!error & !flags$.summary, ]
occ_clean <- occ_df[!error, ]   # includes to_review until you decide
```

## Known Country Centroid Coordinates (South America)

| Country | Approx centroid lat | Approx centroid lon |
|---------|--------------------|--------------------|
| Brazil | -10.333 | -53.200 |
| Colombia | 4.099 | -72.888 |
| Peru | -9.190 | -75.016 |
| Bolivia | -16.290 | -63.589 |
| Argentina | -34.000 | -64.000 |
| Paraguay | -23.442 | -58.444 |

## Ocean Check for Terrestrial Taxa

Use `cc_sea()` with the same buffered land polygon to avoid incorrectly flagging coastal records:

```r
occ_sea_checked <- cc_sea(
  x = occ_df,
  lon = "decimalLongitude",
  lat = "decimalLatitude",
  ref = land
)
```
