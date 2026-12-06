# Tirthahalli: sensor comparison

**Bias disclosure (M7).** YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.

### Summary (one row per sensor)

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   months_with_obs_monsoon |   longest_gap_days |   pure_arecanut_cell_share |   r_vs_s2_ndvi_300m | scale_note                             |
|:---------|-----------------------:|-------------------------:|--------------------------:|-------------------:|---------------------------:|--------------------:|:---------------------------------------|
| S2       |                     10 |                    0.888 |                     0.667 |            121.800 |                      1.000 |             nan     | nan                                    |
| S1       |                     10 |                  nan     |                   nan     |            nan     |                      0.579 |             nan     | nan                                    |
| S3 SYN   |                    300 |                    0.542 |                     0.694 |            365.300 |                      0.055 |               0.858 | covariate only; not a garden-level map |
| S3 LFR   |                    300 |                  nan     |                   nan     |            nan     |                      0.055 |             nan     | covariate only; not a garden-level map |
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
| S2       |                    0.888 |                 1.000 |                     0.667 |            121.800 |                    0.792 | S2A,S2B,S2C                                                 |       nan     | nan                                                                                |
| S1       |                  nan     |               nan     |                   nan     |            nan     |                  nan     | SENTINEL-1A,SENTINEL-1B,SENTINEL-1A,SENTINEL-1A,SENTINEL-1D |       nan     | nan                                                                                |
| S3 SYN   |                    0.542 |                 0.833 |                     0.694 |            365.300 |                  nan     | SENTINEL-3A,SENTINEL-3B                                     |       204.000 | scenes capped at the clearest per season; months outside built seasons not sampled |

### M2 spatial fitness

| sensor                  |   resolution_m |   cells_with_arecanut |   pure_cell_share |   mean_arecanut_fraction |   s1_enl_composite |   s1_enl_after_3x3 | enl_note                                                                    |
|:------------------------|---------------:|----------------------:|------------------:|-------------------------:|-------------------:|-------------------:|:----------------------------------------------------------------------------|
| S2                      |             10 |               5609188 |             1.000 |                    1.000 |             14.666 |             40.297 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S1 (seasonal composite) |             20 |               1757027 |             0.579 |                    0.798 |             14.666 |             40.297 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S3 SYN/LFR              |            300 |                 12850 |             0.055 |                    0.485 |             14.666 |             40.297 | from the 20 m seasonal median composite (multi-temporal), not single scenes |
| S3 LST                  |           1000 |                  1246 |             0.000 |                    0.453 |             14.666 |             40.297 | from the 20 m seasonal median composite (multi-temporal), not single scenes |

### M3 cross-sensor consistency

| comparison                             |   year |       n |   pearson_r |   spearman_rho |   rmse |    bias |   slope |   intercept | note                                                                   |
|:---------------------------------------|-------:|--------:|------------:|---------------:|-------:|--------:|--------:|------------:|:-----------------------------------------------------------------------|
| S2 NDVI at 300 m vs S3 SYN NDVI        |   2024 |   31789 |       0.887 |          0.920 |  0.064 |   0.029 |   0.738 |       0.202 | nan                                                                    |
| S2 NDRE at 300 m vs S3 SYN NDRE        |   2024 |   31789 |       0.874 |          0.906 |  0.051 |   0.013 |   0.571 |       0.199 | nan                                                                    |
| S2 NDMI at 300 m vs S3 SYN NDMI        |   2024 |   31789 |       0.876 |          0.859 |  0.101 |   0.083 |   0.803 |       0.109 | nan                                                                    |
| S2 NDVI at 300 m vs S3 SYN NDVI        |   2025 |   31763 |       0.829 |          0.901 |  0.080 |   0.035 |   0.596 |       0.304 | nan                                                                    |
| S2 NDRE at 300 m vs S3 SYN NDRE        |   2025 |   31763 |       0.801 |          0.871 |  0.066 |   0.034 |   0.498 |       0.243 | nan                                                                    |
| S2 NDMI at 300 m vs S3 SYN NDMI        |   2025 |   31763 |       0.815 |          0.814 |  0.104 |   0.083 |   0.726 |       0.124 | nan                                                                    |
| S1 vh_db vs S2 NDVI on arecanut (20 m) |   2024 | 1015448 |       0.096 |          0.055 | 13.948 | -13.875 |   2.193 |     -14.755 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 rvi vs S2 NDVI on arecanut (20 m)   |   2024 | 1015448 |      -0.085 |         -0.100 |  0.186 |   0.067 |  -0.214 |       0.962 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 vh_db vs S2 NDRE on arecanut (20 m) |   2024 | 1015448 |       0.098 |          0.057 | 13.696 | -13.623 |   2.434 |     -14.317 | structure (radar) vs greenness (optical): weak correlation is expected |
| S1 rvi vs S2 NDRE on arecanut (20 m)   |   2024 | 1015448 |      -0.091 |         -0.101 |  0.363 |   0.320 |  -0.249 |       0.925 | structure (radar) vs greenness (optical): weak correlation is expected |

## Caveats

- Sentinel-3 optical (~300 m) and SLSTR LST (~1 km) cells span many gardens: they are used as covariates and for comparison only, never for garden-level mapping.
- YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.
- Sulya has no GEE sample points, so the YLD, regression and fusion parts are Sringeri-only; plantation maps, Sentinel-1, Sentinel-3 and the sensor comparison cover both taluks.
