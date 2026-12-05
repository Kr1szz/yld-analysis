# Rainfall and YLD risk, Sringeri

**Plain answer.** Across 78 rainfall-vegetation tests for Sringeri, 0 pass a 5 % false-discovery rate. The largest association is prev_monsoon_mm vs ndvi_median (yearly): r = +0.46 [+0.03, +0.88], q = 1.00. So, with the data available, rainfall is **not detectably associated** with the YLD-risk proxy here; the intervals are wide enough that a moderate association cannot be ruled out either.

## 1. Which rainfall to trust

June-September totals by source (taluk means):

|   year |   gauge_mm |   chirps_mm |   era5_mm |
|-------:|-----------:|------------:|----------:|
|   2017 |        nan |        3408 |       nan |
|   2018 |        nan |        4045 |       nan |
|   2019 |        nan |        4311 |       nan |
|   2020 |        nan |        5589 |       nan |
|   2021 |       4008 |        4259 |       nan |
|   2022 |       4131 |        5214 |       nan |
|   2023 |        nan |        2857 |      1987 |
|   2024 |        963 |        5329 |      2918 |
|   2025 |       4576 |        3099 |      2688 |
|   2026 |       3240 |        2124 |       nan |

Monsoon months where the gauge differs from the gridded mean by more than 50 %: 2021-06, 2021-09, 2022-06, 2024-06, 2024-07, 2024-08, 2025-06, 2025-07, 2025-09, 2026-08, 2026-09.

Primary source: **CHIRPS v3** for every analysis (2017 onward, 5 km cells, so the 100 points fall in several cells instead of ERA5's two, and no gaps). The gauge validates it where they overlap; ERA5 is kept for comparison only.

## 2. Long yearly series (design A)

Earliest usable Sentinel-2 L2A dry season on Planetary Computer for these tiles: **2018** (2017 has 5 Jan-Apr dates; 2016 is not fully processed to L2A).

|   year |   n_months |   ndre_median |   ndvi_median |   valid_share |   share_below_baseline_1sd |
|-------:|-----------:|--------------:|--------------:|--------------:|---------------------------:|
|   2018 |          4 |         0.477 |         0.729 |             1 |                      0.004 |
|   2019 |          4 |         0.47  |         0.718 |             1 |                      0.012 |
|   2020 |          4 |         0.479 |         0.737 |             1 |                      0.049 |
|   2021 |          4 |         0.509 |         0.768 |             1 |                      0.013 |
|   2022 |          4 |         0.497 |         0.758 |             1 |                      0.039 |
|   2023 |          4 |         0.499 |         0.76  |             1 |                      0.078 |
|   2024 |          4 |         0.495 |         0.764 |             1 |                      0.109 |
|   2025 |          4 |         0.485 |         0.775 |             1 |                      0.183 |
|   2026 |          4 |         0.489 |         0.77  |             1 |                      0.169 |

First differences (primary):

| outcome                  | predictor          |   n |   pearson_r |   pearson_lo |   pearson_hi |   spearman_r |
|:-------------------------|:-------------------|----:|------------:|-------------:|-------------:|-------------:|
| ndre_median              | prev_monsoon_mm    |   8 |        0.18 |        -0.64 |         0.87 |         0.05 |
| ndre_median              | prev_year_total_mm |   8 |        0.05 |        -0.68 |         0.96 |        -0.12 |
| ndre_median              | prev_heavy_days    |   1 |      nan    |       nan    |       nan    |       nan    |
| ndre_median              | prev_wet_spell     |   1 |      nan    |       nan    |       nan    |       nan    |
| ndvi_median              | prev_monsoon_mm    |   8 |        0.46 |         0.03 |         0.88 |         0.38 |
| ndvi_median              | prev_year_total_mm |   8 |        0.32 |        -0.18 |         0.91 |         0.14 |
| ndvi_median              | prev_heavy_days    |   1 |      nan    |       nan    |       nan    |       nan    |
| ndvi_median              | prev_wet_spell     |   1 |      nan    |       nan    |       nan    |       nan    |
| share_below_baseline_1sd | prev_monsoon_mm    |   8 |        0.29 |        -0.73 |         0.9  |         0.26 |
| share_below_baseline_1sd | prev_year_total_mm |   8 |        0.29 |        -0.8  |         0.89 |         0.21 |
| share_below_baseline_1sd | prev_heavy_days    |   1 |      nan    |       nan    |       nan    |       nan    |
| share_below_baseline_1sd | prev_wet_spell     |   1 |      nan    |       nan    |       nan    |       nan    |

## 3. Rainfall x drainage at the sample points (design B)

12 CHIRPS cells cover the canopy points, so the effective sample for rainfall is the number of cells, not points; CIs resample whole cells.

| predictor             | outcome   |   n |   n_clusters |   pearson_r |   pearson_lo |   pearson_hi |   partial_r |   q_bh |
|:----------------------|:----------|----:|-------------:|------------:|-------------:|-------------:|------------:|-------:|
| monsoon_2023_mm       | dNDRE_adj |  95 |           12 |       0.15  |       -0.13  |        0.327 |       0.043 |  0.998 |
| monsoon_2023_mm       | at_risk   |  95 |           12 |      -0.138 |       -0.33  |        0.122 |      -0.072 |  0.998 |
| monsoon_2024_mm       | dNDRE_adj |  95 |           12 |       0.21  |       -0.041 |        0.363 |       0.08  |  0.998 |
| monsoon_2024_mm       | at_risk   |  95 |           12 |      -0.161 |       -0.337 |        0.084 |      -0.078 |  0.998 |
| monsoon_2023_anom_pct | dNDRE_adj |  95 |           12 |      -0.162 |       -0.369 |        0.055 |      -0.107 |  0.998 |
| monsoon_2023_anom_pct | at_risk   |  95 |           12 |       0.031 |       -0.225 |        0.286 |      -0.014 |  0.998 |
| monsoon_2024_anom_pct | dNDRE_adj |  95 |           12 |       0.266 |        0.088 |        0.411 |       0.124 |  0.998 |
| monsoon_2024_anom_pct | at_risk   |  95 |           12 |      -0.157 |       -0.381 |        0.003 |      -0.059 |  0.998 |
| annual_2023_mm        | dNDRE_adj |  95 |           12 |       0.146 |       -0.139 |        0.322 |       0.04  |  0.998 |
| annual_2023_mm        | at_risk   |  95 |           12 |      -0.136 |       -0.328 |        0.129 |      -0.071 |  0.998 |
| monsoon_clim_mm       | dNDRE_adj |  95 |           12 |       0.184 |       -0.099 |        0.346 |       0.066 |  0.998 |
| monsoon_clim_mm       | at_risk   |  95 |           12 |      -0.148 |       -0.326 |        0.111 |      -0.074 |  0.998 |

Interaction model (standardised; cluster-robust SE by CHIRPS cell): dNDRE_adj ~ rain anomaly 2024 x TWI + 2023 NDRE

| term             |    coef |   se_cluster |       t |      p |   n |   n_clusters |
|:-----------------|--------:|-------------:|--------:|-------:|----:|-------------:|
| intercept        | -0.0115 |       0.0024 | -4.8213 | 0.0005 |  95 |           12 |
| rain_anom_2024_z |  0.0027 |       0.0022 |  1.2385 | 0.2413 |  95 |           12 |
| twi_z            |  0.0031 |       0.0025 |  1.2416 | 0.2402 |  95 |           12 |
| NDRE_2023_z      | -0.0131 |       0.0017 | -7.8187 | 0      |  95 |           12 |
| rain_x_twi       |  0.0034 |       0.002  |  1.684  | 0.1203 |  95 |           12 |

## 4. Lagged monthly (deseasonalised)

Strongest lag for all canopy points: 5 months, r = +0.14 [+0.11, +0.17] (n = 2500 point-months). Lag 0 is same-month and shown only as the known cloud artefact.

## Regression checks against the earlier analysis

| check                                            | expected        |   reproduced |   n | source                                                    | matches   | note                           |
|:-------------------------------------------------|:----------------|-------------:|----:|:----------------------------------------------------------|:----------|:-------------------------------|
| same-month taluk rain vs taluk NDRE              | -0.42           |       -0.222 |  31 | ERA5 at the points (point-weighted), clear-sky taluk mean | False     | same sign, different magnitude |
| lag-5 rain vs taluk NDRE, raw                    | 0.72            |        0.6   |  26 | ERA5 at the points (point-weighted), clear-sky taluk mean | False     | same sign, different magnitude |
| lag-5 rain vs taluk NDRE, seasonal cycle removed | ~0 (disappears) |       -0.01  |  26 | ERA5 at the points (point-weighted), clear-sky taluk mean | True      |                                |
| same-month taluk rain vs taluk NDVI              | -0.42           |       -0.415 |  31 | ERA5 at the points (point-weighted), clear-sky taluk mean | True      |                                |
| lag-5 rain vs taluk NDVI, raw                    | 0.72            |        0.692 |  26 | ERA5 at the points (point-weighted), clear-sky taluk mean | True      |                                |
| lag-5 rain vs taluk NDVI, seasonal cycle removed | ~0 (disappears) |        0.497 |  26 | ERA5 at the points (point-weighted), clear-sky taluk mean | False     | not reproduced                 |
| ERA5 grid cells covering the 100 points          | 2               |        2     | nan | nan                                                       | True      |                                |
| 2024 monsoon total, WRD-SMS gauge (mm)           | 963             |      963.27  | nan | nan                                                       | True      |                                |
| 2024 monsoon total, ERA5 at the points (mm)      | 2644            |     2644.29  | nan | nan                                                       | True      |                                |
| fusion rain_cov_NDVI_2023 vs dNDRE_adj           | -0.47           |       -0.453 | nan | nan                                                       | True      |                                |
| ... partial, controlling for 2023 NDRE           | -0.22           |       -0.201 | nan | nan                                                       | True      |                                |

## Confounders

- Handled: the seasonal cycle (deseasonalised monthly series); shared trends (first differences); baseline canopy condition (partial correlations on 2023 NDRE); same-month cloud contamination (no same-month joins); spatial clustering of rainfall (cluster bootstrap by CHIRPS cell).
- Not handled: management (drainage maintenance, fungicide, fertiliser), garden age and variety, phytoplasma vector density, soil drainage beyond the 250 m SoilGrids layer, and the fact that the outcome is an NDRE-decline proxy, not field-confirmed YLD.

Taluk incidence table (values for the user to fill, with citations): `rain_yld/taluk_incidence_reference.csv`.
