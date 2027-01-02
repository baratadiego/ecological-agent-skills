---
resource_id: extinction-risk-thresholds
skill_id: population-viability-analysis
---

# Extinction Risk Thresholds and IUCN Criterion E

## IUCN Red List Criterion E — Quantitative Analysis

Criterion E uses a PVA to assess extinction risk. All thresholds refer to the probability of extinction within a specified time horizon.

| IUCN Category | Extinction probability | Time horizon |
|---------------|----------------------|--------------|
| Critically Endangered (CR) | ≥ 50% | 10 years or 3 generations (whichever longer, max 100 years) |
| Endangered (EN) | ≥ 20% | 20 years or 5 generations (whichever longer, max 100 years) |
| Vulnerable (VU) | ≥ 10% | 100 years |

**Threshold:** Criterion E is about extinction, when no individual is left. Use a threshold of 1 or 0 individuals with chance among individuals (`--demographic`). A quasi-extinction threshold (for example 50) is reached earlier and more often, so its probability is an upper limit of the extinction probability in the same model. It is a count N, not the effective size Ne. **Document and justify it.**

**Generation time** is the mean age of the parents of the newborn. In a disturbed population use the value before the disturbance.

---

## Minimum Viable Population (MVP) and 50/500 Rule

| Rule | Value | Purpose |
|------|-------|---------|
| Ne = 50 (short-term) | Effective population ≥ 50 | Avoid inbreeding depression over ~5 generations |
| Ne = 500 (long-term) | Effective population ≥ 500 | Maintain adaptive potential indefinitely |
| Ne/N ratio typical range | 0.1–0.5 | Convert effective to census size |

**Example:** If Ne/N = 0.2, then MVP (census) = 500 / 0.2 = 2,500 individuals.

**Caution:** The 50/500 rule is a heuristic about genetic effects. It is not an extinction threshold for Criterion E.

---

## Mean Time to Extinction (MTE) Interpretation

- A mean over the runs that went extinct within the simulated years is always shorter than those years, also for a safe population. Report it with the number of runs it uses.
- The median over all runs (the year when the curve reaches 0.5) has no such problem, but may lie beyond the simulation.
- The spread of the times among runs is not a confidence interval.
- There are no agreed risk classes for MTE. For a category use the probabilities of Criterion E.

---

## Stochastic vs Deterministic Threshold Comparison

| Condition | Recommendation |
|-----------|---------------|
| CV of vital rates < 0.10 | λ of the mean matrix is close to λ_s; extinction risk still needs a stochastic model |
| CV of vital rates 0.10–0.30 | Stochastic PVA recommended |
| CV of vital rates > 0.30 | Report λ_s; λ of the mean matrix is misleading |
| Catastrophic events possible | Include catastrophe years regardless of CV |

The CV limits are rules of thumb of this skill.

**CV calculation:**

```r
# Coefficient of variation for adult survival (example)
Sa_estimates <- c(0.82, 0.79, 0.88, 0.76, 0.85)  # across years
CV_Sa <- sd(Sa_estimates) / mean(Sa_estimates)
cat(sprintf("CV(Sa) = %.3f\n", CV_Sa))
```

---

## Demographic vs Environmental Stochasticity

| Type | Source | Effect on extinction risk | At large N |
|------|--------|--------------------------|-----------|
| Demographic stochasticity | Random individual fates (who dies, who reproduces) | Dominant at small N | Negligible |
| Environmental stochasticity | Year-to-year variation in vital rates | The variance it adds to the growth rate is the same for every N; the risk still falls as N grows, but more slowly than with demographic stochasticity alone | Remains important |
| Catastrophes | Rare events (disease, drought, fire) | Can override all other factors | Matters even at large N |

**Incorporating environmental stochasticity:**

```r
# Draw vital rates from Beta distribution each year
# Beta parameterization: mean = a/(a+b), variance = mean*(1-mean)/(a+b+1)
# The variance must be below mean*(1-mean)

beta_params <- function(mu, sigma2) {
  # sigma2: inter-annual variance
  a <- mu * ((mu * (1 - mu) / sigma2) - 1)
  b <- (1 - mu) * ((mu * (1 - mu) / sigma2) - 1)
  list(shape1 = a, shape2 = b)
}

# Example: adult survival mean = 0.82, variance = 0.01
bp <- beta_params(0.82, 0.01)
Sa_draw <- rbeta(1, bp$shape1, bp$shape2)
```

---

## Reporting Requirements for Criterion E Assessment

A PVA submitted for IUCN Criterion E must document:

1. **Model type:** deterministic/stochastic; software and version
2. **Vital rates:** source, sample size, years of data, CV
3. **Initial population size:** census N, and which individuals it counts
4. **Threshold:** extinction or quasi-extinction, value and justification
5. **Time horizon:** years; generation time used and its source
6. **Uncertainty analysis:** P(ext) over the plausible range of each rate (for example its 95% CI)
7. **Assumptions:** density dependence (yes/no), carrying capacity K
8. **Result:** P(extinction) as a range over plausible rates; simulation error alone is not its uncertainty

---

## Pitfalls

- **Ignoring density dependence:** The error can go both ways. Without a ceiling the population can grow without limit, which makes the risk too low. Without better rates at low density, the risk can be too high.
- **Using mean vital rates for stochastic PVA:** Average rates remove the variance that drives extinction in stochastic models. Always use year-specific rates or CV estimates.
- **Confusing quasi-extinction with extinction:** With a threshold of 50 you estimate the probability of falling to 50, not to 0.
- **Short time series inflating CV:** With only 2–3 years of vital rate data, sampling variance is large. The variance can be far too high or too low.
- **Catastrophe specification without data:** Arbitrary catastrophe rates can dominate PVA results. Document the source of catastrophe frequency and severity parameters.

---

## References

- IUCN Standards and Petitions Committee (2022). *Guidelines for Using the IUCN Red List Categories and Criteria* (version 15.1). IUCN, Gland, Switzerland.
- Shaffer, M.L. (1981). Minimum population sizes for species conservation. *BioScience*, 31(2), 131–134. DOI: 10.2307/1308256
- Brook, B.W., Traill, L.W. & Bradshaw, C.J.A. (2006). Minimum viable population sizes and global extinction risk are unrelated. *Ecology Letters*, 9(4), 375–382. DOI: 10.1111/j.1461-0248.2006.00883.x
- Lande, R. (1993). Risks of population extinction from demographic and environmental stochasticity and random catastrophes. *American Naturalist*, 142(6), 911–927. DOI: 10.1086/285580
