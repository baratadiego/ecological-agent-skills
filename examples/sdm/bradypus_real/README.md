# Brown-throated sloth: distribution model with real data

116 records of *Bradypus variegatus* and eight climate layers (0.5 degree), all from the R package
[dismo](https://CRAN.R-project.org/package=dismo) (GPL-3). They are the data that Phillips et al. (2006) used to present
MaxEnt, with other climate layers. Nothing is downloaded.

## Run

```bash
cd examples/sdm/bradypus_real
bash commands.sh                                            # about 1 minute
Rscript -e 'rmarkdown::render("report/analysis.Rmd")'       # run again and compare the numbers
```

Needs R with `dismo`, `terra`, `sf`, `maxnet`, `gbm`, `randomForest`, `yaml`, `ggplot2`, `jsonlite`, `knitr` and
`rmarkdown` (with pandoc), and Python with `pandas` and `statsmodels`.

## Results

| Result | Value |
|---|---|
| Records after thinning | 85 |
| AUC (spatial blocks) | 0.741 |
| TSS (spatial blocks) | 0.424 |
| AUC of MaxEnt alone | 0.743 |
| AUC of random forest alone | 0.636 |
| Suitable area (million km2) | 7.35 |
| Suitable part of the area (%) | 56.81 |

These numbers came from the commands above. `cv_blocks: internal` in `params.yaml` keeps the folds the same whether or
not blockCV is installed: in an earlier version of this example, the AUC of random forest alone was 0.68 with blockCV and
0.62 without it. In the repository, `tests/run_examples.sh` runs the example in CI and fails if the results leave the tolerance in
`expected.csv`.

## What to notice

- **The ensemble does not beat MaxEnt alone.** An ensemble is not always worth its complexity.
- **Performance is moderate and varies between regions:** the AUC per fold goes from 0.69 to 0.82 (`cv_performance.csv`).
- **The binary map is broad.** With moderate performance, a threshold that keeps 90% of the presences left out of the fit
  also keeps more than half of the area. Use the continuous map.
- **The annual temperature range (bio7) comes first in the three algorithms.** That describes the model. It does not show
  that temperature range limits the species: bio7 is bio5 minus bio6, which were removed.

## Limits

This shows how the scripts work together; it is not a study of the species. The records are old museum data, thinning
is the only correction for sampling bias, the MaxEnt settings were not tuned, and the calibration area is a simple
300 km buffer.

## Reference

Phillips SJ, Anderson RP, Schapire RE (2006) Maximum entropy modeling of species geographic distributions.
*Ecological Modelling* 190:231–259. [doi:10.1016/j.ecolmodel.2005.03.026](https://doi.org/10.1016/j.ecolmodel.2005.03.026)
