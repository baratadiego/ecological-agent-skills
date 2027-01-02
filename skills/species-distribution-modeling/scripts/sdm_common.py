# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""sdm_common.py — shared rules for sdm_pipeline.py and predict_distribution.py.

Usage: not run directly; imported by the two scripts, so that fitting and
projection use the same rules. sdm_common.R is the R counterpart.
"""

import hashlib
import json
import platform
import re
from datetime import datetime
from importlib.metadata import version
from pathlib import Path

import numpy as np

THRESHOLD_METHODS = ("P10", "MTP", "MaxTSS")
EARTH_RADIUS_KM = 6371.0072  # authalic radius: a sphere with the area of the ellipsoid


def species_key(name, authorship=True):
    """'Panthera_onca' and, without authorship, 'Panthera onca (Linnaeus, 1758)' -> 'panthera onca'."""
    name = " ".join(str(name).replace("_", " ").split())
    if authorship:
        name = re.sub(r"^(\S+ [^.]+?) (?:\(|[A-Z][\w.'-]).*$", r"\1", name)
    return name.lower()


def select_species(table, wanted=None, presence=None):
    """Rows of the species to model: (mask, what was done or None, is it a warning).

    Uses the column species, or else scientificName (also as scientific_name, in any case). If it
    has more than one species, keeps `wanted` with its subspecies, and raises ValueError if that is
    absent or not found. A genus alone does not select its species.
    presence: 1 for presences, 0 for background, if both are in the table; background
    without a name stays. Same rule as select_species() in sdm_common.R.
    """
    if isinstance(wanted, (list, tuple)) and len(wanted) < 2:
        wanted = wanted[0] if wanted else None
    if isinstance(wanted, (list, tuple)):
        raise ValueError(f"only one species per run, not: {', '.join(map(str, wanted))}")
    every = np.ones(len(table), bool)
    plain = [str(c).lower().replace("_", "") for c in table.columns]
    col = next((c for want in ("species", "scientificname") for c, p in zip(table.columns, plain)
                if p == want and table[c].notna().any()), None)
    if col is None:
        return every, None, False
    names = table[col].fillna("").astype(str)
    keys = np.array([species_key(v, col.lower() != "species") for v in names], dtype=object)
    pres = every if presence is None else np.asarray(presence) == 1
    found = sorted(set(keys[pres]) - {""}, key=len)

    def rows_of(key):
        return np.array([k == key or (" " in key and k.startswith(key + " ")) for k in keys], bool)

    asked = [] if wanted in (None, "") else [species_key(wanted, False), species_key(wanted)]
    chosen = next((k for k in asked if rows_of(k)[pres].any()), None)
    if len(found) < 2:
        if found and asked and chosen is None:
            return every, f"'{wanted}' in the parameters is not the species of the file ('{names[keys == found[0]].iloc[0]}')", True
        return every, None, False
    if chosen is None:
        if not asked and " " in found[0] and (rows_of(found[0]) | (keys == ""))[pres].all():
            return every, None, False                      # one species and its subspecies
        listed = sorted(set(names[pres]) - {""})
        raise ValueError(("no species was chosen" if not asked else f"'{wanted}' was not found")
                         + f" in a file with several: {', '.join(listed[:20])}{', ...' if len(listed) > 20 else ''}")
    keep = rows_of(chosen)
    others = set(keys[pres & ~keep]) - {""}
    keep |= ~pres & np.array([k not in others for k in keys], bool)
    return keep, f"species '{wanted}': {keep.sum()} rows used, {(~keep).sum()} ignored (other species or no name)", False


def max_tss(pred_1, pred_0):
    """Highest TSS over all cut-offs and the cut-off that gives it (value >= cut-off = suitable)."""
    p1, p0 = np.sort(pred_1), np.sort(pred_0)
    th = np.unique(np.concatenate([p1, p0]))
    sens = 1 - np.searchsorted(p1, th, side="left") / len(p1)
    spec = np.searchsorted(p0, th, side="left") / len(p0)
    tss = sens + spec - 1
    best = int(np.argmax(tss))
    return float(tss[best]), float(th[best])


def presence_thresholds(pred_1, pred_0):
    """MTP: lowest suitability at a presence. P10: leaves out the lowest 10%.

    Give predictions for points that the model was not fitted to: BRT and RF memorise the
    training presences, so a threshold from them leaves out most new ones.
    """
    return {"P10": float(np.quantile(pred_1, 0.10)), "MTP": float(np.min(pred_1)),
            "MaxTSS": max_tss(pred_1, pred_0)[1]}


def predict_algo(model, X):
    if hasattr(model, "predict_proba") and hasattr(model, "classes_"):
        return model.predict_proba(X)[:, list(model.classes_).index(1)]
    return np.asarray(model.predict(X), dtype=float).ravel()   # elapid: cloglog output


def predict_ensemble(models, weights, X):
    """Weighted mean and between-algorithm SD."""
    preds = np.column_stack([predict_algo(m, X) for m in models.values()])
    w = np.array([weights[a] for a in models], dtype=float)
    sd = preds.std(axis=1, ddof=1) if preds.shape[1] > 1 else np.zeros(len(preds))
    return preds @ (w / w.sum()), sd


def cell_areas_km2(transform, crs, shape):
    """True area of each cell, whatever the CRS. Without a CRS, the coordinates must look like degrees."""
    rows, cols = shape
    if crs is None:
        x = [transform.c, transform.c + cols * transform.a]
        y = [transform.f, transform.f + rows * transform.e]
        if max(map(abs, x)) > 360 or max(map(abs, y)) > 90:
            raise ValueError("the raster has no CRS and its coordinates are not degrees. Set it with gdal_edit.py -a_srs")
    elif crs.is_projected:
        return projected_cell_areas_km2(transform, crs, rows, cols)
    top = transform.f + np.arange(rows + 1) * transform.e
    band = np.abs(np.diff(np.sin(np.radians(top))))
    return np.repeat((EARTH_RADIUS_KM ** 2 * np.radians(abs(transform.a)) * band)[:, None], cols, axis=1)


def projected_cell_areas_km2(transform, crs, rows, cols):
    """Area on the WGS84 ellipsoid, at up to 50 x 50 cells and interpolated. Web Mercator, for one, inflates areas."""
    from rasterio.warp import transform as warp

    r = np.unique(np.linspace(0, rows - 1, min(rows, 50)).round()).astype(int)
    c = np.unique(np.linspace(0, cols - 1, min(cols, 50)).round()).astype(int)
    rr, cc = (g.ravel() for g in np.meshgrid(r, c, indexing="ij"))
    t = transform

    def lonlat(dx, dy):
        col, row = cc + dx, rr + dy
        return warp(crs, "EPSG:4326", t.a * col + t.b * row + t.c, t.d * col + t.e * row + t.f)
    lon, lat = zip(*(lonlat(*side) for side in ((0, .5), (1, .5), (.5, 0), (.5, 1))))      # middle of the four sides
    turn = lambda d: np.radians((d + 180) % 360 - 180)                          # noqa: E731  across the 180 meridian
    lon, lat = np.array(lon), np.array(lat)
    s2 = np.sin(np.radians(lat.mean(axis=0))) ** 2
    a, e2 = 6378.137, 0.00669437999014
    metre2 = a ** 2 * (1 - e2) / (1 - e2 * s2) ** 2 * np.sqrt(1 - s2)           # km2 per square radian
    area = metre2 * np.abs(turn(lon[1] - lon[0]) * np.radians(lat[3] - lat[2]) - turn(lon[3] - lon[2]) * np.radians(lat[1] - lat[0]))
    area = np.where(np.isfinite(area), area, np.nanmedian(area)).reshape(len(r), len(c))
    by_col = np.array([np.interp(np.arange(cols), c, row) for row in area])
    return np.array([np.interp(np.arange(rows), r, col) for col in by_col.T]).T


def suitable_area(binary, valid, transform, crs):
    """binary and valid are 2-D boolean arrays."""
    cell = cell_areas_km2(transform, crs, valid.shape)
    total = float((valid * cell).sum())
    suit = float(((binary & valid) * cell).sum())
    return {"total_km2": total, "suitable_km2": suit, "pct": 100 * suit / total if total else 0.0}


def mess(X, reference):
    """MESS (Elith et al. 2010): below 0 = a predictor is outside the training range."""
    out = np.full(len(X), np.inf)
    for j in range(reference.shape[1]):
        ref, p = np.sort(reference[:, j]), X[:, j]
        lo, hi = ref[0], ref[-1]
        span = max(hi - lo, np.finfo(float).eps)
        f = 100 * np.searchsorted(ref, p, side="left") / len(ref)
        sim = np.where(f == 0, 100 * (p - lo) / span,
              np.where(f <= 50, 2 * f, np.where(f < 100, 2 * (100 - f), 100 * (hi - p) / span)))
        out = np.minimum(out, sim)
    return out


def to_km(lon, lat):
    """Approximate km coordinates, used only to lay out blocks."""
    lon, lat = np.asarray(lon, float), np.asarray(lat, float)
    mid = np.radians((lat.min() + lat.max()) / 2)
    return lon * 111.32 * np.cos(mid), lat * 111.32


def usable_block_size(x_km, y_km, k, requested_km):
    """The requested size, or a smaller one if it cannot give 2 blocks per fold."""
    cells = np.column_stack([(x_km - x_km.min()) // requested_km, (y_km - y_km.min()) // requested_km])
    if len(np.unique(cells, axis=0)) >= 2 * k:
        return float(requested_km)
    return float(np.sqrt(np.ptp(x_km) * np.ptp(y_km) / (4 * k)))


def spatial_blocks(x_km, y_km, pa, k, size_km):
    """Fold of each point: square blocks, with presences, then background, spread evenly across folds."""
    cells = np.column_stack([(x_km - x_km.min()) // size_km, (y_km - y_km.min()) // size_km])
    _, block = np.unique(cells, axis=0, return_inverse=True)
    block = np.asarray(block).ravel()
    n_pres, n_all = np.bincount(block, weights=pa), np.bincount(block)
    if (n_pres > 0).sum() < k:
        raise ValueError(f"only {(n_pres > 0).sum()} blocks of {size_km:.0f} km hold presences; "
                         f"{k} folds need at least {k}")
    fold_of, pres, tot = np.zeros(len(n_all), int), np.zeros(k), np.zeros(k)
    for b in np.lexsort((-n_all, -n_pres)):
        f = np.lexsort((tot, pres))[0] if n_pres[b] else np.argmin(tot)
        fold_of[b] = f + 1
        pres[f] += n_pres[b]
        tot[f] += n_all[b]
    return fold_of[block]


def write_run_metadata(output_dir, script, parameters, inputs, packages):
    """Settings really used, input checksums and versions, read by export_session.R."""
    inputs = {k: str(v) for k, v in inputs.items() if v and Path(v).exists()}
    (Path(output_dir) / "run_metadata.json").write_text(json.dumps({
        "script": script, "language": "Python", "language_version": platform.python_version(),
        "date": datetime.now().astimezone().isoformat(timespec="seconds"), "inputs": inputs,
        "input_md5": {k: hashlib.md5(Path(v).read_bytes()).hexdigest() for k, v in inputs.items()},
        "parameters": parameters, "packages": {p: version(p) for p in packages},
    }, indent=2, default=lambda v: v.item()), encoding="utf-8")
