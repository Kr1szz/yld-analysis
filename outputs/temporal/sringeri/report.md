# Temporal validation: second outcome year (Sringeri)

Improvements round, Phase A. Proxy labels (weather-adjusted NDRE decline over two years), not field diagnoses. Source: Sentinel-2 L2A point-month table from Microsoft Planetary Computer at the 100 GEE point coordinates (`data/raw/sringeri_points_pc.csv`) with ERA5 weather (Open-Meteo); the GEE export is used only for the consistency check below.

## Primary results

**T1: temporal hold-out kappa and at-risk recall** (train: predictors 2023-24, labels 2023->2025; test: predictors 2024-25, labels 2024->2026; same points; 95 % point-bootstrap intervals).

| model        |   n_test |   n_atrisk |   Kappa |   Kappa_ci_low |   Kappa_ci_high |   Recall_atrisk |   Recall_atrisk_ci_low |   Recall_atrisk_ci_high |
|:-------------|---------:|-----------:|--------:|---------------:|----------------:|----------------:|-----------------------:|------------------------:|
| RandomForest |       96 |         25 |  -0.198 |         -0.364 |          -0.05  |            0.48 |                  0.278 |                   0.682 |
| SVM          |       96 |         25 |  -0.059 |         -0.126 |           0     |            0    |                  0     |                   0     |
| AdaBoost     |       96 |         25 |  -0.074 |         -0.2   |           0.037 |            0.72 |                  0.538 |                   0.889 |

**T2: change in T1 from the drainage + spread features** (`hydro_spread` minus baseline, paired point bootstrap on the same test points; descriptive, not a significance test).

| model        | metric        |   delta |   ci_low |   ci_high |   n_points |
|:-------------|:--------------|--------:|---------:|----------:|-----------:|
| RandomForest | Kappa         |   0.099 |   -0.113 |     0.304 |         96 |
| RandomForest | Recall_atrisk |   0     |   -0.286 |     0.276 |         96 |
| SVM          | Kappa         |   0.059 |    0     |     0.126 |         96 |
| SVM          | Recall_atrisk |   0     |    0     |     0     |         96 |
| AdaBoost     | Kappa         |  -0.047 |   -0.248 |     0.141 |         96 |
| AdaBoost     | Recall_atrisk |  -0.16  |   -0.462 |     0.13  |         96 |

## Exploratory

All variants, both settings:

| variant      | model        | setting                               |    OA |   Kappa |   F1_macro |   Recall_atrisk |   ROC_AUC |   Brier |
|:-------------|:-------------|:--------------------------------------|------:|--------:|-----------:|----------------:|----------:|--------:|
| baseline     | RandomForest | temporal hold-out (labels 2024->2026) | 0.281 |  -0.198 |      0.281 |           0.48  |     0.326 |   0.374 |
| baseline     | SVM          | temporal hold-out (labels 2024->2026) | 0.708 |  -0.059 |      0.415 |           0     |     0.344 |   0.204 |
| baseline     | AdaBoost     | temporal hold-out (labels 2024->2026) | 0.302 |  -0.074 |      0.298 |           0.72  |     0.343 |   0.31  |
| baseline     | AdaBoost     | spatial CV (labels 2023->2025)        | 0.654 |   0.175 |      0.587 |           0.407 |     0.659 | nan     |
| baseline     | RandomForest | spatial CV (labels 2023->2025)        | 0.662 |   0.222 |      0.61  |           0.48  |     0.66  | nan     |
| baseline     | SVM          | spatial CV (labels 2023->2025)        | 0.709 |   0.148 |      0.54  |           0.167 |     0.577 | nan     |
| hydro        | RandomForest | temporal hold-out (labels 2024->2026) | 0.271 |  -0.186 |      0.271 |           0.52  |     0.276 |   0.36  |
| hydro        | SVM          | temporal hold-out (labels 2024->2026) | 0.74  |   0     |      0.425 |           0     |     0.412 |   0.203 |
| hydro        | AdaBoost     | temporal hold-out (labels 2024->2026) | 0.344 |  -0.172 |      0.335 |           0.44  |     0.332 |   0.318 |
| hydro        | AdaBoost     | spatial CV (labels 2023->2025)        | 0.647 |   0.172 |      0.584 |           0.427 |     0.624 | nan     |
| hydro        | RandomForest | spatial CV (labels 2023->2025)        | 0.629 |   0.159 |      0.579 |           0.46  |     0.621 | nan     |
| hydro        | SVM          | spatial CV (labels 2023->2025)        | 0.678 |   0.09  |      0.519 |           0.167 |     0.545 | nan     |
| spread       | RandomForest | temporal hold-out (labels 2024->2026) | 0.438 |  -0.136 |      0.4   |           0.36  |     0.374 |   0.301 |
| spread       | SVM          | temporal hold-out (labels 2024->2026) | 0.646 |   0.056 |      0.528 |           0.28  |     0.531 |   0.226 |
| spread       | AdaBoost     | temporal hold-out (labels 2024->2026) | 0.438 |  -0.114 |      0.406 |           0.4   |     0.325 |   0.275 |
| spread       | AdaBoost     | spatial CV (labels 2023->2025)        | 0.668 |   0.111 |      0.543 |           0.233 |     0.575 | nan     |
| spread       | RandomForest | spatial CV (labels 2023->2025)        | 0.652 |   0.124 |      0.557 |           0.313 |     0.575 | nan     |
| spread       | SVM          | spatial CV (labels 2023->2025)        | 0.693 |   0.069 |      0.483 |           0.093 |     0.532 | nan     |
| hydro_spread | RandomForest | temporal hold-out (labels 2024->2026) | 0.406 |  -0.1   |      0.391 |           0.48  |     0.425 |   0.31  |
| hydro_spread | SVM          | temporal hold-out (labels 2024->2026) | 0.74  |   0     |      0.425 |           0     |     0.464 |   0.22  |
| hydro_spread | AdaBoost     | temporal hold-out (labels 2024->2026) | 0.333 |  -0.121 |      0.332 |           0.56  |     0.394 |   0.317 |
| hydro_spread | AdaBoost     | spatial CV (labels 2023->2025)        | 0.668 |   0.088 |      0.525 |           0.193 |     0.558 | nan     |
| hydro_spread | RandomForest | spatial CV (labels 2023->2025)        | 0.643 |   0.072 |      0.528 |           0.24  |     0.551 | nan     |
| hydro_spread | SVM          | spatial CV (labels 2023->2025)        | 0.666 |   0.029 |      0.476 |           0.107 |     0.524 | nan     |

Paired differences for every variant:

| variant      | model        | metric        |   delta |   ci_low |   ci_high |
|:-------------|:-------------|:--------------|--------:|---------:|----------:|
| hydro        | RandomForest | Kappa         |   0.012 |   -0.09  |     0.114 |
| hydro        | RandomForest | Recall_atrisk |   0.04  |   -0.095 |     0.182 |
| hydro        | SVM          | Kappa         |   0.059 |    0     |     0.126 |
| hydro        | SVM          | Recall_atrisk |   0     |    0     |     0     |
| hydro        | AdaBoost     | Kappa         |  -0.098 |   -0.248 |     0.032 |
| hydro        | AdaBoost     | Recall_atrisk |  -0.28  |   -0.464 |    -0.107 |
| spread       | RandomForest | Kappa         |   0.062 |   -0.067 |     0.188 |
| spread       | RandomForest | Recall_atrisk |  -0.12  |   -0.273 |     0     |
| spread       | SVM          | Kappa         |   0.115 |   -0.098 |     0.336 |
| spread       | SVM          | Recall_atrisk |   0.28  |    0.107 |     0.478 |
| spread       | AdaBoost     | Kappa         |  -0.04  |   -0.232 |     0.151 |
| spread       | AdaBoost     | Recall_atrisk |  -0.32  |   -0.556 |    -0.067 |
| hydro_spread | RandomForest | Kappa         |   0.099 |   -0.113 |     0.304 |
| hydro_spread | RandomForest | Recall_atrisk |   0     |   -0.286 |     0.276 |
| hydro_spread | SVM          | Kappa         |   0.059 |    0     |     0.126 |
| hydro_spread | SVM          | Recall_atrisk |   0     |    0     |     0     |
| hydro_spread | AdaBoost     | Kappa         |  -0.047 |   -0.248 |     0.141 |
| hydro_spread | AdaBoost     | Recall_atrisk |  -0.16  |   -0.462 |     0.13  |

### Label stability

| class_2025    |   Healthy |   Stressed |   Suspected YLD |   Non-canopy |
|:--------------|----------:|-----------:|----------------:|-------------:|
| Healthy       |        52 |         14 |               0 |            1 |
| Stressed      |        18 |          8 |               0 |            0 |
| Suspected YLD |         1 |          3 |               0 |            0 |
| Non-canopy    |         0 |          0 |               0 |            3 |

Rows: class from labels 2023->2025; columns: class from labels 2024->2026. The two labels share a year (2024 is the predictor/label boundary), so they are not independent. Figure: `figures/label_stability_matrix.png`.

Class counts: 2023->2025 {'Healthy': 67, 'Stressed': 26, 'Suspected YLD': 4, 'Non-canopy': 3}; 2024->2026 {'Healthy': 71, 'Stressed': 25, 'Non-canopy': 4}.

## Planetary Computer vs GEE (2023-2025)

| variable              | kind     |    n |      r |    rmse |   bias_pc_minus_gee |   slope |   sd_gee | material   |
|:----------------------|:---------|-----:|-------:|--------:|--------------------:|--------:|---------:|:-----------|
| B2                    | spectral | 2606 | 0.9243 |  0.0085 |              0.0005 |  0.9794 |   0.0209 | False      |
| B3                    | spectral | 2606 | 0.9423 |  0.0078 |              0.0003 |  0.9937 |   0.022  | False      |
| B4                    | spectral | 2606 | 0.9369 |  0.0092 |              0.0001 |  0.9657 |   0.0255 | False      |
| B5                    | spectral | 2606 | 0.9762 |  0.0063 |              0.0003 |  0.989  |   0.0287 | False      |
| B8                    | spectral | 2606 | 0.9411 |  0.0196 |              0.0003 |  0.9866 |   0.0553 | False      |
| B11                   | spectral | 2606 | 0.9898 |  0.007  |              0.0003 |  0.9823 |   0.0486 | False      |
| NDMI                  | spectral | 2606 | 0.9541 |  0.0339 |             -0.0019 |  0.9854 |   0.1093 | False      |
| NDRE                  | spectral | 2606 | 0.9405 |  0.0331 |             -0.0017 |  0.9662 |   0.0942 | False      |
| NDVI                  | spectral | 2606 | 0.9344 |  0.0463 |             -0.0002 |  0.9527 |   0.1264 | False      |
| Dewpoint_Mean_C       | weather  | 2606 | 0.9737 |  0.8241 |              0.3027 |  0.91   |   3.3147 | False      |
| Precip_Total_mm       | weather  | 2606 | 0.9783 | 38.0962 |             -5.7759 |  0.9496 | 181.756  | False      |
| Relative_Humidity_Pct | weather  | 2606 | 0.9797 |  5.7773 |              3.7287 |  0.7302 |  14.3108 | False      |
| Temp_Mean_C           | weather  | 2606 | 0.8688 |  0.7179 |             -0.0076 |  0.7981 |   1.4423 | False      |

Material = spectral variable with r < 0.8 or |bias| > 0.5 GEE SDs. Figure: `figures/pc_vs_gee_scatter.png`.

## Notes

- One source per experiment: both folds use the Planetary Computer table; the published GEE results are unchanged.
- The training labels are derived from data up to 2025 only; the 2026 test labels use all data.
- Spread features of a test point come from the 2025 training labels of the other points.
- Predictor-relative names (`_p1`, `_p2`, `_p1_p2`) let the 2023-24 model score 2024-25 predictors.
- 2026 has data up to November; the label season (Jan-May, Oct-Dec) lacks December 2026.
