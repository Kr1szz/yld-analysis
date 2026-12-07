# Sringeri: sensor comparison

**Bias disclosure (M7).** YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.

### Summary (one row per sensor)

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   months_with_obs_monsoon |   longest_gap_days |   pure_arecanut_cell_share |   r_vs_s2_ndvi_300m |   r_vs_s2_mtci_300m |   yld_rf_kappa_with_s2 |   yld_rf_delta_kappa_vs_s2 |   plantation_rule_kappa | scale_note                             |
|:---------|-----------------------:|-------------------------:|--------------------------:|-------------------:|---------------------------:|--------------------:|--------------------:|-----------------------:|---------------------------:|------------------------:|:---------------------------------------|
| S2       |                     10 |                    0.916 |                     0.750 |             91.300 |                      1.000 |             nan     |             nan     |                  0.224 |                    nan     |                   0.861 | nan                                    |
| S1       |                     10 |                    0.953 |                     0.972 |             30.400 |                      0.433 |             nan     |             nan     |                  0.181 |                     -0.042 |                   0.864 | nan                                    |
| S3 SYN   |                    300 |                    0.178 |                     0.528 |            608.800 |                      0.014 |               0.902 |             nan     |                  0.191 |                     -0.033 |                   0.876 | covariate only; not a garden-level map |
| S3 LFR   |                    300 |                    0.000 |                     0.000 |           3257.100 |                      0.014 |             nan     |               0.017 |                  0.191 |                     -0.033 |                   0.876 | covariate only; not a garden-level map |
| S3 LST   |                   1000 |                    0.131 |                     0.000 |           1339.400 |                      0.000 |             nan     |             nan     |                  0.177 |                     -0.046 |                   0.864 | covariate only; not a garden-level map |

## Maps

![One extent, four sensors at their own resolution.](maps/cmp_map_01_fcc_side_by_side.png)

*One extent, four sensors at their own resolution.*

![Pixel and cell size over one arecanut valley.](maps/cmp_map_02_zoom_pixel_size.png)

*Pixel and cell size over one arecanut valley.*

![NDVI: Sentinel-2, Sentinel-2 at 300 m, Sentinel-3, difference.](maps/cmp_map_03_ndvi_cross_sensor.png)

*NDVI: Sentinel-2, Sentinel-2 at 300 m, Sentinel-3, difference.*

![How many sensor sets put each pixel in the top-10% priority band.](maps/cmp_map_04_priority_agreement.png)

*How many sensor sets put each pixel in the top-10% priority band.*

## Figures

![Usable observations per month and sensor, with rainfall.](figures/cmp_availability_timeline.png)

*Usable observations per month and sensor, with rainfall.*

![Sentinel-2 at 300 m vs Sentinel-3, matched indices.](figures/cmp_cross_sensor_scatter.png)

*Sentinel-2 at 300 m vs Sentinel-3, matched indices.*

![YLD classifier kappa by sensor set with paired CIs.](figures/cmp_performance_by_sensor_set.png)

*YLD classifier kappa by sensor set with paired CIs.*

![Share of pure-arecanut cells by sensor resolution.](figures/cmp_pure_pixel_share.png)

*Share of pure-arecanut cells by sensor resolution.*

![Class separability of the strongest features per sensor.](figures/cmp_separability_heatmap.png)

*Class separability of the strongest features per sensor.*

![Resolution vs availability vs kappa.](figures/cmp_tradeoff.png)

*Resolution vs availability vs kappa.*

![monthly sensor coverage](figures/monthly_sensor_coverage.png)

*monthly sensor coverage*

### M1 availability

| sensor                   |   months_with_obs_annual |   months_with_obs_dry |   months_with_obs_monsoon |   longest_gap_days |   mean_taluk_valid_share | platforms                           |   mean_scenes_per_month |   scenes_used | note                                                                               |
|:-------------------------|-------------------------:|----------------------:|--------------------------:|-------------------:|-------------------------:|:------------------------------------|------------------------:|--------------:|:-----------------------------------------------------------------------------------|
| S2                       |                    0.916 |                 1.000 |                     0.750 |             91.300 |                    0.776 | S2A,S2B,S2C                         |                 nan     |       nan     | nan                                                                                |
| S1                       |                    0.953 |                 0.917 |                     0.972 |             30.400 |                    1.000 | SENTINEL-1A,SENTINEL-1B,SENTINEL-1D |                   2.234 |       nan     | nan                                                                                |
| S3 SYN                   |                    0.178 |                 0.000 |                     0.528 |            608.800 |                  nan     | SENTINEL-3A,SENTINEL-3B             |                 nan     |        84.000 | scenes capped at the clearest per season; months outside built seasons not sampled |
| S3 LFR                   |                    0.000 |                 0.000 |                     0.000 |           3257.100 |                  nan     | nan                                 |                 nan     |         0.000 | scenes capped at the clearest per season; months outside built seasons not sampled |
| S3 LST                   |                    0.131 |                 0.389 |                     0.000 |           1339.400 |                  nan     | SENTINEL-3A,SENTINEL-3B             |                 nan     |        62.000 | scenes capped at the clearest per season; months outside built seasons not sampled |
| S3 LST (points, monthly) |                    0.243 |                 0.333 |                     0.167 |           1643.800 |                  nan     | nan                                 |                 nan     |       nan     | nan                                                                                |

### M2 spatial fitness

| sensor                  |   resolution_m |   cells_with_arecanut |   pure_cell_share |   mean_arecanut_fraction |   s1_enl_composite |   s1_enl_after_3x3 | enl_note                                                                    |
|:------------------------|---------------:|----------------------:|------------------:|-------------------------:|-------------------:|-------------------:|:----------------------------------------------------------------------------|
| S2                      |             10 |               1291010 |             1.000 |                    1.000 |             16.842 |             35.626 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S1 (seasonal composite) |             20 |                447825 |             0.433 |                    0.721 |             16.842 |             35.626 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S3 SYN/LFR              |            300 |                  4252 |             0.014 |                    0.337 |             16.842 |             35.626 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S3 LST                  |           1000 |                   441 |             0.000 |                    0.293 |             16.842 |             35.626 | from the 20 m seasonal median composite (multi-temporal), not single scenes |

### M3 cross-sensor consistency

| comparison                                                | year      |      n |   pearson_r |   spearman_rho |      rmse |      bias |   slope |   intercept | note                                                                           |
|:----------------------------------------------------------|:----------|-------:|------------:|---------------:|----------:|----------:|--------:|------------:|:-------------------------------------------------------------------------------|
| S2 NDVI at 300 m vs S3 SYN NDVI                           | 2024      |  10706 |       0.909 |          0.879 |     0.049 |     0.029 |   0.825 |       0.156 | nan                                                                            |
| S2 NDRE at 300 m vs S3 SYN NDRE                           | 2024      |  10706 |       0.895 |          0.868 |     0.035 |     0.001 |   0.676 |       0.155 | nan                                                                            |
| S2 NDMI at 300 m vs S3 SYN NDMI                           | 2024      |  10706 |       0.861 |          0.846 |     0.101 |     0.085 |   0.785 |       0.128 | nan                                                                            |
| S2 MTCI at 300 m vs OLCI OTCI                             | 2024      |  10699 |       0.019 |          0.763 | 11096.904 | -1278.501 |   0.000 |       2.245 | nan                                                                            |
| S2 NDVI at 300 m vs S3 SYN NDVI                           | 2025      |  10706 |       0.896 |          0.877 |     0.048 |     0.015 |   0.766 |       0.187 | nan                                                                            |
| S2 NDRE at 300 m vs S3 SYN NDRE                           | 2025      |  10706 |       0.874 |          0.854 |     0.038 |     0.012 |   0.715 |       0.143 | nan                                                                            |
| S2 NDMI at 300 m vs S3 SYN NDMI                           | 2025      |  10706 |       0.827 |          0.797 |     0.091 |     0.064 |   0.721 |       0.125 | nan                                                                            |
| S2 MTCI at 300 m vs OLCI OTCI                             | 2025      |  10708 |       0.016 |          0.780 | 10356.478 | -1101.478 |   0.000 |       2.208 | nan                                                                            |
| S3 LST day (points, monthly) vs ERA5 mean air temperature | 2023-2025 |   1675 |       0.767 |          0.780 |     5.853 |     5.550 |   1.522 |      -7.090 | different quantities (skin vs 2 m air, ~10:00 vs daily mean): bias is expected |
| S1 vh_db vs S2 NDVI on arecanut (20 m)                    | 2024      | 193554 |       0.109 |          0.051 |    13.836 |   -13.783 |   2.691 |     -15.074 | structure (radar) vs greenness (optical): weak correlation is expected         |
| S1 rvi vs S2 NDVI on arecanut (20 m)                      | 2024      | 193554 |      -0.137 |         -0.153 |     0.142 |     0.028 |  -0.343 |       1.054 | structure (radar) vs greenness (optical): weak correlation is expected         |
| S1 vh_db vs S2 NDRE on arecanut (20 m)                    | 2024      | 193554 |       0.068 |          0.019 |    13.577 |   -13.522 |   1.616 |     -13.832 | structure (radar) vs greenness (optical): weak correlation is expected         |
| S1 rvi vs S2 NDRE on arecanut (20 m)                      | 2024      | 193554 |      -0.166 |         -0.175 |     0.321 |     0.289 |  -0.399 |       0.993 | structure (radar) vs greenness (optical): weak correlation is expected         |

### M4 separability of sensor feature sets

| class_pair         | sensor     |   n_features |   jm_set | labels                         |
|:-------------------|:-----------|-------------:|---------:|:-------------------------------|
| At-risk vs Healthy | S2         |           53 |    1.994 | YLD proxy (Healthy vs At-risk) |
| At-risk vs Healthy | S1         |           20 |    1.378 | YLD proxy (Healthy vs At-risk) |
| At-risk vs Healthy | S3 optical |           19 |    1.416 | YLD proxy (Healthy vs At-risk) |
| At-risk vs Healthy | S3 LST     |            8 |    0.555 | YLD proxy (Healthy vs At-risk) |

### M5 performance by sensor set

| task                      | sensor_set   | model        |   kappa_mean |   kappa_sd |   f1_macro_mean |   recall_atrisk_mean |   roc_auc_mean |   delta_kappa_vs_s2 |   ci_low |   ci_high |   rule_agreement_OA |   rule_agreement_kappa |   f1_arecanut |   map_kappa_vs_published |   arecanut_area_difference_ha |
|:--------------------------|:-------------|:-------------|-------------:|-----------:|----------------:|---------------------:|---------------:|--------------------:|---------:|----------:|--------------------:|-----------------------:|--------------:|-------------------------:|------------------------------:|
| YLD risk (Sringeri)       | baseline     | AdaBoost     |        0.142 |      0.052 |           0.565 |                0.529 |          0.618 |             nan     |  nan     |   nan     |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | baseline     | RandomForest |        0.224 |      0.091 |           0.607 |                0.594 |          0.646 |             nan     |  nan     |   nan     |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | baseline     | SVM          |       -0.039 |      0.082 |           0.446 |                0.097 |          0.582 |             nan     |  nan     |   nan     |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1           | AdaBoost     |        0.163 |      0.078 |           0.580 |                0.477 |          0.627 |               0.021 |   -0.121 |     0.154 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1           | RandomForest |        0.181 |      0.107 |           0.586 |                0.555 |          0.603 |              -0.042 |   -0.151 |     0.069 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1           | SVM          |       -0.005 |      0.051 |           0.464 |                0.123 |          0.524 |               0.034 |   -0.079 |     0.159 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s3opt        | AdaBoost     |        0.336 |      0.112 |           0.667 |                0.548 |          0.715 |               0.194 |    0.026 |     0.353 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s3opt        | RandomForest |        0.191 |      0.087 |           0.593 |                0.523 |          0.655 |              -0.033 |   -0.164 |     0.102 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s3opt        | SVM          |        0.001 |      0.050 |           0.469 |                0.123 |          0.552 |               0.040 |   -0.063 |     0.143 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | lst          | AdaBoost     |        0.190 |      0.112 |           0.593 |                0.523 |          0.635 |               0.049 |   -0.033 |     0.134 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | lst          | RandomForest |        0.177 |      0.078 |           0.583 |                0.561 |          0.629 |              -0.046 |   -0.116 |     0.024 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | lst          | SVM          |       -0.049 |      0.084 |           0.445 |                0.103 |          0.539 |              -0.010 |   -0.063 |     0.047 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1_lst       | AdaBoost     |        0.021 |      0.079 |           0.509 |                0.361 |          0.561 |              -0.121 |   -0.249 |     0.009 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1_lst       | RandomForest |        0.093 |      0.051 |           0.543 |                0.471 |          0.574 |              -0.130 |   -0.249 |    -0.009 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1_lst       | SVM          |       -0.012 |      0.093 |           0.465 |                0.123 |          0.555 |               0.027 |   -0.064 |     0.119 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | all          | AdaBoost     |        0.114 |      0.101 |           0.556 |                0.387 |          0.625 |              -0.027 |   -0.188 |     0.137 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | all          | RandomForest |        0.089 |      0.090 |           0.542 |                0.406 |          0.607 |              -0.135 |   -0.277 |     0.008 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | all          | SVM          |       -0.018 |      0.089 |           0.459 |                0.110 |          0.517 |               0.021 |   -0.090 |     0.134 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1_only      | AdaBoost     |        0.071 |      0.103 |           0.534 |                0.342 |          0.554 |              -0.071 |   -0.264 |     0.130 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1_only      | RandomForest |        0.006 |      0.035 |           0.500 |                0.394 |          0.558 |              -0.217 |   -0.428 |     0.009 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s1_only      | SVM          |       -0.001 |      0.068 |           0.440 |                0.058 |          0.501 |               0.038 |   -0.083 |     0.167 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s3opt_only   | AdaBoost     |        0.121 |      0.095 |           0.559 |                0.381 |          0.557 |              -0.021 |   -0.259 |     0.235 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s3opt_only   | RandomForest |        0.059 |      0.086 |           0.530 |                0.355 |          0.519 |              -0.164 |   -0.404 |     0.087 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | s3opt_only   | SVM          |        0.000 |      0.015 |           0.408 |                0.006 |          0.379 |               0.039 |   -0.054 |     0.138 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | hydro        | AdaBoost     |        0.135 |      0.104 |           0.566 |                0.471 |          0.639 |              -0.006 |   -0.133 |     0.120 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | hydro        | RandomForest |        0.231 |      0.103 |           0.613 |                0.555 |          0.639 |               0.007 |   -0.080 |     0.093 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | hydro        | SVM          |        0.147 |      0.112 |           0.555 |                0.245 |          0.611 |               0.186 |    0.049 |     0.319 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | spread       | AdaBoost     |        0.151 |      0.102 |           0.575 |                0.445 |          0.636 |               0.009 |   -0.094 |     0.112 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | spread       | RandomForest |        0.167 |      0.054 |           0.581 |                0.510 |          0.635 |              -0.056 |   -0.127 |     0.008 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | spread       | SVM          |       -0.043 |      0.061 |           0.438 |                0.077 |          0.538 |              -0.004 |   -0.067 |     0.064 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | hydro_spread | AdaBoost     |        0.167 |      0.117 |           0.582 |                0.477 |          0.630 |               0.026 |   -0.101 |     0.154 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | hydro_spread | RandomForest |        0.195 |      0.082 |           0.596 |                0.523 |          0.618 |              -0.029 |   -0.125 |     0.062 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | hydro_spread | SVM          |        0.011 |      0.055 |           0.472 |                0.129 |          0.551 |               0.050 |   -0.048 |     0.145 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | timeseries   | AdaBoost     |        0.252 |      0.083 |           0.626 |                0.503 |          0.677 |               0.111 |   -0.029 |     0.251 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | timeseries   | RandomForest |        0.229 |      0.085 |           0.612 |                0.561 |          0.686 |               0.006 |   -0.148 |     0.148 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| YLD risk (Sringeri)       | timeseries   | SVM          |        0.085 |      0.060 |           0.528 |                0.232 |          0.597 |               0.123 |    0.034 |     0.219 |             nan     |                nan     |       nan     |                  nan     |                       nan     |
| Plantation map (Sringeri) | s2_only      | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.895 |                  0.861 |         0.823 |                    0.942 |                        31.500 |
| Plantation map (Sringeri) | s1           | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.898 |                  0.864 |         0.830 |                    0.921 |                      -226.500 |
| Plantation map (Sringeri) | s3opt        | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.907 |                  0.876 |         0.842 |                    0.873 |                       577.900 |
| Plantation map (Sringeri) | lst          | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.898 |                  0.864 |         0.829 |                    0.927 |                       153.100 |
| Plantation map (Sringeri) | s1_lst       | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.899 |                  0.865 |         0.830 |                    0.908 |                       -97.900 |
| Plantation map (Sringeri) | all          | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.910 |                  0.880 |         0.848 |                    0.866 |                       529.600 |
| Plantation map (Sringeri) | s1_only      | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.566 |                  0.421 |         0.555 |                    0.271 |                     -9046.100 |
| Plantation map (Sringeri) | s3opt_only   | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.630 |                  0.507 |         0.560 |                    0.301 |                     -4645.500 |
| Plantation map (Sringeri) | hydro        | RandomForest |      nan     |    nan     |         nan     |              nan     |        nan     |             nan     |  nan     |   nan     |               0.978 |                  0.970 |         0.981 |                    0.708 |                       800.000 |

### M6 map agreement with the Sentinel-2 baseline

| map               | variant    |   kappa_vs_s2_baseline |   arecanut_area_difference_ha |   top10_jaccard |   pixels_changing_band |   pixels_compared |
|:------------------|:-----------|-----------------------:|------------------------------:|----------------:|-----------------------:|------------------:|
| arecanut (final)  | s2_only    |                  0.942 |                        31.500 |         nan     |                nan     |           nan     |
| arecanut (final)  | s1         |                  0.921 |                      -226.500 |         nan     |                nan     |           nan     |
| arecanut (final)  | s3opt      |                  0.873 |                       577.900 |         nan     |                nan     |           nan     |
| arecanut (final)  | lst        |                  0.927 |                       153.100 |         nan     |                nan     |           nan     |
| arecanut (final)  | s1_lst     |                  0.908 |                       -97.900 |         nan     |                nan     |           nan     |
| arecanut (final)  | all        |                  0.866 |                       529.600 |         nan     |                nan     |           nan     |
| arecanut (final)  | s1_only    |                  0.271 |                     -9046.100 |         nan     |                nan     |           nan     |
| arecanut (final)  | s3opt_only |                  0.301 |                     -4645.500 |         nan     |                nan     |           nan     |
| arecanut (final)  | hydro      |                  0.708 |                       800.000 |         nan     |                nan     |           nan     |
| YLD priority (RF) | s1         |                nan     |                       nan     |           0.252 |             101043.000 |        369273.000 |
| YLD priority (RF) | s3opt      |                nan     |                       nan     |           0.373 |              85614.000 |        369273.000 |
| YLD priority (RF) | lst        |                nan     |                       nan     |           0.433 |              70766.000 |        369273.000 |
| YLD priority (RF) | s1_lst     |                nan     |                       nan     |           0.168 |             114203.000 |        369273.000 |
| YLD priority (RF) | all        |                nan     |                       nan     |           0.184 |             115305.000 |        369273.000 |
| YLD priority (RF) | s1_only    |                nan     |                       nan     |           0.059 |             148522.000 |        369273.000 |
| YLD priority (RF) | s3opt_only |                nan     |                       nan     |           0.052 |             148112.000 |        369273.000 |

## Caveats

- Sentinel-3 optical (~300 m) and SLSTR LST (~1 km) cells span many gardens: they are used as covariates and for comparison only, never for garden-level mapping.
- YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.
