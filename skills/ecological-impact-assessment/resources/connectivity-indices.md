# Connectivity Indices: IIC, PC, ECA, dIIC and dPC

Computed by `scripts/connectivity_metrics.R`. Each patch is a node; the distance between two patches is the straight line
between their edges.

## Definitions

`a` = patch area, `A` = landscape area, sums over all pairs `i, j`, including `i = j`.

| Index | Formula | Notes |
|---|---|---|
| IIC | Σ aᵢaⱼ / (1 + nlᵢⱼ) / A² | `nl` = links on the shortest path. Patches are linked when their distance is at most `--distance` |
| PC | Σ aᵢaⱼ p*ᵢⱼ / A² | `p*` = the highest product of probabilities over all paths, stepping stones included |
| ECA (ha) | √(Σ aᵢaⱼ p*ᵢⱼ) | Area of one continuous patch with the same PC |
| dIIC, dPC (%) | 100 × (index − index without patch k) / index | `A` stays the same when the patch is removed |

Probability of a direct movement: `p = P^(d / D)`, with `D` = `--distance` and `P` = `--probability`.

## Choices

- **Distance and probability go together.** A median dispersal distance has P = 0.5. For a distance that few individuals pass,
  use P = 0.05. For the mean of a negative exponential, use P = 0.368. The choice can change which patch comes first.
- **Patches from a raster:** gaps are multiples of the cell size. In IIC, a distance equal to one of them (90 m with cells of
  30 m) links or separates many patches by a rounding of centimetres. Choose a value between two multiples. PC is not affected.
- **Uncertain distance:** repeat with a low, a medium and a high value, and report whether the order of the patches holds.
- **Landscape area:** IIC and PC are comparable only between landscapes with the same `A`. Without `--landscape_area_ha`
  they are divided by the habitat area, which changes when habitat is lost. dIIC, dPC and ECA do not depend on `A`.
- **Before and after:** use the same distance, probability and landscape area, and compare the change of ECA (%) with the
  change of habitat area (%). A larger loss of ECA means that connectivity fell more than area alone explains.

## Reading dIIC and dPC

- dPC is the share of PC lost if that patch alone disappears. It is not the share that the patch "owns".
- **The sum of dPC is not 100% and not the PC.** It is 100% when no patch is connected to another, and more when they are:
  the link between two patches is lost with either of them, and with the stepping stones that it needs.
- Losing two patches is not the sum of their dPC. Remove both and run the script again: dPC = 100 × (1 − ECA²after / ECA²before).
- An isolated patch has dPC = 100 × a² / ECA², not 0. Most of dPC is often patch area: compare the order with the order by area.
- There are no general thresholds for "critical" or "low" dPC. Use the order within the landscape.

## What it does not do

- **Least-cost paths:** roads, rivers and land use between patches do not count.
- **Circuit theory:** no current flow and no pinch points.
- **Corridor maps:** it ranks patches, not the land between them.
- **Thousands of patches:** 300 patches take about 15 seconds and 1,000 take more than 6 minutes (time grows with the cube). Remove very small patches first, and say so.
- Habitat outside the study area is ignored, so patches near the limit may look less connected than they are.

## Patches from a land-cover raster

```r
library(terra)
p <- patches(rast("landcover.tif") == 3, directions = 8, zeroAsNA = TRUE)   # 3 = habitat class
names(p) <- "patch_id"
writeVector(as.polygons(p), "patches.gpkg")
```

## References

- Pascual-Hortal, L. & Saura, S. (2006). Comparison and development of new graph-based landscape connectivity indices: towards the priorization of habitat patches and corridors for conservation. *Landscape Ecology*, 21, 959–967. (IIC)
- Saura, S. & Pascual-Hortal, L. (2007). A new habitat availability index to integrate connectivity in landscape conservation planning: comparison with existing indices and application to a case study. *Landscape and Urban Planning*, 83, 91–103. (PC)
- Saura, S., Estreguil, C., Mouton, C. & Rodríguez-Freire, M. (2011). Network analysis to assess landscape connectivity trends: application to European forests (1990–2000). *Ecological Indicators*, 11, 407–416. (ECA)
