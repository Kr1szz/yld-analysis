# Feature extraction: drainage, spread and time series (Sringeri)

Improvements round, Phases C to E. Proxy labels (from NDRE change between the 2023 and 2025 dry seasons) are used throughout, so every association below is descriptive.

## Classifier variants (Random Forest, identical spatial folds)

`hydro` adds TWI, flow accumulation, HAND, distances to DEM drainage lines and OSM waterways and SoilGrids clay/sand; `spread` adds the at-risk share of *training* points within 1, 2 and 5 km, an IDW share and the distance to the nearest at-risk training point, computed inside each fold (a test point never sees its own or any other test label); `timeseries` adds harmonic, Theil-Sen and break features of monthly NDRE/NDVI up to April 2024.

| variant   |   Kappa_mean |   Kappa_std |   Recall_atrisk_mean |   F1_macro_mean |   kappa_delta |   kappa_ci_low |   kappa_ci_high |
|:----------|-------------:|------------:|---------------------:|----------------:|--------------:|---------------:|----------------:|
| baseline  |        0.224 |       0.091 |                0.594 |           0.607 |           nan |            nan |             nan |

kappa_delta and its interval: paired bootstrap of the out-of-fold predictions against the baseline (descriptive, not a significance test).

## C. Drainage and soil covariates by class

| feature         |   n_healthy |   n_at_risk |   median_healthy |   median_at_risk |   mannwhitney_p |
|:----------------|------------:|------------:|-----------------:|-----------------:|----------------:|
| twi             |          64 |          31 |            6.25  |            6.614 |           0.351 |
| flow_acc_log    |          64 |          31 |            3.431 |            3.556 |           0.498 |
| hand            |          64 |          31 |           32.589 |           37.242 |           0.855 |
| dist_drainage_m |          64 |          31 |          344.924 |          291.548 |           0.172 |
| dist_stream_m   |          64 |          31 |         1344.43  |         1212.97  |           0.89  |
| soil_clay_0_30  |          64 |          31 |           30.802 |           32.502 |           0.106 |
| soil_sand_0_30  |          64 |          31 |           42.455 |           41.925 |           0.248 |

Figures: `figures/hydro_by_class.png`, `figures/twi_partial_dependence.png`. Maps: `maps/map_15_twi.png`, `maps/map_16_dist_stream.png`, `maps/map_17_soil_clay.png`.

Hydrology runs on the 30 m DEM; SoilGrids cells are 250 m, so a garden and its neighbours usually share one soil value. OSM waterways are incomplete; the DEM drainage distance covers every valley.

## D. Spatial clustering of decline

| level               | statistic       |   band_m |     n |   n_significant_q05 |   n_decline_cluster |   n_gain_cluster |   median_neighbours |   n_HH |   n_LL |   global_moran_I |
|:--------------------|:----------------|---------:|------:|--------------------:|--------------------:|-----------------:|--------------------:|-------:|-------:|-----------------:|
| arecanut grid 100 m | Gi*             |      500 | 12386 |                3889 |                1761 |             2128 |                  43 |    nan |    nan |          nan     |
| labelled points     | Gi*             |     2000 |    95 |                   0 |                   0 |                0 |                   4 |    nan |    nan |          nan     |
| labelled points     | local Moran's I |     2000 |    95 |                   0 |                 nan |              nan |                   4 |      0 |      0 |            0.049 |

Gi* uses binary distance bands (500 m on the 100 m grid, 2 km at the points) with Benjamini-Hochberg FDR at 5 %. The value is relative dNDRE, so a 'decline cluster' is a group of cells that lost more NDRE than typical arecanut. Bands are fixed defaults until Phase F estimates a variogram range. Map: `maps/map_18_dndre_hotspots.png`; tables: `tables/hotspot_summary.csv`, `tables/hotspots_grid_100m.csv`, `tables/hotspots_points.csv`.

## E. Time-series features by class

| feature           |   median_healthy |   median_at_risk |   mannwhitney_p |
|:------------------|-----------------:|-----------------:|----------------:|
| ts_ndre_trend     |          -0.0007 |          -0.0148 |          0.0044 |
| ts_ndre_theilsen  |          -0.0001 |          -0.0141 |          0.0079 |
| ts_ndre_amp1      |           0.0575 |           0.039  |          0.0186 |
| ts_ndre_break_mag |          -0.0243 |          -0.0262 |          0.5075 |
| ts_ndvi_trend     |           0.0005 |          -0.0176 |          0.0029 |
| ts_n_obs          |          13      |          13      |          0.414  |

Caveat: the labels come from NDRE change between 2023 and 2025, and these features describe NDRE from 2023 to April 2024. A point that started high in 2023 is more likely to be labelled 'declining' (regression to the mean) and also tends to show a negative early trend, so part of this association is built in. Temporal validation (Phase A) is the honest test.

Map: `maps/map_19_ndre_trend_arecanut.png`; figures: `figures/ts_example_curves.png`, `figures/ts_importance.png`.
