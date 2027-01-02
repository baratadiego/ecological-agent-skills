---
resource_id: sensitivity-elasticity-reference
skill_id: population-viability-analysis
---

# Sensitivity and Elasticity Analysis Reference

## Definitions

| Term | Symbol | Formula | Units |
|------|--------|---------|-------|
| Sensitivity | S_ij | ∂λ/∂a_ij | λ per matrix element unit |
| Elasticity | E_ij | (a_ij/λ) × ∂λ/∂a_ij | dimensionless proportion |
| Lower-level sensitivity | ∂λ/∂θ | chain rule via vital rates | λ per vital rate unit |
| LTRE contribution | c_ij | (a_ij treated − a_ij control) × s_ij of the midpoint matrix | Part of Δλ |

---

## Life Table Response Experiment (LTRE)

LTRE partitions the observed difference in λ between two treatments (or populations) into contributions from each matrix element:

```r
# lambda, sensitivity and elasticity: from popbio, or the base R lines in matrix-model-guide.md
suppressPackageStartupMessages(library(popbio))

# Two population matrices
A_control <- matrix(c(0, 0, 1.2, 0.25, 0.55, 0, 0, 0.30, 0.85),
                    nrow = 3, byrow = TRUE)
A_treat   <- matrix(c(0, 0, 0.9, 0.20, 0.50, 0, 0, 0.25, 0.80),
                    nrow = 3, byrow = TRUE)

lambda_c <- lambda(A_control)
lambda_t <- lambda(A_treat)
cat(sprintf("λ control = %.4f, λ treatment = %.4f, Δλ = %.4f\n",
            lambda_c, lambda_t, lambda_t - lambda_c))

# Midpoint matrix and its sensitivity
A_mid <- (A_control + A_treat) / 2
S_mid <- sensitivity(A_mid)

# LTRE contributions
LTRE_contrib <- (A_treat - A_control) * S_mid
cat("LTRE contributions:\n"); print(round(LTRE_contrib, 4))
cat(sprintf("Sum of contributions: %.4f (should ≈ Δλ = %.4f)\n",
            sum(LTRE_contrib), lambda_t - lambda_c))
```

---

## Prospective vs Retrospective Analysis

| Analysis type | Question answered | Method |
|---------------|------------------|--------|
| Prospective (sensitivity/elasticity) | Which vital rates, if changed, would most change λ? | Eigenvalue derivatives |
| Retrospective (LTRE) | Which vital rates actually caused observed λ differences? | Observed differences × sensitivities |

**Key distinction:** A vital rate may have high elasticity (prospective) but contribute little to observed population differences (retrospective) if it varies little among populations or years.

---

## Stochastic Sensitivity (Stochastic Elasticity)

When rates vary between years, change one element a little in every year and see how log λ_s changes. Use the same order of
years for both runs; otherwise simulation error hides the small difference.

```r
# A_list: one matrix per year. Returns the proportional change of λ_s per proportional change of each element.
stoch_elasticity <- function(A_list, steps = 20000, burn = 200, delta = 1e-3) {
  years <- sample(length(A_list), steps, replace = TRUE)       # the same years for all runs
  log_lambda_s <- function(mats) {
    n <- rep(1, nrow(mats[[1]])); logs <- numeric(steps)
    for (t in seq_len(steps)) {
      n <- mats[[years[t]]] %*% n
      logs[t] <- log(sum(n)); n <- n / sum(n)                  # rescale each year: no overflow
    }
    mean(logs[-seq_len(burn)])
  }
  base <- log_lambda_s(A_list)
  E <- 0 * A_list[[1]]
  for (k in which(Reduce(`+`, A_list) > 0)) {
    E[k] <- (log_lambda_s(lapply(A_list, function(A) { A[k] <- A[k] * (1 + delta); A })) - base) / delta
  }
  E                                                            # sums to about 1
}
```

---

## Common Elasticity Patterns

- Long-lived species that breed slowly: adult survival usually has the highest elasticity.
- Short-lived species that breed early: fecundity and juvenile survival have more weight.

This is a tendency, not a rule. Compute the elasticities of the matrix at hand; do not take values from other species.

---

## Management Implications of Elasticity

```r
E <- elasticity(A)   # A: the mean matrix

# Which life stage should managers prioritise?
stage_names <- c("Juvenile", "Subadult", "Adult")

# Column sums of E = elasticity of λ to all rates of each stage, fecundity included
col_sums <- colSums(E)
names(col_sums) <- stage_names
cat("Elasticity to transitions FROM each stage:\n")
print(round(col_sums, 4))

# Row sums = elasticity of λ to transitions INTO each stage; for every stage equal to the column sum
row_sums <- rowSums(E)
names(row_sums) <- stage_names
cat("Elasticity to transitions INTO each stage:\n")
print(round(row_sums, 4))

# Fecundity vs survival tradeoff
fec <- row(A) == 1 & col(A) > 1   # set to your fecundity elements; a_1_1 is often stasis
fec_el  <- sum(E[fec])
surv_el <- sum(E[!fec])
cat(sprintf("Fecundity elasticity total: %.3f\n", fec_el))
cat(sprintf("Survival elasticity total: %.3f\n", surv_el))
```

---

## Uncertainty Propagation in Sensitivity Analysis

```r
# Bootstrap confidence intervals on elasticities
# Assumes you have multiple annual matrices
bootstrap_elasticity <- function(A_list, n_boot = 1000) {
  boot_E <- replicate(n_boot, {
    A_boot <- Reduce("+", sample(A_list, length(A_list), replace = TRUE)) /
              length(A_list)
    elasticity(A_boot)
  }, simplify = FALSE)
  # 95% CI for each element
  E_lower <- apply(simplify2array(boot_E), c(1, 2), quantile, 0.025)
  E_upper <- apply(simplify2array(boot_E), c(1, 2), quantile, 0.975)
  list(lower = E_lower, upper = E_upper)
}
```

---

## Pitfalls

- **Reporting sensitivities for fecundity and survival on same scale:** Fecundity is unbounded (can be 0, 1, 10, 100 offspring) while survival is bounded [0, 1]. Sensitivities are not directly comparable; always interpret elasticities (proportional) for cross-element comparison.
- **Interpreting elasticity as management priority without feasibility:** High elasticity on adult survival does not mean managers CAN improve adult survival. Always overlay feasibility (budget, methods, political will).
- **LTRE with non-additive contributions:** When A_control and A_treat differ by large amounts, the linear midpoint approximation breaks down. Compare the sum of the contributions with the real Δλ; if they differ much, recompute λ changing one rate at a time.
- **Elasticity changes with environmental context:** Elasticities are properties of the matrix, which changes with environment. Report elasticities for the average matrix AND across observed range of environmental variation.

---

## References

- de Kroon, H., van Groenendael, J. & Ehrlén, J. (2000). Elasticities: a review of methods and model limitations. *Ecology*, 81(3), 607–618. DOI: 10.1890/0012-9658(2000)081[0607:EAROMA]2.0.CO;2
- Caswell, H. (2000). Prospective and retrospective perturbation analyses: their roles in conservation biology. *Ecology*, 81(3), 619–627. DOI: 10.1890/0012-9658(2000)081[0619:PARPAT]2.0.CO;2
- Tuljapurkar, S., Horvitz, C.C. & Pascarella, J.B. (2003). The many growth rates and elasticities of populations in random environments. *American Naturalist*, 162(4), 489–502. DOI: 10.1086/378648
