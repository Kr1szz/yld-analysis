# Rainfall and YLD risk, Koppa

**Plain answer.** Across 24 rainfall-vegetation tests for Koppa, 0 pass a 5 % false-discovery rate. The largest association is prev_wet_spell vs share_below_baseline_1sd (yearly): r = +0.56 [+0.48, +0.99], q = 0.91. So, with the data available, rainfall is **not detectably associated** with the YLD-risk proxy here; the intervals are wide enough that a moderate association cannot be ruled out either.

## 1. Which rainfall to trust

June-September totals by source (taluk means), the analysis years and the CHIRPS 1991-2017 normal (the gauge and ERA5 records do not reach back that far):

| year           |   gauge_mm |   chirps_mm |   era5_mm |
|:---------------|-----------:|------------:|----------:|
| 1991-2017 mean |        nan |        3692 |       nan |
| 2018           |        nan |        2936 |       nan |
| 2019           |        nan |        3132 |       nan |
| 2020           |        nan |        4411 |       nan |
| 2021           |        nan |        3386 |       nan |
| 2022           |        nan |        3980 |       nan |
| 2023           |        nan |        2095 |      1631 |
| 2024           |        nan |        4004 |      2425 |
| 2025           |        nan |        2272 |      2188 |
| 2026           |        nan |        1511 |       nan |

Monsoon months where the gauge differs from the gridded mean by more than 50 %: none.

Primary source: **CHIRPS v3** for every analysis (1991 onward; normal 1991-2017; 5 km cells, so the 100 points fall in several cells instead of ERA5's two, and no gaps). The gauge validates it where they overlap; ERA5 is kept for comparison only.

## 2. Long yearly series (design A)

Earliest usable Sentinel-2 L2A dry season on Planetary Computer for these tiles: **2018** (2017 has 5 Jan-Apr dates; 2016 is not fully processed to L2A).

|   year |   n_months |   ndre_median |   ndvi_median |   valid_share |   share_below_baseline_1sd |
|-------:|-----------:|--------------:|--------------:|--------------:|---------------------------:|
|   2018 |          4 |         0.479 |         0.719 |             1 |                      0.004 |
|   2019 |          4 |         0.463 |         0.704 |             1 |                      0.026 |
|   2020 |          4 |         0.478 |         0.723 |             1 |                      0.061 |
|   2021 |          4 |         0.51  |         0.759 |             1 |                      0.019 |
|   2022 |          4 |         0.502 |         0.752 |             1 |                      0.038 |
|   2023 |          4 |         0.491 |         0.741 |             1 |                      0.111 |
|   2024 |          4 |         0.496 |         0.748 |             1 |                      0.112 |
|   2025 |          4 |         0.482 |         0.762 |             1 |                      0.212 |
|   2026 |          4 |         0.493 |         0.765 |             1 |                      0.162 |

First differences (primary):

| outcome                  | predictor          |   n |   pearson_r |   pearson_lo |   pearson_hi |   spearman_r |
|:-------------------------|:-------------------|----:|------------:|-------------:|-------------:|-------------:|
| ndre_median              | prev_monsoon_mm    |   8 |       -0.09 |        -0.96 |         0.8  |        -0.24 |
| ndre_median              | prev_year_total_mm |   8 |       -0.16 |        -0.93 |         0.92 |        -0.19 |
| ndre_median              | prev_heavy_days    |   8 |       -0.13 |        -0.96 |         0.63 |        -0.1  |
| ndre_median              | prev_wet_spell     |   8 |       -0.32 |        -0.97 |        -0.11 |        -0.4  |
| ndvi_median              | prev_monsoon_mm    |   8 |        0.33 |        -0.32 |         0.82 |         0.21 |
| ndvi_median              | prev_year_total_mm |   8 |        0.28 |        -0.38 |         0.91 |         0.31 |
| ndvi_median              | prev_heavy_days    |   8 |        0.15 |        -0.67 |         0.82 |         0.26 |
| ndvi_median              | prev_wet_spell     |   8 |       -0.1  |        -0.49 |         0.31 |        -0.05 |
| share_below_baseline_1sd | prev_monsoon_mm    |   8 |        0.53 |        -0.7  |         0.99 |         0.57 |
| share_below_baseline_1sd | prev_year_total_mm |   8 |        0.5  |        -0.8  |         0.92 |         0.5  |
| share_below_baseline_1sd | prev_heavy_days    |   8 |        0.39 |        -0.79 |         0.98 |         0.43 |
| share_below_baseline_1sd | prev_wet_spell     |   8 |        0.56 |         0.48 |         0.99 |         0.79 |

## Confounders

- Handled: the seasonal cycle (deseasonalised monthly series); shared trends (first differences); baseline canopy condition (partial correlations on 2023 NDRE); same-month cloud contamination (no same-month joins); spatial clustering of rainfall (cluster bootstrap by CHIRPS cell).
- Not handled: management (drainage maintenance, fungicide, fertiliser), garden age and variety, phytoplasma vector density, soil drainage beyond the 250 m SoilGrids layer, and the fact that the outcome is an NDRE-decline proxy, not field-confirmed YLD.

Taluk incidence table (values for the user to fill, with citations): `rain_yld/taluk_incidence_reference.csv`.
