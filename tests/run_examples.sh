#!/usr/bin/env bash
# Usage: bash tests/run_examples.sh [folder ...]
# Runs the examples with real data from scratch, compares the results with expected.csv, and
# runs the exported analysis.Rmd again. Needs R (dismo, unmarked, rmarkdown, ...) and Python.
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
[ $# -gt 0 ] || set -- examples/sdm/bradypus_real examples/occupancy/frogs_real
for ex in "$@"; do
  echo "== $ex"
  cd "$root/$ex"
  rm -rf data outputs report logs
  bash commands.sh > run.log 2>&1 || { tail -40 run.log; echo "FAIL: $ex/commands.sh"; exit 1; }
  Rscript - <<'R'
e <- read.csv("expected.csv", check.names = FALSE)
e$now <- mapply(function(f, col, where) {
  d <- read.csv(f, check.names = FALSE)
  if (grepl("=", where)) { kv <- strsplit(where, "=")[[1]]; d <- d[d[[kv[1]]] == kv[2], , drop = FALSE] }
  if (where == "count") nrow(d) else mean(d[[col]], na.rm = TRUE)
}, e$file, e$column, e$where)
e$ok <- abs(e$now - e$value) <= e$tolerance & !is.na(e$now)
print(e[c("result", "value", "now", "tolerance", "ok")], digits = 4, row.names = FALSE)
if (!all(e$ok)) stop("Results outside the tolerance.")
R
  Rscript -e 'rmarkdown::render("report/analysis.Rmd", quiet = TRUE)' || { echo "FAIL: $ex/report/analysis.Rmd"; exit 1; }
  echo "PASS: $ex"
done
