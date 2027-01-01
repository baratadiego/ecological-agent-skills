# Raster Preparation

What to settle before `scripts/stack_and_extract.R` or `scripts/stack_and_extract.py`: source of the layers, units,
grid and coordinate reference system (CRS).

## 1. Climate layers

| Source | Official site | How to get it |
|---|---|---|
| WorldClim 2.1 (Fick & Hijmans 2017) | <https://worldclim.org> | in R, `geodata::worldclim_global(var = "bio", res = 10, path = "data/raw")`; `res` in minutes: 10, 5, 2.5 or 0.5 |
| CHELSA (Karger et al. 2017) | <https://chelsa-climate.org> | from the download page of the site |

- Put one version of one source in the folder. Current and future layers must come from the same source.
- Record the source, version, period and date of download in `params.yaml`.
- The files must be GeoTIFF (`.tif`). A layer takes its name from the band description or, without one, from the file name.

## 2. Units

- Some files store integers with a scale and an offset, CHELSA temperatures for example. Both scripts apply them, so the
  stack is in physical units. A program that ignores them gives raw numbers.
- WorldClim 2.1 temperatures are in °C and precipitation in mm. WorldClim 1.4 temperatures are in °C x 10, with no
  scale in the file.
- The log gives the lowest and highest value of each layer. Compare them with what is possible in the study area: a mean
  annual temperature of 250 is in tenths of a degree, and -9999 or -32768 is a NoData value that the file does not declare.

## 3. One grid for all layers

Without `reference_layer` the scripts stop when CRS, extent or resolution differ. With it, every other layer is
brought to the grid of that layer, once:

| Layer | Rule | Why |
|---|---|---|
| Continuous (climate, elevation, NDVI) | bilinear; finer cells, half the size or less, are averaged | no steps, and no single fine cell stands for a coarse one |
| Classes (land cover, soil), named in `categorical_layers` | class of the cell at the centre | the mean of classes 3 and 33 is not a class |

- `prepare_future_layers.R` uses the same two rules, with the current stack as reference. Name the class layers there too.
- Choose the coarsest important layer as reference. A finer grid adds cells, not information.
- Cells much coarser than land cover lose the rare classes. Better predictors are the proportions of each class in the
  cell, computed first as continuous layers.
- R and Python give the same values (tests/python/test_stack_and_extract.py).
- Cells belong to the study area when their centre is inside it. Points in an edge cell whose centre is outside get NA
  and are counted in the log. To keep coastal or border records, widen the area by one cell.

## 4. CRS for areas and distances

The model itself can stay in longitude/latitude: the SDM scripts compute the area of each cell and lay out blocks in km.
For other measurements:

| To measure | Use |
|---|---|
| Area, world | EPSG:6933 (EASE-Grid 2.0, 86°S to 86°N) or EPSG:8857 (Equal Earth) |
| Area, South America | ESRI:102033 (Albers; an ESRI code, not EPSG) |
| Area, other regions | EPSG:3035 (Europe), EPSG:5070 (conterminous USA), EPSG:3577 (Australia), ESRI:102022 (Africa) |
| Area or distance inside one UTM zone | the UTM zone of the site |
| Distance, larger region | geodesic distance from longitude/latitude: `terra::distance()` in R, `pyproj.Geod` in Python |

- Equal-area does not mean equal-distance: in EPSG:6933 a degree of longitude at 60°N is drawn 73% too long.
- Never measure in EPSG:3857 or EPSG:3395 (Mercator). At 30°S areas come out a third too large and distances 15% too long.
- EPSG:5880 (Brazil Polyconic) covers all of Brazil but is not equal-area: 5% too large at 36°W, 8°S.

UTM zone = floor((longitude + 180) / 6) + 1. SIRGAS 2000 zones used in Brazil:

| Zone | 18S | 19S | 20S | 21S | 22S | 23S | 24S | 25S |
|---|---|---|---|---|---|---|---|---|
| Longitude (W) | 78-72 | 72-66 | 66-60 | 60-54 | 54-48 | 48-42 | 42-36 | 36-30 |
| EPSG | 31978 | 31979 | 31980 | 31981 | 31982 | 31983 | 31984 | 31985 |

Check any other code before use: `pyproj.CRS("EPSG:31982").area_of_use`.

## References

- Fick & Hijmans 2017. Int. J. Climatol. DOI: [10.1002/joc.5086](https://doi.org/10.1002/joc.5086)
- Karger et al. 2017. Sci. Data 4:170122. DOI: [10.1038/sdata.2017.122](https://doi.org/10.1038/sdata.2017.122)
