# Worked Example: Ecosystem Services — Atlantic Forest Remnants (São Paulo)

> **No longer covered.** No skill or script of this repository assesses ecosystem services. The usual tool is InVEST.

> **Unverified numbers.** The data and model outputs behind the figures below are not archived in this repository, so they cannot be verified. Treat them as illustrations of the workflow and the output format: do not cite them or use them as reference values.

**Workflow:** none (the former assess-ecosystem-services was removed)  
**System:** Atlantic Forest remnants in São Paulo state  
**Study area:** ~248,000 km² (state of São Paulo)  
**Land cover:** MapBiomas Collection 8, 2022  
**Services assessed:** Carbon storage, erosion control, pollination habitat

---

## Land Cover Summary (São Paulo, 2022)

| Class | Area (Mha) | % of state |
|-------|-----------|-----------|
| Native forest (dense) | 2.41 | 9.7% |
| Secondary forest | 1.18 | 4.8% |
| Savanna / Cerrado | 0.43 | 1.7% |
| Planted pasture | 6.82 | 27.5% |
| Sugarcane | 5.14 | 20.7% |
| Soy / corn | 3.67 | 14.8% |
| Urban | 2.89 | 11.7% |
| Other | 1.89 | 7.6% |

---

## Carbon Storage Results

| Land cover | C stock (MgC/ha) | Total C (MtC) | % of state total |
|-----------|-----------------|--------------|-----------------|
| Dense forest | 178.2 | 429.5 | 61.3% |
| Secondary forest | 68.4 | 80.7 | 11.5% |
| Cerrado | 52.1 | 22.4 | 3.2% |
| Pasture | 18.3 | 124.8 | 17.8% |
| Sugarcane | 12.1 | 62.2 | 8.9% |

Dense forest stores 10× more carbon per hectare than pasture.

---

## Erosion Control (RUSLE C-factor approach)

| Land cover | C-factor | Avoided erosion (t/ha/yr) | % erosion service |
|-----------|---------|--------------------------|------------------|
| Dense forest | 0.0001 | 18.4 | 38.2% |
| Secondary forest | 0.005 | 17.9 | 18.6% |
| Cerrado | 0.01 | 17.4 | 6.7% |
| Pasture | 0.15 | 16.2 | 28.4% |

---

## Pollination Habitat Index

| Land cover | Pollination index | Total area × index |
|-----------|----------------|--------------------|
| Dense forest | 1.00 | 24,100 km² |
| Secondary forest | 0.85 | 10,030 km² |
| Cerrado | 0.75 | 3,225 km² |
| Pasture | 0.20 | 13,640 km² |
| Sugarcane | 0.10 | 5,140 km² |

---

## Trade-off Analysis (Spearman correlations, class-level)

| Service pair | ρ | Relationship |
|-------------|---|-------------|
| Carbon × Erosion control | 0.92 | **Strong synergy** |
| Carbon × Pollination | 0.89 | **Strong synergy** |
| Erosion × Pollination | 0.84 | **Synergy** |
| Forest × Agricultural productivity | -0.78 | **Trade-off** |

All three services are strongly synergistic — native vegetation provides carbon, erosion control, AND pollination habitat simultaneously, with no trade-offs among these services.

---

## Key Recommendation

Restoring 500,000 ha of secondary forest in the highest-priority areas (currently degraded pasture adjacent to forest remnants) would generate an estimated:
- +34.2 MtC additional carbon stock
- +8.95 million t/yr erosion avoided
- +425,000 km² (weighted) additional pollination habitat

At a 3% social discount rate, the net present value of these services exceeds the opportunity cost of land conversion in 78% of priority parcels.
