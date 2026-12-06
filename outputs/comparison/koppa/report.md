# Koppa: sensor comparison

**Bias disclosure (M7).** YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.

### Summary (one row per sensor)

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   months_with_obs_monsoon |   longest_gap_days |   pure_arecanut_cell_share |   r_vs_s2_ndvi_300m | scale_note                             |
|:---------|-----------------------:|-------------------------:|--------------------------:|-------------------:|---------------------------:|--------------------:|:---------------------------------------|
| S2       |                     10 |                    0.916 |                     0.750 |             91.300 |                      1.000 |             nan     | nan                                    |
| S1       |                     10 |                  nan     |                   nan     |            nan     |                      0.448 |             nan     | nan                                    |
| S3 SYN   |                    300 |                    0.215 |                     0.639 |            517.500 |                      0.011 |               0.890 | covariate only; not a garden-level map |
| S3 LFR   |                    300 |                  nan     |                   nan     |            nan     |                      0.011 |             nan     | covariate only; not a garden-level map |
| S3 LST   |                   1000 |                  nan     |                   nan     |            nan     |                      0.000 |             nan     | covariate only; not a garden-level map |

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
| S2       |                    0.916 |                 1.000 |                     0.750 |             91.300 |                    0.786 | S2A,S2B,S2C                                                 |       nan     | nan                                                                                |
| S1       |                  nan     |               nan     |                   nan     |            nan     |                  nan     | SENTINEL-1A,SENTINEL-1B,SENTINEL-1A,SENTINEL-1A,SENTINEL-1D |       nan     | nan                                                                                |
| S3 SYN   |                    0.215 |                 0.000 |                     0.639 |            517.500 |                  nan     | SENTINEL-3A,SENTINEL-3B                                     |        96.000 | scenes capped at the clearest per season; months outside built seasons not sampled |

### M2 spatial fitness

| sensor                  |   resolution_m |   cells_with_arecanut |   pure_cell_share |   mean_arecanut_fraction |   s1_enl_composite |   s1_enl_after_3x3 | enl_note                                                                    |
|:------------------------|---------------:|----------------------:|------------------:|-------------------------:|-------------------:|-------------------:|:----------------------------------------------------------------------------|
| S2                      |             10 |               1737388 |             1.000 |                    1.000 |             13.815 |             29.026 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S1 (seasonal composite) |             20 |                596708 |             0.448 |                    0.728 |             13.815 |             29.026 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S3 SYN/LFR              |            300 |                  5523 |             0.011 |                    0.349 |             13.815 |             29.026 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S3 LST                  |           1000 |                   566 |             0.000 |                    0.308 |             13.815 |             29.026 | from the 20 m seasonal median composite (multi-temporal), not single scenes |

### M3 cross-sensor consistency

| comparison                             |   year |      n |   pearson_r |   spearman_rho |   rmse |    bias |   slope |   intercept | note                                                                   |
|:---------------------------------------|-------:|-------:|------------:|---------------:|-------:|--------:|--------:|------------:|:-----------------------------------------------------------------------|
| S2 NDVI at 300 m vs S3 SYN NDVI        |   2024 |  13770 |       0.903 |          0.897 |  0.046 |   0.028 |   0.738 |       0.214 | nan                                                                    |
| S2 NDRE at 300 m vs S3 SYN NDRE        |   2024 |  13770 |       0.888 |          0.880 |  0.035 |   0.004 |   0.588 |       0.198 | nan                                                                    |
| S2 NDMI at 300 m vs S3 SYN NDMI        |   2024 |  13770 |       0.809 |          0.788 |  0.109 |   0.096 |   0.653 |       0.155 | nan                                                                    |
| S2 NDVI at 300 m vs S3 SYN NDVI        |   2025 |  13770 |       0.878 |          0.865 |  0.044 |   0.015 |   0.693 |       0.236 | nan                                                                    |
| S2 NDRE at 300 m vs S3 SYN NDRE        |   2025 |  13770 |       0.845 |          0.827 |  0.039 |   0.018 |   0.621 |       0.190 | nan                                                                    |
| S2 NDMI at 300 m vs S3 SYN NDMI        |   2025 |  13770 |       0.745 |          0.706 |  0.093 |   0.073 |   0.597 |       0.151 | nan                                                                    |
| S1 vh_db vs S2 NDVI on arecanut (20 m) |   2024 | 266459 |       0.125 |          0.088 | 14.167 | -14.100 |   3.215 |     -15.756 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 rvi vs S2 NDVI on arecanut (20 m)   |   2024 | 266459 |      -0.098 |         -0.112 |  0.148 |   0.038 |  -0.233 |       0.959 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 vh_db vs S2 NDRE on arecanut (20 m) |   2024 | 266459 |       0.120 |          0.079 | 13.916 | -13.848 |   3.192 |     -14.932 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 rvi vs S2 NDRE on arecanut (20 m)   |   2024 | 266459 |      -0.121 |         -0.132 |  0.324 |   0.290 |  -0.297 |       0.932 | structure (radar) vs greenness (optical): weak correlation is expected |

## Caveats

- Sentinel-3 optical (~300 m) and SLSTR LST (~1 km) cells span many gardens: they are used as covariates and for comparison only, never for garden-level mapping.
- YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.
- Sulya has no GEE sample points, so the YLD, regression and fusion parts are Sringeri-only; plantation maps, Sentinel-1, Sentinel-3 and the sensor comparison cover both taluks.
