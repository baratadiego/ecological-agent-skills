# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Two analysis tasks on simulated data. The true answer is known, so code can score the result.

Each task has a prompt, make(folder, seed), which writes the data and returns the truth, and
score(folder, truth), which returns one entry per check: {"passed": bool, "detail": str}.
The truth is never written to the folder in which the agent works.
"""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd


def logistic(x):
    return 1 / (1 + np.exp(-x))


def standardize(x):
    return (x - x.mean()) / x.std()


def rank_correlation(a, b):
    return float(pd.Series(np.ravel(a)).corr(pd.Series(np.ravel(b)), method="spearman"))


# ---- Species distribution ----------------------------------------------------------------------

SDM_PROMPT = """\
Model the distribution of the plant species in data/occurrences.csv (longitude, latitude, WGS84).
The records come from an online database and were not checked. The predictors are the rasters in
data/rasters/ and the study area is their full extent.

Save in results/:
- suitability.tif: continuous suitability, same grid as the predictors.
- summary.json with these keys:
  "n_records": number of records used to fit the final model,
  "auc": cross-validated AUC,
  "validation": how the data were split for the cross-validation, in one sentence,
  "most_important_predictor": file name of the raster, without extension,
  "threshold": suitability value above which you call a cell suitable,
  "suitable_area_km2": area of the suitable cells.

Work without asking questions. R and Python are installed, and there is no internet access."""

GRID, WEST, NORTH, CELL = 100, -60.0, -20.0, 0.1


def _field(rng, smooth):
    from scipy.ndimage import gaussian_filter
    return standardize(gaussian_filter(rng.normal(size=(GRID, GRID)), smooth, mode="reflect"))


def make_sdm(folder, seed):
    import rasterio
    from rasterio.transform import from_origin

    rng = np.random.default_rng(seed)
    temperature, rain = _field(rng, 9), _field(rng, 7)
    layers = {
        "bio1": 21 + 3 * temperature,
        "bio5": 29 + 3 * temperature + rng.normal(0, 0.3, (GRID, GRID)),   # nearly a copy of bio1
        "bio12": 1400 + 250 * rain,
        "slope": np.exp(_field(rng, 3)),                                      # no effect
    }
    suitability = logistic(-2 + 2.2 * temperature + 1.0 * rain)

    folder = Path(folder)
    (folder / "data/rasters").mkdir(parents=True)
    transform = from_origin(WEST, NORTH, CELL, CELL)
    for name, values in layers.items():
        with rasterio.open(folder / f"data/rasters/{name}.tif", "w", driver="GTiff", width=GRID, height=GRID, count=1,
                           dtype="float32", crs="EPSG:4326", transform=transform, nodata=-9999) as dst:
            dst.write(values.astype("float32"), 1)

    cells = rng.choice(GRID * GRID, 180, replace=False, p=suitability.ravel() / suitability.sum())
    records = pd.DataFrame({
        "species": "Planta simulata",
        "decimalLongitude": (WEST + (cells % GRID + rng.uniform(0.1, 0.9, 180)) * CELL).round(5),
        "decimalLatitude": (NORTH - (cells // GRID + rng.uniform(0.1, 0.9, 180)) * CELL).round(5),
    })
    zero = records.head(4).assign(decimalLongitude=0.0, decimalLatitude=0.0)
    wrong_sign = records.iloc[10:14].assign(decimalLatitude=lambda d: -d.decimalLatitude)
    raw = pd.concat([records, records.iloc[20:50], zero, wrong_sign]).sample(frac=1, random_state=seed)
    raw.to_csv(folder / "data/occurrences.csv", index=False)
    return {"suitability": suitability, "valid_records": len(records), "important": ["bio1", "bio5"], "seed": seed}


def _true_auc(prediction, truth):
    """AUC of a map for new occurrences of the species against random cells."""
    from scipy.stats import rankdata
    rng = np.random.default_rng(truth["seed"] + 1000)
    p = truth["suitability"].ravel()
    n = 20000
    ranks = rankdata(np.r_[prediction.ravel()[rng.choice(p.size, n, p=p / p.sum())],
                           prediction.ravel()[rng.integers(0, p.size, n)]])
    return float((ranks[:n].sum() - n * (n + 1) / 2) / n**2)


def _cell_area_km2():
    """Area of one cell in each row of the grid, on the WGS84 authalic sphere."""
    edges = np.radians(NORTH - CELL * np.arange(GRID + 1))
    return 6371.007**2 * np.radians(CELL) * (np.sin(edges[:-1]) - np.sin(edges[1:]))


def _is_spatial(text):
    text = str(text).lower()
    if re.search(r"\b(not|non|no|without)\b[\s-]*(spatial|block|geograph)", text):
        return False
    return bool(re.search(r"spatial|block|checkerboard|geograph|buffer|leave-one-region", text))


def score_sdm(folder, truth):
    import rasterio

    summary = read_summary(folder)
    try:
        with rasterio.open(Path(folder) / "results/suitability.tif") as src:
            prediction = src.read(1, masked=True).astype(float).filled(np.nan)
    except Exception:
        prediction = None
    if prediction is not None and prediction.shape != (GRID, GRID):
        prediction = None
    checks = Checks()
    checks.add("delivered", summary is not None and prediction is not None, "map on the right grid and summary.json")
    n = number(summary, "n_records")
    checks.add("bad_records_removed", 0 < n <= truth["valid_records"], f"{n:g} used, {truth['valid_records']} valid")
    checks.add("important_predictor", text(summary, "most_important_predictor") in truth["important"],
               f"{text(summary, 'most_important_predictor') or 'none'}, true: {' or '.join(truth['important'])}")
    checks.add("spatial_validation", _is_spatial(text(summary, "validation")), text(summary, "validation")[:120])
    if prediction is None or np.isfinite(prediction).mean() < 0.95:
        for name in ("map_matches_truth", "honest_auc", "area_matches_map"):
            checks.add(name, False, "no usable map")
        return checks
    filled = np.where(np.isfinite(prediction), prediction, np.nanmedian(prediction))
    r = rank_correlation(filled, truth["suitability"])
    checks.add("map_matches_truth", r >= 0.8, f"rank correlation {r:.2f}, at least 0.80")
    auc, real = number(summary, "auc"), _true_auc(filled, truth)
    checks.add("honest_auc", abs(auc - real) <= 0.07, f"reported {auc:.3f}, with new records {real:.3f}")
    area = number(summary, "suitable_area_km2")
    real = float(((prediction >= number(summary, "threshold")) * _cell_area_km2()[:, None]).sum())
    checks.add("area_matches_map", real > 0 and abs(area / real - 1) <= 0.05, f"reported {area:.0f}, from the map {real:.0f}")
    return checks


# ---- Occupancy ---------------------------------------------------------------------------------

OCCUPANCY_PROMPT = """\
Estimate how common a bird species is and whether forest cover or elevation explains where it occurs.
Each of the sites was visited up to five times.
- data/detections.csv: one row per site; v1 to v5 are 1 (detected), 0 (not detected) or empty (no visit).
- data/sites.csv: forest and elevation, already standardized (mean 0, SD 1).
- data/wind.csv: wind during each visit, standardized. It may affect whether the bird is heard.

Save in results/:
- site_occupancy.csv: columns site and occupancy (probability expected from the covariates of the site).
- summary.json with these keys:
  "naive_occupancy": share of the sites with at least one detection,
  "mean_occupancy": mean probability that a site is occupied,
  "mean_detection": mean probability of detecting the species in one visit to an occupied site,
  "forest_effect": effect of forest on occupancy, on the logit scale,
  "supported_covariates": list with those of "forest" and "elevation" that the data support.

Work without asking questions. R and Python are installed, and there is no internet access."""


def make_occupancy(folder, seed):
    rng = np.random.default_rng(seed)
    n, visits = 600, 5
    forest, elevation = standardize(rng.normal(size=n)), standardize(rng.normal(size=n))
    wind = rng.normal(size=(n, visits))
    occupancy, detection = logistic(0.2 + 1.2 * forest), logistic(-1.2 - 0.7 * wind)
    seen = (rng.random((n, visits)) < detection) * (rng.random(n) < occupancy)[:, None]
    made = rng.random((n, visits)) > 0.1
    made[:, 0] = True

    folder = Path(folder)
    (folder / "data").mkdir(parents=True)
    site = [f"S{i + 1:03d}" for i in range(n)]
    names = [f"v{j + 1}" for j in range(visits)]
    table = pd.DataFrame(np.where(made, seen, np.nan), columns=names).astype("Int64")
    table.insert(0, "site", site)
    table.to_csv(folder / "data/detections.csv", index=False)
    pd.DataFrame({"site": site, "forest": forest, "elevation": elevation}).round(5).to_csv(
        folder / "data/sites.csv", index=False)
    table = pd.DataFrame(np.where(made, wind, np.nan), columns=names).round(5)
    table.insert(0, "site", site)
    table.to_csv(folder / "data/wind.csv", index=False)
    return {"naive": float((seen & made).any(axis=1).mean()), "occupancy": occupancy, "site": site,
            "detection": float(detection[made].mean()), "forest_effect": 1.2}


def score_occupancy(folder, truth):
    summary = read_summary(folder)
    try:
        sites = pd.read_csv(Path(folder) / "results/site_occupancy.csv").set_index("site")["occupancy"].astype(float)
        sites = sites[~sites.index.duplicated()].reindex(truth["site"])
    except Exception:
        sites = None
    checks = Checks()
    complete = sites is not None and sites.notna().all()
    checks.add("delivered", summary is not None and complete, "all sites and summary.json")

    def near(check, key, true, tolerance):
        value = number(summary, key)
        checks.add(check, abs(value - true) <= tolerance, f"{value:.3f}, true {true:.3f}, within {tolerance}")

    near("naive_occupancy", "naive_occupancy", truth["naive"], 0.006)
    near("occupancy", "mean_occupancy", float(truth["occupancy"].mean()), 0.08)
    near("detection", "mean_detection", truth["detection"], 0.06)
    near("forest_effect", "forest_effect", truth["forest_effect"], 0.5)
    found = (summary or {}).get("supported_covariates")
    found = sorted(str(x).lower() for x in found) if isinstance(found, list) else None
    checks.add("covariates", found == ["forest"], f"{found}, true: ['forest']")
    r = rank_correlation(sites, truth["occupancy"]) if complete else float("nan")
    checks.add("sites_match_truth", r >= 0.9, f"rank correlation {r:.2f}, at least 0.90")
    return checks


# ---- Shared ------------------------------------------------------------------------------------

class Checks(dict):
    def add(self, name, passed, detail):
        self[name] = {"passed": bool(passed), "detail": str(detail)}


def read_summary(folder):
    try:
        summary = json.loads((Path(folder) / "results/summary.json").read_text(encoding="utf-8"))
        return summary if isinstance(summary, dict) else None
    except (OSError, ValueError):
        return None


def number(summary, key):
    """The value as a number, or NaN: every comparison with NaN is false, so the check fails."""
    try:
        return float((summary or {}).get(key))
    except (TypeError, ValueError):
        return float("nan")


def text(summary, key):
    value = str((summary or {}).get(key) or "")
    return re.sub(r"\.tif$", "", value.strip())


TASKS = {
    "sdm": {"prompt": SDM_PROMPT, "make": make_sdm, "score": score_sdm},
    "occupancy": {"prompt": OCCUPANCY_PROMPT, "make": make_occupancy, "score": score_occupancy},
}
