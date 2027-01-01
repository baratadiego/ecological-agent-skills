---
name: population-viability-analysis
description: "Builds matrix population models (Leslie/Lefkovitch) and runs stochastic PVA simulations to assess extinction risk and IUCN criteria. Use this skill when the user mentions PVA, population viability, lambda growth rate, Leslie or Lefkovitch matrices, quasi-extinction thresholds, elasticity or sensitivity analysis, stochastic population projections, minimum viable population (MVP), or IUCN Criterion E assessment."
skill_version: 2.0.0
maturity: core
---

# Skill: population-viability-analysis

**Domain:** PVA · Leslie matrix · Environmental and demographic stochasticity · Extinction risk · IUCN criteria  
**Used by:** run-population-viability

---

## Purpose

Guides the agent through population viability analysis using deterministic matrix models and stochastic simulations. Covers construction of Leslie or Lefkovitch stage-structured matrices, computation of population growth rate (λ), sensitivity and elasticity analysis, stochastic projection with variation between years (and, as an option, chance among individuals), and estimation of extinction or quasi-extinction probability for IUCN Criterion E.

---

## When to Invoke

Invoke this skill when:

- The user requests a population viability analysis or extinction risk assessment
- A Leslie or Lefkovitch matrix must be built from vital rate data
- Population growth rate (λ) and its sensitivity to demographic parameters are needed
- Stochastic population projections are requested with extinction probability curves
- IUCN Criterion E must be evaluated (the scripts do not evaluate Criteria A–D)

**trigger_keywords:** `PVA`, `population viability`, `extinction risk`, `minimum viable population`, `Leslie matrix`, `Lefkovitch matrix`, `population projection`, `lambda`, `demographic analysis`, `IUCN criterion`, `quasi-extinction`, `stochastic simulation`, `vital rates`, `survival rate`, `fecundity`

---

## Inputs

| Input | Format | Required |
|---|---|---|
| Vital rates: one row per year (the time step), columns `a_i_j` = rate from stage j to stage i; absent elements are 0 | CSV UTF-8, commas between columns, decimal point | Required |
| Column `year`: a different number in every row, no summary rows. Without it, the rows are taken in file order | In the same CSV | Needed when N is taken from the table |
| Initial population size: column `N` or `population_N` (value of the latest year that has one) or `n_init` | Integer | Required for the stochastic analysis |
| Which elements are fecundity (`--fecundity`, the full list: it replaces the default) | List | When they are not row 1 without `a_1_1` |
| Generation time in years (`--gen_time`) | Number | Recommended; else computed from the mean matrix |
| Projection years, number of runs, threshold | Integers (100, 1000, 50) | Optional |

N, the threshold and the matrix must count the same individuals (for example females only).

---

## Outputs

| Output | Description |
|---|---|
| `lambda_summary.csv` | λ with 95% CI (bootstrap of years), doubling or halving time, generation time |
| `stable_stage.csv` | Stable stage distribution and reproductive value (stage 1 = 1) |
| `sensitivity_elasticity.csv` | ∂λ/∂a_ij and elasticity of each element |
| `vital_rate_cv.csv` | Mean, SD and CV of each element (R) |
| `stochastic_pva_results.csv` | Probability within `t_max`, time to the event, stochastic growth rate λ_s, category, settings |
| `extinction_curve.csv` | P(N has reached the threshold) by year |
| `iucn_criterion_e.csv` | Horizon, probability, simulation error and limit of CR, EN and VU |
| `trajectory_plot.png`, `extinction_curve.png`, `pva_trajectories.png`, `elasticity_heatmap.png` | Plots |

How to read `stochastic_pva_results.csv`:

- `mte_mean_yr` and `mte_median_yr` use only the `mte_runs_used` runs that reached the threshold within `t_max`. They are not the
  expected time for the population. `mte_CI_*` is the range of 95% of those runs, not a confidence interval.
- `median_time_all_runs_yr` is the year in which half of all runs have reached the threshold; `NA` if later than `t_max`.
- `iucn_category` = `Not met` means that Criterion E is not met. It does not mean Least Concern: Criteria A–D may apply.

---

## Steps

1. **Build the table of rates**
   One row per year. Stasis plus growth out of a stage is its survival and cannot be above 1; the scripts stop if it is.
   Fecundity is the number of stage-1 individuals at the next census per individual now, not clutch size.
   Ask the user which elements are fecundity. `a_1_1` is taken as stasis unless it is listed in `--fecundity`
   (age-structured models that breed in the first class need this).
   Give the full list, for example `--fecundity a_1_1,a_1_2`. Check the list of elements in the log: a column with another name is not a rate. Document stage boundaries in `decision_log.md`.

2. **Mean matrix** *(`matrix_pva.R`, or `pva_analysis.py`)*
   λ, its CI from resampled years, stable stage, sensitivity, elasticity, generation time.
   λ < 1: the mean matrix predicts decline. If the CI includes 1, the data cannot tell growth from decline.
   Elasticity shows which rate moves λ most in proportion; whether managers can change that rate is a separate question.

3. **Choose the event and the generation time**
   - For IUCN Criterion E use `quasi_ext` = 1 with `--demographic` (or 0, the last individual). Criterion E is about extinction.
   - The default of 50 is quasi-extinction. It is more likely than extinction, so a category from it is an upper limit: say so.
   - Use a published generation time when there is one (`--gen_time`): it sets the CR and EN horizons. Otherwise the scripts use
     the mean age of parents at the stable stage, T = λ v'w / (v'Fw), with F the fecundity elements of the mean matrix.

4. **Stochastic simulation** *(`stochastic_pva.R`, or `pva_analysis.py`)*
   Each year of each run gets new rates.
   - `--method draws` (default): independent Beta (survival) and lognormal (fecundity) draws with the observed mean and variance.
     If survival out of a stage exceeds 1, it is rescaled to 1 and the log says how often.
   - `--method years`: a whole observed year is drawn, which keeps the correlations between rates. Prefer it when good and bad
     years affect all rates and there are about 10 years or more; it cannot give a year worse than those observed.
   - λ_s comes from a separate long run without threshold, so it includes the runs that would have gone extinct.

5. **Criterion E**
   | Category | Probability of extinction | Within |
   |---|---|---|
   | CR | ≥ 50% | 10 years or 3 generations, the longer, at most 100 years |
   | EN | ≥ 20% | 20 years or 5 generations, the longer, at most 100 years |
   | VU | ≥ 10% | 100 years |

   The scripts always simulate at least 100 years, so a short `t_max` does not change the category.
   If the log says that a probability is within simulation error of a limit, increase `n_sim`.

6. **Uncertainty and report**
   Simulation error (`p_se`) is only part of the uncertainty. Repeat with plausible low and high rates and report the range
   of the probability. Record sources of the rates, threshold, generation time, method and seed in `decision_log.md`.

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `Rscript scripts/matrix_pva.R <vital_rates_csv> <output_dir> [n_init] [t_max] [quasi_ext] [--seed 42] [--fecundity a_1_2,a_1_3]` | Mean matrix: λ with CI, stable stage, sensitivity, elasticity, generation time | `lambda_summary.csv`, `stable_stage.csv`, `sensitivity_elasticity.csv`, `vital_rate_cv.csv`, `elasticity_heatmap.png`, `pva_trajectories.png` |
| `Rscript scripts/stochastic_pva.R <vital_rates_csv> <output_dir> [n_init] [t_max] [n_sim] [quasi_ext] [--gen_time G] [--seed 42] [--fecundity a_1_2,a_1_3] [--method draws] [--demographic]` | Stochastic simulation and IUCN Criterion E | `stochastic_pva_results.csv`, `extinction_curve.csv`, `iucn_criterion_e.csv`, `extinction_curve.png`, `trajectory_plot.png` |
| `python scripts/pva_analysis.py <vital_rates_csv> <output_dir> [--n_init N] [--t_max 100] [--n_sim 1000] [--quasi_ext 50] [--gen_time G] [--seed 42] [--fecundity a_1_2,a_1_3] [--method draws] [--demographic]` | Both analyses in Python, same methods | `lambda_summary.csv`, `stable_stage.csv`, `sensitivity_elasticity.csv`, `stochastic_pva_results.csv`, `extinction_curve.csv`, `iucn_criterion_e.csv`, `trajectory_plot.png` |

In the R scripts, write `NA` for a positional argument to keep its default, for example `stochastic_pva.R rates.csv out NA 100 5000 1 --demographic`.

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|---|---|---|
| 1 year of rates | Variation between years unknown | Only the matrix analysis; the stochastic part stops |
| 2 to 4 years | Variance very uncertain | Do not report one probability; show a range over plausible rates and variances |
| Start size at or below the threshold | The event has already happened (the scripts stop) | Use a lower threshold |
| Start size or threshold below about 50–100 | Chance among individuals matters | Add `--demographic` |
| CV of a rate > 0.30 | Strong variation between years | λ of the mean matrix is too optimistic; report λ_s |
| Log says that the life cycle is not connected | A stage never leads to reproduction, or λ is only its survival | Leave out the post-reproductive stage, and do not count it in N |
| CI of λ includes 1 | Growth and decline are both possible | Report both; do not claim stability |
| Log reports rescaled survival in many years | The draws do not fit the data | Use `--method years` |

---

## Key Decisions to Document

Record the following in `decision_log.md` after running this skill:

- Source of vital rate estimates (literature, field data, expert elicitation) and associated uncertainty
- Choice of Leslie vs. Lefkovitch structure and age/stage class boundaries
- Extinction or quasi-extinction threshold (a count N, not the effective size Ne) and its justification
- Elements treated as fecundity, and the generation time and its source
- Method of drawing the rates (`draws` or `years`), `--demographic`, seed
- Whether IUCN criterion E classification was performed and the result

---

## Tools and Libraries

**R**
```r
suppressPackageStartupMessages(library(ggplot2))   # plots; the matrix analysis uses base R
```

**Python**
```python
import numpy as np               # eigenvalues, simulation
import pandas as pd              # tables
import matplotlib.pyplot as plt  # plots
```

---

## Resources

- [`skills/population-viability-analysis/resources/matrix-model-guide.md`](resources/matrix-model-guide.md) — Leslie vs. Lefkovitch matrices, λ computation, sensitivity and elasticity reference table
- [`skills/population-viability-analysis/resources/extinction-risk-thresholds.md`](resources/extinction-risk-thresholds.md) — IUCN Criterion E, extinction and quasi-extinction thresholds, MVP
- [`skills/population-viability-analysis/resources/sensitivity-elasticity-reference.md`](resources/sensitivity-elasticity-reference.md) — LTRE, stochastic elasticity, management implications

---

## Notes

- **λ of the mean matrix is not the long-run growth rate:** When rates vary between years, the long-run growth rate λ_s is lower than λ if the years are independent.
- **Not in the model:** density dependence, carrying capacity, Allee effects, inbreeding, trends in the rates, correlation between consecutive years, and catastrophes that are not in the table. A population with a low ceiling has a higher risk than the scripts report.
- **The observed variance includes sampling error:** Rates estimated from few individuals vary more than the true rates, which makes the risk too high. Use variance corrected for sampling when the user has it.
- **The start is at the stable stage distribution.** A released or disturbed population can differ from it for years.
- **The bootstrap CI of λ is too narrow with few years** (about 10 or less), and it leaves out the sampling error within years.
- **Do not extrapolate far beyond the data:** 5 years of rates say little about 100 years. State this limit in the report.
