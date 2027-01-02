# Occupancy Study Design Reference

## Minimum Survey Requirements

### Rule of Thumb
- **Sites:** ≥ 30 sites (≥ 50 recommended for covariate estimation)
- **Surveys per site:** ≥ 3 repeat visits within a closed season
- **Detection probability:** If p > 0.3, fewer sites needed; if p < 0.1, many more required

### Sites for a Target Precision of ψ

Constant ψ and p, no covariates, large-sample variance
([MacKenzie & Royle 2005](https://doi.org/10.1111/j.1365-2664.2005.01098.x)):

| ψ (occupancy) | p (detection) | Surveys/site | Sites, SE = 0.10 | Sites, SE = 0.05 | Sites, SE = 25% of ψ |
|---|---|---|---|---|---|
| 0.5 | 0.5 | 3 | 38 | 150 | 24 |
| 0.5 | 0.3 | 5 | 43 | 172 | 28 |
| 0.3 | 0.5 | 3 | 29 | 114 | 51 |
| 0.3 | 0.3 | 5 | 32 | 127 | 57 |
| 0.1 | 0.5 | 3 | 12 | 46 | 184 |
| 0.1 | 0.3 | 5 | 13 | 51 | 201 |

For other values, with p* = 1 − (1 − p)^K:

sites = ψ / SE² × [(1 − ψ) + (1 − p*) / (p* − K p (1 − p)^(K−1))]

- For a rare species use the last column: a SE of 0.10 says nothing about a ψ of 0.1
- Below about 30 sites the formula is too optimistic. Covariates need more sites
- Power to detect a change in ψ needs its own calculation:
  [Guillera-Arroita & Lahoz-Monfort 2012](https://doi.org/10.1111/j.2041-210X.2012.00225.x)

### Confirming Absence
Minimum surveys to confirm absence with confidence 1−α:

K ≥ log(α) / log(1 − p)

Example: p = 0.3, α = 0.05 → K ≥ log(0.05)/log(0.7) ≈ 8.4 → 9 surveys

## Closure Assumption

The population must be **closed** (no births, deaths, immigration, emigration) within a season. Practical guidelines:
- Mammals: typically 1–4 weeks per season
- Birds (breeding): 2–6 weeks
- Amphibians (breeding): days to 2 weeks
- If closure is uncertain: use dynamic (multi-season) model or robust design

## Common Protocols by Taxa

| Taxa | Protocol | Primary p covariate |
|------|---------|-------------------|
| Large mammals | Camera trap | Trap-nights (effort) |
| Birds | Point count | Observer, time of day |
| Amphibians | Acoustic survey | Temperature, rainfall |
| Reptiles | Visual encounter | Temperature, time of day |
| Bats | Acoustic detector | Night, temperature |
| Plants | Plot survey | Surveyor, season |
