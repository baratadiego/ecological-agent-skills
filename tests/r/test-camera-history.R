# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

# Runs the real camera_history.R on small surveys with answers worked out by hand,
# then feeds its files to the real occupancy_analysis.R.
library(testthat)

cam_root   <- normalizePath(if (file.exists("tests/data/patches.csv")) getwd() else file.path(getwd(), "..", ".."))
cam_script <- file.path(cam_root, "skills/occupancy-and-detection/scripts/camera_history.R")
occ_script <- file.path(cam_root, "skills/occupancy-and-detection/scripts/occupancy_analysis.R")
run_r <- function(dir, script, ...) {
  old <- setwd(dir); on.exit(setwd(old))
  suppressWarnings(system2(file.path(R.home("bin"), "Rscript"), shQuote(c(script, ...)), stdout = TRUE, stderr = TRUE))
}
survey <- function(records, stations, problems = NULL) {
  d <- tempfile("cam_"); dir.create(d)
  writeLines(enc2utf8(records), file.path(d, "rec.csv"), useBytes = TRUE)
  writeLines(stations, file.path(d, "st.csv"))
  if (!is.null(problems)) writeLines(problems, file.path(d, "prob.csv"))
  d
}
run_cam <- function(d, ...) run_r(d, cam_script, "rec.csv", "st.csv", "out", ...)
ran     <- function(log) expect_null(attr(log, "status"), info = paste(tail(log, 15), collapse = "\n"))
stopped <- function(log, text) {
  expect_false(is.null(attr(log, "status")))
  expect_true(any(grepl(text, log)), info = paste(log, collapse = "\n"))
}
out <- function(d, f) read.csv(file.path(d, "out", f), encoding = "UTF-8")
history <- function(d, sp) unname(as.matrix(out(d, paste0("detection_history_", sp, ".csv"))[, -1]))

# A: 1-29 June, no failure. B: failed 8-14 June (all of occasion 2). C: set 10 June, no record at all.
stations <- c("station,setup,retrieval,forest,habitat", "A,2024-06-01,2024-06-29,0.8,wet", "B,2024-06-01,2024-06-29,0.3,dry",
              "C,2024-06-10,2024-06-20,0.5,wet")
problems <- c("station,from,to", "B,2024-06-08,2024-06-14")
records  <- c("station,camera,species,datetime",
              "A,c1,Aguti,2024-06-01 10:00:00", "A,c2,Aguti,2024-06-01 10:10:00",      # second camera, same event
              "A,c1,Puma concolor,2024-06-04 00:00:00",                                # exactly midnight
              "A,c1,Puma concolor,2024-06-08 00:00:00", "B,c1,Puma concolor,2024-06-15 05:00:00",
              "A,c1,Puma concolor,2024-06-29 08:00:00")

test_that("histories, effort, events and RAI equal the hand count", {
  d <- survey(records, stations, problems)
  ran(run_cam(d, "--occasion_days=7", "--problems=prob.csv"))
  # Occasions: 1-7, 8-14, 15-21, 22-28 and 29 June
  e <- out(d, "effort.csv")
  expect_equal(names(e), c("site", "occasion", "effort"))
  m <- tapply(e$effort, list(e$site, e$occasion), sum)
  expect_equal(unname(m["A", ]), c(6.5, 7, 7, 7, 0.5))
  expect_equal(unname(m["B", ]), c(6.5, NA, 7, 7, 0.5))
  expect_equal(unname(m["C", ]), c(NA, 4.5, 5.5, NA, NA))
  expect_equal(history(d, "Puma_concolor"), rbind(c(1, 1, 0, 0, 1), c(0, NA, 1, 0, 0), c(NA, 0, 0, NA, NA)))
  expect_equal(history(d, "Aguti"),         rbind(c(1, 0, 0, 0, 0), c(0, NA, 0, 0, 0), c(NA, 0, 0, NA, NA)))
  expect_false(file.exists(file.path(d, "out/detection_history.csv")))     # never one species under a neutral name
  r <- out(d, "rai.csv")                                                   # 28 + 21 + 10 = 59 trap nights, C included
  expect_equal(r$species, c("Aguti", "Puma concolor")); expect_equal(r$trap_nights, c(59, 59))
  expect_equal(r$photos, c(2, 4)); expect_equal(r$events, c(1, 4)); expect_equal(r$stations_detected, c(1, 2))
  expect_equal(r$rai, 100 * c(1, 4) / 59)
  ev <- out(d, "independent_records.csv")
  expect_equal(nrow(ev), 5); expect_true("2024-06-04 00:00:00" %in% ev$datetime); expect_true("camera" %in% names(ev))
  sc <- out(d, "site_covariates.csv")
  expect_equal(sc, data.frame(site = c("A", "B", "C"), forest = c(0.8, 0.3, 0.5), habitat = c("wet", "dry", "wet")))
  expect_false(file.exists(file.path(d, "out/excluded_records.csv")))
})

test_that("effort equals an independent count of half days", {
  set.seed(3); n <- 12; day0 <- as.Date("2023-12-20")
  s <- day0 + c(0, sample(0:30, n - 1, TRUE)); r <- s + sample(5:60, n, TRUE)
  f <- s + sample(0:4, n, TRUE); t <- pmin(r, f + sample(0:20, n, TRUE))
  id <- sprintf("%02d", 1:n)
  d <- survey(c("station,species,datetime", sprintf("01,x,%s 12:00", s[1] + 0:40)),
              c("station,setup,retrieval", paste(id, s, r, sep = ",")), c("station,from,to", paste(id, f, t, sep = ",")))
  ran(run_cam(d, "--occasion_days=10", "--problems=prob.csv"))
  # Each half day of a deployment (noon to noon) is listed once, then counted
  halves <- do.call(rbind, lapply(1:n, function(i) {
    h <- seq(0.5, by = 0.5, length.out = 2 * as.integer(r[i] - s[i])); date <- s[i] + floor(h)
    data.frame(site = id[i], date = date)[!(date >= f[i] & date <= t[i]), ]
  }))
  halves$occasion <- paste0("occ", floor(as.integer(halves$date - day0) / 10) + 1)
  want <- as.data.frame(table(site = halves$site, occasion = halves$occasion), stringsAsFactors = FALSE)
  e <- read.csv(file.path(d, "out/effort.csv"), colClasses = c(site = "character"))
  e$effort[is.na(e$effort)] <- 0
  both <- merge(e, want, all.x = TRUE); both$Freq[is.na(both$Freq)] <- 0
  expect_equal(both$effort, both$Freq / 2); expect_equal(sum(e$effort), nrow(halves) / 2)
})

test_that("the two independence rules differ and are named in the output", {
  clock <- format(as.POSIXct("2024-06-02 08:00:00", tz = "UTC") + 0:6 * 20 * 60, "%Y-%m-%d %H:%M:%S")
  d <- survey(c("station,species,datetime", paste("A,x,", sample(clock), sep = "")), stations)    # unsorted
  ran(run_cam(d, "--occasion_days=7"))
  r <- out(d, "rai.csv"); expect_equal(r$events, 4); expect_equal(r$rule, "last_event")           # 0, 40, 80, 120 min
  ran(run_cam(d, "--occasion_days=7", "--rule=last_photo"))
  r <- out(d, "rai.csv"); expect_equal(r$events, 1); expect_equal(r$rule, "last_photo")
  ran(run_cam(d, "--occasion_days=7", "--rule=last_photo", "--independence_minutes=20"))          # a gap equal to the limit counts
  expect_equal(out(d, "rai.csv")$events, 7)
})

test_that("dates are read only with the stated format", {
  st <- c("station,setup,retrieval", "A,01/04/2024,30/04/2024")
  d <- survey(c("station,species,datetime", "A,x,03/04/2024 10:00", "A,x,5/4/2024 10:00"), st)
  stopped(run_cam(d, "--occasion_days=7"), "st.csv, row 1: setup '01/04/2024'")
  ran(run_cam(d, "--occasion_days=7", "--date_format=%d/%m/%Y %H:%M"))
  expect_equal(out(d, "independent_records.csv")$datetime, c("2024-04-03 10:00:00", "2024-04-05 10:00:00"))
  d <- survey(c("station,species,datetime", "A,x,2024:06:03 00:00:00"), stations)                 # EXIF records, ISO stations
  ran(run_cam(d, "--occasion_days=7", "--date_format=%Y:%m:%d %H:%M:%S"))
  for (bad in c("03/06/2024 10:00:00", "03-06-2024 10:00:00", "2024-06-04", "2024-06-31 10:00:00", "2024-06-04 10:00:00 PM")) {
    d <- survey(c("station,species,datetime", "A,x,2024-06-03T10:00", paste0("A,x,", bad)), stations)
    stopped(run_cam(d, "--occasion_days=7"), "rec.csv, row 2: datetime")
  }
  # A year with two digits is not the year 24: this gave 730514 trap nights
  d <- survey(c("station,species,datetime", "A,x,03/04/2024 10:00"), c("station,setup,retrieval", "A,01/04/24,30/04/2024"))
  stopped(run_cam(d, "--occasion_days=7", "--date_format=%d/%m/%Y %H:%M"), "st.csv, row 1: setup '01/04/24'")
  d <- survey(records, sub("2024-06-20", "20-06-2024", stations))
  stopped(run_cam(d, "--occasion_days=7"), "row 3: retrieval '20-06-2024'")
})

test_that("records that cannot be placed stop the run or are counted and listed", {
  d <- survey(c(records, "D,c1,Aguti,2024-06-03 10:00:00"), stations)
  stopped(run_cam(d, "--occasion_days=7"), "1 records come from stations that are not in st.csv: D")
  d <- survey(c(records, "C,c1,Aguti,2024-06-09 10:00:00", "B,c1,Aguti,2024-06-10 10:00:00", "A,c1,Aguti,2000-01-01 00:00:00"),
              stations, problems)
  log <- run_cam(d, "--occasion_days=7", "--problems=prob.csv"); ran(log)
  expect_true(any(grepl("3 of 9 records are left out \\(2 outside deployment, 1 during a reported problem\\)", log)))
  x <- out(d, "excluded_records.csv"); expect_setequal(x$station, c("A", "B", "C")); expect_equal(nrow(x), 3)
  expect_equal(out(d, "rai.csv")$photos, c(2, 4)); expect_true(is.na(history(d, "Aguti")[2, 2]))
  d <- survey(c("station,species,datetime", "A,x,2000-01-01 00:00:00"), stations)                 # nothing usable left
  ran(run_cam(d, "--occasion_days=7")); expect_equal(out(d, "rai.csv")$events, 0)
  expect_equal(sum(history(d, "x"), na.rm = TRUE), 0)
})

test_that("unusable tables and options stop with a reason", {
  go <- function(..., rec = records, st = stations, prob = NULL) run_cam(survey(rec, st, prob), "--occasion_days=7", ...)
  stopped(run_cam(survey(records, stations)), "--occasion_days is required")
  stopped(go(st = c(stations, "A,2024-07-01,2024-07-09,1,wet")), "'A' has more than one row")
  stopped(go(st = sub("2024-06-20", "2024-06-10", stations)), "retrieval is not after setup at station 'C'")
  stopped(go(rec = gsub(",", ";", records)), "separated by commas")
  stopped(go(rec = c("station,species,datetime", rep("A,x,2024-06-03 10:00:00,extra,more", 3))), "rec.csv is not a valid CSV|rec.csv, row 1")
  stopped(go(rec = c(records, "A,c1,,2024-06-03 10:00:00")), "row 7: 'species' is empty")
  stopped(go(rec = c(records, "A,c1,puma_concolor,2024-06-03 10:00:00")), "Use one spelling")
  stopped(go(prob = sub("2024-06-14", "2024-07-14", problems), "--problems=prob.csv"), "prob.csv, row 1: .*outside the deployment")
  stopped(go("--problem=prob.csv"), "Unknown option")
  stopped(go("--date_format=%d/%m/%Y"), "must give the date, a space and the time")
  stopped(go("--rule=both"), "--rule must be")
})

test_that("spaces inside quotes and columns without a name do not change the result", {
  d <- survey(c('"","station","species","datetime"', '"1","A","Puma","2024-06-03 10:00:00"', '"2","A ","Puma ","2024-06-03 10:05:00"'),
              c('"",station,setup,retrieval,forest,,', "1,A,2024-06-01,2024-06-15,0.8,,", "2,B,2024-06-01,2024-06-15,0.3,,"))
  ran(run_cam(d, "--occasion_days=7"))
  r <- out(d, "rai.csv"); expect_equal(r$species, "Puma"); expect_equal(c(r$photos, r$events), c(2, 1))
  expect_equal(out(d, "site_covariates.csv"), data.frame(site = c("A", "B"), forest = c(0.8, 0.3)))
})

test_that("names with accents are kept and other encodings stop", {
  d <- survey(c("\ufeffstation,species,datetime", "A,On\u00e7a pintada,2024-06-03 10:00:00"), stations)
  ran(run_cam(d, "--occasion_days=7"))
  expect_equal(out(d, "rai.csv")$species, "On\u00e7a pintada")
  expect_equal(length(list.files(file.path(d, "out"), "^detection_history_On.*pintada\\.csv$")), 1)
  writeBin(c(charToRaw("station,species,datetime\nA,On"), as.raw(0xe7), charToRaw("a,2024-06-03 10:00:00\n")), file.path(d, "rec.csv"))
  stopped(run_cam(d, "--occasion_days=7"), "rec.csv, line 2: not UTF-8")
})

test_that("the files go into occupancy_analysis.R unchanged and give each species its own occupancy", {
  skip_if_not_installed("unmarked")
  set.seed(11); n <- 200; id <- sprintf("S%03d", 1:n); forest <- rnorm(n)
  truth <- list(rare = rbinom(n, 1, 0.25), common = rbinom(n, 1, plogis(0.8 + 1.5 * forest)))
  rows <- unlist(lapply(names(truth), function(s) lapply(which(truth[[s]] == 1), function(i) {
    days <- which(rbinom(41, 1, 0.08) == 1); if (length(days)) sprintf("%s,%s,%s 06:30:00", id[i], s, as.Date("2024-06-01") + days)
  })))
  d <- survey(c("station,species,datetime", rows), c("station,setup,retrieval,forest", paste(id, "2024-06-01", "2024-07-13", forest, sep = ",")),
              c("station,from,to", paste(id[1:60], "2024-06-10", "2024-06-18", sep = ",")))
  ran(run_cam(d, "--occasion_days=7", "--problems=prob.csv"))
  writeLines(c("name,p_formula,psi_formula", "null,~1,~1", "full,~effort,~forest"), file.path(d, "cand.csv"))
  for (s in names(truth)) {
    log <- run_r(d, occ_script, sprintf("out/detection_history_%s.csv", s), "out/site_covariates.csv", s, "cand.csv",
                 "--obs-covs=out/effort.csv", "--nsim=5")
    ran(log)
    psi <- read.csv(file.path(d, s, "occupancy_estimates.csv"))
    expect_equal(psi$site, id)
    expect_lt(abs(mean(psi$Predicted) - mean(truth[[s]])), 0.07)
  }
  eff <- read.csv(file.path(d, "common/covariate_effects.csv"))
  b <- eff[eff$term == "forest", ]; expect_true(b$lower95 < 1.5 * sd(forest) && b$upper95 > 1.5 * sd(forest))
  # Without covariates in the stations table only the null model is fitted
  write.csv(data.frame(site = id), file.path(d, "only_sites.csv"), row.names = FALSE)
  ran(run_r(d, occ_script, "out/detection_history_common.csv", "only_sites.csv", "null", "--nsim=3"))
  expect_equal(read.csv(file.path(d, "null/model_selection_table.csv"))$name, "null")
})

test_that("photos of every day are detections in every occasion, whatever the independence rule", {
  # One photo each 20 minutes for 28 days: with last_photo, a single event
  times <- format(seq(as.POSIXct("2024-06-01 12:00:00", tz = "UTC"), by = "20 min", length.out = 27 * 72), "%Y-%m-%d %H:%M:%S")
  d <- survey(c("station,camera,species,datetime", paste0("A,c1,Aguti,", times)), stations[1:2])
  for (rule in c("last_photo", "last_event")) {
    ran(run_cam(d, "--occasion_days=7", paste0("--rule=", rule)))
    expect_equal(history(d, "Aguti")[1, 1:4], c(1, 1, 1, 1), info = rule)
  }
})
