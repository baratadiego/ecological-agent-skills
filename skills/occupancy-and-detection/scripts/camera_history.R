# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Usage: Rscript camera_history.R <records_csv> <stations_csv> <output_dir> --occasion_days=N [--problems=FILE] [--independence_minutes=30] [--rule=last_event|last_photo] [--date_format="%Y-%m-%d %H:%M:%S"]
#
# Camera-trap records to detection histories, trap nights and relative abundance index (RAI).
#
#   records.csv    columns station, species, datetime (one row per photo); optional camera
#   stations.csv   columns station, setup, retrieval (one row per station); other columns are site covariates
#   --problems     columns station, from, to: first and last whole day without operation
#   --occasion_days         length of an occasion; occasion 1 starts on the first setup date of the survey
#   --independence_minutes  minimum gap between events of one species at one station (all cameras together)
#   --rule         last_event: gap since the last INDEPENDENT event (default); last_photo: gap since the last photo
#   --date_format  strptime format of datetime: date first, then time. Default: ISO, YYYY-MM-DD HH:MM[:SS].
#                  Dates without time are ISO or the date part of this format. Clock times are used as written.
#
# Effort: setup and retrieval days count 0.5 trap night each, days in --problems count 0, other days 1.
# Outputs: detection_history_<species>.csv (1, 0, empty = no effort) and site_covariates.csv for occupancy_analysis.R,
#          effort.csv (for its --obs-covs; empty = no effort), independent_records.csv, rai.csv,
#          excluded_records.csv (only if records fall outside the operation dates)
# Requires: base R only

log_msg  <- function(level, ...) message(format(Sys.time(), "[%Y-%m-%d %H:%M:%S]"), " [", level, "]  ", sprintf(...))
log_info <- function(...) log_msg("INFO", ...)
log_warn <- function(...) log_msg("WARN", ...)
fail     <- function(...) { log_msg("ERROR", ...); stop(sprintf(...), call. = FALSE) }

# Without this, accents are written as <U+00E7> where R starts in the plain C locale
if (!l10n_info()[["UTF-8"]]) suppressWarnings(invisible(Sys.setlocale("LC_CTYPE", "C.UTF-8")))

# ── Arguments ─────────────────────────────────────────────────────────────────
args  <- commandArgs(trailingOnly = TRUE)
flags <- args[startsWith(args, "--")]
args  <- args[!startsWith(args, "--")]
flag  <- function(name, default) {
  hit <- flags[startsWith(flags, paste0("--", name, "="))]
  if (length(hit)) sub("^--[^=]*=", "", hit[1]) else default
}
known   <- c("occasion_days", "problems", "independence_minutes", "rule", "date_format")
unknown <- flags[!sub("^--([^=]*)=.*", "\\1", flags) %in% known]
if (length(unknown)) fail("Unknown option: %s (options are written --name=value)", unknown[1])
if (length(args) != 3) fail("Give three paths: <records_csv> <stations_csv> <output_dir>")
records_file <- args[1]; stations_file <- args[2]; output_dir <- args[3]
problems_file <- flag("problems", NULL)
occ_days <- suppressWarnings(as.numeric(flag("occasion_days", NA)))
if (is.na(occ_days) || occ_days < 1 || occ_days %% 1 != 0) fail("--occasion_days is required: a whole number of days, for example 7.")
gap_min <- suppressWarnings(as.numeric(flag("independence_minutes", "30")))
if (is.na(gap_min) || gap_min < 0) fail("--independence_minutes must be a number of minutes, 0 or more.")
rule <- flag("rule", "last_event")
if (!rule %in% c("last_event", "last_photo")) fail("--rule must be last_event or last_photo.")
time_format <- flag("date_format", "%Y-%m-%d %H:%M:%S")
iso_default <- time_format == "%Y-%m-%d %H:%M:%S"
day_format  <- sub("[ T]+%[HIRT].*$", "", time_format)
if (day_format == time_format) fail("--date_format must give the date, a space and the time, for example \"%%d/%%m/%%Y %%H:%%M\".")

# ── 1. Read ───────────────────────────────────────────────────────────────────
read_table <- function(f, needed) {
  if (!file.exists(f)) fail("Input file not found: %s", f)
  lines <- readLines(f, encoding = "UTF-8", warn = FALSE)
  if (!all(validUTF8(lines))) fail("%s, line %d: not UTF-8. Save the table as CSV UTF-8.", f, which(!validUTF8(lines))[1])
  if (!length(lines)) fail("%s is empty.", f)
  lines[1] <- sub("^\ufeff", "", lines[1])
  d <- tryCatch(read.csv(text = lines, encoding = "UTF-8", colClasses = "character", check.names = FALSE, na.strings = "", strip.white = TRUE),
                error = function(e) fail("%s is not a valid CSV: %s", f, conditionMessage(e)))
  d <- d[names(d) != ""]                               # row numbers or empty columns added by other programs
  d[] <- lapply(d, function(x) { x <- trimws(x); x[x == ""] <- NA; x })       # also spaces inside quotes
  absent <- setdiff(needed, names(d))
  if (length(absent)) fail("%s lacks the column(s) %s (is it separated by commas?)", f, paste(absent, collapse = ", "))
  if (!nrow(d)) fail("%s has no rows.", f)
  for (v in needed) if (anyNA(d[[v]])) fail("%s, row %d: '%s' is empty.", f, which(is.na(d[[v]]))[1], v)
  d
}
# strptime() ignores trailing text and reads 03-04-2024 as the year 3, so the result must print back as the input.
# With %Y it reads 01/04/24 as the year 24, so years before 1900 are refused
parse_strict <- function(x, format) {
  t <- as.POSIXct(strptime(x, format, tz = "UTC"))
  plain <- function(s) tolower(gsub("(^|[^0-9])0+([0-9])", "\\1\\2", s))
  t[is.na(t) | plain(format(t, format)) != plain(x) | t < as.POSIXct("1900-01-01", tz = "UTC")] <- NA
  t
}
stop_bad_date <- function(t, x, f, column, expected) {
  if (anyNA(t)) fail("%s, row %d: %s '%s' does not match %s (%d unreadable in total). Set --date_format.",
                     f, which(is.na(t))[1], column, x[is.na(t)][1], expected, sum(is.na(t)))
}
read_day <- function(d, column, f) {
  t <- parse_strict(d[[column]], day_format)
  if (anyNA(t)) { iso <- parse_strict(d[[column]], "%Y-%m-%d"); if (!anyNA(iso)) t <- iso }
  stop_bad_date(t, d[[column]], f, column, day_format)
  as.Date(t)
}

st <- read_table(stations_file, c("station", "setup", "retrieval"))
if (anyDuplicated(st$station)) {
  fail("Station '%s' has more than one row in %s. Use its first setup and last retrieval, and put the gap in --problems.",
       st$station[duplicated(st$station)][1], stations_file)
}
setup <- read_day(st, "setup", stations_file); retrieval <- read_day(st, "retrieval", stations_file)
bad <- which(retrieval <= setup)
if (length(bad)) fail("%s, row %d: retrieval is not after setup at station '%s'.", stations_file, bad[1], st$station[bad[1]])

rec <- read_table(records_file, c("station", "species", "datetime"))
text <- rec$datetime
if (iso_default) {                                     # ISO also allows T as separator and no seconds
  text <- sub("^(\\d{4}-\\d{2}-\\d{2})T", "\\1 ", text)
  text <- sub("^(\\S+ \\d{1,2}:\\d{2})$", "\\1:00", text)
}
rec$time <- parse_strict(text, time_format)
stop_bad_date(rec$time, rec$datetime, records_file, "datetime", if (iso_default) "YYYY-MM-DD HH:MM[:SS]" else time_format)
rec$row <- match(rec$station, st$station)
if (anyNA(rec$row)) {
  lost <- is.na(rec$row)
  fail("%d records come from stations that are not in %s: %s", sum(lost), stations_file,
       paste(head(unique(rec$station[lost]), 5), collapse = ", "))
}
species <- sort(unique(rec$species))
safe    <- gsub("[^[:alnum:]]+", "_", species)
twin    <- tolower(safe) %in% tolower(safe)[duplicated(tolower(safe))]
if (any(twin)) fail("Species names that differ only in case, spaces or punctuation: %s. Use one spelling.", paste(species[twin], collapse = " | "))

# ── 2. Effort: trap nights per station and day, then per occasion ─────────────
start  <- min(setup)
n_days <- as.integer(max(retrieval) - start) + 1L
n_occ  <- ceiling(n_days / occ_days)
daily  <- matrix(0, nrow(st), n_days)
for (i in seq_len(nrow(st))) {
  days <- as.integer(setup[i] - start):as.integer(retrieval[i] - start) + 1L
  daily[i, days] <- c(0.5, rep(1, length(days) - 2), 0.5)
}
if (!is.null(problems_file)) {
  pr <- read_table(problems_file, c("station", "from", "to"))
  from <- read_day(pr, "from", problems_file); to <- read_day(pr, "to", problems_file)
  i <- match(pr$station, st$station)
  bad <- which(is.na(i) | to < from | from < setup[i] | to > retrieval[i])
  if (length(bad)) fail("%s, row %d: unknown station, 'to' before 'from', or dates outside the deployment of station '%s'.",
                        problems_file, bad[1], pr$station[bad[1]])
  for (j in seq_along(i)) daily[i[j], as.integer(from[j] - start):as.integer(to[j] - start) + 1L] <- 0
}
occasion <- (seq_len(n_days) - 1) %/% occ_days + 1
effort   <- t(rowsum(t(daily), occasion))
occ_name <- paste0("occ", seq_len(n_occ))
total    <- sum(effort)
if (total == 0) fail("No station has any trap night.")
log_info("Stations: %d | Trap nights: %.1f | Occasions: %d of %d days from %s", nrow(st), total, n_occ, occ_days, start)
if (n_days %% occ_days) log_info("The last occasion covers only %d days; use effort as a detection covariate.", n_days %% occ_days)
if (n_occ < 2) log_warn("Only one occasion: occupancy models need repeated occasions. Use a shorter --occasion_days.")
if (any(rowSums(effort) == 0)) log_warn("Stations without any trap night: %s", paste(st$station[rowSums(effort) == 0], collapse = ", "))

# ── 3. Records outside the operation dates ────────────────────────────────────
dir.create(output_dir, recursive = TRUE, showWarnings = FALSE)
out <- function(d, f) write.csv(d, file.path(output_dir, f), row.names = FALSE, na = "", fileEncoding = "UTF-8")
rec$date <- as.Date(rec$time)
outside  <- rec$date < setup[rec$row] | rec$date > retrieval[rec$row]
rec$day  <- as.integer(rec$date - start) + 1L
off      <- !outside
off[off] <- daily[cbind(rec$row, rec$day)[off, , drop = FALSE]] == 0
rec$reason <- ifelse(outside, "outside deployment", ifelse(off, "during a reported problem", NA))
show <- c("station", intersect("camera", names(rec)), "species", "datetime")
excluded <- !is.na(rec$reason)
unlink(file.path(output_dir, "excluded_records.csv"))      # never leave the list of an earlier run
if (any(excluded)) {
  log_warn("%d of %d records are left out (%d outside deployment, %d during a reported problem): see excluded_records.csv. Check camera clocks and dates.",
           sum(excluded), nrow(rec), sum(outside), sum(off))
  out(rec[excluded, c(show, "reason")], "excluded_records.csv")
}
rec <- rec[!excluded, ]

# ── 4. Independent events ─────────────────────────────────────────────────────
rec <- rec[order(rec$row, rec$species, rec$time), ]
is_event <- function(t) {
  keep <- logical(length(t)); last <- -Inf
  for (k in seq_along(t)) {
    keep[k] <- t[k] - last >= gap_min * 60
    if (keep[k] || rule == "last_photo") last <- t[k]
  }
  keep
}
keep <- ave(as.numeric(rec$time), rec$row, rec$species, FUN = is_event) == 1
ev <- rec[keep, ]
ev$datetime <- format(ev$time, "%Y-%m-%d %H:%M:%S")        # a midnight record keeps its time
ev$occasion <- occ_name[occasion[ev$day]]
log_info("DECISION | independence = %g min since the last %s | %d photos give %d events", gap_min,
         if (rule == "last_event") "independent event" else "photo", nrow(rec), nrow(ev))
out(ev[, c(show, "occasion")], "independent_records.csv")

# ── 5. Detection histories, effort, covariates, RAI ───────────────────────────
for (s in seq_along(species)) {
  y <- ifelse(effort > 0, 0L, NA)
  e <- rec[rec$species == species[s], ]                    # every photo: an occasion can hold photos and no new event
  y[cbind(e$row, occasion[e$day])] <- 1L
  colnames(y) <- occ_name
  out(data.frame(site = st$station, y), sprintf("detection_history_%s.csv", safe[s]))
}
out(data.frame(site = rep(st$station, n_occ), occasion = rep(occ_name, each = nrow(st)),
               effort = ifelse(effort > 0, effort, NA)[seq_along(effort)]), "effort.csv")
covariates <- setdiff(names(st), c("station", "setup", "retrieval"))
out(cbind(site = st$station, st[covariates]), "site_covariates.csv")

per_species <- function(x, f) vapply(species, function(s) f(x[x$species == s, ]), 0, USE.NAMES = FALSE)
rai <- data.frame(species = species, photos = per_species(rec, nrow), events = per_species(ev, nrow),
                  stations_detected = per_species(ev, function(d) length(unique(d$station))),
                  stations = nrow(st), trap_nights = total)
rai$rai <- 100 * rai$events / total
rai$independence_minutes <- gap_min; rai$rule <- rule
out(rai, "rai.csv")
log_info("Species: %d | Outputs written to: %s", length(species), output_dir)
