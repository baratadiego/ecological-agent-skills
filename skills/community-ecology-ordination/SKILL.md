---
name: community-ecology-ordination
description: "Performs multivariate community ecology analyses including ordination, diversity metrics, and assemblage comparisons. Use this skill when the user mentions species composition, NMDS, PCA ordination, PERMANOVA, beta diversity, alpha diversity, species richness, Bray-Curtis dissimilarity, indicator species analysis, cluster analysis, species-by-site matrices, diversity indices, or assemblage structure comparisons."
skill_version: 2.0.0
maturity: core
---

# Skill: community-ecology-ordination

**Domain:** NMDS · PCA · PCoA · Diversity · Clustering · Composition  
**Phase:** 3 — Specialist  
**Used by:** analyze-community-structure

---

## Purpose

Guides the agent through multivariate analysis of ecological communities: ordination of species assemblages, diversity metric computation, beta diversity partitioning, cluster analysis, and hypothesis testing on community composition.

---

## When to Invoke

- Analysing species composition across multiple sites
- Comparing community structure between treatments, habitats, or time periods
- Computing alpha and beta diversity metrics
- Identifying species groups or site clusters

---

## Inputs

| Input | Format | Required |
|-------|--------|----------|
| Species matrix: sites in rows, species in columns, abundance or 0/1 | CSV, site id in the first column | Yes |
| Metadata per site | CSV, site id in the first column | Yes, for the scripts |
| Grouping variable | Metadata column named `group` | For the group tests |

The files must be comma-separated with a decimal point and saved as UTF-8 ("CSV UTF-8" in Excel). Spaces around names,
ids and values are ignored. Only blank cells and `NA` count as missing.

The scripts match the two files by site id, so the row order is free. They stop, with a message, on sites without
metadata, sites without a group, NA or empty cells, text or negative values, sites without individuals, repeated ids, a
`group` that differs between the files, and groups with fewer than 3 sites. Fix the data, and report what was removed.
Check the group sizes in the log: a misspelt label makes an extra group.

---

## Outputs

| Output | Written by | Description |
|--------|------------|-------------|
| `diversity_metrics.csv` | both scripts | Richness, Shannon (natural log) and Simpson (1 - D) per site |
| `bray_curtis_matrix.csv` | both scripts | Dissimilarity between all pairs of sites |
| `permanova_results.csv` | both scripts | Pseudo-F, R2, p-value, degrees of freedom, sums of squares, permutations, seed |
| `permdisp_results.csv`, `permdisp_distances.csv` | both scripts | Test of equal dispersion, and the distance of each site to its group median, with the small-sample correction |
| `cluster_dendrogram.png` | both scripts | UPGMA clustering with its cophenetic correlation |
| `ordination_plot.png`, `nmds_scores.csv` | R script | NMDS plot with the stress value; site scores |
| `permanova_results.txt` | R script | The tables as printed by vegan |
| `pcoa_plot.png`, `pcoa_scores.csv`, `pcoa_eigenvalues.csv` | Python script | PCoA plot, site scores, all eigenvalues including negative ones |
| `community_report.md` | the agent | Full analysis narrative |

The two scripts give the same diversity, distances, F and R2. The p-values come from different random permutations and
differ slightly.

---

## Steps

Steps marked *(script)* are done by the scripts below. The agent writes the code for the others.

### 1. Data Preparation
- Remove sites without individuals and report how many
- Decide whether to keep species found at only one site
- Transform the matrix (square root, Hellinger, presence/absence) **before** running a script; the scripts use the values
  as given, in every step. On a 0/1 matrix, Bray-Curtis is the Sørensen dissimilarity
- Bray-Curtis also reflects total abundance. If sampling effort differs, standardise or rarefy first

### 2. Alpha Diversity
- Richness, Shannon and Simpson per site *(script)*
- Rarefaction curves from counts of individuals, to assess sampling adequacy
- Mean and standard error per group

### 3. Ordination
- NMDS with k = 2, up to 50 random starts *(R script)*. Report the stress. Below 0.1 is good, 0.1 to 0.2 usable, above 0.2
  unreliable, and near 0 usually means too few sites or groups with nothing in common
- Stress always falls when k increases, so choose the smallest k with acceptable stress, not the k with the lowest stress
- PCoA *(Python script)*. Report the share of the axes and the size of the negative eigenvalues
- PCA only on environmental variables (correlation matrix) or on Hellinger-transformed abundances

### 4. Beta Diversity Partitioning
- Partition total beta diversity into turnover and nestedness (R package `betapart`)

### 5. Hypothesis Testing
- PERMANOVA: do groups differ in composition? *(script)*. Report pseudo-F, R2, p and the number of permutations
- PERMDISP: do groups differ in dispersion? *(script)*. Always report it with PERMANOVA. The scripts use the small-sample
  correction (`bias.adjust = TRUE` in vegan); without it small groups look less variable than they are. With fewer than
  5 sites in a group and very unequal sizes, the test still rejects somewhat too often
- If all sites within each group are identical, the PERMANOVA F is infinite (`Inf`). If distances to the median do not vary
  within groups, PERMDISP is not defined and its F and p are empty or `NA`
- The scripts permute sites freely and test one factor. For blocks, repeated visits, nested sites or several factors, use
  `vegan::adonis2` with a restricted permutation design (`permute::how`)
- A p-value cannot be lower than 1 / (permutations + 1). Very small groups raise this limit, because few different
  arrangements exist: with 3 + 3 sites p cannot be much below 0.1, so the test cannot reach 0.05. The R script then uses
  all permutations (719 for 6 sites) and reports that number

### 6. Species Contributions
- SIMPER: species that contribute to the dissimilarity between groups. It is descriptive and favours abundant, variable species
- IndVal: indicator species per group (R package `indicspecies`)

### 7. Cluster Analysis
- UPGMA (average linkage) on Bray-Curtis, with the cophenetic correlation *(script)*
- Ward linkage and k-means assume Euclidean distances. Use them on Hellinger-transformed data or on the square root of
  Bray-Curtis, not on Bray-Curtis itself
- Choose the number of clusters by silhouette width

---

## Scripts

Use these scripts before writing new code. Run them from the project root and replace `scripts/` with the full path
to the `scripts/` folder beside this file. `<required>` `[optional]`. Files listed under Outputs but not in this table
are written by the agent, not by a script.

| Command | What it does | Writes in `<output_dir>` |
|---|---|---|
| `Rscript scripts/community_analysis.R <species_matrix_csv> <metadata_csv> <output_dir>` | Diversity, NMDS, clustering, PERMANOVA and PERMDISP (vegan) | `diversity_metrics.csv`, `bray_curtis_matrix.csv`, `nmds_scores.csv`, `ordination_plot.png`, `cluster_dendrogram.png`, `permanova_results.csv`, `permanova_results.txt`, `permdisp_results.csv`, `permdisp_distances.csv` |
| `python scripts/community_analysis.py <species_matrix_csv> <metadata_csv> <output_dir>` | Diversity, PCoA, clustering, PERMANOVA and PERMDISP | `diversity_metrics.csv`, `bray_curtis_matrix.csv`, `pcoa_scores.csv`, `pcoa_eigenvalues.csv`, `pcoa_plot.png`, `cluster_dendrogram.png`, `permanova_results.csv`, `permdisp_results.csv`, `permdisp_distances.csv` |

Without a `group` column the tests are skipped with a warning and the other files are still written. Each run first
deletes the PERMANOVA and PERMDISP files of an earlier run in `<output_dir>`.

---

## Decision Points

| Condition | Diagnosis | Recommended Action |
|-----------|-----------|-------------------|
| n_sites < 5 per group | Insufficient replication for PERMANOVA | Treat the tests as descriptive (the scripts warn below 5 and stop below 3) |
| NMDS stress > 0.2 | Ordination distorting community distances | Use k = 3, or report the PCoA |
| NMDS stress > 0.3 | Ordination is unreliable | Do not use NMDS; switch to PCoA or PCA on transformed data |
| Species occurring in < 5% of sites | Rare species have little weight in Bray-Curtis on raw counts, but much in presence/absence | Repeat the analysis without them and report whether the result changes |
| PERMANOVA significant but PERMDISP also significant | Groups differ in dispersion, and perhaps also in composition | Report both; look at the ordination. With unequal group sizes PERMANOVA rejects too often when the smaller group is the more variable one, and too rarely in the opposite case |
| PERMANOVA significant but R2 < 0.05 | Small effect | Report R2 first |

---

## Key Decisions to Document

- Dissimilarity metric and rationale
- Rare species handling
- Data transformation applied
- Number of NMDS dimensions
- Permutation count, permutation design and seed
- Sites and species removed

---

## Tools and Libraries

**R:** `vegan`, `ggplot2` (script); `betapart`, `indicspecies` (other steps)  
**Python:** `numpy`, `pandas`, `scipy`, `matplotlib`

---

## Resources

- `resources/dissimilarity-metric-guide.md` — which metric for which data type
- `resources/nmds-interpretation-guide.md` — how to read and report NMDS plots
- `examples/example-prompts.md` — example requests

---

## Notes

- Report PERMDISP with every PERMANOVA; a difference in dispersion alone can make PERMANOVA significant
- Report the stress with every NMDS plot
- When sampling effort differs between sites, compare richness after rarefaction, not raw richness
