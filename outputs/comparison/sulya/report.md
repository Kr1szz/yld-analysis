# Sulya: sensor comparison

**Bias disclosure (M7).** YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.

### Summary (one row per sensor)

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   months_with_obs_monsoon |   longest_gap_days |   pure_arecanut_cell_share |   r_vs_s2_ndvi_300m |   r_vs_s2_mtci_300m |   plantation_rule_kappa | scale_note                             |
|:---------|-----------------------:|-------------------------:|--------------------------:|-------------------:|---------------------------:|--------------------:|--------------------:|------------------------:|:---------------------------------------|
| S2       |                     10 |                    0.963 |                     0.889 |             30.400 |                      1.000 |             nan     |             nan     |                   0.852 | nan                                    |
| S1       |                     10 |                  nan     |                   nan     |            nan     |                      0.579 |             nan     |             nan     |                   0.855 | nan                                    |
| S3 SYN   |                    300 |                    0.346 |                     0.500 |            974.100 |                      0.051 |               0.857 |             nan     |                   0.873 | covariate only; not a garden-level map |
| S3 LFR   |                    300 |                    0.196 |                     0.000 |           1369.800 |                      0.051 |             nan     |               0.037 |                   0.873 | covariate only; not a garden-level map |
| S3 LST   |                   1000 |                    0.131 |                     0.000 |           1339.400 |                      0.000 |             nan     |             nan     |                 nan     | covariate only; not a garden-level map |

## Maps

![One extent, four sensors at their own resolution.](maps/cmp_map_01_fcc_side_by_side.png)

*One extent, four sensors at their own resolution.*

![Pixel and cell size over one arecanut valley.](maps/cmp_map_02_zoom_pixel_size.png)

*Pixel and cell size over one arecanut valley.*

![NDVI: Sentinel-2, Sentinel-2 at 300 m, Sentinel-3, difference.](maps/cmp_map_03_ndvi_cross_sensor.png)

*NDVI: Sentinel-2, Sentinel-2 at 300 m, Sentinel-3, difference.*

## Figures

![Usable observations per month and sensor, with rainfall.](figures/cmp_availability_timeline.png)

*Usable observations per month and sensor, with rainfall.*

![Sentinel-2 at 300 m vs Sentinel-3, matched indices.](figures/cmp_cross_sensor_scatter.png)

*Sentinel-2 at 300 m vs Sentinel-3, matched indices.*

![Share of pure-arecanut cells by sensor resolution.](figures/cmp_pure_pixel_share.png)

*Share of pure-arecanut cells by sensor resolution.*

![monthly sensor coverage](figures/monthly_sensor_coverage.png)

*monthly sensor coverage*

### M1 availability

| sensor   |   months_with_obs_annual |   months_with_obs_dry |   months_with_obs_monsoon |   longest_gap_days |   mean_taluk_valid_share | platforms                                                   |   scenes_used | note                                                                               |
|:---------|-------------------------:|----------------------:|--------------------------:|-------------------:|-------------------------:|:------------------------------------------------------------|--------------:|:-----------------------------------------------------------------------------------|
| S2       |                    0.963 |                 1.000 |                     0.889 |             30.400 |                    0.844 | S2A,S2B,S2C                                                 |       nan     | nan                                                                                |
| S1       |                  nan     |               nan     |                   nan     |            nan     |                  nan     | SENTINEL-1A,SENTINEL-1B,SENTINEL-1A,SENTINEL-1A,SENTINEL-1D |       nan     | nan                                                                                |
| S3 SYN   |                    0.346 |                 0.528 |                     0.500 |            974.100 |                  nan     | SENTINEL-3A,SENTINEL-3B                                     |       132.000 | scenes capped at the clearest per season; months outside built seasons not sampled |
| S3 LFR   |                    0.196 |                 0.583 |                     0.000 |           1369.800 |                  nan     | SENTINEL-3A,SENTINEL-3B                                     |        72.000 | scenes capped at the clearest per season; months outside built seasons not sampled |
| S3 LST   |                    0.131 |                 0.389 |                     0.000 |           1339.400 |                  nan     | SENTINEL-3A,SENTINEL-3B                                     |        62.000 | scenes capped at the clearest per season; months outside built seasons not sampled |

### M2 spatial fitness

| sensor                  |   resolution_m |   cells_with_arecanut |   pure_cell_share |   mean_arecanut_fraction |   s1_enl_composite |   s1_enl_after_3x3 | enl_note                                                                    |
|:------------------------|---------------:|----------------------:|------------------:|-------------------------:|-------------------:|-------------------:|:----------------------------------------------------------------------------|
| S2                      |             10 |               2452868 |             1.000 |                    1.000 |             12.561 |             25.341 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S1 (seasonal composite) |             20 |                770545 |             0.579 |                    0.796 |             12.561 |             25.341 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S3 SYN/LFR              |            300 |                  6542 |             0.051 |                    0.416 |             12.561 |             25.341 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S3 LST                  |           1000 |                   692 |             0.000 |                    0.351 |             12.561 |             25.341 | from the 20 m seasonal median composite (multi-temporal), not single scenes |

### M3 cross-sensor consistency

| comparison                             |   year |      n |   pearson_r |   spearman_rho |      rmse |      bias |   slope |   intercept | note                                                                   |
|:---------------------------------------|-------:|-------:|------------:|---------------:|----------:|----------:|--------:|------------:|:-----------------------------------------------------------------------|
| S2 NDVI at 300 m vs S3 SYN NDVI        |   2024 |  15759 |       0.882 |          0.853 |     0.073 |     0.069 |   0.717 |       0.280 | nan                                                                    |
| S2 NDRE at 300 m vs S3 SYN NDRE        |   2024 |  15759 |       0.810 |          0.771 |     0.038 |     0.030 |   0.625 |       0.220 | nan                                                                    |
| S2 NDMI at 300 m vs S3 SYN NDMI        |   2024 |  15759 |       0.753 |          0.712 |     0.099 |     0.091 |   0.658 |       0.179 | nan                                                                    |
| S2 MTCI at 300 m vs OLCI OTCI          |   2024 |  15759 |       0.022 |          0.555 | 13225.081 | -1660.889 |   0.000 |       2.514 | nan                                                                    |
| S2 NDVI at 300 m vs S3 SYN NDVI        |   2025 |  15759 |       0.833 |          0.768 |     0.054 |     0.044 |   0.637 |       0.320 | nan                                                                    |
| S2 NDRE at 300 m vs S3 SYN NDRE        |   2025 |  15759 |       0.737 |          0.666 |     0.042 |     0.031 |   0.586 |       0.240 | nan                                                                    |
| S2 NDMI at 300 m vs S3 SYN NDMI        |   2025 |  15759 |       0.676 |          0.629 |     0.091 |     0.078 |   0.626 |       0.174 | nan                                                                    |
| S2 MTCI at 300 m vs OLCI OTCI          |   2025 |  15756 |       0.052 |          0.684 | 14349.919 | -1674.261 |   0.000 |       2.576 | nan                                                                    |
| S1 vh_db vs S2 NDVI on arecanut (20 m) |   2024 | 444878 |       0.073 |          0.059 |    14.075 |   -14.025 |   1.608 |     -14.488 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 rvi vs S2 NDVI on arecanut (20 m)   |   2024 | 444878 |      -0.143 |         -0.148 |     0.148 |    -0.045 |  -0.328 |       0.967 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 vh_db vs S2 NDRE on arecanut (20 m) |   2024 | 444878 |       0.033 |          0.020 |    13.846 |   -13.795 |   0.748 |     -13.661 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 rvi vs S2 NDRE on arecanut (20 m)   |   2024 | 444878 |      -0.176 |         -0.181 |     0.233 |     0.185 |  -0.418 |       0.939 | structure (radar) vs greenness (optical): weak correlation is expected |

### M5 performance by sensor set

| task                   | sensor_set   | model        |   rule_agreement_OA |   rule_agreement_kappa |   f1_arecanut |   map_kappa_vs_published |   arecanut_area_difference_ha |
|:-----------------------|:-------------|:-------------|--------------------:|-----------------------:|--------------:|-------------------------:|------------------------------:|
| Plantation map (Sulya) | s2_only      | RandomForest |               0.889 |                  0.852 |         0.859 |                    0.933 |                       215.000 |
| Plantation map (Sulya) | s1           | RandomForest |               0.891 |                  0.855 |         0.861 |                    0.914 |                      -982.000 |
| Plantation map (Sulya) | s3opt        | RandomForest |               0.904 |                  0.873 |         0.891 |                    0.856 |                      2045.300 |
| Plantation map (Sulya) | s1_only      | RandomForest |               0.495 |                  0.327 |         0.548 |                    0.125 |                    -19784.300 |
| Plantation map (Sulya) | s3opt_only   | RandomForest |               0.603 |                  0.470 |         0.565 |                    0.338 |                    -11330.000 |
| Plantation map (Sulya) | hydro        | RandomForest |               0.949 |                  0.932 |         0.981 |                    0.631 |                      3125.800 |

### M6 map agreement with the Sentinel-2 baseline

| map              | variant    |   kappa_vs_s2_baseline |   arecanut_area_difference_ha |
|:-----------------|:-----------|-----------------------:|------------------------------:|
| arecanut (final) | s2_only    |                  0.933 |                       215.000 |
| arecanut (final) | s1         |                  0.914 |                      -982.000 |
| arecanut (final) | s3opt      |                  0.856 |                      2045.300 |
| arecanut (final) | s1_only    |                  0.125 |                    -19784.300 |
| arecanut (final) | s3opt_only |                  0.338 |                    -11330.000 |
| arecanut (final) | hydro      |                  0.631 |                      3125.800 |

## Caveats

- Sentinel-3 optical (~300 m) and SLSTR LST (~1 km) cells span many gardens: they are used as covariates and for comparison only, never for garden-level mapping.
- YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.
- Sulya has no GEE sample points, so the YLD, regression and fusion parts are Sringeri-only; plantation maps, Sentinel-1, Sentinel-3 and the sensor comparison cover both taluks.
