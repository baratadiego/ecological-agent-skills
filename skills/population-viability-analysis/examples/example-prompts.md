---
skill_id: population-viability-analysis
example_count: 5
---

# Population Viability Analysis — Example Prompts

## Scenario 1: IUCN Criterion E Assessment for an Endangered Antelope

**Context:** 7 years of mark-recapture data for a savanna antelope. Need IUCN listing recommendation.

**Prompt:**
> "I have 7 years of vital rate estimates (adult survival, subadult survival, juvenile survival, fecundity) for a savanna antelope. Build a Lefkovitch matrix, estimate λ and its 95% bootstrap CI, run a stochastic PVA with 1,000 simulations over 100 years, and classify the species under IUCN Criterion E."

**Expected workflow:**
1. `matrix_pva.R` → `lambda_summary.csv` with λ, its bootstrap CI and the generation time
2. Check with the user which elements are fecundity, and the generation time
3. `stochastic_pva.R` with quasi_ext = 1 and `--demographic` (Criterion E is about extinction)
4. Load `iucn_criterion_e.csv` → report qualifying category
5. Run sensitivity analysis → identify most critical vital rate for management

**Key decision points:**
- If λ < 0.95 → calculate MTE; report as urgent
- CR needs P ≥ 0.50 within 10 years or 3 generations, EN ≥ 0.20 within 20 years or 5 generations, VU ≥ 0.10 within 100 years
- `p_se` is simulation error only. For the uncertainty of the rates, rerun with low and high rates and report the range

---

## Scenario 2: Elasticity-Guided Management of a Sea Turtle

**Context:** Leatherback sea turtle at a nesting beach. Limited budget for conservation action. Determine whether protecting adult survival or nest success has higher λ return.

**Prompt:**
> "Build a 5-stage Lefkovitch matrix for leatherback sea turtles using published vital rates (eggs, hatchlings, juveniles, subadults, adults). Compute elasticity for each matrix element and identify whether management should prioritise adult survival (bycatch reduction) or fecundity (nest protection) based on elasticity."

**Expected workflow:**
1. `matrix_pva.R vital_rates.csv outputs/ 250 100 10` (the table needs one row per set of published rates)
2. Load `sensitivity_elasticity.csv` → compare fecundity vs adult survival elasticity
3. Plot `elasticity_heatmap.png` — visualise management targets
4. Change the rates as each action would, rerun, and compare λ
5. Report which action gives the higher Δλ per unit of cost

**Expected finding:** none in advance. Report what the matrix gives; in long-lived species survival usually outweighs fecundity.

---

## Scenario 3: Minimum Viable Population for a Reintroduction

**Context:** Planning a reintroduction of a mountain ungulate to a restored habitat. Need to determine the minimum founding population size to achieve < 10% extinction risk over 50 years.

**Prompt:**
> "Using vital rates from a source population of mountain ungulates, determine the minimum founding population size (N₀) needed to keep P(extinction at 50 years) < 0.10. Run stochastic PVA for N₀ = 20, 50, 100, 200 individuals."

**Expected workflow:**
1. Loop `stochastic_pva.R` for each N₀ (20, 50, 100, 200) with t_max = 50, quasi_ext = 1 and `--demographic`: the threshold must be below N₀
2. Read P at year 50 from each `extinction_curve.csv`
3. Plot P(extinction) vs N₀ with a line at 0.10 (the goal of this project, not an IUCN limit)
4. Identify minimum N₀ where P(extinction) < 0.10

**Key decision points:**
- If minimum N₀ > 200 → assess carrying capacity of release site
- If carrying capacity < minimum viable population → rule out reintroduction

---

## Scenario 4: Catastrophe Modeling for a Wildfire-Prone Species

**Context:** Rare ground-nesting bird in fire-prone ecosystem. Historical records show a major fire every 8–12 years that reduces adult survival by 60% in the fire year.

**Prompt:**
> "I have vital rates for a rare ground-nesting bird. Include a catastrophe module in the stochastic PVA: every 10 years (Poisson-distributed), adult survival drops to 40% of its normal value. Compare P(extinction at 100 yr) with and without catastrophes."

**Expected workflow:**
1. Run baseline stochastic PVA (no catastrophes)
2. Add fire years to the table in the proportion they occur (1 in 10), with adult survival multiplied by 0.40
3. Run with `--method years`, which resamples whole years and so keeps that frequency
4. Compare extinction curves with and without catastrophes
5. Calculate contribution of catastrophes to P(extinction)

---

## Scenario 5: Two-Population Meta-Population PVA

**Context:** Two isolated populations of a tree frog connected by occasional dispersal (5% annual exchange rate). Assess whether dispersal prevents extinction in the smaller population.

**Prompt:**
> "I have vital rates for two isolated tree frog populations (N₁ = 800, N₂ = 120) with 5% annual immigration from pop1 to pop2. Run a two-population stochastic PVA and compare P(extinction of pop2 at 50 yr) with and without dispersal from pop1."

**Expected workflow:**
1. Run single-population PVA for pop2 alone → baseline P(extinction)
2. Add dispersal term: each year, move 5% of each stage of pop1 to pop2: subtract them from pop1 and add them to pop2
3. Re-run with dispersal → compare extinction curves (the scripts have no dispersal: this needs new code, checked against the run without it)
4. Calculate rescue effect: ΔP(extinction) = P_no_dispersal − P_with_dispersal

**Expected finding:** Dispersal rescue effect strongest when pop2 < MVP; diminishes when pop2 is large enough to self-sustain.
