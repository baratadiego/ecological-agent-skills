---
name: biostatistics-workbench
description: "Runs frequentist statistical analyses including GLMs, GLMMs, model selection, assumption diagnostics, and trend tests of time series for ecological data. Use this skill when the user needs statistical tests, linear or mixed models, ANOVA, effect sizes, confidence intervals, AIC-based model selection, residual diagnostics, overdispersion checks, regression analysis, p-value interpretation, normality tests, or hypothesis testing on ecological datasets, and for trends over time: Mann-Kendall, seasonal Kendall, Sen slope, autocorrelation, or monthly anomalies of NDVI, rainfall, temperature or abundance."
skill_version: 2.0.0
maturity: core
---

# Skill: biostatistics-workbench

**Domain:** Hypothesis testing · GLM/GLMM · Assumptions · Effect sizes · CIs · Trends  
**Phase:** 1 — Foundation  
**Used by:** assess-ecological-impact, analyze-environmental-change, analyze-community-structure, produce-technical-report

---

## Purpose

Guides the agent through the selection, execution, and interpretation of statistical methods appropriate for ecological data. Covers classical tests, generalised linear models, mixed models, assumption diagnostics, effect size estimation, model selection, and trends in time series.

---

## When to Invoke

- Choosing a statistical test for a specific research question and data structure
- Fitting GLM or GLMM with ecological response variables
- Checking distributional assumptions (normality, homoscedasticity, independence)
- Reporting effect sizes and confidence intervals
- Performing model selection (AIC, LRT, cross-validation)
- Testing whether a series rises or falls over the years, at one or many sites, and finding values unusual for their season

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Response variable(s) | Numeric or count vector | Yes |
| Predictor variable(s) | Numeric, categorical, or both | Yes |
| Random effects structure (if any) | Description or formula | Conditional |
| Study design description | Text | Recommended |
| Time series, for trends | CSV with `date` (YYYY-MM-DD, YYYY-MM or YYYY), a value column and, for several series, a site column; at most one row per period and site | For trends |

---

## Outputs

The first six files are written by both GLM scripts, the next three by `trend_analysis.py`; `stats_report.md` is written by the agent.

| Output | Description |
|--------|-------------|
| `model_selection.csv` | One row per candidate, best first: AIC, AICc, number of parameters, ΔAIC, ΔAICc, Akaike weight (from AICc), NB dispersion `alpha`, and `random_sd` with `--random` |
| `effect_sizes.csv` | Every coefficient of every candidate (`best` marks the selected one): estimate on the link scale, SE, p, Wald 95% CI, change per SD of the predictor, and the effect size with its CI |
| `vif.csv` | Variance inflation factor per predictor (generalised for categories) |
| `diagnostics.csv` | Best model: Pearson dispersion, observed and expected zeros, largest Cook's distance, residual tests. With `--random`: only the zeros and the residual tests |
| `diagnostics_{model}.png` | Best model: quantile residuals against fitted values, and their QQ plot |
| `best_model_summary.txt` | Best model as printed by statsmodels or R |
| `trend_results.csv` | One row per site: n, gaps, S, tau-b, z and p (raw and corrected for autocorrelation), `p_fdr` over the sites, AR(1) coefficient, variance inflation, Sen slope per year with 95% CI, method, and a note with problems |
| `anomalies.csv` | One row per value: mean and SD of the same season in the baseline years, difference and z |
| `trend_plot.png` | Series, Sen slope and values with \|z\| > 2, for the first 12 sites |
| `stats_report.md` | Plain-language interpretation of results (written by the agent) |

---

## Steps

### 1. Define the Research Question and Data Structure
- Clarify the response variable type: continuous, count, binary, proportion, ordinal
- Clarify the predictor types: fixed categorical, fixed continuous, random grouping
- Identify the sampling design: independent, nested, repeated measures, spatial

### 2. Select the Appropriate Method

| Response | Distribution | Recommended model |
|----------|-------------|------------------|
| Continuous, normal residuals | Gaussian | LM / LMM |
| Continuous, positive and skewed | Log-normal, Gamma | GLM Gamma / LM on log |
| Count, variance equal to the mean | Poisson | GLM Poisson |
| Count, overdispersed | Negative binomial | GLM NB |
| Count, more zeros than the fitted NB expects | ZIP / ZINB | Zero-inflated model |
| Binary (0/1) | Binomial | GLM logistic |
| Proportion from counts (k of n) | Binomial | GLM logistic with `cbind(k, n - k)` |
| Proportion, continuous (0–1, exclusive) | Beta | Beta regression |
| Ordinal | Ordered | Proportional odds model |
| One value per year, month or quarter: trend over time | None | (Seasonal) Kendall test and Sen slope: `trend_analysis.py` |

The distribution refers to the residuals of the model, not to the raw response. The scripts fit only the Gaussian,
negative binomial and 0/1 binomial models. For the others, and for interactions, write the code.
Measurements in whole numbers (such as mass in grams) look like counts to the scripts: use `--family gaussian`.

For a trend, read `resources/trend-rules.md` and then:
- Set `--period` to the values per year (12 for monthly): each month is then compared only with itself, or the annual
  cycle would hide the trend
- With several sites use `--site` and report `p_fdr`; with one site report `p_corrected`. Never report `p_raw` alone
- Read `note`: in short, persistent series the corrected test still finds too many trends
- For trends with covariates, or a change after an event, fit a model instead. The script finds no breakpoints or recovery times: use the R package `bfast`

Steps 3 to 7 are for the regression models.

### 3. Check Assumptions Before Fitting
- Collinearity: read `vif.csv` (flag VIF > 5; critical > 10). For a quadratic effect (x and x^2), subtract the mean of x
  before squaring: the fit is the same and the coefficient of x has a meaning
- Sample size adequacy: events-per-variable rule (EPV ≥ 10 for logistic; the rarer of 0 and 1 counts as the event)
- Independence: confirm no pseudoreplication; identify random effects structure

### 4. Fit Model(s)
- Fit the global model first
- Fit a set of candidate models based on a priori hypotheses. The default set is nested in the order of `--predictors`
  (null, a, a + b, ...), so that order changes which models are compared. Use `--candidates all` when it has no meaning
- Avoid purely data-driven stepwise selection; document candidate model rationale
- Use `--random` in the R script when rows repeat inside sites, years or individuals

### 5. Check Assumptions After Fitting
- Read the warnings in the log and `diagnostics.csv`, and look at the plot
- Quantile residuals must follow the normal line and show no trend or change in spread. Pearson residuals of 0/1 data
  or small counts are not normal even when the model is right
- Pearson dispersion near 1; Cook's distance below 1; zeros near the expected number. The first two are not given with
  `--random`: the fitted group effects absorb part of the residual variation, so a dispersion below 1 is normal there. For
  the same reason the QQ line can be less steep; check that it is straight, or use `DHARMa` on the `glmmTMB` model
- Plot the residuals against each numeric predictor, and check spatial or temporal correlation (agent)

### 6. Model Selection
- Models are ranked by AICc, which is close to AIC in large samples. Compare only models fitted to the same rows
- Report ΔAICc and Akaike weights; models within 2 units are about equally supported
- AIC selects a useless predictor in about 16% of samples, for each predictor tried: selection is not a test
- Avoid selecting models based on p-value alone

### 7. Report Effect Sizes and CIs
- `effect_size` is the odds ratio (0/1), the rate ratio (counts) per unit of the predictor, or the standardised
  coefficient (Gaussian; for a category, the difference in SD of the response)
- Use `estimate_per_sd` to compare predictors
- The CI are Wald intervals: normal for 0/1 and counts, Student t for Gaussian. With `--random`, the t of a Gaussian model
  has the degrees of freedom of `nlme`: about the number of groups for a predictor that is constant within the groups, about
  rows minus groups for the others. With few groups these intervals are still somewhat too narrow.
  In small or unbalanced logistic data prefer profile likelihood (`confint()` of a `glm` in R)
- The CI of a selected model ignore the selection and are too narrow. Report the full model when inference is the goal
- A row with the note `separation` has no finite estimate: merge levels or use a penalised (Firth) model

### 8. Generate Outputs
- The scripts write the tables, the plot and the summary
- The agent writes `stats_report.md` with plain-language interpretation

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `python scripts/glm_pipeline.py <data_csv> <response_var> <output_dir> [--predictors a,b,c] [--candidates nested\|all] [--family auto\|gaussian]` | Candidate GLMs ranked by AICc, with effect sizes, 95% CI, VIF and residual checks. Family chosen from the response: binomial (0/1), negative binomial (counts) or Gaussian | `model_selection.csv`, `effect_sizes.csv`, `vif.csv`, `diagnostics.csv`, `best_model_summary.txt`, `diagnostics_{model}.png` |
| `Rscript scripts/glm_pipeline.R <data_csv> <response_var> <output_dir> [--predictors a,b,c] [--candidates nested\|all] [--family auto\|gaussian] [--random group]` | The same analysis with the same numbers, plus a random intercept for one grouping column | The same files; with `--random`, the deviance is empty and `diagnostics.csv` has no Pearson dispersion or Cook's distance |
| `python scripts/trend_analysis.py <data_csv> <output_dir> --value column --period 1\|2\|3\|4\|6\|12\|23 [--site column] [--baseline first_year-last_year]` | Kendall test (seasonal when `--period` is above 1) corrected for autocorrelation, Sen slope per year, and anomalies against the same season. 23 is for 16-day composites. Stops on two values in one period, and on dates or numbers it cannot read | `trend_results.csv`, `anomalies.csv`, `trend_plot.png` |

The CSV must be UTF-8, with a comma between columns and a point in decimals. Spaces around names and values are removed.
In the GLM scripts, text and TRUE/FALSE columns are categories, with the first level in alphabetical order as the reference. Numeric columns
have a linear effect. Rows with a missing value in any column used leave every model, and the log says how many. Missing
means an empty cell, `NA`, `N/A`, `NaN` or `NULL`; `None` is kept as a category. A text column where most values occur
once is refused as an identifier. AIC counts the coefficients, plus one for the dispersion (negative binomial, Gaussian)
and one for the random intercept. The randomised residuals of count and 0/1 models use a different random number
generator in R and Python, so only their p-values in `diagnostics.csv` differ.

---

## Decision Points

- Response variable distribution and link function
- Random effects structure and rationale
- Candidate model set and justification
- Model selection criterion used
- Effect size metric chosen
- For trends: values per year, first and last year, baseline years of the anomalies

---

## Tools and Libraries

**Scripts:** `statsmodels` (GLM only), `scipy`, `matplotlib` (Python); `MASS`, and `glmmTMB` for `--random` (R)  
**Other analyses:** `lme4`, `DHARMa`, `emmeans`, `performance`, `effectsize`, `betareg` (R); `pingouin` (Python)

---

## Resources

- `resources/test-selection-guide.md` — flowchart for test selection
- `resources/glm-family-link-reference.md` — GLM family and link function guide
- `resources/effect-size-reference.md` — which effect size to report per test
- `resources/trend-rules.md` — trends: preparation, method, measured false positive rates
- `examples/example-prompts.md` — example requests

---

## Notes

- Never report p-values without effect sizes
- Multiple comparisons: apply Bonferroni or FDR correction when testing many hypotheses
- Overdispersion in Poisson models must always be checked (dispersion parameter)
