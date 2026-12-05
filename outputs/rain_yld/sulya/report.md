# Rainfall and YLD risk, Sulya

**Plain answer.** Across 24 rainfall-vegetation tests for Sulya, 0 pass a 5 % false-discovery rate. The largest association is prev_wet_spell vs ndvi_median (yearly): r = +0.66 [-0.08, +0.97], q = 0.92. So, with the data available, rainfall is **not detectably associated** with the YLD-risk proxy here; the intervals are wide enough that a moderate association cannot be ruled out either.

## 1. Which rainfall to trust

June-September totals by source (taluk means), the analysis years and the CHIRPS 1991-2017 normal (the gauge and ERA5 records do not reach back that far):

| year           |   gauge_mm |   chirps_mm |   era5_mm |
|:---------------|-----------:|------------:|----------:|
| 1991-2017 mean |        nan |        4198 |       nan |
| 2018           |        nan |        4045 |       nan |
| 2019           |        nan |        3824 |       nan |
| 2020           |        nan |        5230 |       nan |
| 2021           |       2494 |        3874 |       nan |
| 2022           |       3044 |        4447 |       nan |
| 2023           |        nan |        2489 |      1761 |
| 2024           |       2852 |        4211 |      2558 |
| 2025           |       3399 |        3509 |      2504 |
| 2026           |       2712 |        2401 |       nan |

Monsoon months where the gauge differs from the gridded mean by more than 50 %: 2025-09, 2026-08.

Primary source: **CHIRPS v3** for every analysis (1991 onward; normal 1991-2017; 5 km cells, so the 100 points fall in several cells instead of ERA5's two, and no gaps). The gauge validates it where they overlap; ERA5 is kept for comparison only.

## 2. Long yearly series (design A)

Earliest usable Sentinel-2 L2A dry season on Planetary Computer for these tiles: **2018** (2017 has 5 Jan-Apr dates; 2016 is not fully processed to L2A).

|   year |   n_months |   ndre_median |   ndvi_median |   valid_share |   share_below_baseline_1sd |
|-------:|-----------:|--------------:|--------------:|--------------:|---------------------------:|
|   2018 |          4 |         0.512 |         0.733 |             1 |                      0.003 |
|   2019 |          4 |         0.499 |         0.723 |             1 |                      0.031 |
|   2020 |          4 |         0.54  |         0.773 |             1 |                      0.022 |
|   2021 |          4 |         0.549 |         0.772 |             1 |                      0.024 |
|   2022 |          4 |         0.539 |         0.768 |             1 |                      0.058 |
|   2023 |          4 |         0.527 |         0.76  |             1 |                      0.138 |
|   2024 |          4 |         0.53  |         0.76  |             1 |                      0.132 |
|   2025 |          4 |         0.521 |         0.77  |             1 |                      0.188 |
|   2026 |          4 |         0.52  |         0.772 |             1 |                      0.206 |

First differences (primary):

| outcome                  | predictor          |   n |   pearson_r |   pearson_lo |   pearson_hi |   spearman_r |
|:-------------------------|:-------------------|----:|------------:|-------------:|-------------:|-------------:|
| ndre_median              | prev_monsoon_mm    |   8 |       -0.1  |        -0.91 |         0.35 |        -0.12 |
| ndre_median              | prev_year_total_mm |   8 |       -0.19 |        -0.83 |         0.3  |        -0.21 |
| ndre_median              | prev_heavy_days    |   8 |       -0.17 |        -0.9  |         0.5  |        -0.07 |
| ndre_median              | prev_wet_spell     |   8 |        0.31 |        -0.8  |         0.9  |        -0.07 |
| ndvi_median              | prev_monsoon_mm    |   8 |        0.02 |        -0.49 |         0.64 |         0    |
| ndvi_median              | prev_year_total_mm |   8 |       -0.07 |        -0.66 |         0.73 |        -0.07 |
| ndvi_median              | prev_heavy_days    |   8 |       -0.19 |        -0.73 |         0.62 |        -0.1  |
| ndvi_median              | prev_wet_spell     |   8 |        0.66 |        -0.08 |         0.97 |         0.43 |
| share_below_baseline_1sd | prev_monsoon_mm    |   8 |        0.41 |        -0.34 |         0.91 |         0.43 |
| share_below_baseline_1sd | prev_year_total_mm |   8 |        0.34 |        -0.33 |         0.94 |         0.43 |
| share_below_baseline_1sd | prev_heavy_days    |   8 |        0.26 |        -0.34 |         0.97 |         0.24 |
| share_below_baseline_1sd | prev_wet_spell     |   8 |        0.13 |        -0.61 |         0.95 |         0.38 |

## Confounders

- Handled: the seasonal cycle (deseasonalised monthly series); shared trends (first differences); baseline canopy condition (partial correlations on 2023 NDRE); same-month cloud contamination (no same-month joins); spatial clustering of rainfall (cluster bootstrap by CHIRPS cell).
- Not handled: management (drainage maintenance, fungicide, fertiliser), garden age and variety, phytoplasma vector density, soil drainage beyond the 250 m SoilGrids layer, and the fact that the outcome is an NDRE-decline proxy, not field-confirmed YLD.

Taluk incidence table (values for the user to fill, with citations): `rain_yld/taluk_incidence_reference.csv`.
