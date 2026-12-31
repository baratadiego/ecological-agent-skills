# Usage: Rscript get_data.R
# Writes data/raw/ from the files that the R package dismo carries. No download.
library(terra)
ex <- system.file("ex", package = "dismo")
if (ex == "") stop("Install dismo first: install.packages('dismo')")
dir.create("data/raw/rasters", recursive = TRUE, showWarnings = FALSE)
occ <- read.csv(file.path(ex, "bradypus.csv"))
write.csv(data.frame(species = occ$species, decimalLongitude = occ$lon, decimalLatitude = occ$lat),
          "data/raw/occurrences.csv", row.names = FALSE)
grids <- list.files(ex, "^bio[0-9]+\\.grd$", full.names = TRUE)
for (g in grids) {
  r <- rast(g); names(r) <- sub("\\.grd$", "", basename(g)); crs(r) <- "EPSG:4326"
  writeRaster(r, file.path("data/raw/rasters", paste0(names(r), ".tif")), overwrite = TRUE)
}
# Calibration area: records plus 300 km. It is a simple rule for an example; see calibration-area-guide.md.
sf::sf_use_s2(TRUE)
pts <- sf::st_as_sf(occ, coords = c("lon", "lat"), crs = 4326)
area <- sf::st_buffer(sf::st_convex_hull(sf::st_union(pts)), 300000)
sf::write_sf(sf::st_sf(id = 1, geometry = area), "data/raw/area.shp", quiet = TRUE)
cat(nrow(occ), "records and", length(grids), "climate layers written to data/raw\n")
