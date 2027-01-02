# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript stack_and_extract.R <raster_dir> <points_csv> <study_area_shp> <output_dir> [reference_layer] [categorical_layers]
# Requires: terra; sf only to align layers
#
# Clips the predictor rasters to the study area, stacks them and reads them at the points.
# reference_layer: layer whose grid the others are brought to; without it, different grids stop the script.
# categorical_layers: layers with classes, separated by commas; aligned by nearest cell, not bilinear.
# Same rules and same values as stack_and_extract.py.

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "species-distribution-modeling"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)

suppressPackageStartupMessages(library(terra))
# No datum grids from the internet: the coordinates would depend on the connection
if ("projNetwork" %in% getNamespaceExports("terra")) suppressMessages(projNetwork(FALSE)) else
  invisible(terra:::.PROJ_network(FALSE, ""))   # older terra

fail <- function(...) {
  log_error(...)
  stop(sprintf(...), call. = FALSE)
}
listed <- function(x) paste(x, collapse = ", ")

# The table as text, so that no column changes. The header is read as a row: with one field less than the
# others, read.csv would take the first column as row names and shift the coordinates.
read_points <- function(path) {
  bytes <- readBin(path, "raw", file.size(path))
  if (identical(head(bytes, 3), as.raw(c(0xef, 0xbb, 0xbf)))) bytes <- bytes[-(1:3)]
  if (!validUTF8(rawToChar(bytes[bytes != 0]))) fail("%s is not UTF-8. Save it again as CSV UTF-8.", path)
  clean <- tempfile(fileext = ".csv")
  writeBin(bytes, clean)
  pts <- tryCatch(read.csv(clean, header = FALSE, colClasses = "character", na.strings = character(), fill = FALSE),
                  error = function(e) fail("%s is not a table with the same number of fields in every line: %s",
                                           path, conditionMessage(e)))
  names(pts) <- unlist(pts[1, ])
  pts <- pts[-1, , drop = FALSE]
  rownames(pts) <- NULL
  if (!all(c("decimalLongitude", "decimalLatitude") %in% names(pts))) {
    fail("%s needs the columns decimalLongitude and decimalLatitude, separated by commas. Columns present: %s",
         path, listed(names(pts)))
  }
  if (sum(names(pts) == "decimalLongitude") > 1 || sum(names(pts) == "decimalLatitude") > 1) {
    fail("%s has more than one column decimalLongitude or decimalLatitude", path)
  }
  pts
}

# Coordinates as numbers (NA = missing)
degrees <- function(pts, col, limit) {
  text  <- trimws(pts[[col]])
  value <- suppressWarnings(as.numeric(text))
  bad   <- (is.na(value) & !text %in% c("", "NA", "NaN")) | (!is.na(value) & abs(value) > limit)
  if (any(bad)) {
    fail("%s: %d value(s) are not decimal degrees, for example '%s'. Points must be WGS84 longitude/latitude.",
         col, sum(bad), text[bad][1])
  }
  value
}

# One layer per band. Name: band description or file name; the file name if descriptions repeat.
list_layers <- function(raster_dir) {
  files <- sort(list.files(raster_dir, pattern = "\\.tiff?$", ignore.case = TRUE, full.names = TRUE), method = "radix")
  if (length(files) == 0) fail("No .tif file in %s", raster_dir)
  layers <- unlist(lapply(files, function(f) {
    r    <- rast(f)
    info <- describe(f)
    levels(r) <- NULL                                  # codes, not class labels
    if (crs(r) == "") fail("Raster without CRS: %s. Set it (gdal_edit.py -a_srs) from the documentation of the layer.", basename(f))
    north_up <- any(grepl("^Pixel Size = \\([0-9][^,]*,-", info))
    if (!north_up) fail("Raster that is rotated or not north-up: %s. Warp it first (gdalwarp).", basename(f))
    if (any(grepl("Mask Flags:.*PER_DATASET", info))) {
      fail("Raster with a mask band: %s. Turn the mask into NoData first (gdalwarp -dstnodata).", basename(f))
    }
    stem <- tools::file_path_sans_ext(basename(f))
    if (nlyr(r) > 1) stem <- paste0(stem, "_", seq_len(nlyr(r)))
    band_of <- cumsum(grepl("^Band [0-9]+ ", info))
    lapply(seq_len(nlyr(r)), function(i) {
      text <- sub("^  Description = ", "", grep("^  Description = ", info[band_of == i], value = TRUE))
      list(path = f, band = i, rast = r[[i]], name = c(text, stem[i])[1], stem = stem[i])
    })
  }), recursive = FALSE)
  names  <- vapply(layers, `[[`, "", "name")
  repeated <- names %in% names[duplicated(names)]
  names[repeated] <- vapply(layers[repeated], `[[`, "", "stem")
  if (anyDuplicated(names)) fail("Repeated layer names: %s", listed(unique(names[duplicated(names)])))
  setNames(layers, names)
}

# Same CRS and size, and edges within 1% of a cell
same_grid <- function(a, b) {
  same.crs(a, b) && all(dim(a)[1:2] == dim(b)[1:2]) &&
    all(abs(as.vector(ext(a)) - as.vector(ext(b))) < 0.01 * rep(res(b), each = 2))
}

# Cell number of each point; NA outside. A point on an edge goes to the cell to the right/below.
cell_of <- function(r, xy) {
  pos <- function(f, n) {
    f <- ifelse(is.finite(f), round(f, 6), -1)
    ifelse(f == n, n - 1, ifelse(f < 0 | f > n, NA, floor(f)))
  }
  pos((ymax(r) - xy[, 2]) / yres(r), nrow(r)) * ncol(r) + pos((xy[, 1] - xmin(r)) / xres(r), ncol(r)) + 1
}

# The cells of the reference grid that touch the box of the study area
clip_grid <- function(ref, area) {
  e <- as.vector(ext(area))
  if (!all(is.finite(e))) fail("The study area could not be brought to the CRS of the rasters.")
  col <- round((e[1:2] - xmin(ref)) / xres(ref), 6)
  row <- round((ymax(ref) - e[4:3]) / yres(ref), 6)
  col <- c(max(0, floor(col[1])), min(ncol(ref), ceiling(col[2])))
  row <- c(max(0, floor(row[1])), min(nrow(ref), ceiling(row[2])))
  if (col[2] <= col[1] || row[2] <= row[1]) fail("The study area does not overlap the rasters.")
  rast(nrows = row[2] - row[1], ncols = col[2] - col[1], crs = crs(ref),
       extent = ext(xmin(ref) + col * xres(ref), ymax(ref) - rev(row) * yres(ref)))
}

# Cells whose centre is inside the area. In cell units, rounded, so that a border that runs exactly
# through the centres gives the same answer in R and Python.
centre_inside <- function(grid, area) {
  g <- geom(area)
  g[, "x"] <- round((g[, "x"] - xmin(grid)) / xres(grid), 6)
  g[, "y"] <- round((g[, "y"] - ymax(grid)) / yres(grid), 6)
  unit <- rast(nrows = nrow(grid), ncols = ncol(grid), extent = ext(0, ncol(grid), -nrow(grid), 0), crs = "local", vals = 1)
  !is.na(values(mask(unit, vect(g, type = "polygons", crs = "local"), touches = FALSE))[, 1])
}

# Cell size of the layer / cell size of the grid, per axis, at the centre of the grid. Given to GDAL because
# versions estimate it differently. Below 0.5, bilinear averages the finer cells; from 0.5, it joins the 4 nearest (1).
# Rounded for the comparison: exactly 0.5 is common (2.5 and 5 arc-minutes) and must not depend on the last digit.
warp_scale <- function(r, grid) {
  mid  <- c((xmin(grid) + xmax(grid)) / 2, (ymin(grid) + ymax(grid)) / 2)
  half <- res(grid) / 2
  p <- rbind(mid - c(half[1], 0), mid + c(half[1], 0), mid - c(0, half[2]), mid + c(0, half[2]))
  p <- project(p, from = crs(grid), to = crs(r))
  s <- res(r) / c(diff(range(p[, 1])), diff(range(p[, 2])))
  ifelse(round(s, 6) >= 0.5, 1, s)
}

# The layer on the clipped grid, in physical units (scale and offset applied)
on_grid <- function(layer, grid, aligned, categorical) {
  r <- layer$rast
  if (aligned) {
    out <- crop(r, grid, snap = "near")
    ext(out) <- ext(grid)
    return(out)
  }
  if (categorical) {
    xy <- xyFromCell(grid, seq_len(ncell(grid)))
    if (!same.crs(r, grid)) xy <- project(xy, from = crs(grid), to = crs(r))
    cell <- cell_of(r, xy)
    v <- rep(NA_real_, length(cell))
    if (any(!is.na(cell))) v[!is.na(cell)] <- r[cell[!is.na(cell)]][, 1]
    return(setValues(grid, v))
  }
  if (!requireNamespace("sf", quietly = TRUE)) fail("Package sf is needed to align layers.")
  info <- scoff(r)
  s    <- warp_scale(r, grid)
  tmp  <- tempfile(fileext = ".tif")
  e    <- as.vector(ext(grid))
  num  <- function(x) format(x, digits = 17, trim = TRUE, scientific = FALSE)
  no_flag <- grepl("^FLT", datatype(r)) && !any(grepl("NoData Value=", describe(layer$path)))
  sf::gdal_utils("warp", layer$path, tmp, quiet = TRUE, options = c(
    "-t_srs", crs(grid), "-te", num(e[c(1, 3, 2, 4)]), "-ts", ncol(grid), nrow(grid), "-r", "bilinear", "-et", "0",
    "-ot", "Float64", "-dstnodata", "nan", if (no_flag) c("-srcnodata", "nan"), "-wo", paste0("XSCALE=", num(s[1])),
    "-wo", paste0("YSCALE=", num(s[2])), "-wo", "UNIFIED_SRC_NODATA=NO"))
  out <- rast(tmp)[[layer$band]]
  scoff(out) <- cbind(1, 0)                            # GDAL may or may not copy them; applied here
  setValues(grid, values(out)[, 1] * info[1, 1] + info[1, 2])
}

# ── 1. Inputs ─────────────────────────────────────────────────────────────────
args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 4) fail("Four arguments are required: raster_dir, points_csv, study_area_shp, output_dir.")
for (f in args[1:3]) if (!file.exists(f)) fail("Input not found: %s", f)
output_dir  <- args[4]
reference   <- if (length(args) >= 5) args[5] else NULL
categorical <- if (length(args) >= 6) trimws(strsplit(args[6], ",")[[1]]) else character()
categorical <- categorical[categorical != ""]

log_step(1, "Read points, layers and study area")
pts <- read_points(args[2])
lon <- degrees(pts, "decimalLongitude", 180)
lat <- degrees(pts, "decimalLatitude", 90)
layers <- list_layers(args[1])
log_info("Points: %d | layers: %s", nrow(pts), listed(names(layers)))
unknown <- setdiff(c(reference, categorical), names(layers))
if (length(unknown)) fail("Not a layer: %s. Layers: %s", listed(unknown), listed(names(layers)))
clash <- intersect(names(layers), names(pts))
if (length(clash)) fail("The points table already has column(s) with the name of a layer: %s. Rename or drop them.", listed(clash))
area <- vect(args[3])
if (crs(area) == "") fail("Study area without CRS: %s. A shapefile needs its .prj file.", args[3])
if (nrow(area) == 0 || !is.polygons(area)) fail("The study area must hold polygons only: %s", args[3])

# ── 2. Common grid ────────────────────────────────────────────────────────────
log_step(2, paste0("Clip to the study area", if (!is.null(reference)) paste(" on the grid of", reference)))
ref_name <- if (is.null(reference)) names(layers)[1] else reference
ref      <- layers[[ref_name]]$rast
aligned  <- vapply(layers, function(v) same_grid(v$rast, ref), TRUE)
if (!all(aligned) && is.null(reference)) {
  fail("Layers with another CRS, extent or resolution than %s: %s. Give reference_layer to align them, and categorical_layers for classes.",
       ref_name, listed(names(layers)[!aligned]))
}
for (n in names(layers)[!aligned]) {
  is_class <- n %in% categorical
  log_decision("resampling", paste0(n, ": ", if (is_class) "nearest cell" else "bilinear"),
               if (is_class) "declared categorical" else "continuous; declare it in categorical_layers if it holds classes")
}
area   <- project(area, crs(ref))
grid   <- clip_grid(ref, area)
inside <- centre_inside(grid, area)
mask_r <- setValues(grid, ifelse(inside, 1, NA))
if (!any(inside)) fail("No cell has its centre inside the study area.")

has_xy <- !is.na(lon) & !is.na(lat)
xy     <- matrix(NA_real_, nrow(pts), 2)
if (any(has_xy)) xy[has_xy, ] <- project(cbind(lon, lat)[has_xy, , drop = FALSE], from = "EPSG:4326", to = crs(ref))
cell    <- cell_of(grid, xy)
used    <- !is.na(cell) & inside[cell]
in_area <- rep(FALSE, nrow(pts))
ok_xy   <- is.finite(xy[, 1]) & is.finite(xy[, 2])
if (any(ok_xy)) in_area[ok_xy] <- is.related(vect(xy[ok_xy, , drop = FALSE], crs = crs(ref)), area, "intersects")
if (!any(used)) fail("No point falls on a cell of the study area. Check the area and that longitude and latitude are not swapped.")

# ── 3. Stack and values at the points ─────────────────────────────────────────
log_step(3, "Write the stack and read it at the points")
env <- as.data.frame(matrix(NA_real_, nrow(pts), length(layers), dimnames = list(NULL, names(layers))))
stack <- list()
for (n in names(layers)) {
  r <- mask(on_grid(layers[[n]], grid, aligned[[n]], n %in% categorical), mask_r)
  r <- ifel(is.finite(r), r, NA)                       # a raster of logarithms can hold -Inf
  n_ok <- global(r, "notNA")[1, 1]
  if (n_ok == 0) fail("Layer %s has no value inside the study area.", n)
  span <- minmax(r, compute = TRUE)
  log_info("%s: %d cells with data of %d, from %.6g to %.6g", n, as.integer(n_ok), sum(inside), span[1], span[2])
  env[used, n] <- r[cell[used]][, 1]
  stack[[n]] <- r
}
stack <- rast(stack)
names(stack) <- names(layers)
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
writeRaster(stack, file.path(output_dir, "predictors_stack.tif"), overwrite = TRUE, datatype = "FLT4S", NAflag = -9999)
write.csv(env, file.path(output_dir, "env_matrix.csv"), row.names = FALSE)       # input of collinearity_check
write.csv(cbind(pts, env), file.path(output_dir, "points_with_env.csv"), row.names = FALSE)

full <- stats::complete.cases(env)
log_info("Points with a value in every layer: %d of %d", sum(full), nrow(pts))
lost <- c("without coordinates" = sum(!has_xy),
          "outside the study area" = sum(has_xy & !used & !in_area),
          "inside the study area, but in an edge cell whose centre is outside it" = sum(has_xy & !used & in_area),
          "on NoData of at least one layer" = sum(used & !full))
for (why in names(lost)[lost > 0]) log_warn("%d point(s) kept with NA: %s", lost[[why]], why)
log_info("Written in %s: predictors_stack.tif, points_with_env.csv, env_matrix.csv", output_dir)
