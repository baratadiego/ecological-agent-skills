---
skill_id: population-viability-analysis
example_type: full_walkthrough
taxon: African savanna elephant (Loxodonta africana)
region: none (made-up rates)
---

# African Elephant PVA — Full Walkthrough

**The rates are made up to show the method. They are not field data: do not cite the results.** The numbers below are
the real output of the scripts for this table, so the example can be repeated.

## 1. Table of vital rates

Females only, four stages (calf, juvenile, subadult, adult), one row per year. `a_i_j` is the rate from stage j to stage i.
Fecundity counts female calves only. 2004 is a drought year. Save as `vital_rates.csv`:

```csv
year,a_1_1,a_2_1,a_2_2,a_3_2,a_3_3,a_4_3,a_4_4,a_1_3,a_1_4,N
2001,0.45,0.43,0.79,0.15,0.81,0.15,0.965,0.03,0.12,310
2002,0.44,0.42,0.80,0.15,0.80,0.16,0.960,0.02,0.11,316
2003,0.46,0.44,0.79,0.16,0.81,0.16,0.970,0.03,0.13,327
2004,0.25,0.24,0.70,0.13,0.77,0.15,0.920,0.01,0.05,301
2005,0.43,0.42,0.78,0.15,0.80,0.15,0.955,0.02,0.11,304
2006,0.45,0.44,0.79,0.15,0.81,0.16,0.965,0.03,0.12,312
2007,0.46,0.43,0.80,0.15,0.80,0.16,0.960,0.03,0.12,321
2008,0.44,0.43,0.79,0.15,0.81,0.15,0.965,0.02,0.11,328
2009,0.45,0.42,0.79,0.16,0.80,0.16,0.960,0.03,0.12,336
2010,0.46,0.44,0.80,0.15,0.81,0.16,0.970,0.03,0.12,347
```

- Stasis: `a_1_1`, `a_2_2`, `a_3_3`, `a_4_4`. Growth to the next stage: `a_2_1`, `a_3_2`, `a_4_3`. Fecundity: `a_1_3`, `a_1_4`.
- In each year, stasis plus growth of a stage is its survival, so it cannot be above 1 (calves in 2001: 0.45 + 0.43 = 0.88).

## 2. Mean matrix

```bash
Rscript scripts/matrix_pva.R vital_rates.csv outputs/matrix
```

| Result | Value |
|---|---|
| lambda (bootstrap of years, 95% CI) | 1.0035 (0.984–1.017) |
| Generation time | 32.5 years |
| Highest elasticity | `a_4_4`, adult survival: 0.62 |

The interval of lambda includes 1: these data cannot tell growth from decline. The log warns that `a_1_1` is taken as
stasis, which is right here.

## 3. Extinction risk

```bash
Rscript scripts/stochastic_pva.R vital_rates.csv outputs/herd NA 100 5000 1 --demographic --method years
Rscript scripts/stochastic_pva.R vital_rates.csv outputs/small 6 100 5000 1 --demographic --method years
```

`--method years` draws whole observed years, so a drought hits all rates together, here on average once in 10 years.

| Start | P(N <= 1 in 97 years), CR limit 50% | P(N <= 1 in 100 years), EN limit 20%, VU limit 10% | Criterion E |
|---|---|---|---|
| 347 females (last N in the table) | 0.000 | 0.000 | Not met |
| 6 females | 0.342 | 0.349 (SE 0.007) | EN |

- lambda_s is 1.003 in both runs: the difference in risk comes from chance among few individuals.
- 1747 of the 5000 small herds were lost, after 48 years on average. That mean says nothing about the other 3253.
- 0.349 is far from the limits of 0.2 and 0.5. When the log says that a probability is within simulation error of a limit
  (here with 12 females: 0.092, limit 0.1), the category can change with the seed: use more runs, for example 60000.
- "Not met" is about Criterion E only. Criteria A to D can still apply.

## 4. How much more adult mortality can the population take?

```r
vr <- read.csv("vital_rates.csv")
m <- colMeans(vr[grep("^a_", names(vr))])
A <- matrix(0, 4, 4)
for (n in names(m)) { ij <- as.integer(strsplit(n, "_")[[1]][2:3]); A[ij[1], ij[2]] <- m[[n]] }
growth <- function(s) { B <- A; B[4, 4] <- s; max(Re(eigen(B)$values)) }
uniroot(function(s) growth(s) - 1, c(0.7, 0.99), tol = 1e-6)$root   # 0.9536
```

Mean adult survival is 0.959. Growth stops at 0.954, so there is almost no margin for poaching.

## 5. Decision log

```yaml
- skill_id: population-viability-analysis
  decision: "Event = N <= 1 with chance among individuals"
  rationale: "Criterion E is about extinction, not quasi-extinction"
- skill_id: population-viability-analysis
  decision: "Whole observed years are resampled"
  rationale: "A drought lowers all rates in the same year"
- skill_id: population-viability-analysis
  decision: "Generation time computed from the mean matrix (32.5 years)"
  rationale: "No published value was used"
```

Not included: density dependence, inbreeding, catastrophes that are not in the table, and uncertainty of the rates themselves.
