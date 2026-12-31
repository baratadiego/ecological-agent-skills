# Usage: Rscript get_data.R
# Writes data/ from frog2001pcru.csv, which the R package unmarked carries. No download.
f <- system.file("csv", "frog2001pcru.csv", package = "unmarked")
if (f == "") stop("Install unmarked first: install.packages('unmarked')")
d <- read.csv(f, colClasses = c(RouteNumStopNum = "character"))
d <- d[order(d$RouteNumStopNum, d$JulianDate), ]
d$visit <- ave(d$JulianDate, d$RouteNumStopNum, FUN = seq_along)
sites <- unique(d$RouteNumStopNum)
y <- matrix(NA_integer_, length(sites), max(d$visit), dimnames = list(NULL, paste0("visit", seq_len(max(d$visit)))))
y[cbind(match(d$RouteNumStopNum, sites), d$visit)] <- as.integer(d$Pcru > 0)   # call index 1 to 3 = heard
site <- paste0("s", sites)                                                     # text, so 1.10 does not become 1.1
dir.create("data", showWarnings = FALSE)
write.csv(data.frame(site, y), "data/detection_history.csv", row.names = FALSE, na = "")
write.csv(data.frame(site, route = paste0("r", sub("[.].*", "", sites))), "data/site_covariates.csv", row.names = FALSE)
write.csv(data.frame(site = paste0("s", d$RouteNumStopNum), occasion = paste0("visit", d$visit), date = d$JulianDate,
                     temperature = d$Temperature, wind = d$Wind, minutes = d$MinAfterSunset),
          "data/survey_covariates.csv", row.names = FALSE)
cat(length(sites), "stops and", nrow(d), "surveys written to data\n")
