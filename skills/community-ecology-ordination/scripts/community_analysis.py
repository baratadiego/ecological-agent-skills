#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
community_analysis.py
Alpha diversity, Bray-Curtis dissimilarity, PCoA, clustering (UPGMA), PERMANOVA and PERMDISP.

Usage: python community_analysis.py <species_matrix_csv> <metadata_csv> <output_dir>
Requires: pandas, numpy, scipy, matplotlib

Both files have the site id in the first column; rows are matched by it, in any order.
The tests need a 'group' column in the metadata (or in the species matrix).
"""
import csv
import logging
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "community-ecology-ordination"
_LOG_DIR   = Path("logs")
_LOG_DIR.mkdir(parents=True, exist_ok=True)
_log_file  = _LOG_DIR / f"skill_{SKILL_NAME}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(levelname)s] [" + SKILL_NAME + "] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(_log_file, encoding="utf-8"),
    ],
)
logger = logging.getLogger(SKILL_NAME)

def log_step(n: int, desc: str) -> None:
    logger.info("-- STEP %d: %s", n, desc)

def log_decision(var: str, val, why: str) -> None:
    logger.info("DECISION | %s = %s | %s", var, val, why)

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import cophenet, dendrogram, linkage
from scipy.spatial.distance import pdist, squareform

SEED, NPERM = 42, 999
NUMBER = r"[+-]?([0-9]+\.?[0-9]*|\.[0-9]+)([eE][+-]?[0-9]+)?"      # the same rule as in community_analysis.R
TEST_FILES = ("permanova_results.csv", "permanova_results.txt", "permdisp_results.csv", "permdisp_distances.csv")


def read_table(path):
    """Read a CSV as text, with the site id (first column) as index. Only blank and NA are missing."""
    if not Path(path).exists():
        raise ValueError(f"file not found: {path}. Check the path and the working directory.")
    table = f"{path} is not a valid comma-separated table"
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            rows = [row for row in csv.reader(f, strict=True) if row]
    except UnicodeDecodeError:
        raise ValueError(f"{path} is not in UTF-8. Save the file as CSV UTF-8.") from None
    except csv.Error as e:
        raise ValueError(f"{table}: {e}") from None
    if len({len(row) for row in rows}) != 1:
        raise ValueError(f"{table}: it is empty or the rows have different numbers of columns.")
    raw = pd.DataFrame(rows, dtype=str)
    if raw.shape[1] < 2:
        raise ValueError(f"only one column found in {path}. The file must be comma-separated, with a decimal point.")
    raw = raw.apply(lambda col: col.str.strip())
    raw = raw.mask(raw.isin(["", "NA"]))
    names, tab = raw.iloc[0, 1:].fillna("(no name)"), raw.iloc[1:]
    ids = tab[0]
    if ids.isna().any():
        raise ValueError(f"{path} has {ids.isna().sum()} row(s) without a site id in the first column.")
    for what, x in (("site id", ids), ("column name", names)):
        if x.duplicated().any():
            raise ValueError(f"{path} has a repeated {what}: {', '.join(x[x.duplicated()].unique()[:5])}. Merge or rename.")
    return pd.DataFrame(tab.iloc[:, 1:].values, index=pd.Index(ids.values, name="site"), columns=list(names))


def load_data(sp_file, meta_file):
    """Return the numeric species matrix and the group of each site (None without a 'group' column)."""
    sp, meta = read_table(sp_file), read_table(meta_file)
    missing = sp.index.difference(meta.index, sort=False)
    if len(missing):
        raise ValueError(f"{len(missing)} of {len(sp)} sites have no metadata: {', '.join(missing[:5])}. Add them to the "
                         "metadata or remove them from the species matrix; the first column of both files must be the site id.")
    if len(meta) > len(sp):
        logger.warning("%d metadata site(s) are not in the species matrix and are not used.", len(meta) - len(sp))
    meta = meta.loc[sp.index]

    group = meta["group"] if "group" in meta else None
    if "group" in sp:
        logger.warning("Dropping non-numeric columns from species matrix: group (it is a site label, not a species)")
        own = sp.pop("group")
        if group is None:
            group = own
        elif (own.fillna("") != group.fillna("")).any():
            raise ValueError(f"the 'group' column differs between the two files for {(own.fillna('') != group.fillna('')).sum()} "
                             "site(s). Correct it or keep it only in the metadata.")
    shared = [c for c in sp if c in meta]
    if shared:
        raise ValueError(f"column(s) {', '.join(shared)} are in both files. Keep only species in the species matrix.")
    num = sp.where(sp.apply(lambda col: col.str.fullmatch(NUMBER, na=False))).astype(float)
    text = [c for c in sp if (num[c].isna() & sp[c].notna()).any()]
    if text:
        raise ValueError(f"species matrix has text in column(s) {', '.join(text[:5])}. Remove label columns and use numbers only.")
    if num.isna().any(axis=None):
        raise ValueError(f"species matrix has {int(num.isna().sum().sum())} empty or NA cell(s). Write 0 for species that were "
                         "looked for and not found; remove sites or species that were not surveyed.")
    if num.shape[0] < 5 or num.shape[1] < 2:
        raise ValueError(f"found {num.shape[0]} site(s) and {num.shape[1]} species; at least 5 sites (rows) and 2 species "
                         "(columns) are needed. Check that the file is comma-separated with sites in rows.")
    if (num < 0).any(axis=None) or np.isinf(num).any(axis=None):
        raise ValueError("species matrix has negative or infinite values. Bray-Curtis and the diversity indices need abundances >= 0.")
    empty = num.index[num.sum(axis=1) == 0]
    if len(empty):
        raise ValueError(f"{len(empty)} site(s) have no individuals: {', '.join(empty[:5])}. Bray-Curtis is undefined between "
                         "empty sites. Remove them from the species matrix and report how many were removed.")
    if group is not None:
        if group.isna().any():
            raise ValueError(f"{group.isna().sum()} site(s) have no group: {', '.join(group.index[group.isna()][:5])}. "
                             "Fill in the 'group' column or remove these sites.")
        size = group.value_counts().sort_index()
        if len(size) < 2 or size.min() < 3:
            raise ValueError(f"group sizes are {size.to_dict()}; the tests need at least 2 groups with 3 sites each. Merge or "
                             "remove small groups, or remove the 'group' column to run without tests.")
        if size.min() < 5:
            logger.warning("The smallest group has %d sites. With fewer than 5 per group, treat the tests as descriptive.", size.min())
        logger.info("Group sizes: %s", ", ".join(f"{name}: {n}" for name, n in size.items()))
    return num, group


def bray_curtis_matrix(sp: pd.DataFrame) -> np.ndarray:
    return squareform(pdist(sp.to_numpy(float), "braycurtis"))


def alpha_diversity(sp: pd.DataFrame) -> pd.DataFrame:
    x = sp.to_numpy(float)
    p = x / x.sum(axis=1, keepdims=True)
    return pd.DataFrame({
        "site":     sp.index,
        "richness": (x > 0).sum(axis=1),
        "shannon":  np.abs(np.sum(p * np.log(np.where(p > 0, p, 1)), axis=1)),
        "simpson":  1 - np.sum(p**2, axis=1),
    })


def pcoa(d):
    """Principal coordinates with |eigenvalue| > 0, largest first; axes with negative eigenvalues are imaginary."""
    a = -0.5 * d**2
    a = a - a.mean(axis=0) - a.mean(axis=1, keepdims=True) + a.mean()
    val, vec = np.linalg.eigh(a)
    val, vec = val[::-1], vec[:, ::-1]
    keep = np.abs(val) > 1.5e-8
    return vec[:, keep] * np.sqrt(np.abs(val[keep])), val[keep]


def permanova(d, codes, nperm, rng):
    """One-way PERMANOVA (pseudo-F of Anderson) with free permutation of the sites."""
    n, size = len(codes), np.bincount(codes)
    df = (len(size) - 1, n - len(size))
    d2, onehot = d**2, np.eye(len(size))
    ss_total = d2.sum() / (2 * n)

    def within(c):
        g = onehot[c]
        return ((d2 @ g) * g).sum(axis=0) @ (1 / (2 * size))

    ssw = within(codes)
    f = (ss_total - ssw) / df[0] / (ssw / df[1]) if ssw > 1e-12 * ss_total else np.inf
    # A larger F is a smaller ss_within; the tolerance counts ties in spite of rounding
    limit = ssw * (1 + 1e-9) + 1e-12 * ss_total
    hits = sum(within(rng.permutation(codes)) <= limit for _ in range(nperm))
    return {"statistic": f, "p_value": (1 + hits) / (1 + nperm), "r2": 1 - ssw / ss_total, "df_between": df[0],
            "df_within": df[1], "ss_between": ss_total - ssw, "ss_within": ssw, "permutations": nperm, "seed": SEED}


def spatial_median(x):
    """Point with the smallest sum of distances to the rows of x (Weiszfeld)."""
    m = np.median(x, axis=0)
    for _ in range(5000):
        w = 1 / np.maximum(np.linalg.norm(x - m, axis=1), 1e-12)
        new = w @ x / w.sum()
        done = np.abs(new - m).max() < 1e-10
        m = new
        if done:
            break
    # The median can be one of the points, where the iteration converges slowly
    cand = np.vstack([m, x])
    return cand[np.linalg.norm(cand[:, None] - x, axis=2).sum(axis=1).argmin()]


def permdisp(coords, eig, codes, nperm, rng):
    """Homogeneity of dispersion as in vegan::betadisper (spatial median, bias.adjust = TRUE) and permutest."""
    d2 = np.zeros(len(codes))
    for g in np.unique(codes):
        x = coords[codes == g]
        for axes, sign in ((eig > 0, 1), (eig < 0, -1)):
            if axes.any():
                d2[codes == g] += sign * ((x[:, axes] - spatial_median(x[:, axes]))**2).sum(axis=1)
    if (d2 < -1e-14).any():
        logger.warning("%d squared distance(s) to the group median are negative and set to 0.", (d2 < -1e-14).sum())
    size = np.bincount(codes)
    # Distances to the median of a small group are too short, hence the factor
    dist = np.sqrt(np.maximum(d2, 0) * (size / (size - 1))[codes])
    dist[dist < 1e-7] = 0               # rounding noise
    df = (len(size) - 1, len(codes) - len(size))

    def anova(y):
        mean = np.bincount(codes, y) / size
        return (size * (mean - y.mean())**2).sum(), ((y - mean[codes])**2).sum()

    ssb, ssw = anova(dist)
    out = {"statistic": np.nan, "p_value": np.nan, "df_between": df[0], "df_within": df[1], "ss_between": ssb,
           "ss_within": ssw, "permutations": nperm, "seed": SEED}
    if ssw <= 1e-8 * (dist @ dist):
        logger.warning("PERMDISP is not defined: distances to the median do not vary within groups.")
        return out, dist
    resid = dist - (np.bincount(codes, dist) / size)[codes]
    f = ssb / df[0] / (ssw / df[1])
    hits = 0
    for _ in range(nperm):
        b, w = anova(rng.permutation(resid))
        hits += b / df[0] / (w / df[1]) >= f - 1.5e-8
    return {**out, "statistic": f, "p_value": (1 + hits) / (1 + nperm)}, dist


def main():
    if len(sys.argv) != 4:
        raise ValueError("usage: python community_analysis.py <species_matrix_csv> <metadata_csv> <output_dir>")
    sp_file, meta_file, output_dir = sys.argv[1], sys.argv[2], Path(sys.argv[3])

    log_step(1, "Load and check the species matrix and metadata")
    sp, group = load_data(sp_file, meta_file)
    output_dir.mkdir(parents=True, exist_ok=True)
    for name in TEST_FILES:             # results of an earlier run must not pass for results of this one
        (output_dir / name).unlink(missing_ok=True)
    logger.info("Sites: %d | Species: %d (%d absent from all sites)", *sp.shape, (sp.sum() == 0).sum())
    log_decision("random_seed", SEED, "makes the permutation tests repeatable")

    log_step(2, "Alpha diversity")
    div = alpha_diversity(sp)
    div.to_csv(output_dir / "diversity_metrics.csv", index=False)
    logger.info("Mean richness: %.1f | Mean Shannon (natural log): %.2f", div["richness"].mean(), div["shannon"].mean())

    log_step(3, "Bray-Curtis dissimilarity")
    log_decision("distance_metric", "bray-curtis", "abundances as given, no transformation; used in every step below")
    dm = bray_curtis_matrix(sp)
    if dm.max() < 1e-12:
        raise ValueError("all sites have the same composition, so there is nothing to ordinate or test.")
    pd.DataFrame(dm, index=sp.index, columns=sp.index).to_csv(output_dir / "bray_curtis_matrix.csv")

    log_step(4, "PCoA ordination")
    coords, eig = pcoa(dm)
    positive = eig[eig > 0]
    share = np.where(eig > 0, eig / positive.sum(), np.nan)
    pd.DataFrame({"axis": np.arange(1, len(eig) + 1), "eigenvalue": eig, "share_of_positive": share}).to_csv(
        output_dir / "pcoa_eigenvalues.csv", index=False)
    logger.info("Negative eigenvalues: %d, %.1f%% of the sum of the positive ones (imaginary axes, not plotted).",
                (eig < 0).sum(), -100 * eig[eig < 0].sum() / positive.sum())
    xy = np.column_stack([coords[:, :len(positive)], np.zeros(len(sp))])[:, :2]   # zeros if there is only one axis
    scores = pd.DataFrame(xy, index=sp.index, columns=["PC1", "PC2"])
    if group is not None:
        scores["group"] = group
    scores.to_csv(output_dir / "pcoa_scores.csv")
    fig, ax = plt.subplots(figsize=(7, 6))
    for name, sub in (scores.groupby("group") if group is not None else [(None, scores)]):
        ax.scatter(sub["PC1"], sub["PC2"], label=name, s=50, alpha=0.8)
    for i, label in enumerate((ax.set_xlabel, ax.set_ylabel)):
        label(f"PC{i + 1} ({100 * share[i] if i < len(positive) else 0:.1f}% of positive eigenvalues)")
    ax.set_title("PCoA (Bray-Curtis)")
    ax.set_aspect("equal", "datalim")
    if group is not None:
        ax.legend()
    fig.tight_layout()
    fig.savefig(output_dir / "pcoa_plot.png", dpi=150)
    plt.close(fig)

    log_step(5, "PERMANOVA and PERMDISP")
    if group is None:
        logger.warning("No 'group' column, so PERMANOVA and PERMDISP are skipped. To run them, name the grouping column 'group'.")
    else:
        log_decision("permutations", NPERM, "free permutation of sites; not valid for paired, nested or repeated sites")
        codes, names = pd.factorize(group, sort=True)
        rng = np.random.default_rng(SEED)
        perm = permanova(dm, codes, NPERM, rng)
        disp, dist = permdisp(coords, eig, codes, NPERM, rng)
        pd.DataFrame([perm]).to_csv(output_dir / "permanova_results.csv", index=False)
        pd.DataFrame([disp]).to_csv(output_dir / "permdisp_results.csv", index=False)
        pd.DataFrame({"site": sp.index, "group": group.values, "distance_to_median": dist}).to_csv(
            output_dir / "permdisp_distances.csv", index=False)
        logger.info("PERMANOVA: F = %.3f | R2 = %.3f | p = %.4f", perm["statistic"], perm["r2"], perm["p_value"])
        logger.info("PERMDISP: F = %.3f | p = %.4f | mean distance to median: %s", disp["statistic"], disp["p_value"],
                    ", ".join(f"{n} {dist[codes == i].mean():.3f}" for i, n in enumerate(names)))
        if disp["p_value"] < 0.05:
            logger.warning("Dispersion differs between groups: a low PERMANOVA p-value may come from spread, not from composition.")

    log_step(6, "Hierarchical clustering")
    log_decision("linkage_method", "average (UPGMA)", "valid for Bray-Curtis; Ward assumes Euclidean distances")
    cond = squareform(dm, checks=False)
    tree = linkage(cond, method="average")
    c = cophenet(tree, cond)[0]
    logger.info("Cophenetic correlation: %.3f", c)
    if c < 0.7:
        logger.warning("Cophenetic correlation below 0.70: the dendrogram represents the distances poorly.")
    fig, ax = plt.subplots(figsize=(min(max(8, len(sp) / 3), 60), 5))
    dendrogram(tree, labels=list(sp.index), ax=ax, leaf_rotation=90, leaf_font_size=8)
    ax.set_title(f"UPGMA clustering (Bray-Curtis) | cophenetic r = {c:.3f}")
    fig.tight_layout()
    fig.savefig(output_dir / "cluster_dendrogram.png", dpi=150)
    plt.close(fig)
    logger.info("Outputs written to: %s", output_dir)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        logger.error("Stopped: %s", e, exc_info=not isinstance(e, ValueError))
        sys.exit(1)
