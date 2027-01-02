#!/usr/bin/env python3
# ecological-agent-skills / Copyright (C) 2026 Francisco Diego Barros Barata
# SPDX-License-Identifier: GPL-3.0-or-later

"""
trend_analysis.py
Monotonic trend of a time series per site: (seasonal) Kendall test corrected for autocorrelation, and Sen slope per year.
Usage: python trend_analysis.py <data_csv> <output_dir> --value column --period 1|2|3|4|6|12|23 [--site column] [--baseline first_year-last_year]

The CSV needs a column 'date' (YYYY-MM-DD, YYYY-MM or YYYY) and at most one row per period and site. The order is free.
--period: values per year. 1 = annual, 4 = quarterly, 12 = monthly, 23 = 16-day composites that start on day 1, 17, ...
Above 1, only values of the same season are compared (January with January), so the annual cycle does not matter.
p_corrected: the variance of S is multiplied by the inflation that an AR(1) process gives (resources/trend-rules.md).
--baseline: years that give the mean and SD of each season for the anomalies. Default: all years.
Writes trend_results.csv, anomalies.csv and trend_plot.png
Requires: pandas, numpy, scipy, matplotlib
"""
import argparse
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

SKILL_NAME = "biostatistics-workbench"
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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

MISSING = ["", "NA", "N/A", "NaN", "nan", "NULL", "null"]
MIN_VALUES, MIN_YEARS = 10, 4
SHORT, FEW_EFFECTIVE = 60, 8                   # below these, false positives can exceed 5% (resources/trend-rules.md)
PERSISTENT = 0.9                               # from this AR(1) coefficient too
PHI = np.arange(0, 0.991, 0.01)                # AR(1) coefficients tried
MAX_PANELS = 12


class InputError(Exception):
    """The data or the arguments cannot give a valid answer."""


def read_series(path, value: str, site, period: int) -> pd.DataFrame:
    """Columns site, date, year, season (from 0), step (periods since year 0) and value, sorted by site and date."""
    if not Path(path).exists():
        raise InputError(f"Input file not found: {path}")
    try:
        raw = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise InputError(f"{path} has characters that are not UTF-8. Save the file as CSV UTF-8.") from None
    except (pd.errors.EmptyDataError, pd.errors.ParserError) as e:
        raise InputError(f"{path} is empty or is not a regular table: {e}") from None
    if not isinstance(raw.index, pd.RangeIndex):                                   # the first column became row names
        raise InputError(f"{path}: the rows have more values than the header. Correct the commas.")
    raw.columns = raw.columns.str.strip()
    wanted = ["date", value] + ([site] if site else [])
    unknown = [c for c in wanted if c not in raw.columns]
    if unknown or len(set(wanted)) < len(wanted):
        raise InputError(f"Columns not in the data: {unknown or 'none'}; each name can be used once. "
                         f"Available columns: {list(raw.columns)}")
    raw = raw[wanted].apply(lambda x: x.str.strip())
    raw = raw[(raw != "").any(axis=1)]                                             # blank rows at the end of the sheet
    text = raw[value]
    number = pd.to_numeric(text.where(~text.isin(MISSING)), errors="coerce")
    bad = text[(number.isna() & ~text.isin(MISSING)) | np.isinf(number)]
    if len(bad):
        raise InputError(f"Column '{value}' has values that are not numbers, such as {list(bad.unique()[:5])}. "
                         "Correct them (decimals need a point) or leave them empty.")
    date = pd.to_datetime((raw["date"] + "-01-01").str[:10], format="%Y-%m-%d", errors="coerce")
    bad = raw["date"][date.isna() | ~raw["date"].str.fullmatch(r"\d{4}(-\d{2}){0,2}")]
    if len(bad):
        raise InputError(f"Dates must be YYYY-MM-DD, YYYY-MM or YYYY. Found {list(bad.unique()[:5])}.")
    if period > 1 and (raw["date"].str.len() == 4).any():
        raise InputError(f"Some dates are only a year, but --period is {period}. Use --period 1 or give the month.")
    season = (date.dt.dayofyear - 1) // 16 if period == 23 else (date.dt.month - 1) * period // 12
    data = pd.DataFrame({"site": raw[site] if site else "all", "date": date, "year": date.dt.year, "season": season,
                         "step": date.dt.year * period + season, "value": number})
    if data["site"].isin(MISSING).any():
        raise InputError(f"Column '{site}' is empty in {data['site'].isin(MISSING).sum()} rows.")
    if data["value"].isna().any():
        logger.warning("%d of %d rows have no value and count as gaps.", data["value"].isna().sum(), len(data))
    data = data.dropna(subset="value").sort_values(["site", "date"], kind="stable").reset_index(drop=True)
    if data.empty:
        raise InputError(f"Column '{value}' has no values.")
    twice = data[data.duplicated(["site", "step"], keep=False)]
    if len(twice):
        raise InputError(f"More than one value in the same period (--period {period}): site {twice['site'].iloc[0]}, "
                         f"{', '.join(twice['date'].dt.strftime('%Y-%m-%d')[:2])}. Is --period right? Are there several sites "
                         "(--site)? Otherwise make one value per period first, such as the mean or the sum.")
    return data


def spacing(step: np.ndarray, period: int, site: str) -> int:
    """Periods between planned observations. Above 1 only for surveys every 2, 3, ... years."""
    unit = int(np.gcd.reduce(np.diff(step)))
    if period > 1 and unit > 1:
        raise InputError(f"Site {site}: the values are always {unit} periods apart (or a multiple), so --period {period} "
                         f"is not the sampling interval. Use {'--period 1' if unit % period == 0 else 'the values per year'}.")
    return unit


def variance_inflation(step, season, x, weight, unit: int):
    """How much autocorrelation multiplies the variance of S. Returns (AR(1) coefficient, inflation).

    The residuals (season means and a straight line removed) have less autocorrelation than the series itself.
    For each coefficient in PHI the expected residual autocorrelation is known, which corrects that bias. The larger
    of the coefficients from lags 1 and 2 is used: white noise on top of an AR(1) process hides part of lag 1.
    Normal scores of the residuals are used: in skewed data or with outliers, the autocorrelation of the values is too low."""
    X = np.column_stack([season[:, None] == np.unique(season), step - step.mean()]).astype(float)
    Q = np.linalg.qr(X)[0]
    M = np.eye(len(x)) - Q @ Q.T
    r = M @ x
    if r @ r < 1e-16 * max(((x - x.mean()) ** 2).sum(), 1e-300):                   # exact line, or a constant series
        return 0.0, 1.0
    r = M @ stats.norm.ppf((stats.rankdata(np.round(r / r.std(), 9)) - 0.5) / len(r))
    lag = np.abs(step[:, None] - step) // unit
    powers = PHI[:, None] ** np.arange(lag.max() + 1)
    by_lag = lambda a: powers @ np.bincount(lag.ravel(), a.ravel())
    phi = 0.0
    for h in (1, 2):
        L = (lag == h).astype(float)
        if L.any():
            expected = np.maximum.accumulate(by_lag(M @ L @ M) / by_lag(M))
            phi = max(phi, float(np.interp(r @ L @ r / (r @ r), expected, PHI)))
    ranks = 6 / np.pi * np.arcsin(phi ** lag / 2)                                  # correlation between ranks
    # A strongly autocorrelated series varies little inside the period, so its ranks are spread as if the values were
    # further apart: each season is divided by the SD expected within it. Without this, the inflation falls to 1 near phi = 1.
    w = weight.copy()
    for s in np.unique(season):
        inside = season == s
        m = inside.sum()
        if m > 1:
            w[inside] /= np.sqrt(1 - (ranks[np.ix_(inside, inside)].sum() - m) / (m * (m - 1)))
    return phi, max(1.0, float(w @ ranks @ w / (weight @ weight)))


def kendall(d: pd.DataFrame, period: int, unit: int) -> dict:
    """Test and slope of one site."""
    step, season, year, x = (d[c].to_numpy() for c in ("step", "season", "year", "value"))
    n = len(x)
    i, j = np.nonzero((season[:, None] == season) & (step[:, None] < step))         # pairs of the same season, i earlier
    sign = np.sign(x[j] - x[i])
    S, var, pairs, z_season, weight = sign.sum(), 0.0, 0.0, [], np.zeros(n)
    for s in np.unique(season):
        inside = season == s
        m, ties = inside.sum(), np.unique(x[inside], return_counts=True)[1]
        full = m * (m - 1) * (2 * m + 5) / 18
        v = full - (ties * (ties - 1) * (2 * ties + 5)).sum() / 18                  # variance of S with ties
        if v > 0:
            weight[inside] = (2 * np.arange(m) - m + 1) * np.sqrt(v / full)         # S is close to sum(weight * rank)
            z_season.append(sign[season[i] == s].sum() / np.sqrt(v))
        var += v
        all_pairs = m * (m - 1) / 2
        pairs += np.sqrt(all_pairs * (all_pairs - (ties * (ties - 1)).sum() / 2))   # as in tau-b
    phi, inflation = variance_inflation(step, season, x, weight, unit) if var > 0 else (0.0, 1.0)
    z = np.sign(S) * max(abs(S) - 1, 0) / np.sqrt([var, var * inflation]) if var > 0 else np.zeros(2)
    p = 2 * stats.norm.sf(np.abs(z))
    slopes = np.sort((x[j] - x[i]) / (year[j] - year[i]))
    half = stats.norm.ppf(0.975) * np.sqrt(var * inflation)
    low, high = (len(slopes) - half) / 2 - 1, (len(slopes) + half) / 2              # positions, from 0
    ci = np.interp([low, high], np.arange(len(slopes)), slopes) if low >= 0 else [np.nan] * 2
    notes = []
    if var == 0:
        notes.append("constant, or no season seen twice")
    if n < SHORT or n / inflation < FEW_EFFECTIVE:
        notes.append("short for the correction: false positives can exceed 5%")
    if phi >= PERSISTENT:
        notes.append("autocorrelation of 0.9 or more: a trend cannot be told from slow random change")
    gaps = (step[-1] - step[0]) // unit + 1 - n
    if gaps > n or (np.diff(step) == unit).sum() < n / 2:
        notes.append("many gaps: autocorrelation poorly known")
    limit = stats.norm.ppf(1 - 0.025 / max(len(z_season), 1))
    if z_season and min(z_season) < -limit and max(z_season) > limit:
        notes.append("seasons with opposite trends: one overall trend is misleading")
    return {"n": n, "n_gaps": gaps, "first": d["date"].iloc[0].date(),
            "last": d["date"].iloc[-1].date(), "S": int(S), "tau": S / pairs if pairs else np.nan, "z": z[0], "p_raw": p[0],
            "ar1": phi, "variance_inflation": inflation, "z_corrected": z[1], "p_corrected": p[1],
            "sen_slope_per_year": np.median(slopes), "slope_ci_low": ci[0], "slope_ci_high": ci[1],
            "method": ("seasonal Kendall" if period > 1 else "Mann-Kendall") + ", AR(1) variance correction",
            "note": "; ".join(notes)}


def fdr(p: pd.Series) -> pd.Series:
    """Benjamini-Hochberg adjusted p-values; sites without a test are not counted."""
    q, known = pd.Series(np.nan, index=p.index), p.dropna().sort_values(ascending=False)
    q[known.index] = (known * len(known) / np.arange(len(known), 0, -1)).cummin()
    return q


def anomalies(data: pd.DataFrame, baseline) -> pd.DataFrame:
    """Difference from the mean of the same season and site, in SD of that season, over the baseline years."""
    first, last = baseline or (data["year"].min(), data["year"].max())
    base = data[data["year"].between(first, last)].groupby(["site", "season"])["value"].agg(["mean", "std", "count"])
    out = data.join(base, on=["site", "season"])
    enough = (out["count"] >= 3) & (out["std"] > 1e-12 * out["mean"].abs())
    out["anomaly"] = out["value"] - out["mean"]
    out["z"] = (out["anomaly"] / out["std"]).where(enough)
    if not enough.all():
        logger.warning("%d values have no z: their season has fewer than 3 baseline values, or no variation.", (~enough).sum())
    if base["count"].median() < 10:
        logger.warning("About %.0f baseline values per season: mean and SD are imprecise, and a value inside the baseline "
                       "cannot have |z| above (k - 1) / sqrt(k), with k values.", base["count"].median())
    out["season"] += 1
    out["date"] = out["date"].dt.date
    out["baseline"] = f"{first}-{last}"
    return out.rename(columns={"mean": "baseline_mean", "std": "baseline_sd", "count": "baseline_n"})[
        ["site", "date", "season", "value", "baseline_mean", "baseline_sd", "baseline_n", "anomaly", "z", "baseline"]]


def plot(data: pd.DataFrame, table: pd.DataFrame, z: pd.Series, value: str, period: int, path: Path) -> None:
    shown = table[:MAX_PANELS]
    value = value.replace("$", r"\$")                                              # not a formula
    if len(table) > len(shown):
        logger.warning("The plot shows the first %d of %d sites.", len(shown), len(table))
    fig, axes = plt.subplots(len(shown), 1, figsize=(9, 2.8 * len(shown) + 0.6), squeeze=False)
    for ax, r in zip(axes[:, 0], shown.itertuples()):
        d = data[data["site"] == r.site]
        t = d["step"] / period
        full = pd.Series(d["value"].to_numpy(), index=d["step"]).reindex(range(d["step"].min(), d["step"].max() + 1))
        line = full if period > 1 else full.dropna()                                # a gap breaks the line
        ax.plot(line.index / period, line, color="0.6", marker=".", markersize=4, linewidth=1, label=value)
        far = z[d.index].abs() > 2
        ax.plot(t[far], d["value"][far], "o", color="tab:orange", markersize=5, label="|z| > 2 for its season")
        title = str(r.site).replace("$", r"\$")
        if not np.isnan(r.p_corrected):
            fit = np.median(d["value"] - r.sen_slope_per_year * t) + r.sen_slope_per_year * t
            ax.plot(t, fit, color="tab:blue", linewidth=2, label="Sen slope")
            title += f": {r.sen_slope_per_year:.3g} per year, corrected p = {r.p_corrected:.2g}"
        ax.set_title(title, fontsize=10)
        ax.set_ylabel(value)
    axes[0, 0].legend(fontsize=8)
    axes[-1, 0].set_xlabel("Year")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def run(data_csv: str, output_dir: Path, value: str, period: int, site=None, baseline=None) -> None:
    if baseline:
        m = re.fullmatch(r"(\d{4})-(\d{4})", baseline)
        baseline = m and tuple(map(int, m.groups()))
        if not baseline or baseline[0] > baseline[1]:
            raise InputError("--baseline must be two years, such as 2001-2010.")
    data = read_series(data_csv, value, site, period)
    if baseline and not data["year"].between(*baseline).any():
        raise InputError(f"No values in the baseline {baseline[0]}-{baseline[1]}.")

    rows = []
    for name, d in data.groupby("site", sort=True):
        if len(d) < MIN_VALUES or d["year"].max() - d["year"].min() + 1 < MIN_YEARS:
            rows.append({"site": name, "n": len(d), "first": d["date"].iloc[0].date(), "last": d["date"].iloc[-1].date(),
                         "note": f"not tested: fewer than {MIN_VALUES} values or {MIN_YEARS} years"})
        else:
            rows.append({"site": name, **kendall(d, period, spacing(d["step"].to_numpy(), period, name))})
    table = pd.DataFrame(rows)
    if "p_corrected" not in table:
        raise InputError(f"Too short: every series has fewer than {MIN_VALUES} values or {MIN_YEARS} years.")
    table.insert(table.columns.get_loc("p_corrected") + 1, "p_fdr", fdr(table["p_corrected"]))
    z = anomalies(data, baseline)

    for r in table.itertuples():
        if not np.isnan(r.p_corrected):
            logger.info("%s: n = %d, %d gaps, tau = %.3f, slope = %.4g per year (95%% CI %.4g to %.4g), p = %.3g, "
                        "corrected p = %.3g", r.site, r.n, r.n_gaps, r.tau, r.sen_slope_per_year, r.slope_ci_low,
                        r.slope_ci_high, r.p_raw, r.p_corrected)
        if r.note:
            logger.warning("%s: %s.", r.site, r.note)
    if len(table) > 1:
        logger.info("%d sites: judge each one by p_fdr, not by p_corrected.", len(table))
    output_dir.mkdir(parents=True, exist_ok=True)
    table.to_csv(output_dir / "trend_results.csv", index=False)
    z.to_csv(output_dir / "anomalies.csv", index=False)
    plot(data, table, z["z"], value, period, output_dir / "trend_plot.png")
    logger.info("Outputs written to: %s", output_dir)


def main():
    parser = argparse.ArgumentParser(description="Trend of time series, corrected for season and autocorrelation")
    parser.add_argument("data_csv")
    parser.add_argument("output_dir")
    parser.add_argument("--value", required=True, help="Column with the measurements")
    parser.add_argument("--period", required=True, type=int, choices=[1, 2, 3, 4, 6, 12, 23], help="Values per year")
    parser.add_argument("--site", default=None, help="Column that separates the series")
    parser.add_argument("--baseline", default=None, help="Years for the anomalies, such as 2001-2010")
    args = parser.parse_args()
    try:
        run(args.data_csv, Path(args.output_dir), args.value, args.period, args.site, args.baseline)
    except InputError as e:
        logger.error("%s", e)
        sys.exit(1)
    except Exception as e:
        logger.error("Unexpected error: %s\nCheck: the format of the CSV file and the values of the columns used", e)
        raise


if __name__ == "__main__":
    main()
