---
resource_id: matrix-model-guide
skill_id: population-viability-analysis
---

# Population Matrix Model Guide

## Leslie vs Lefkovitch Matrix

| Feature | Leslie matrix | Lefkovitch matrix |
|---------|--------------|------------------|
| Stage definition | Age classes (1, 2, 3, … years) | Life-history stages (juvenile, subadult, adult) |
| Transition type | Survival only, on the sub-diagonal | Growth (sub-diagonal) and stasis (diagonal) |
| Data requirement | Age-specific survival and fecundity | Stage-specific survival, growth, stasis, fecundity |
| Best for | Species with fixed maturation age | Species with variable development time |
| Examples | Birds and mammals of known age | Sea turtles, forest trees, long-lived mammals |

---

## Matrix Structure

### Leslie matrix (3 age classes)

```
A = | F1   F2   F3  |   ← fecundity row (top)
    | P1   0    0   |   ← survival to next age
    | 0    P2   P3  |   ← P3 = survival in the last class (3 years and older)
```

Where:
- Fᵢ = age-specific fecundity (offspring produced per individual in age class i)
- Pᵢ = probability of surviving from age class i to i+1

F1 is fecundity. The scripts take `a_1_1` as stasis, so give the full list: `--fecundity a_1_1,a_1_2,a_1_3`.

### Lefkovitch matrix (juvenile–subadult–adult)

```
A = | Sj   0    F   |   ← Sj = juvenile stasis, F = offspring per adult
    | Gj   Ssa  0   |   ← Gj = juvenile growth, Ssa = subadult stasis
    | 0    Gsa  Sa  |   ← Gsa = subadult growth, Sa = adult survival (stasis)
```

Stasis plus growth of one stage (one column without fecundity) is its survival, so it cannot be above 1.

---

## Computing λ and Sensitivity/Elasticity in R

```r
# 3-stage Lefkovitch matrix; every column without fecundity sums to 1 or less
A <- matrix(c(
  0,    0,    0.8,   # fecundity (adults only)
  0.3,  0.6,  0,     # juvenile growth, subadult stasis
  0,    0.2,  0.9    # subadult growth, adult survival
), nrow = 3, byrow = TRUE)

ev <- eigen(A); i <- which.max(Re(ev$values))
lambda <- Re(ev$values[i])                       # > 1 growth, < 1 decline
w <- abs(Re(ev$vectors[, i])); w <- w / sum(w)   # stable stage distribution
el <- eigen(t(A)); v <- abs(Re(el$vectors[, which.max(Re(el$values))]))   # reproductive value
S <- outer(v, w) / sum(v * w)                    # sensitivity
E <- A * S / lambda                              # elasticity; sums to 1

Fec <- A * (row(A) == 1)                         # fecundity elements
gen_time <- lambda * sum(v * w) / sum(v * (Fec %*% w))   # mean age of parents at the stable stage
```

The package popbio has functions for all of these except this generation time. `matrix_pva.R` does the same as this code.

---

## Interpreting Sensitivity and Elasticity

| Metric | Formula | Interpretation | Management use |
|--------|---------|----------------|---------------|
| Sensitivity | ∂λ/∂aᵢⱼ | Absolute change in λ per unit change in aᵢⱼ | Identifies demographically critical transitions |
| Elasticity | (aᵢⱼ/λ) × ∂λ/∂aᵢⱼ | Proportional change in λ per proportional change in aᵢⱼ | Comparable across transitions; sums to 1 |

**Key elasticity patterns by life history:**

| Life history guild | Highest elasticity usually on |
|-------------------|------------------------------|
| Short-lived, high fecundity | Fecundity (F) and juvenile survival |
| Long-lived, low fecundity | Adult survival (Sa) — protect adults |
| Intermediate | No single rate dominates |

**Rule:** With an adult survival elasticity above 0.5, a 1% change in adult survival changes λ more than a 1% change in all other rates together. This compares equal proportional changes. Survival near 1 can rise only a little, so compare the changes that each action can really produce.

---

## Uncertainty in Vital Rates: Sensitivity Range vs Point Estimate

When fewer than 3 years of data are available:

```r
# Range of λ across the plausible rates, with the matrix A from above
growth <- function(f, sa) { B <- A; B[1, 3] <- f; B[3, 3] <- sa; max(Re(eigen(B)$values)) }
grid <- expand.grid(f = c(0.6, 1.2), sa = c(0.75, 0.90))
range(mapply(growth, grid$f, grid$sa))
```

**Report:** λ = [min, max] (vital rate uncertainty), not a single point estimate.

---

## Pitfalls

- **Stage matrix built from different populations:** Vital rates from captive populations overestimate survival. Always use wild rates or correct for captivity effects.
- **Disconnected stages:** If some stages never lead to the others (e.g., no pathway from stage 1 to stage 3), λ describes only one part of the life cycle, and the result depends on the initial stages. Check the connections.
- **Fertility confusion:** Fecundity in the first row should be the number of stage-1 individuals produced per individual per time step — not clutch size or litter size directly. Account for sex ratio and offspring survival to first census.
- **Time step mismatch:** If survival rates are annual but fecundity is seasonal, standardise all vital rates to the same time step before building the matrix.
- **λ ≈ 1 with wide CI:** A point estimate of λ = 1.01 with uncertainty range [0.92, 1.10] should NOT be reported as "stable population." Report the full range.

---

## References

- Caswell, H. (2001). *Matrix Population Models: Construction, Analysis, and Interpretation* (2nd ed.). Sinauer Associates.
- Morris, W.F. & Doak, D.F. (2002). *Quantitative Conservation Biology*. Sinauer Associates. ISBN: 978-0878935468
- Crouse, D.T., Crowder, L.B. & Caswell, H. (1987). A stage-based population model for loggerhead sea turtles. *Ecology*, 68(5), 1412–1423. DOI: 10.2307/1939225
