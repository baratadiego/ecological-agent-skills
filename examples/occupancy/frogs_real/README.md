# Spring peeper: occupancy with real data

Call surveys of *Pseudacris crucifer* at 130 roadside stops in Delaware in 2001, up to three visits per stop, from the
North American Amphibian Monitoring Program. The file `frog2001pcru.csv` comes with the R package [unmarked](https://CRAN.R-project.org/package=unmarked) (GPL-3). Nothing is
downloaded.

## Run

```bash
cd examples/occupancy/frogs_real
bash commands.sh                                            # about 1 minute
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'       # run again and compare the numbers
```

Needs R with `unmarked`, `jsonlite`, `knitr` and `rmarkdown` (with pandoc).

## Results

| Result | Value |
|---|---|
| Stops | 130 |
| Stops with the species heard (naive occupancy) | 0.738 |
| Estimated occupancy | 0.802 |
| Mean detection per visit | 0.516 |
| Effect of date on detection (logit per SD) | -3.26 |

These numbers came from the commands above. In the repository, `tests/run_examples.sh` runs the example in CI and fails if they leave the
tolerance in `expected.csv`.

## What to notice

- **Detection depends strongly on the date.** The species is heard less as the season advances. A survey made only late
  in the season would miss most of the occupied stops.
- **Two models are supported,** with date alone and with date and temperature (`model_selection_table.csv`). Do not
  present the first as the only one.
- **The fit is not perfect:** c-hat is about 2, so the script ranks by QAICc and widens the intervals (`gof_report.md`).

## Limits

- The data have no site covariates, so occupancy is a single average.
- Stops of the same route are close to each other and not independent; the model ignores this.
- Occupancy is assumed constant over the season. If frogs leave the stops, lower detection late in the season may be
  absence.
