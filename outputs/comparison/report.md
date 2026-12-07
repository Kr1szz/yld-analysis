# Sensor comparison

**Bias disclosure.** YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.

## Sringeri

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   pure_arecanut_cell_share |   yld_rf_delta_kappa_vs_s2 |
|:---------|-----------------------:|-------------------------:|---------------------------:|---------------------------:|
| S2       |                     10 |                    0.916 |                      1.000 |                    nan     |
| S1       |                     10 |                    0.953 |                      0.433 |                     -0.042 |
| S3 SYN   |                    300 |                    0.178 |                      0.014 |                     -0.033 |
| S3 LFR   |                    300 |                    0.000 |                      0.014 |                     -0.033 |
| S3 LST   |                   1000 |                    0.131 |                      0.000 |                     -0.046 |

## Sulya

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   pure_arecanut_cell_share |
|:---------|-----------------------:|-------------------------:|---------------------------:|
| S2       |                     10 |                    0.963 |                      1.000 |
| S1       |                     10 |                  nan     |                      0.579 |
| S3 SYN   |                    300 |                    0.346 |                      0.051 |
| S3 LFR   |                    300 |                    0.196 |                      0.051 |
| S3 LST   |                   1000 |                    0.131 |                      0.000 |

## Koppa

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   pure_arecanut_cell_share |
|:---------|-----------------------:|-------------------------:|---------------------------:|
| S2       |                     10 |                    0.916 |                      1.000 |
| S1       |                     10 |                  nan     |                      0.448 |
| S3 SYN   |                    300 |                    0.215 |                      0.011 |
| S3 LFR   |                    300 |                  nan     |                      0.011 |
| S3 LST   |                   1000 |                  nan     |                      0.000 |

## Tirthahalli

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   pure_arecanut_cell_share |
|:---------|-----------------------:|-------------------------:|---------------------------:|
| S2       |                     10 |                    0.888 |                      1.000 |
| S1       |                     10 |                  nan     |                      0.579 |
| S3 SYN   |                    300 |                    0.542 |                      0.055 |
| S3 LFR   |                    300 |                  nan     |                      0.055 |
| S3 LST   |                   1000 |                  nan     |                      0.000 |

## Taluks

- [Sringeri](sringeri/report.md)
- [Sulya](sulya/report.md)
- [Koppa](koppa/report.md)
- [Tirthahalli](thirthahalli/report.md)
