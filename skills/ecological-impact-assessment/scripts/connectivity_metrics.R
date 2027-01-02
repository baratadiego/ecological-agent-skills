# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript connectivity_metrics.R <patches_gpkg> <output_dir> --distance <m> [--probability 0.5] [--landscape_area_ha <ha>]
# Habitat connectivity (IIC, PC, ECA) and the importance of each patch (dIIC, dPC)
#   patches_gpkg: one polygon per patch (GeoPackage or shapefile), with a unique column patch_id (or id).
#                 Column area_ha is used when present; otherwise the area comes from the polygons.
#   --distance: dispersal distance in metres. In IIC, patches up to this distance are linked.
#   --probability: probability of dispersal at that distance, for PC (0.5: the distance is the median; 0.05: near the maximum)
#   --landscape_area_ha: whole study area. Without it, IIC and PC are divided by the habitat area.
# Writes: connectivity_metrics.csv, patch_importance.csv
# Distances are straight lines between patch edges; patches that touch are at distance 0, and connected.
# Requires: sf

# ── Inline logger ─────────────────────────────────────────────────────────────
SKILL_NAME <- "ecological-impact-assessment"
.log_ts  <- function() format(Sys.time(), "[%Y-%m-%d %H:%M:%S]")
log_info <- function(...) message(.log_ts(), " [INFO]  ", sprintf(...))
log_warn <- function(...) message(.log_ts(), " [WARN]  ", sprintf(...))
log_error<- function(...) message(.log_ts(), " [ERROR] ", sprintf(...))
log_step <- function(n, d) log_info("-- STEP %d: %s", n, d)
log_decision <- function(v, val, why) log_info("DECISION | %s = %s | %s", v, val, why)
fail <- function(...) { log_error(...); quit(status = 1) }

usage <- "Usage: Rscript connectivity_metrics.R <patches_gpkg> <output_dir> --distance <m> [--probability 0.5] [--landscape_area_ha <ha>]"

# ── Arguments ─────────────────────────────────────────────────────────────────
args  <- commandArgs(trailingOnly = TRUE)
args  <- unlist(lapply(args, function(a) if (grepl("^--[a-z_]+=", a)) c(sub("=.*", "", a), sub("^[^=]*=", "", a)) else a))
opts  <- list(distance = NA, probability = 0.5, landscape_area_ha = NA)
files <- character(0)
while (length(args) > 0) {
  if (startsWith(args[1], "--")) {
    name  <- substring(args[1], 3)
    value <- suppressWarnings(as.numeric(args[2]))
    if (!name %in% names(opts)) fail("Unknown option: %s\n%s", args[1], usage)
    if (!is.finite(value) || value <= 0) fail("%s needs a number above 0.\n%s", args[1], usage)
    opts[[name]] <- value
    args <- args[-(1:2)]
  } else {
    files <- c(files, args[1]); args <- args[-1]
  }
}
if (length(files) != 2) fail("Two arguments are needed: the patches and the output folder.\n%s", usage)
if (is.na(opts$distance)) fail("--distance is needed: a dispersal distance of the species, in metres.\n%s", usage)
if (opts$probability >= 1) fail("--probability must be between 0 and 1.")
if (!file.exists(files[1])) fail("Input not found: %s\nGive a GPKG or SHP with one polygon per habitat patch", files[1])
suppressPackageStartupMessages(library(sf))
# No datum grids from the internet: the coordinates would depend on the connection
invisible(sf_proj_network(FALSE))

# ── Patches ───────────────────────────────────────────────────────────────────
log_step(1, "Load and check the patches")
layers  <- tryCatch(st_layers(files[1])$name, error = function(e) character(0))
if (length(layers) > 1) fail("The file has %d layers: %s. Save the one with the patches in its own file.", length(layers), paste(layers, collapse = ", "))
patches <- tryCatch(st_read(files[1], quiet = TRUE), error = function(e) fail("Could not read %s: %s", files[1], conditionMessage(e)))
n <- nrow(patches)
if (!inherits(patches, "sf") || any(st_is_empty(patches)) || !all(st_geometry_type(patches) %in% c("POLYGON", "MULTIPOLYGON")))
  fail("Every row must be a polygon: distances are measured between patch edges.")
if (n < 2) fail("At least 2 patches are needed. Found: %d", n)
id_col <- intersect(c("patch_id", "id"), names(patches))[1]
if (is.na(id_col)) fail("No column patch_id (or id). Columns found: %s", paste(names(patches), collapse = ", "))
id <- patches[[id_col]]
id <- if (is.numeric(id)) ifelse(is.na(id), NA, format(id, scientific = FALSE, trim = TRUE, digits = 15, drop0trailing = TRUE)) else as.character(id)   # 100000, not 1e+05
if (anyNA(id) || any(trimws(id) == "")) fail("Patches without a value in %s: rows %s", id_col, paste(which(is.na(id) | trimws(id) == ""), collapse = ", "))
if (anyDuplicated(id)) fail("Repeated values in %s: %s. Use one row per patch.", id_col, paste(unique(id[duplicated(id)]), collapse = ", "))

lonlat <- tryCatch(suppressWarnings(st_transform(st_geometry(patches), 4326)), error = function(e)
  fail("The patches have no CRS, or one that is not on Earth, so the unit of the distances is unknown."))
box    <- st_bbox(lonlat)
if (!st_is_longlat(patches) && all(abs(st_bbox(patches)) <= c(180, 90, 180, 90)))
  fail("The coordinates look like degrees, but the file says %s. Correct the CRS of the file.", st_crs(patches)$input)
if (box[["xmax"]] - box[["xmin"]] > 90) fail("The patches span more than 90 degrees of longitude. Use a projected CRS and a smaller area.")
# Degrees are not metres, and some projections stretch distances (Web Mercator, global equal-area). Compare the length of
# an east-west and a north-south line across the patches, on the map and on the ground.
mid      <- c(mean(box[c("xmin", "xmax")]), mean(box[c("ymin", "ymax")]))
cross    <- st_sfc(st_linestring(cbind(box[c("xmin", "xmax")], mid[2])), st_linestring(cbind(mid[1], box[c("ymin", "ymax")])), crs = 4326)
metres   <- function(x) as.numeric(units::set_units(st_length(x), "m"))
distorts <- st_is_longlat(patches) || any(abs(metres(st_transform(cross, st_crs(patches))) / metres(cross) - 1) > 0.01)
if (distorts) {
  crs <- sprintf("+proj=laea +lat_0=%.4f +lon_0=%.4f +datum=WGS84 +units=m", mid[2], mid[1])
  log_warn("%s does not measure in true metres: patches projected to %s", st_crs(patches)$input, crs)
  patches <- st_transform(patches, crs)
}
invalid <- !(st_is_valid(patches) %in% TRUE)
if (any(invalid)) {
  log_warn("Polygons repaired with st_make_valid: %s", paste(id[invalid], collapse = ", "))
  patches <- st_make_valid(patches)
}

area_of    <- function(x) as.numeric(units::set_units(st_area(x), "m^2"))
polygon_ha <- area_of(patches) / 10000
from_column <- "area_ha" %in% names(patches)
area <- if (from_column) suppressWarnings(as.numeric(as.character(patches$area_ha))) else polygon_ha
bad  <- !is.finite(area) | area <= 0
if (any(bad)) fail("Area missing, zero or negative in patches: %s", paste(id[bad], collapse = ", "))
off <- abs(area / polygon_ha - 1) > 0.05
if (any(off)) log_warn("area_ha differs by more than 5%% from the polygon in patches: %s. Check its unit.", paste(id[off], collapse = ", "))
if (area_of(st_union(patches)) / 10000 < 0.99 * sum(polygon_ha)) log_warn("Patches overlap: the shared area counts more than once.")

habitat   <- sum(area)
landscape <- if (is.na(opts$landscape_area_ha)) habitat else opts$landscape_area_ha
if (landscape < habitat * (1 - 1e-6)) fail("--landscape_area_ha (%g) is smaller than the sum of the patch areas (%g ha).", landscape, habitat)
landscape_source <- if (is.na(opts$landscape_area_ha)) "sum of patch areas" else "given"
log_decision("distance", opts$distance, "metres between patch edges; link threshold of IIC")
log_decision("probability", opts$probability, "probability of dispersal at that distance, in PC")
log_decision("landscape_area_ha", round(landscape, 4), landscape_source)
log_decision("area", if (from_column) "column area_ha" else "polygons", "habitat area of each patch")

# ── Shortest paths ────────────────────────────────────────────────────────────
# Floyd-Warshall works on the matrix, where 0 is a distance. In a sparse graph, 0 would mean "no link".
via <- function(d, k) pmin(d, outer(d[, k], d[k, ], "+"))
# Calls done(k, d) with the shortest paths that do not pass through patch k, for each k. Halving the set of patches
# left out takes about log2(n) times the work of one run, instead of n times.
without_each <- function(d, left_out, done) {
  if (length(left_out) == 1) return(done(left_out, d))
  half <- seq_len(length(left_out) %/% 2)
  for (keep in list(left_out[half], left_out[-half])) {
    d_keep <- d
    for (k in setdiff(left_out, keep)) d_keep <- via(d_keep, k)
    without_each(d_keep, keep, done)
  }
}
# Sum of a_i * a_j * f(shortest path), for the whole landscape and without each patch
index_sums <- function(d, f) {
  total <- function(d, i) sum(outer(area[i], area[i]) * f(d[i, i, drop = FALSE]))
  paths <- d
  for (k in seq_len(n)) paths <- via(paths, k)
  removed <- numeric(n)
  without_each(d, seq_len(n), function(k, d) removed[k] <<- total(d, -k))
  list(all = total(paths, seq_len(n)), removed = removed, paths = paths)
}

log_step(2, "Distances and indices")
d <- matrix(as.numeric(units::set_units(st_distance(patches), "m")), n)
diag(d) <- 0
links <- ifelse(d <= opts$distance, 1, Inf)
diag(links) <- 0
iic <- index_sums(links, function(paths) 1 / (1 + paths))
pc  <- index_sums(d, function(paths) opts$probability^(paths / opts$distance))
# The landscape area stays the same when a patch is removed, so it cancels in dIIC and dPC
importance <- function(s) 100 * (s$all - s$removed) / s$all
first     <- apply(is.finite(iic$paths), 1, function(x) which(x)[1])       # first patch of each component
component <- match(first, unique(first))

# ── Results ───────────────────────────────────────────────────────────────────
log_step(3, "Write the results")
metrics <- c(IIC = iic$all / landscape^2, PC = pc$all / landscape^2, ECA_ha = sqrt(pc$all), n_patches = n,
             n_links = sum(links == 1) / 2, n_components = max(component), habitat_area_ha = habitat,
             landscape_area_ha = landscape, distance_m = opts$distance, probability = opts$probability)
note <- c(IIC = paste("divided by the squared landscape area:", landscape_source), PC = paste("divided by the squared landscape area:", landscape_source),
          ECA_ha = "area of one patch with the same PC; does not depend on the landscape area",
          n_links = "pairs of patches up to the distance", n_components = "groups of linked patches",
          habitat_area_ha = if (from_column) "column area_ha" else "area of the polygons", landscape_area_ha = landscape_source,
          distance_m = "straight line between patch edges", probability = "probability of dispersal at the distance")
metrics <- data.frame(metric = names(metrics), value = signif(unname(metrics), 8), note = unname(note[names(metrics)]))
patches_out <- data.frame(patch_id = id, area_ha = signif(area, 8), component = component,
                          dIIC_pct = round(importance(iic), 4), dPC_pct = round(importance(pc), 4))
patches_out <- patches_out[order(-patches_out$dPC_pct), ]
dir.create(files[2], recursive = TRUE, showWarnings = FALSE)
write.csv(metrics, file.path(files[2], "connectivity_metrics.csv"), row.names = FALSE, na = "", fileEncoding = "UTF-8")
write.csv(patches_out, file.path(files[2], "patch_importance.csv"), row.names = FALSE, fileEncoding = "UTF-8")
if (sum(links == 1) == 0) log_warn("No pair of patches is within %g m: IIC counts only the area of each patch.", opts$distance)
log_info("IIC = %.6g | PC = %.6g | ECA = %.6g ha of %.6g ha of habitat | %d components", iic$all / landscape^2, pc$all / landscape^2,
         sqrt(pc$all), habitat, max(component))
log_info("Saved in %s: connectivity_metrics.csv, patch_importance.csv", files[2])
