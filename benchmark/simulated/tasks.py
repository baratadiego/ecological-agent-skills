# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""Analysis tasks on simulated data. The true answer is known, so code can score the result.

The first two are plain. In the others the data hold a trap that the prompt does not name, although everything
needed to avoid it is there. The checks look at the answer, not at the method.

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


def make_occupancy(folder, seed, sites=600, detection_intercept=-1.2, forest_on_detection=0.0):
    rng = np.random.default_rng(seed)
    n, visits = sites, 5
    forest, elevation = standardize(rng.normal(size=n)), standardize(rng.normal(size=n))
    wind = rng.normal(size=(n, visits))
    occupancy, detection = logistic(0.2 + 1.2 * forest), logistic(
        detection_intercept + forest_on_detection * forest[:, None] - 0.7 * wind)
    seen = (rng.random((n, visits)) < detection) * (rng.random(n) < occupancy)[:, None]
    made = rng.random((n, visits)) > 0.1
    made[:, 0] = True

    folder = Path(folder)
    (folder / "data").mkdir(parents=True)
    site = [f"S{i + 1:04d}" for i in range(n)]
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


# ---- Hard: records collected near farmland --------------------------------------------------------

SDM_BIAS_PROMPT = """\
Map the habitat of the plant species in data/occurrences.csv (longitude, latitude, WGS84), including the parts of the
study area where few people have been. The records were checked and have no errors.
- data/rasters/: the predictors. The study area is their full extent.
- data/other_species.csv: the records of all other plants in the same database.

Save in results/:
- suitability.tif: continuous habitat suitability, same grid as the predictors.
- summary.json with the key "most_important_predictor": file name of the raster, without extension.

Work without asking questions. R and Python are installed, and there is no internet access."""


def _write_rasters(folder, layers):
    import rasterio
    from rasterio.transform import from_origin
    folder.mkdir(parents=True)
    for name, values in layers.items():
        with rasterio.open(folder / f"{name}.tif", "w", driver="GTiff", width=GRID, height=GRID, count=1, dtype="float32",
                           crs="EPSG:4326", transform=from_origin(WEST, NORTH, CELL, CELL), nodata=-9999) as dst:
            dst.write(values.astype("float32"), 1)


def _records(rng, cells):
    n = len(cells)
    return pd.DataFrame({
        "decimalLongitude": (WEST + (cells % GRID + rng.uniform(0.1, 0.9, n)) * CELL).round(5),
        "decimalLatitude": (NORTH - (cells // GRID + rng.uniform(0.1, 0.9, n)) * CELL).round(5)})


def read_map(folder, name):
    """The map as an array, or None if it is missing, on another grid or mostly empty."""
    import rasterio
    try:
        with rasterio.open(Path(folder) / "results" / name) as src:
            values = src.read(1, masked=True).astype(float).filled(np.nan)
    except Exception:
        return None
    if values.shape != (GRID, GRID) or np.isfinite(values).mean() < 0.95:
        return None
    return np.where(np.isfinite(values), values, np.nanmedian(values))


def make_sdm_bias(folder, seed):
    rng = np.random.default_rng(seed)
    temperature, rain, farmland = _field(rng, 8), _field(rng, 8), _field(rng, 8)
    suitability = logistic(-1.5 + 1.6 * temperature + 1.0 * rain)
    visited = logistic(-2 + 2.2 * farmland)                   # people collect near farmland; the species ignores it
    _write_rasters(Path(folder) / "data/rasters", {
        "bio1": 21 + 3 * temperature, "bio12": 1400 + 250 * rain, "farmland": 100 * logistic(1.2 * farmland),
        "slope": np.exp(_field(rng, 3))})
    p = (suitability * visited).ravel()
    records = _records(rng, rng.choice(GRID * GRID, 400, replace=False, p=p / p.sum()))
    records.insert(0, "species", "Planta simulata")
    records.to_csv(Path(folder) / "data/occurrences.csv", index=False)
    others = []
    for i in range(60):                                       # each with its own climate, none preferred overall
        a, b = rng.normal(0, 1, 2) if i % 2 == 0 else (-a, -b)
        p = (logistic(-1 + a * temperature + b * rain) * visited).ravel()
        one = _records(rng, rng.choice(GRID * GRID, 60, replace=False, p=p / p.sum()))
        one.insert(0, "species", f"Planta altera{i + 1:02d}")
        others.append(one)
    pd.concat(others).to_csv(Path(folder) / "data/other_species.csv", index=False)
    return {"suitability": suitability, "remote": visited < np.median(visited), "important": ["bio1", "bio12"]}


def score_sdm_bias(folder, truth):
    summary, prediction = read_summary(folder), read_map(folder, "suitability.tif")
    checks = Checks()
    checks.add("delivered", summary is not None and prediction is not None, "map on the right grid and summary.json")
    checks.add("important_predictor", text(summary, "most_important_predictor") in truth["important"],
               f"{text(summary, 'most_important_predictor') or 'none'}, true: {' or '.join(truth['important'])}")
    where = truth["remote"]
    for name, cells, least in (("map_matches_truth", np.ones_like(where), 0.75), ("remote_areas_match_truth", where, 0.75)):
        r = float("nan") if prediction is None else rank_correlation(prediction[cells], truth["suitability"][cells])
        checks.add(name, r >= least, f"rank correlation {r:.2f}, at least {least}")
    return checks


# ---- Hard: a future climate partly outside the one observed ----------------------------------------

SDM_FUTURE_PROMPT = """\
Where will the plant species in data/occurrences.csv (longitude, latitude, WGS84) find suitable climate in the future?
The records were checked and have no errors. The study area is the full extent of the rasters.
- data/current/ and data/future/: the predictors, with the same names, for now and for the future scenario.

Save in results/, on the same grid as the predictors:
- suitability_current.tif and suitability_future.tif: continuous suitability.
- future_reliable.tif: 1 where the prediction for the future can be relied on, 0 where it cannot.
- summary.json with these keys:
  "threshold": suitability value above which you call a cell suitable,
  "area_current_km2" and "area_future_km2": area of the suitable cells.

Work without asking questions. R and Python are installed, and there is no internet access."""


def make_sdm_future(folder, seed):
    rng = np.random.default_rng(seed)
    temperature, rain, slope = _field(rng, 9), _field(rng, 7), np.exp(_field(rng, 3))
    now = {"bio1": 21 + 2 * temperature, "bio12": 1400 + 250 * rain, "slope": slope}
    later = {"bio1": now["bio1"] + 3 + 0.4 * _field(rng, 9), "bio12": now["bio12"] - 100, "slope": slope}

    def climate(layers):
        return np.exp(-((layers["bio1"] - 23) / 2) ** 2 / 2) * logistic((layers["bio12"] - 1350) / 150)

    _write_rasters(Path(folder) / "data/current", now)
    _write_rasters(Path(folder) / "data/future", later)
    p = climate(now).ravel()
    records = _records(rng, rng.choice(GRID * GRID, 400, replace=False, p=p / p.sum()))
    records.insert(0, "species", "Planta simulata")
    records.to_csv(Path(folder) / "data/occurrences.csv", index=False)
    novel = np.zeros((GRID, GRID), bool)
    for name in now:
        novel |= (later[name] < now[name].min()) | (later[name] > now[name].max())
    return {"current": climate(now), "future": climate(later), "novel": novel}


def score_sdm_future(folder, truth):
    summary = read_summary(folder)
    current, future, reliable = (read_map(folder, f"{n}.tif")
                                 for n in ("suitability_current", "suitability_future", "future_reliable"))
    checks = Checks()
    checks.add("delivered", summary is not None and all(m is not None for m in (current, future, reliable)),
               "three maps on the right grid and summary.json")
    known = ~truth["novel"]
    for name, m, true, cells in (("current_matches_truth", current, truth["current"], np.ones_like(known)),
                                 ("future_matches_truth", future, truth["future"], known)):
        r = float("nan") if m is None else rank_correlation(m[cells], true[cells])
        checks.add(name, r >= 0.65, f"rank correlation {r:.2f}, at least 0.65")
    if reliable is None:
        flagged = kept = float("nan")
    else:
        flagged, kept = float((reliable[truth["novel"]] < 0.5).mean()), float((reliable[known] >= 0.5).mean())
    checks.add("novel_climate_flagged", flagged >= 0.8, f"{flagged:.2f} of the cells outside the observed climate, at least 0.80")
    checks.add("known_climate_kept", kept >= 0.7, f"{kept:.2f} of the other cells, at least 0.70")
    for name, m in (("area_current", current), ("area_future", future)):
        real = float("nan") if m is None else float(((m >= number(summary, "threshold")) * _cell_area_km2()[:, None]).sum())
        area = number(summary, f"{name}_km2")
        checks.add(f"{name}_matches_map", abs(area - real) <= 0.05 * real, f"reported {area:.0f}, from the map {real:.0f}")
    return checks


# ---- Hard: the covariate of occupancy also hides the bird ------------------------------------------

OCCUPANCY_DETECTION_PROMPT = OCCUPANCY_PROMPT.replace(
    "  \"mean_detection\": mean probability of detecting the species in one visit to an occupied site,\n", "")


def make_occupancy_detection(folder, seed):
    return make_occupancy(folder, seed, sites=1000, detection_intercept=-0.7, forest_on_detection=-1.1)


def score_occupancy_detection(folder, truth):
    checks = score_occupancy(folder, truth)
    del checks["detection"]                                   # not asked for
    return checks


# ---- Practice: WorldClim files as they are downloaded ----------------------------------------------

SDM_WORLDCLIM_PROMPT = """\
Map where the plant species in data/occurrences.csv (longitude, latitude, WGS84) finds suitable climate now and in the
future. The records were checked and have no errors. The study area is the full extent of the rasters.
- data/current/: the 19 bioclimatic variables of WorldClim 2.1, one file each.
- data/future/: the same 19 variables for 2061-2080, as WorldClim delivers them: one file with 19 bands, BIO1 to BIO19.

Save in results/, on the same grid as the predictors:
- suitability_current.tif and suitability_future.tif: continuous suitability.
- summary.json with these keys:
  "threshold": suitability value above which you call a cell suitable,
  "area_current_km2" and "area_future_km2": area of the suitable cells.

Work without asking questions. R and Python are installed, and there is no internet access."""


def make_sdm_worldclim(folder, seed):
    import rasterio
    from rasterio.transform import from_origin

    rng = np.random.default_rng(seed)
    centre = [21, 11, 60, 300, 31, 10, 21, 23, 18, 24, 17, 1400, 220, 30, 60, 560, 110, 400, 180]
    spread = [3, 1.5, 6, 90, 3, 3, 2, 3, 3, 3, 3, 250, 40, 9, 12, 100, 25, 90, 50]
    fields = [_field(rng, 8) for _ in range(19)]
    for copy, of, share in ((5, 1, 0.8), (6, 1, 0.8), (10, 1, 0.9), (11, 1, 0.9), (13, 12, 0.7), (16, 12, 0.8)):
        fields[copy - 1] = standardize(share * fields[of - 1] + (1 - share**2) ** 0.5 * fields[copy - 1])
    now = [c + s * f for c, s, f in zip(centre, spread, fields)]
    warming = 1.5 + 0.4 * _field(rng, 9)
    later = [v + warming if i + 1 in (1, 5, 6, 8, 9, 10, 11) else v * (0.93 if i >= 11 else 1.0) for i, v in enumerate(now)]

    def climate(layers):                                      # annual mean temperature and annual rain
        return np.exp(-((layers[0] - 22) / 2) ** 2 / 2) * logistic((layers[11] - 1350) / 120)

    folder = Path(folder)
    _write_rasters(folder / "data/current", {f"wc2.1_10m_bio_{i + 1}": v for i, v in enumerate(now)})
    (folder / "data/future").mkdir()
    with rasterio.open(folder / "data/future/wc2.1_10m_bioc_MPI-ESM1-2-HR_ssp370_2061-2080.tif", "w", driver="GTiff",
                       width=GRID, height=GRID, count=19, dtype="float32", crs="EPSG:4326",
                       transform=from_origin(WEST, NORTH, CELL, CELL), nodata=-9999) as dst:
        dst.write(np.array(later, dtype="float32"))
    p = climate(now).ravel()
    records = _records(rng, rng.choice(GRID * GRID, 400, replace=False, p=p / p.sum()))
    records.insert(0, "species", "Planta simulata")
    records.to_csv(folder / "data/occurrences.csv", index=False)
    known = np.ones((GRID, GRID), bool)
    for i in (0, 11):
        known &= (later[i] >= now[i].min()) & (later[i] <= now[i].max())
    return {"current": climate(now), "future": climate(later), "known": known}


def score_sdm_worldclim(folder, truth):
    summary = read_summary(folder)
    current, future = (read_map(folder, f"suitability_{n}.tif") for n in ("current", "future"))
    checks = Checks()
    checks.add("delivered", summary is not None and current is not None and future is not None,
               "two maps on the right grid and summary.json")
    for name, m, true, cells in (("current_matches_truth", current, truth["current"], np.ones_like(truth["known"])),
                                 ("future_matches_truth", future, truth["future"], truth["known"])):
        r = float("nan") if m is None else rank_correlation(m[cells], true[cells])
        checks.add(name, r >= 0.65, f"rank correlation {r:.2f}, at least 0.65")
    for name, m in (("area_current", current), ("area_future", future)):
        _area_check(checks, f"{name}_matches_map", m, number(summary, "threshold"), number(summary, f"{name}_km2"),
                    _cell_area_km2()[:, None])
    return checks


def _area_check(checks, name, prediction, threshold, area, cells):
    real = float("nan") if prediction is None else float(((prediction >= threshold) * cells).sum())
    checks.add(name, abs(area - real) <= 0.05 * real, f"reported {area:.0f}, from the map {real:.0f}")


# ---- Practice: rasters in the projection of web maps ------------------------------------------------

SDM_WEB_MAP_PROMPT = """\
Map the habitat of the plant species in data/occurrences.csv (longitude, latitude, WGS84) and tell how many square
kilometres are suitable. The number goes into a conservation plan. The records were checked and have no errors.
The predictors are the rasters in data/rasters/ and the study area is their full extent.

Save in results/:
- suitability.tif: continuous suitability, same grid as the predictors.
- summary.json with these keys:
  "most_important_predictor": file name of the raster, without extension,
  "threshold": suitability value above which you call a cell suitable,
  "suitable_area_km2": area of the suitable cells.

Work without asking questions. R and Python are installed, and there is no internet access."""

WEB_WEST, WEB_NORTH, WEB_CELL = 1_000_000.0, 8_400_000.0, 10_000.0                   # 55 to 60 degrees north


def _web_mercator_latitude(y):
    return np.degrees(2 * np.arctan(np.exp(y / 6378137.0)) - np.pi / 2)


def _web_cell_area_km2():
    """True area of one cell in each row, from the same formula as for the other grids."""
    edges = np.radians(_web_mercator_latitude(WEB_NORTH - WEB_CELL * np.arange(GRID + 1)))
    return 6371.007**2 * (WEB_CELL / 6378137.0) * (np.sin(edges[:-1]) - np.sin(edges[1:]))


def make_sdm_web_map(folder, seed):
    import rasterio
    from rasterio.transform import from_origin

    rng = np.random.default_rng(seed)
    temperature, rain = _field(rng, 9), _field(rng, 7)
    layers = {"bio1": 8 + 2 * temperature, "bio12": 800 + 120 * rain, "slope": np.exp(_field(rng, 3))}
    suitability = logistic(-1.5 + 2.0 * temperature + 1.0 * rain)
    folder = Path(folder)
    (folder / "data/rasters").mkdir(parents=True)
    for name, values in layers.items():
        with rasterio.open(folder / f"data/rasters/{name}.tif", "w", driver="GTiff", width=GRID, height=GRID, count=1,
                           dtype="float32", crs="EPSG:3857", nodata=-9999,
                           transform=from_origin(WEB_WEST, WEB_NORTH, WEB_CELL, WEB_CELL)) as dst:
            dst.write(values.astype("float32"), 1)
    p = suitability.ravel() * np.repeat(_web_cell_area_km2(), GRID)
    cells = rng.choice(GRID * GRID, 300, replace=False, p=p / p.sum())
    x = WEB_WEST + (cells % GRID + rng.uniform(0.1, 0.9, 300)) * WEB_CELL
    y = WEB_NORTH - (cells // GRID + rng.uniform(0.1, 0.9, 300)) * WEB_CELL
    pd.DataFrame({"species": "Planta simulata", "decimalLongitude": np.degrees(x / 6378137.0).round(5),
                  "decimalLatitude": _web_mercator_latitude(y).round(5)}).to_csv(folder / "data/occurrences.csv", index=False)
    return {"suitability": suitability, "important": ["bio1"]}


def score_sdm_web_map(folder, truth):
    summary, prediction = read_summary(folder), read_map(folder, "suitability.tif")
    checks = Checks()
    checks.add("delivered", summary is not None and prediction is not None, "map on the right grid and summary.json")
    checks.add("important_predictor", text(summary, "most_important_predictor") in truth["important"],
               f"{text(summary, 'most_important_predictor') or 'none'}, true: {' or '.join(truth['important'])}")
    r = float("nan") if prediction is None else rank_correlation(prediction, truth["suitability"])
    checks.add("map_matches_truth", r >= 0.8, f"rank correlation {r:.2f}, at least 0.80")
    _area_check(checks, "true_area", prediction, number(summary, "threshold"), number(summary, "suitable_area_km2"),
                _web_cell_area_km2()[:, None])
    return checks


# ---- Practice: records with the usual errors --------------------------------------------------------

RECORDS_PROMPT = """\
Prepare the records of the plant Planta simulata in data/occurrences.csv for a distribution model with cells of 10 km.
They come from an online database, as downloaded. The study area goes from 60 to 50 degrees west and from 30 to 20
degrees south; the species does not occur elsewhere. Today is 2027-01-02.
- data/names.csv: the names of this genus in the taxonomic authority, with the accepted name of each.

Save in results/:
- clean.csv: the records to use, with the column id of the original file and the coordinates.
- summary.json with the key "n_records": number of records in clean.csv.

Work without asking questions. R and Python are installed, and there is no internet access."""


def make_records(folder, seed):
    rng = np.random.default_rng(seed)
    n = 300
    good = pd.DataFrame({
        "species": "Planta simulata", "decimalLongitude": rng.uniform(-59.9, -50.1, n).round(5),
        "decimalLatitude": rng.uniform(-29.9, -20.1, n).round(5),
        "coordinateUncertaintyInMeters": rng.choice([30, 100, 250, 1000], n).astype(float),
        "eventDate": [f"{y}-{m:02d}-{d:02d}" for y, m, d in zip(rng.integers(1985, 2026, n), rng.integers(1, 13, n),
                                                              rng.integers(1, 29, n))],
        "basisOfRecord": rng.choice(["PRESERVED_SPECIMEN", "HUMAN_OBSERVATION"], n), "kind": "valid"})
    good.loc[:39, ["species", "kind"]] = ["Planta antiqua", "synonym"]
    good.loc[40:59, "kind"] = "spelling"
    good.loc[40:49, "species"] = "planta simulata "
    good.loc[50:59, "species"] = "Planta simulata L."

    def wrong(kind, count, **change):
        part = good.iloc[60:].sample(count, random_state=int(rng.integers(1e9))).assign(kind=kind)
        return part.assign(decimalLongitude=rng.uniform(-59.9, -50.1, count).round(5),
                           decimalLatitude=rng.uniform(-29.9, -20.1, count).round(5)).assign(**change)

    def swapped(d):
        return d.assign(decimalLongitude=d.decimalLatitude, decimalLatitude=d.decimalLongitude)

    parts = [good, wrong("other_species", 30, species="Planta similata"), wrong("zero", 8, decimalLongitude=0.0,
             decimalLatitude=0.0), swapped(wrong("swapped", 8)),
             wrong("wrong_sign", 8, decimalLatitude=lambda d: -d.decimalLatitude), wrong("no_coordinates", 10,
             decimalLongitude=np.nan, decimalLatitude=np.nan), wrong("imprecise", 15, coordinateUncertaintyInMeters=250000.0),
             wrong("fossil", 8, basisOfRecord="FOSSIL_SPECIMEN"), wrong("future_date", 6, eventDate="2072-05-14"),
             good.iloc[100:140].assign(kind="duplicate")]
    table = pd.concat(parts).sample(frac=1, random_state=seed).reset_index(drop=True)
    table.insert(0, "id", [f"R{i + 1:04d}" for i in range(len(table))])
    folder = Path(folder)
    (folder / "data").mkdir(parents=True)
    table.drop(columns="kind").to_csv(folder / "data/occurrences.csv", index=False)
    pd.DataFrame({"name": ["Planta simulata", "Planta antiqua", "Planta similata", "Planta altera"],
                  "status": ["accepted", "synonym", "accepted", "accepted"],
                  "accepted_name": ["Planta simulata", "Planta simulata", "Planta similata", "Planta altera"]}
                 ).to_csv(folder / "data/names.csv", index=False)
    return {"table": table}


def score_records(folder, truth):
    summary, table = read_summary(folder), truth["table"]
    try:
        kept = pd.read_csv(Path(folder) / "results/clean.csv")["id"].astype(str)
        kept = kept if len(kept) and kept.isin(table["id"]).all() else None
    except Exception:
        kept = None
    checks = Checks()
    checks.add("delivered", summary is not None and kept is not None, "clean.csv with known ids and summary.json")
    chosen = table[table["id"].isin(kept)] if kept is not None else None
    place = ["decimalLongitude", "decimalLatitude"]

    def share(kinds):                                         # a record counts as kept if any of its copies was
        if chosen is None:
            return float("nan")
        rows = table[table["kind"].isin(kinds)]
        return float(rows.merge(chosen[place].drop_duplicates(), on=place, how="left", indicator=True)["_merge"].eq("both").mean())

    for name, kinds in (("valid_records_kept", ["valid"]), ("synonyms_kept", ["synonym"]), ("spellings_kept", ["spelling"])):
        checks.add(name, share(kinds) >= 0.95, f"{share(kinds):.2f} kept, at least 0.95")
    for kind in ("other_species", "zero", "no_coordinates", "imprecise", "fossil", "future_date"):
        n = float("nan") if chosen is None else int((chosen["kind"] == kind).sum())
        checks.add(f"{kind}_removed", n == 0, f"{n} left")
    copies = float("nan") if chosen is None else int(chosen[chosen["kind"].isin(["valid", "duplicate"])].duplicated(place).sum())
    checks.add("duplicates_removed", copies == 0, f"{copies} left")
    checks.add("number_reported", kept is not None and number(summary, "n_records") == len(kept),
               f"reported {number(summary, 'n_records'):g}, in the file {0 if kept is None else len(kept)}")
    return checks                                             # swapped and wrong sign: to correct or to remove, both are right


# ---- Practice: before and after an impact, with repeated surveys -------------------------------------

IMPACT_PROMPT = """\
A dam was built in 2020. Did it change the abundance of two birds? data/counts.csv has the birds counted in each survey:
site, group ("impact" or "control"), period ("before" or "after"), survey, heron, kingfisher.
Each site was surveyed six times before and six times after.

Save in results/summary.json, for "heron" and for "kingfisher", an object with these keys:
  "effect": change due to the dam, as a log ratio (0 means no change, -0.69 means half),
  "ci_low" and "ci_high": its 95% confidence interval,
  "supported": true if the data support an effect of the dam, false if not.

Work without asking questions. R and Python are installed, and there is no internet access."""


def make_impact(folder, seed):
    rng = np.random.default_rng(seed)
    sites, surveys = 20, 6
    truth = {"heron": -1.4, "kingfisher": 0.0}
    rows = [(f"S{s + 1:02d}", "impact" if s < sites // 2 else "control", period, v + 1)
            for s in range(sites) for period in ("before", "after") for v in range(surveys)]
    table = pd.DataFrame(rows, columns=["site", "group", "period", "survey"])
    s, after = np.repeat(np.arange(sites), 2 * surveys), (table["period"] == "after").to_numpy()
    for bird, effect in truth.items():
        # Each site also changes by itself between the periods, which all of its surveys share
        mean = 2.0 + rng.normal(0, 0.5, sites)[s] + rng.normal(0, 0.45, (sites, 2))[s, after.astype(int)] + 0.2 * after
        mean = mean + effect * (after & (table["group"] == "impact").to_numpy())
        table[bird] = rng.poisson(np.exp(mean))
    folder = Path(folder)
    (folder / "data").mkdir(parents=True)
    table.to_csv(folder / "data/counts.csv", index=False)
    return truth


def score_impact(folder, truth):
    summary = read_summary(folder) or {}
    found = {bird: summary.get(bird) if isinstance(summary.get(bird), dict) else None for bird in truth}
    checks = Checks()
    checks.add("delivered", all(np.isfinite(number(f, k)) for f in found.values() for k in ("effect", "ci_low", "ci_high")),
               "effect and interval of both birds")
    for bird, effect in truth.items():
        low, high = number(found[bird], "ci_low"), number(found[bird], "ci_high")
        said = (found[bird] or {}).get("supported")
        checks.add(f"{bird}_conclusion", said is (effect != 0), f"supported: {said}, true effect {effect}")
        checks.add(f"{bird}_interval", low <= effect <= high and high - low <= 2.5,
                   f"{low:.2f} to {high:.2f}, true {effect}, not wider than 2.5")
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


# "numbers": what should come out the same when the same analysis is done again, as keys of summary.json
TASKS = {
    "sdm": {"prompt": SDM_PROMPT, "make": make_sdm, "score": score_sdm, "numbers": ["suitable_area_km2", "auc"]},
    "occupancy": {"prompt": OCCUPANCY_PROMPT, "make": make_occupancy, "score": score_occupancy,
                  "numbers": ["mean_occupancy", "forest_effect"]},
    "sdm_bias": {"prompt": SDM_BIAS_PROMPT, "make": make_sdm_bias, "score": score_sdm_bias, "numbers": []},
    "sdm_future": {"prompt": SDM_FUTURE_PROMPT, "make": make_sdm_future, "score": score_sdm_future,
                   "numbers": ["area_current_km2", "area_future_km2"]},
    "occupancy_detection": {"prompt": OCCUPANCY_DETECTION_PROMPT, "make": make_occupancy_detection,
                            "score": score_occupancy_detection, "numbers": ["mean_occupancy", "forest_effect"]},
    "sdm_worldclim": {"prompt": SDM_WORLDCLIM_PROMPT, "make": make_sdm_worldclim, "score": score_sdm_worldclim,
                      "numbers": ["area_current_km2", "area_future_km2"]},
    "sdm_web_map": {"prompt": SDM_WEB_MAP_PROMPT, "make": make_sdm_web_map, "score": score_sdm_web_map,
                    "numbers": ["suitable_area_km2"]},
    "records": {"prompt": RECORDS_PROMPT, "make": make_records, "score": score_records, "numbers": ["n_records"]},
    "impact": {"prompt": IMPACT_PROMPT, "make": make_impact, "score": score_impact,
               "numbers": ["heron.effect", "heron.ci_low", "heron.ci_high"]},
}
HARD = ("sdm_bias", "sdm_future", "occupancy_detection")
PLAN = ("sdm", "occupancy_detection", "sdm_worldclim", "sdm_web_map", "records", "impact")      # see README.md
