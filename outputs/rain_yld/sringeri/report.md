# Rainfall and YLD risk, Sringeri

**Plain answer.** Across 98 rainfall-vegetation tests for Sringeri, 0 pass a 5 % false-discovery rate. The largest association is prev_heavy_days vs ndre_median (yearly): r = +0.46 [-0.27, +0.85], q = 1.00. So, with the data available, rainfall is **not detectably associated** with the YLD-risk proxy here; the intervals are wide enough that a moderate association cannot be ruled out either.

## 1. Which rainfall to trust

June-September totals by source (taluk means), the analysis years and the CHIRPS 1991-2017 normal (the gauge and ERA5 records do not reach back that far):

| year           |   gauge_mm |   chirps_mm |   era5_mm |
|:---------------|-----------:|------------:|----------:|
| 1991-2017 mean |        nan |        4867 |       nan |
| 2018           |        nan |        4045 |       nan |
| 2019           |        nan |        4311 |       nan |
| 2020           |        nan |        5589 |       nan |
| 2021           |       4008 |        4259 |       nan |
| 2022           |       4131 |        5214 |       nan |
| 2023           |        nan |        2857 |      1987 |
| 2024           |        963 |        5329 |      2918 |
| 2025           |       4576 |        3099 |      2688 |
| 2026           |       3240 |        2124 |       nan |

Monsoon months where the gauge differs from the gridded mean by more than 50 %: 2021-06, 2021-09, 2022-06, 2024-06, 2024-07, 2024-08, 2025-06, 2025-07, 2025-09, 2026-08, 2026-09.

Primary source: **CHIRPS v3** for every analysis (1991 onward; normal 1991-2017; 5 km cells, so the 100 points fall in several cells instead of ERA5's two, and no gaps). The gauge validates it where they overlap; ERA5 is kept for comparison only.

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
| ndre_median              | prev_heavy_days    |   8 |        0.28 |        -0.65 |         0.88 |         0.05 |
| ndre_median              | prev_wet_spell     |   8 |       -0.1  |        -0.66 |         0.54 |        -0.02 |
| ndvi_median              | prev_monsoon_mm    |   8 |        0.46 |         0.03 |         0.88 |         0.38 |
| ndvi_median              | prev_year_total_mm |   8 |        0.32 |        -0.18 |         0.91 |         0.14 |
| ndvi_median              | prev_heavy_days    |   8 |        0.43 |        -0.15 |         0.86 |         0.38 |
| ndvi_median              | prev_wet_spell     |   8 |        0    |        -0.35 |         0.74 |         0    |
| share_below_baseline_1sd | prev_monsoon_mm    |   8 |        0.29 |        -0.73 |         0.9  |         0.26 |
| share_below_baseline_1sd | prev_year_total_mm |   8 |        0.29 |        -0.8  |         0.89 |         0.21 |
| share_below_baseline_1sd | prev_heavy_days    |   8 |        0.09 |        -0.89 |         0.87 |         0.26 |
| share_below_baseline_1sd | prev_wet_spell     |   8 |        0.41 |         0.29 |         0.92 |         0.64 |

## 3. Rainfall x drainage at the sample points (design B)

12 CHIRPS cells cover the canopy points, so the effective sample for rainfall is the number of cells, not points; CIs resample whole cells.

| predictor             | outcome   |   n |   n_clusters |   pearson_r |   pearson_lo |   pearson_hi |   partial_r |   q_bh |
|:----------------------|:----------|----:|-------------:|------------:|-------------:|-------------:|------------:|-------:|
| monsoon_2023_mm       | dNDRE_adj |  95 |           12 |       0.144 |       -0.151 |        0.333 |       0.034 |  0.998 |
| monsoon_2023_mm       | at_risk   |  95 |           12 |      -0.096 |       -0.262 |        0.189 |      -0.025 |  0.998 |
| monsoon_2024_mm       | dNDRE_adj |  95 |           12 |       0.189 |       -0.097 |        0.354 |       0.051 |  0.998 |
| monsoon_2024_mm       | at_risk   |  95 |           12 |      -0.109 |       -0.258 |        0.167 |      -0.019 |  0.998 |
| monsoon_2023_anom_pct | dNDRE_adj |  95 |           12 |      -0.131 |       -0.337 |        0.077 |      -0.046 |  0.998 |
| monsoon_2023_anom_pct | at_risk   |  95 |           12 |       0.014 |       -0.218 |        0.306 |      -0.048 |  0.999 |
| monsoon_2024_anom_pct | dNDRE_adj |  95 |           12 |       0.21  |        0.065 |        0.343 |       0.054 |  0.998 |
| monsoon_2024_anom_pct | at_risk   |  95 |           12 |      -0.091 |       -0.313 |        0.08  |       0.014 |  0.998 |
| heavy_days_2023       | dNDRE_adj |  95 |           12 |       0.165 |       -0.075 |        0.336 |       0.046 |  0.998 |
| heavy_days_2023       | at_risk   |  95 |           12 |      -0.133 |       -0.332 |        0.129 |      -0.058 |  0.998 |
| heavy_days_2024       | dNDRE_adj |  95 |           12 |       0.185 |       -0.086 |        0.349 |       0.044 |  0.998 |
| heavy_days_2024       | at_risk   |  95 |           12 |      -0.105 |       -0.281 |        0.168 |      -0.013 |  0.998 |
| wet_spell_2023        | dNDRE_adj |  95 |           12 |       0.107 |       -0.154 |        0.327 |      -0.011 |  0.998 |
| wet_spell_2023        | at_risk   |  95 |           12 |      -0.063 |       -0.255 |        0.229 |       0.01  |  0.998 |
| wet_spell_2024        | dNDRE_adj |  95 |           12 |       0.039 |       -0.211 |        0.266 |      -0.048 |  0.998 |
| wet_spell_2024        | at_risk   |  95 |           12 |      -0.003 |       -0.203 |        0.261 |       0.05  |  0.999 |
| annual_2023_mm        | dNDRE_adj |  95 |           12 |       0.143 |       -0.156 |        0.33  |       0.034 |  0.998 |
| annual_2023_mm        | at_risk   |  95 |           12 |      -0.095 |       -0.258 |        0.192 |      -0.025 |  0.998 |
| monsoon_clim_mm       | dNDRE_adj |  95 |           12 |       0.172 |       -0.134 |        0.344 |       0.046 |  0.998 |
| monsoon_clim_mm       | at_risk   |  95 |           12 |      -0.103 |       -0.252 |        0.183 |      -0.021 |  0.998 |

Interaction model (standardised; cluster-robust SE by CHIRPS cell): dNDRE_adj ~ rain anomaly 2024 x TWI + 2023 NDRE

| term             |    coef |   se_cluster |       t |      p |   n |   n_clusters |
|:-----------------|--------:|-------------:|--------:|-------:|----:|-------------:|
| intercept        | -0.0117 |       0.0023 | -5.1351 | 0.0003 |  95 |           12 |
| rain_anom_2024_z |  0.0007 |       0.0021 |  0.3579 | 0.7272 |  95 |           12 |
| twi_z            |  0.0026 |       0.0028 |  0.9544 | 0.3604 |  95 |           12 |
| NDRE_2023_z      | -0.0137 |       0.0017 | -8.1448 | 0      |  95 |           12 |
| rain_x_twi       |  0.0031 |       0.0019 |  1.6533 | 0.1265 |  95 |           12 |

## 4. Lagged monthly (deseasonalised)

Strongest lag for all canopy points: 5 months, r = +0.13 [+0.09, +0.17] (n = 2500 point-months). Lag 0 is same-month and shown only as the known cloud artefact.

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
