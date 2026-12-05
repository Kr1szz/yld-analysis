# Evaluation upgrades (Sringeri)

Improvements round, Phase F. Proxy labels throughout; descriptive comparisons.

## Variograms and CV block size

| variable         |   n_points |   nugget |   psill |   range_m | converged   |
|:-----------------|-----------:|---------:|--------:|----------:|:------------|
| at_risk (target) |         95 |   0.2    |  0.0293 |   5898.96 | True        |
| dNDRE_adj        |         95 |   0.0005 |  0.0002 |   3842.37 | True        |
| SAVI_2023        |         95 |   0.0025 |  0.0015 |   6509.28 | True        |
| dNDMI_23_24      |         95 |   0.0014 |  0.0002 |   6618.08 | True        |
| NDMI_2024        |         95 |   0.0082 |  0.0009 |   3762.97 | True        |
| dSAVI_23_24      |         95 |   0.0007 |  0.0001 |   6746.06 | True        |
| NDRE_2024        |         95 |   0      |  0.0044 |   1543.72 | True        |

Block size: **6.7 km** (largest variogram range). `--cv-blocks range` uses square blocks of this size; the default `kmeans` keeps the published folds. Figure: `figures/variogram.png`.

## Blocking comparison (with a logistic baseline)

| blocking           | model        |   Kappa_mean |   Kappa_std |   Recall_atrisk_mean |   F1_macro_mean |   ROC_AUC_mean |
|:-------------------|:-------------|-------------:|------------:|---------------------:|----------------:|---------------:|
| kmeans (published) | AdaBoost     |        0.142 |       0.052 |                0.529 |           0.565 |          0.618 |
| kmeans (published) | Logistic     |        0.155 |       0.054 |                0.658 |           0.558 |          0.624 |
| kmeans (published) | RandomForest |        0.224 |       0.091 |                0.594 |           0.607 |          0.646 |
| kmeans (published) | SVM          |       -0.039 |       0.082 |                0.097 |           0.446 |          0.582 |
| range grid 6.7 km  | AdaBoost     |        0.221 |       0.1   |                0.548 |           0.609 |          0.686 |
| range grid 6.7 km  | Logistic     |        0.202 |       0.032 |                0.684 |           0.585 |          0.677 |
| range grid 6.7 km  | RandomForest |        0.256 |       0.096 |                0.555 |           0.626 |          0.692 |
| range grid 6.7 km  | SVM          |        0.077 |       0.059 |                0.103 |           0.482 |          0.667 |

Figure: `figures/blocking_comparison.png`. The logistic model is evaluated here only; the published model set (RF, SVM, AdaBoost) is unchanged.

## Calibration

| model        | setting                   |   Brier |   Kappa_mean |
|:-------------|:--------------------------|--------:|-------------:|
| AdaBoost     | uncalibrated              |  0.2326 |       0.1416 |
| Logistic     | uncalibrated              |  0.2385 |       0.1547 |
| RandomForest | uncalibrated              |  0.2336 |       0.2237 |
| SVM          | uncalibrated              |  0.2244 |      -0.039  |
| AdaBoost     | isotonic (training folds) |  0.2192 |       0.0822 |
| Logistic     | isotonic (training folds) |  0.2328 |      -0.0195 |
| RandomForest | isotonic (training folds) |  0.2202 |       0.0618 |
| SVM          | isotonic (training folds) |  0.2384 |       0.0291 |

Isotonic calibration is fitted inside each training fold (inner spatial out-of-fold probabilities). Calibration is monotone, so the within-taluk percentile priority bands are unchanged by it (up to ties); it matters for reading probabilities as risks. Figure: `figures/reliability_diagrams.png`.

## Uncertainty

| layer                 |   median |    p90 |
|:----------------------|---------:|-------:|
| sd_across_models      |   0.0897 | 0.1459 |
| sd_across_fold_refits |   0.0851 | 0.1323 |
| entropy_mean_p        |   0.9663 | 0.9989 |

Maps: `maps/map_20_risk_uncertainty.png` (SD across models and across fold refits), `maps/map_21_priority_with_uncertainty.png` (priority band x uncertainty tercile).
