# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript prepare_future_layers.R <current_stack_tif> <future_layers_dir> <study_area_shp> <output_dir> [ssp_label] [year_label] [categorical_layers]

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "species-distribution-modeling"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
dir.create("logs", recursive=TRUE, showWarnings=FALSE)

#
# Arguments:
#   current_stack.tif   : Reference calibration raster stack (sets CRS, resolution, extent)
#   future_layers_dir   : Directory with the future .tif files (one per variable); their grids may differ
#   study_area.shp      : Shapefile / GeoPackage defining the projection area (G area)
#   output_dir          : Directory to write the prepared future stack (created if absent)
#   ssp_label           : Optional SSP label for output filename (default: "ssp245")
#   year_label          : Optional time horizon label for output filename (default: "2050")
#   categorical_layers  : Optional layers with classes (land cover, soil), by their name in the current stack,
#                         separated by commas. They take the class of the cell at the centre; the others, bilinear
#                         (finer cells, half the size or less, are averaged). Same rule as stack_and_extract.R.
#
# Output:
#   future_stack_{ssp_label}_{year_label}.tif  — prepared stack ready for model projection

suppressPackageStartupMessages(library(terra))
suppressPackageStartupMessages(library(sf))
# No datum grids from the internet: the coordinates would depend on the connection
if ("projNetwork" %in% getNamespaceExports("terra")) suppressMessages(projNetwork(FALSE)) else
  invisible(terra:::.PROJ_network(FALSE, ""))   # older terra

fail <- function(...) {
  log_error(...)
  stop(sprintf(...), call. = FALSE)
}
listed <- function(x) paste(x, collapse = ", ")

# ── Alignment: same functions as stack_and_extract.R. Change both together. ──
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

# The layer on the grid of the calibration stack, in physical units (scale and offset applied)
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

# ── 1. Parse arguments ──────────────────────────────────────────────────────
log_step(1, "Parse command-line arguments")
args <- commandArgs(trailingOnly = TRUE)

if (length(args) < 4) {
  log_warn("Fewer than 4 arguments. Using default paths for testing.")
  current_tif      <- "data/predictors/env_train.tif"
  future_dir       <- "data/raw/ssp245_2050/"
  study_area_path  <- "data/study_area/g_area.shp"
  output_dir       <- "output/future_layers"
  ssp_label        <- "ssp245"
  year_label       <- "2050"
  categorical      <- character()
} else {
  current_tif      <- args[1]
  future_dir       <- args[2]
  study_area_path  <- args[3]
  output_dir       <- args[4]
  ssp_label        <- if (length(args) >= 5) args[5] else "ssp245"
  year_label       <- if (length(args) >= 6) args[6] else "2050"
  categorical      <- if (length(args) >= 7) trimws(strsplit(args[7], ",")[[1]]) else character()
  categorical      <- categorical[categorical != ""]
}

log_info("Script: prepare_future_layers.R | Skill: %s", SKILL_NAME)
log_info("Calibration stack  : %s", current_tif)
log_info("Future directory    : %s", future_dir)
log_info("Study area         : %s", study_area_path)
log_info("Output dir          : %s", output_dir)
log_info("SSP label           : %s", ssp_label)
log_info("Year label          : %s", year_label)

log_decision("ssp_label",  ssp_label,  "SSP scenario label for output file naming")
log_decision("year_label", year_label, "temporal horizon label for output file naming")

# ── Input precondition checks ─────────────────────────────────────────────────
if (!file.exists(current_tif)) {
  log_error(
    "Input not found: %s\nProbable cause: file not yet generated pelo passo anterior.\nCheck a saida de: species-distribution-modeling (prepare_predictors ou similar)\nPrevious skill: species-distribution-modeling",
    current_tif
  )
  stop("Calibration stack not found: ", current_tif)
}

if (!file.exists(study_area_path)) {
  log_error(
    "Input not found: %s\nProbable cause: shapefile de study area missing.\nCheck a saida de: ecological-data-foundation ou etapa de definicao da G area.\nPrevious skill: species-distribution-modeling",
    study_area_path
  )
  stop("Study area file not found: ", study_area_path)
}

if (!dir.exists(future_dir)) {
  log_error(
    "Future layers directory not found: %s\nProbable cause: CHELSA/WorldClim future layers not yet downloaded.\nDownload the future GeoTIFFs and place them in: %s\nPrevious skill: species-distribution-modeling",
    future_dir, future_dir
  )
  stop("Future layers directory not found: ", future_dir)
}

# ── 2. Create output directory ───────────────────────────────────────────────
log_step(2, "Create output directory")
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
log_info("Output directory ready: %s", output_dir)

# ── 3. Load reference calibration stack ─────────────────────────────────────
log_step(3, "Load reference calibration stack")
ref_stack <- tryCatch({
  rast(current_tif)
}, error = function(e) {
  log_error(
    "Failed to load calibration stack '%s': %s\nProbable cause: corrupted GeoTIFF file or format not supported by terra.\nPrevious skill: species-distribution-modeling",
    current_tif, conditionMessage(e)
  )
  stop(e)
})

log_info("CRS    : %s", crs(ref_stack, describe = TRUE)$name)
log_info("Extent : %s", paste(round(as.vector(ext(ref_stack)), 3), collapse = ", "))
log_info("Res    : %s", paste(res(ref_stack), collapse = " x "))
log_info("Layers : %s", paste(names(ref_stack), collapse = ", "))
unknown <- setdiff(categorical, names(ref_stack))
if (length(unknown)) fail("Not a layer of the calibration stack: %s. Layers: %s", listed(unknown), listed(names(ref_stack)))

# ── 4. Load study area (G area) ──────────────────────────────────────────────
log_step(4, "Load study area (G area)")
study_area <- tryCatch({
  vect(study_area_path)
}, error = function(e) {
  log_error(
    "Failed to load study area '%s': %s\nProbable cause: corrupted shapefile, invalid projection or unsupported format.\nCheck: ogrinfo '%s'\nPrevious skill: species-distribution-modeling",
    study_area_path, conditionMessage(e), study_area_path
  )
  stop(e)
})

if (crs(study_area) == "") fail("Study area without CRS: %s. A shapefile needs its .prj file.", study_area_path)

# Reproject study area to match calibration CRS if needed
if (!identical(crs(study_area), crs(ref_stack))) {
  log_info("Reprojecting study area to calibration CRS...")
  study_area <- tryCatch(
    project(study_area, crs(ref_stack)),
    error = function(e) {
      log_error(
        "Failed to reprojetar study area: %s\nProbable cause: CRS invalido ou incompativel.\nPrevious skill: species-distribution-modeling",
        conditionMessage(e)
      )
      stop(e)
    }
  )
  log_info("Reprojection completed.")
} else {
  log_info("Study area CRS already matches calibration. No reprojection needed.")
}

# ── 5. Load future climate layers ────────────────────────────────────────────
log_step(5, "Load future climate layers")
future_raw <- list_layers(future_dir)
log_info("Raw future layer names: %s", listed(names(future_raw)))

# ── 6. Rename future layers to match calibration ─────────────────────────────
log_step(6, "Rename future layers to match calibration")
# Same names: reorder. Otherwise find each calibration name inside the future names as a whole
# word (bio1 is not found in bio12; bio_1, bio01 and bio1 are the same), then by bioclimatic number
# (wc2.1_10m_bio_12 and bio12). Position is the last resort, and never used for bioclimatic layers:
# sorted as text, bio_10 comes before bio_2.
as_words <- function(x) paste0("_", gsub("[^a-z0-9]+", "_", gsub("bio[_-]?0*([0-9]+)", "_bio\\1_", tolower(x))), "_")
find_layer <- function(name, among) {
  i <- which(grepl(gsub("_+", "_", as_words(name)), gsub("_+", "_", as_words(among)), fixed = TRUE))
  if (length(i) != 1 && !is.na(bio_number(name))) i <- which(bio_number(among) == bio_number(name))
  if (length(i) == 1) i else NA_integer_
}
# 12 for bio12, bio_12 or wc2.1_10m_bio_12, and for band 12 of a WorldClim file of future climate
# (wc2.1_10m_bioc_..., bio1 to bio19 in order); NA for other layers
bio_number <- function(x) {
  x  <- tolower(x)
  at <- regexpr("(^|[^a-z])bio(clim)?[_-]?0*[0-9]+", x)
  n  <- rep(NA_character_, length(x))
  n[at > 0] <- regmatches(x, at)
  band <- is.na(n) & grepl("^wc2.*_bioc_.*_[0-9]+$", x)
  n[band] <- x[band]
  n <- as.integer(sub(".*[^0-9]0*([0-9]+)$", "\\1", n))
  ifelse(n %in% 1:19, n, NA_integer_)
}

ref_names    <- names(ref_stack)
future_names <- names(future_raw)
matched      <- vapply(ref_names, find_layer, 1L, among = future_names)

if (setequal(ref_names, future_names)) {
  # Names match already — reorder to calibration order
  future_raw <- future_raw[ref_names]
  log_info("Layer names match. Reordered to match calibration.")
  log_decision("rename_strategy", "reorder", "identical names, reordered only")

} else if (!anyNA(matched) && !anyDuplicated(matched)) {
  future_raw <- future_raw[matched]
  log_decision("rename_strategy", "by_name", paste(future_names[matched], "->", ref_names, collapse = "; "))
  names(future_raw) <- ref_names

} else if (length(future_names) == length(ref_names) && all(is.na(bio_number(c(ref_names, future_names))))) {
  # Same count but different names — rename by position
  log_warn(
    "Layer names do not match the calibration stack. Renaming by position (%d layers): check the pairs below.",
    length(ref_names)
  )
  log_info("Old names  : %s", paste(future_names, collapse = ", "))
  log_info("New names  : %s", paste(ref_names,    collapse = ", "))
  log_decision("rename_strategy", "by_position", "same number of layers but different names")
  names(future_raw) <- ref_names

} else {
  missing_layers <- ref_names[is.na(matched)]
  log_error(
    "Cannot match future layers to calibration layers.\nCalibration expects: %s\nFuture layers: %s\nNo match for: %s\nAction: rename the future .tif files to exactly match the calibration layer names.\nPrevious skill: species-distribution-modeling",
    paste(ref_names,    collapse = ", "),
    paste(future_names, collapse = ", "),
    paste(missing_layers, collapse = ", ")
  )
  stop(
    "Cannot match future layers to calibration layers.\n",
    "  Calibration expects: ", paste(ref_names, collapse = ", "), "\n",
    "  Future layers found: ", paste(future_names, collapse = ", "), "\n",
    "  Could not find match for: ", paste(missing_layers, collapse = ", "), "\n",
    "  Action: rename future .tif files to match calibration layer names exactly."
  )
}

# ── 7. Bring each layer to the calibration grid, then mask ───────────────────
log_step(7, "Bring future layers to the calibration grid and mask to the study area")
grid   <- rast(ref_stack, nlyrs = 1)
covered <- crop(study_area, ext(grid))
outside <- 100 * (1 - (if (nrow(covered)) sum(expanse(covered)) else 0) / sum(expanse(study_area)))
if (outside > 1) {
  log_warn("%.0f%% of the study area is outside the calibration stack and will be missing from the projection. To project there, give a current stack that covers the whole study area, with the same layers (stack_and_extract.R).",
           outside)
}
inside <- centre_inside(grid, study_area)
if (!any(inside)) fail("No cell of the calibration stack has its centre inside the study area.")
mask_r <- setValues(grid, ifelse(inside, 1, NA))

future_resampled <- rast(lapply(ref_names, function(n) {
  layer    <- future_raw[[n]]
  aligned  <- same_grid(layer$rast, grid)
  is_class <- n %in% categorical
  if (!aligned) {
    log_decision("resampling", paste0(n, ": ", if (is_class) "nearest cell" else "bilinear"),
                 if (is_class) "declared categorical" else "continuous; declare it in categorical_layers if it holds classes")
  }
  r <- mask(on_grid(layer, grid, aligned, is_class), mask_r)
  r <- ifel(is.finite(r), r, NA)
  n_ok <- global(r, "notNA")[1, 1]
  if (n_ok == 0) fail("Future layer %s has no value inside the study area.", n)
  span <- minmax(r, compute = TRUE)
  log_info("%s: %d cells with data of %d, from %.6g to %.6g", n, as.integer(n_ok), sum(inside), span[1], span[2])
  r
}))
names(future_resampled) <- ref_names

# ── 8. Geometry verification ────────────────────────────────────────────────
log_step(8, "Check future stack geometry against calibration")
geom_ok <- compareGeom(ref_stack, future_resampled, res = TRUE, crs = TRUE, stopOnError = FALSE)

if (!geom_ok) {
  log_error(
    "Geometry check FAILED after resampling.\nCalibration: ext=%s res=%s crs=%s\nFuture     : ext=%s res=%s crs=%s\nCheck for extent or datum incompatibilities and re-run.\nPrevious skill: species-distribution-modeling",
    as.character(ext(ref_stack)),
    paste(res(ref_stack), collapse = "x"),
    crs(ref_stack, describe = TRUE)$name,
    as.character(ext(future_resampled)),
    paste(res(future_resampled), collapse = "x"),
    crs(future_resampled, describe = TRUE)$name
  )
  stop(
    "Geometry verification FAILED after resampling.\n",
    "  Calibration: ext=", as.character(ext(ref_stack)),
    " res=", paste(res(ref_stack), collapse="x"),
    " crs=", crs(ref_stack, describe=TRUE)$name, "\n",
    "  Future:      ext=", as.character(ext(future_resampled)),
    " res=", paste(res(future_resampled), collapse="x"),
    " crs=", crs(future_resampled, describe=TRUE)$name, "\n",
    "  Check for extent or datum mismatches and re-run."
  )
}
log_info("Geometry check PASSED.")

# ── 9. Final layer name verification ────────────────────────────────────────
log_step(9, "Check final layer names")
if (!identical(names(future_resampled), names(ref_stack))) {
  name_diff <- setdiff(names(future_resampled), names(ref_stack))
  log_error(
    "Layer name mismatch in final stack.\nExpected: %s\nObtained: %s\nDivergent: %s\nPrevious skill: species-distribution-modeling",
    paste(names(ref_stack),       collapse = ", "),
    paste(names(future_resampled), collapse = ", "),
    paste(name_diff, collapse = ", ")
  )
  stop(
    "Layer name mismatch in final stack.\n",
    "  Expected: ", paste(names(ref_stack), collapse = ", "), "\n",
    "  Got:      ", paste(names(future_resampled), collapse = ", "), "\n",
    "  Differing layers: ", paste(name_diff, collapse = ", ")
  )
}
log_info("Layer names verified. Layers: %s", paste(names(future_resampled), collapse = ", "))

# ── 10. Save output ───────────────────────────────────────────────────────────
log_step(10, "Write prepared future stack")
out_filename <- paste0("future_stack_", ssp_label, "_", year_label, ".tif")
out_path     <- file.path(output_dir, out_filename)

tryCatch({
  writeRaster(future_resampled, out_path, overwrite = TRUE)
  log_info("Written: %s", out_path)
}, error = function(e) {
  log_error(
    "Failed to write output raster '%s': %s\nProbable cause: no write permission or insufficient disk space.\nPrevious skill: species-distribution-modeling",
    out_path, conditionMessage(e)
  )
  stop(e)
})

# ── 11. Summary ───────────────────────────────────────────────────────────────
log_step(11, "Display prepared future layers summary")
log_info("========== PREPARED FUTURE LAYERS SUMMARY ==========")
log_info("SSP                : %s", ssp_label)
log_info("Temporal horizon   : %s", year_label)
log_info("Prepared layers    : %d", nlyr(future_resampled))
log_info("Layer names        : %s", paste(names(future_resampled), collapse = ", "))
log_info("Output CRS         : %s", crs(future_resampled, describe = TRUE)$name)
log_info("Output resolution  : %s units", paste(res(future_resampled), collapse = " x "))
log_info("Output file        : %s", out_path)
log_info("=========================================================")
log_info("Ready for: maxnet::predict(), biomod2::BIOMOD_Projection() or sdm_pipeline.py")
