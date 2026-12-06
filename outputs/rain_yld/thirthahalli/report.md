# Rainfall and YLD risk, Tirthahalli

**Plain answer.** Across 24 rainfall-vegetation tests for Tirthahalli, 0 pass a 5 % false-discovery rate. The largest association is prev_heavy_days vs ndre_median (yearly): r = +0.38 [-0.41, +0.82], q = 0.96. So, with the data available, rainfall is **not detectably associated** with the YLD-risk proxy here; the intervals are wide enough that a moderate association cannot be ruled out either.

## 1. Which rainfall to trust

June-September totals by source (taluk means), the analysis years and the CHIRPS 1991-2017 normal (the gauge and ERA5 records do not reach back that far):

| year           |   gauge_mm |   chirps_mm |   era5_mm |
|:---------------|-----------:|------------:|----------:|
| 1991-2017 mean |        nan |        3462 |       nan |
| 2018           |        nan |        2742 |       nan |
| 2019           |        nan |        3208 |       nan |
| 2020           |        nan |        3993 |       nan |
| 2021           |        nan |        3070 |       nan |
| 2022           |        nan |        3598 |       nan |
| 2023           |        nan |        1720 |      1295 |
| 2024           |        nan |        3901 |      1999 |
| 2025           |        nan |        2521 |      1761 |
| 2026           |        nan |        1776 |       nan |

Monsoon months where the gauge differs from the gridded mean by more than 50 %: none.

Primary source: **CHIRPS v3** for every analysis (1991 onward; normal 1991-2017; 5 km cells, so the 100 points fall in several cells instead of ERA5's two, and no gaps). The gauge validates it where they overlap; ERA5 is kept for comparison only.

## 2. Long yearly series (design A)

Earliest usable Sentinel-2 L2A dry season on Planetary Computer for these tiles: **2018** (2017 has 5 Jan-Apr dates; 2016 is not fully processed to L2A).

|   year |   n_months |   ndre_median |   ndvi_median |   valid_share |   share_below_baseline_1sd |
|-------:|-----------:|--------------:|--------------:|--------------:|---------------------------:|
|   2018 |          4 |         0.437 |         0.667 |             1 |                      0.009 |
|   2019 |          4 |         0.43  |         0.665 |             1 |                      0.012 |
|   2020 |          4 |         0.441 |         0.677 |             1 |                      0.07  |
|   2021 |          4 |         0.47  |         0.71  |             1 |                      0.032 |
|   2022 |          4 |         0.471 |         0.715 |             1 |                      0.038 |
|   2023 |          4 |         0.463 |         0.705 |             1 |                      0.074 |
|   2024 |          4 |         0.464 |         0.713 |             1 |                      0.097 |
|   2025 |          4 |         0.457 |         0.721 |             1 |                      0.145 |
|   2026 |          4 |         0.463 |         0.728 |             1 |                      0.131 |

First differences (primary):

| outcome                  | predictor          |   n |   pearson_r |   pearson_lo |   pearson_hi |   spearman_r |
|:-------------------------|:-------------------|----:|------------:|-------------:|-------------:|-------------:|
| ndre_median              | prev_monsoon_mm    |   8 |       -0.06 |        -0.89 |         0.67 |        -0.19 |
| ndre_median              | prev_year_total_mm |   8 |       -0.11 |        -0.83 |         0.67 |        -0.1  |
| ndre_median              | prev_heavy_days    |   8 |       -0.02 |        -0.94 |         0.7  |        -0.29 |
| ndre_median              | prev_wet_spell     |   8 |       -0.1  |        -0.76 |         0.42 |         0.02 |
| ndvi_median              | prev_monsoon_mm    |   8 |        0.1  |        -0.58 |         0.62 |         0.14 |
| ndvi_median              | prev_year_total_mm |   8 |        0.09 |        -0.42 |         0.59 |         0.19 |
| ndvi_median              | prev_heavy_days    |   8 |        0.1  |        -0.76 |         0.64 |         0.02 |
| ndvi_median              | prev_wet_spell     |   8 |        0.05 |        -0.37 |         0.4  |         0.31 |
| share_below_baseline_1sd | prev_monsoon_mm    |   8 |        0.31 |        -0.31 |         0.84 |         0.24 |
| share_below_baseline_1sd | prev_year_total_mm |   8 |        0.27 |        -0.41 |         0.78 |         0.1  |
| share_below_baseline_1sd | prev_heavy_days    |   8 |        0.15 |        -0.6  |         0.84 |         0.12 |
| share_below_baseline_1sd | prev_wet_spell     |   8 |        0.31 |        -0.07 |         0.84 |         0.33 |

## Confounders

- Handled: the seasonal cycle (deseasonalised monthly series); shared trends (first differences); baseline canopy condition (partial correlations on 2023 NDRE); same-month cloud contamination (no same-month joins); spatial clustering of rainfall (cluster bootstrap by CHIRPS cell).
- Not handled: management (drainage maintenance, fungicide, fertiliser), garden age and variety, phytoplasma vector density, soil drainage beyond the 250 m SoilGrids layer, and the fact that the outcome is an NDRE-decline proxy, not field-confirmed YLD.

Taluk incidence table (values for the user to fill, with citations): `rain_yld/taluk_incidence_reference.csv`.
