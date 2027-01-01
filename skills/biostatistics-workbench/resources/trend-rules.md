# Rules for Trends in Time Series

For `scripts/trend_analysis.py`. It answers one question: does the series of a site rise or fall over the years, and how fast?

## Before the test

- One value per period and site. Reduce daily or irregular data first (mean, or sum for rainfall), always with the same rule.
- Gaps are allowed and counted in `n_gaps`. A gap that is not random (clouds in the wet season, no surveys in bad years)
  can create or hide a trend, and no test corrects it. The same holds for a change of sensor or method.
- Choose the start and end years before looking at the data. Starting at a fire or a drought creates a trend.

## What the script computes

| Item | Method |
|------|--------|
| Test, `--period 1` | Mann-Kendall, variance corrected for ties |
| Test, `--period` above 1 | Seasonal Kendall (Hirsch et al. 1982): each season is compared only with itself and the S values are added |
| Slope | Median of all pairwise slopes within the same season, per year (Sen 1968) |
| CI of the slope | Ranks of the pairwise slopes, with the corrected variance. Empty when there are too few pairs for it |
| `p_raw` | Assumes independent values. Do not report it alone |
| `p_corrected` | Variance of S multiplied by `variance_inflation`, the idea of Hamed and Rao (1998), with an AR(1) model |
| `p_fdr` | Benjamini-Hochberg over the sites. With several sites, use this one |
| Anomaly `z` | (value - mean) / SD of the same season and site, over the `baseline` years |

The correction differs from the published one: the autocorrelation at each lag is not estimated separately, which is
unstable in short series. One AR(1) coefficient is estimated from lags 1 and 2 of the residuals (without season and
straight line), after turning them into normal scores so that outliers and skewed data do not hide it, and corrected for its
bias with the expected value for the same dates. Negative autocorrelation counts as zero.

## How often it finds a trend that does not exist

Simulated series without trend, test at 5%, 500 to 2000 series per cell. The Monte Carlo error is up to 3 points, or 4 in
the raw rates near 50%. The AR(1) columns are Gaussian. "AR + noise" is AR(1) 0.8 plus white noise
with the same variance, as in a persistent process measured with error. "Skewed" is exp(1.5 x), with x an AR(1) of 0.8.

| Series | n | AR(1) = 0: raw / corrected | 0.4: raw / corrected | 0.8: raw / corrected | AR + noise: corrected | Skewed: corrected |
|---|---|---|---|---|---|---|
| Annual | 20 | 5% / 3% | 15% / 5% | 45% / **24%** | 11% | **24%** |
| Annual | 30 | 4% / 2% | 18% / 6% | 47% / **15%** | 12% | **16%** |
| Annual | 40 | 4% / 2% | 18% / 5% | 48% / 11% | 12% | 12% |
| Annual | 60 | 5% / 2% | 19% / 5% | 49% / 9% | 12% | 12% |
| Annual | 120 | 5% / 3% | 19% / 6% | 50% / 8% | 10% | 9% |
| Annual | 240 | 6% / 4% | 15% / 4% | 50% / 8% | 11% | 8% |
| Quarterly | 20 | 4% / 2% | 12% / 4% | 37% / **18%** | 8% | **18%** |
| Quarterly | 40 | 5% / 2% | 15% / 4% | 45% / 10% | 11% | 12% |
| Quarterly | 80 | 5% / 2% | 18% / 4% | 49% / 7% | 11% | 9% |
| Monthly | 60 | 4% / 2% | 15% / 3% | 44% / 7% | 7% | 9% |
| Monthly | 120 | 4% / 2% | 19% / 4% | 49% / 5% | 10% | 9% |
| Monthly | 240 | 5% / 3% | 16% / 5% | 50% / 6% | 12% | 8% |

- The correction is near 5% for moderate autocorrelation (0.4), and cautious when there is none. With strong autocorrelation
  (0.8) it stays at 5 to 10% in long series, and up to 12% in skewed or noisy data, without a note in the output.
- It is not enough in short, strongly persistent series. The script writes a note below 60 values, or when the series is
  worth fewer than 8 independent values (`n / variance_inflation`). Then do not claim a trend from a p just below 0.05.
- Cycles of several years (such as El Nino) or long memory are not AR(1), and the rate can be higher than in the table.

## Reading the result

- Report the slope per year with its CI, the corrected p, n, gaps and years. A large p is not proof of stability: read the CI.
- A monotonic trend is not a cause. A step, such as a fire, also gives a small p: look at `trend_plot.png`.
- The note about opposite seasons means that the overall slope hides a rise in some months and a fall in others. Run those
  months separately.
- Sites close together are not independent, so many significant neighbours are less evidence than they seem.
- About 5% of normal values have |z| above 2. Set `--baseline` to the years before a disturbance, if there are at least 10.

The script does not search for breakpoints or measure recovery time.

## References

- Benjamini Y, Hochberg Y (1995) Controlling the false discovery rate. J. R. Stat. Soc. B 57:289-300.
- Hamed KH, Rao AR (1998) A modified Mann-Kendall trend test for autocorrelated data. J. Hydrol. 204:182-196.
- Hirsch RM, Slack JR, Smith RA (1982) Techniques of trend analysis for monthly water quality data. Water Resour. Res. 18:107-121.
- Mann HB (1945) Nonparametric tests against trend. Econometrica 13:245-259.
- Sen PK (1968) Estimates of the regression coefficient based on Kendall's tau. J. Am. Stat. Assoc. 63:1379-1389.
