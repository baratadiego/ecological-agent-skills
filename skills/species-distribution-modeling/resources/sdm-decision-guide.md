# SDM Decision Guide

What to decide at each stage of a species distribution model: why it matters, how to do it with the scripts of this
repository, and the literature behind it. Record every choice in `logs/decision_log.md`.

The layout (why, how, references) and most of the bibliography follow the guidance texts of
[Wallace](https://wallaceecomod.github.io/) (Kass et al. 2018), a GPL-3 application for the same kind of model. The
wording and the links to scripts are ours.

| Stage | Decision | Setting |
|---|---|---|
| 1 | Sampling bias and thinning | third argument of `clean_occurrences.R`, `--thin-km` in Python |
| 2 | Calibration area and background | polygon given to `stack_and_extract`; `modeling.background_n`, `data.background` |
| 3 | Validation folds | `modeling.cv_method`, `cv_folds`, `cv_block_size_km`, `cv_blocks` (R) |
| 4 | Model complexity | `tune_maxnet.R`; `hyperparameters.maxnet` |
| 5 | Evaluation metrics | `cv_performance.csv`, `validate_sdm` |
| 6 | Meaning of the output, and threshold | `modeling.threshold_method` |
| 7 | Transfer to other places or times | `project_scenarios.R`, `predict_distribution`, `extrapolation_risk` |

---

## 1. Sampling bias and thinning

**Why.** Records gather where people go. Records along roads sample some climates more than others and reduce map
accuracy (Kadmon et al. 2004). Clustered records also place near-copies of the training points in the test set, which
inflates accuracy (Veloz 2009). Thinning records in space (Boria et al. 2014) or in environmental space (Varela et al.
2014) reduces both effects.

**How.**
- Choose a distance in km from the clustering of the records and the resolution of the predictors, not from the number
  of records you would like to keep. Try two or three distances and report how the result changes.
- The scripts repeat a random thinning and keep the largest set, as spThin does (Aiello-Lammens et al. 2015).
- Thinning throws information away. With few records, prefer a background with the same bias as the records, such as
  sites of a target group (Phillips et al. 2009): save them as a CSV and set `data.background`.

**References.** Kadmon et al. 2004; Veloz 2009; Phillips et al. 2009; Boria et al. 2014; Varela et al. 2014;
Aiello-Lammens et al. 2015.

---

## 2. Calibration area and background

**Why.** The background tells the model which conditions were available to the species. If the area includes regions the
species never reached, for example beyond a barrier, their absence of records is read as unsuitable climate. That
changes the estimated niche and its transfer (Anderson & Raza 2010; Barve et al. 2011). A larger area also raises
AUC without a better model, because distant background is easy to tell apart (Lobo et al. 2008; Acevedo et al. 2012).

**How.**
- Draw the area from dispersal, barriers and biogeography; `calibration-area-guide.md` lists the methods. A country
  border is seldom a good choice.
- Give the polygon to `stack_and_extract`. Cells outside become NoData, so the background is sampled only inside.
  `raster-preparation.md` covers the grid, units and CRS of the layers.
- Never compare the AUC of models calibrated in different areas.

**References.** Anderson & Raza 2010; Barve et al. 2011; Acevedo et al. 2012; Lobo et al. 2008.

---

## 3. Validation folds

**Why.** Points close together share climate and history. Random folds put neighbours in both training and test sets
and overstate how well the model predicts elsewhere. Folds made of spatial blocks give a fairer estimate, above all when
the model will be transferred (Roberts et al. 2017; Muscarella et al. 2014).

**How.**
- Keep `cv_method: spatial_block`. The report names the method really used.
- Set `cv_block_size_km` above the range of spatial autocorrelation of the model residuals or, failing that, of the
  predictors (Roberts et al. 2017; Valavi et al. 2019). The scripts do not estimate this range. They shrink blocks that
  are too large for the study area, with a warning.
- In R, `cv_blocks: auto` uses blockCV when it is installed and the script's own square blocks otherwise. The folds, and
  so the metrics, differ. Write `internal` or `blockCV` when others must get your numbers.
- A test set collected independently is still better than any partition.

**References.** Muscarella et al. 2014; Roberts et al. 2017; Valavi et al. 2019.

---

## 4. Model complexity

**Why.** The MaxEnt defaults do not suit every dataset. Models that are too complex fit noise and transfer badly;
models that are too simple miss real responses. Warren & Seifert (2011) found that choosing the regularisation by AICc
gave better estimates of suitability and of variable importance than choosing by AUC.

**How.**
- Run `tune_maxnet.R`. It compares combinations of regularisation multiplier and feature classes with ENMeval
  (Muscarella et al. 2014; Kass et al. 2021), keeps those with omission rate up to 0.15 and AICc within 2 of the best,
  and takes the lowest omission rate among them. If none qualifies, it takes the lowest AICc and says so.
- Copy the selected values into `params.yaml`. If the multiplier is at the edge of the grid, extend the grid.
- Look at the response curves. A jagged curve or a second peak without a biological reason is a sign of overfitting.

**References.** Warren & Seifert 2011; Muscarella et al. 2014; Merow et al. 2013; Kass et al. 2021.

---

## 5. Evaluation metrics

**Why.** AUC weighs all thresholds equally, including those nobody would use, and depends on the extent of the area
(Lobo et al. 2008). With background instead of true absences, it measures how well presences are told apart from the
background, not from places where the species is absent (Peterson et al. 2008).

**How.**
- Report AUC and TSS per fold with their spread (`cv_performance.csv`), never the training values alone.
- With presence and background data, add a measure that needs no absences: the omission rate at a stated threshold or
  the Boyce index (Boyce et al. 2002; Hirzel et al. 2006). `validate_sdm` of
  `model-validation-and-uncertainty` computes the Boyce index from `cv_predictions.csv`.
- A low AUC does not prove that a model is bad, nor a high one that it is good. Check the map and the curves.

**References.** Boyce et al. 2002; Hirzel et al. 2006; Lobo et al. 2008; Peterson et al. 2008.

---

## 6. Meaning of the output, and threshold

**Why.** The cloglog output can be read as a probability of presence only under strong assumptions: random or
representative sampling, constant detection, and a known or assumed abundance or prevalence (Phillips et al. 2017;
Merow et al. 2013). Records gathered from databases seldom meet them (Yackulic et al. 2013).

**How.**
- Call it relative suitability in maps and text. If you need occupancy probability, collect repeated visits and use the
  `occupancy-and-detection` skill.
- Use a threshold only when the question needs a binary map, and decide it beforehand:

| `threshold_method` | Rule | When |
|---|---|---|
| `P10` (default) | Leaves out the 10% of presences with the lowest suitability | Records with some doubtful locations |
| `MTP` | Lowest suitability at any presence | Few, carefully checked records |
| `MaxTSS` | Highest sensitivity + specificity | Comparison with studies that used it; with background data its value depends on the area |

- The scripts take the three values from the presences left out of each cross-validation fold. Random forest and BRT
  memorise the training presences: a threshold from those leaves out far more than 10% of new presences, and the map is
  too small.
- Report the threshold with the area, and show the area under a second threshold.

**References.** Merow et al. 2013; Yackulic et al. 2013; Phillips et al. 2017.

---

## 7. Transfer to other places or times

**Why.** Future climates and other regions can hold conditions, or combinations of conditions, that the calibration
area does not have (Williams & Jackson 2007). There the model extrapolates, and different algorithms can give opposite
answers from the same data (Fitzpatrick & Hargrove 2009). MESS shows where at least one predictor is outside the
training range (Elith et al. 2010).

**How.**
- Read `pct_novel_climate` in `scenario_comparison.csv` and the `mess_{label}.tif` map before the suitability map.
  Mask or hatch the cells with MESS below 0.
- MESS looks at one predictor at a time. Run `extrapolation_risk` to add MOP, which looks at them together.
- Use several climate models and emission scenarios, and state the assumptions: niche conserved, and dispersal either
  unlimited or absent (Anderson 2013).

**References.** Williams & Jackson 2007; Fitzpatrick & Hargrove 2009; Elith et al. 2010; Anderson 2013.

---

## References

| Reference | DOI |
|---|---|
| Acevedo P, Jiménez-Valverde A, Lobo JM, Real R (2012) Delimiting the geographical background in species distribution modelling. *J Biogeogr* 39:1383–1390 | [10.1111/j.1365-2699.2012.02713.x](https://doi.org/10.1111/j.1365-2699.2012.02713.x) |
| Aiello-Lammens ME, Boria RA, Radosavljevic A, Vilela B, Anderson RP (2015) spThin: an R package for spatial thinning of species occurrence records for use in ecological niche models. *Ecography* 38:541–545 | [10.1111/ecog.01132](https://doi.org/10.1111/ecog.01132) |
| Anderson RP (2013) A framework for using niche models to estimate impacts of climate change on species distributions. *Ann N Y Acad Sci* 1297:8–28 | [10.1111/nyas.12264](https://doi.org/10.1111/nyas.12264) |
| Anderson RP, Raza A (2010) The effect of the extent of the study region on GIS models of species geographic distributions and estimates of niche evolution. *J Biogeogr* 37:1378–1393 | [10.1111/j.1365-2699.2010.02290.x](https://doi.org/10.1111/j.1365-2699.2010.02290.x) |
| Barve N et al. (2011) The crucial role of the accessible area in ecological niche modeling and species distribution modeling. *Ecol Modell* 222:1810–1819 | [10.1016/j.ecolmodel.2011.02.011](https://doi.org/10.1016/j.ecolmodel.2011.02.011) |
| Boria RA, Olson LE, Goodman SM, Anderson RP (2014) Spatial filtering to reduce sampling bias can improve the performance of ecological niche models. *Ecol Modell* 275:73–77 | [10.1016/j.ecolmodel.2013.12.012](https://doi.org/10.1016/j.ecolmodel.2013.12.012) |
| Boyce MS, Vernier PR, Nielsen SE, Schmiegelow FKA (2002) Evaluating resource selection functions. *Ecol Modell* 157:281–300 | [10.1016/S0304-3800(02)00200-4](https://doi.org/10.1016/S0304-3800%2802%2900200-4) |
| Elith J, Kearney M, Phillips S (2010) The art of modelling range-shifting species. *Methods Ecol Evol* 1:330–342 | [10.1111/j.2041-210X.2010.00036.x](https://doi.org/10.1111/j.2041-210X.2010.00036.x) |
| Fitzpatrick MC, Hargrove WW (2009) The projection of species distribution models and the problem of non-analog climate. *Biodivers Conserv* 18:2255 | [10.1007/s10531-009-9584-8](https://doi.org/10.1007/s10531-009-9584-8) |
| Hirzel AH, Le Lay G, Helfer V, Randin C, Guisan A (2006) Evaluating the ability of habitat suitability models to predict species presences. *Ecol Modell* 199:142–152 | [10.1016/j.ecolmodel.2006.05.017](https://doi.org/10.1016/j.ecolmodel.2006.05.017) |
| Kadmon R, Farber O, Danin A (2004) Effect of roadside bias on the accuracy of predictive maps produced by bioclimatic models. *Ecol Appl* 14:401–413 | [10.1890/02-5364](https://doi.org/10.1890/02-5364) |
| Kass JM et al. (2018) Wallace: a flexible platform for reproducible modeling of species niches and distributions built for community expansion. *Methods Ecol Evol* 9:1151–1156 | [10.1111/2041-210X.12945](https://doi.org/10.1111/2041-210X.12945) |
| Kass JM et al. (2021) ENMeval 2.0: redesigned for customizable and reproducible modeling of species' niches and distributions. *Methods Ecol Evol* 12:1602–1608 | [10.1111/2041-210X.13628](https://doi.org/10.1111/2041-210X.13628) |
| Lobo JM, Jiménez-Valverde A, Real R (2008) AUC: a misleading measure of the performance of predictive distribution models. *Glob Ecol Biogeogr* 17:145–151 | [10.1111/j.1466-8238.2007.00358.x](https://doi.org/10.1111/j.1466-8238.2007.00358.x) |
| Merow C, Smith MJ, Silander JA (2013) A practical guide to MaxEnt for modeling species' distributions. *Ecography* 36:1058–1069 | [10.1111/j.1600-0587.2013.07872.x](https://doi.org/10.1111/j.1600-0587.2013.07872.x) |
| Muscarella R et al. (2014) ENMeval: an R package for conducting spatially independent evaluations and estimating optimal model complexity for Maxent ecological niche models. *Methods Ecol Evol* 5:1198–1205 | [10.1111/2041-210X.12261](https://doi.org/10.1111/2041-210X.12261) |
| Peterson AT, Papeş M, Soberón J (2008) Rethinking receiver operating characteristic analysis applications in ecological niche modeling. *Ecol Modell* 213:63–72 | [10.1016/j.ecolmodel.2007.11.008](https://doi.org/10.1016/j.ecolmodel.2007.11.008) |
| Phillips SJ et al. (2009) Sample selection bias and presence-only distribution models: implications for background and pseudo-absence data. *Ecol Appl* 19:181–197 | [10.1890/07-2153.1](https://doi.org/10.1890/07-2153.1) |
| Phillips SJ, Anderson RP, Dudík M, Schapire RE, Blair ME (2017) Opening the black box: an open-source release of Maxent. *Ecography* 40:887–893 | [10.1111/ecog.03049](https://doi.org/10.1111/ecog.03049) |
| Roberts DR et al. (2017) Cross-validation strategies for data with temporal, spatial, hierarchical, or phylogenetic structure. *Ecography* 40:913–929 | [10.1111/ecog.02881](https://doi.org/10.1111/ecog.02881) |
| Valavi R, Elith J, Lahoz-Monfort JJ, Guillera-Arroita G (2019) blockCV: an R package for generating spatially or environmentally separated folds for k-fold cross-validation of species distribution models. *Methods Ecol Evol* 10:225–232 | [10.1111/2041-210X.13107](https://doi.org/10.1111/2041-210X.13107) |
| Varela S, Anderson RP, García-Valdés R, Fernández-González F (2014) Environmental filters reduce the effects of sampling bias and improve predictions of ecological niche models. *Ecography* 37:1084–1091 | [10.1111/j.1600-0587.2013.00441.x](https://doi.org/10.1111/j.1600-0587.2013.00441.x) |
| Veloz SD (2009) Spatially autocorrelated sampling falsely inflates measures of accuracy for presence-only niche models. *J Biogeogr* 36:2290–2299 | [10.1111/j.1365-2699.2009.02174.x](https://doi.org/10.1111/j.1365-2699.2009.02174.x) |
| Warren DL, Seifert SN (2011) Ecological niche modeling in Maxent: the importance of model complexity and the performance of model selection criteria. *Ecol Appl* 21:335–342 | [10.1890/10-1171.1](https://doi.org/10.1890/10-1171.1) |
| Williams JW, Jackson ST (2007) Novel climates, no-analog communities, and ecological surprises. *Front Ecol Environ* 5:475–482 | [10.1890/070037](https://doi.org/10.1890/070037) |
| Yackulic CB et al. (2013) Presence-only modelling using MAXENT: when can we trust the inferences? *Methods Ecol Evol* 4:236–243 | [10.1111/2041-210x.12004](https://doi.org/10.1111/2041-210x.12004) |
