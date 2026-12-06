# Sensor comparison

**Bias disclosure.** YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference labels (--yld-labels-file / --reference-file) are a fair test.

## Tirthahalli

| sensor   |   nominal_resolution_m |   months_with_obs_annual |   pure_arecanut_cell_share |
|:---------|-----------------------:|-------------------------:|---------------------------:|
| S2       |                     10 |                    0.888 |                      1.000 |
| S1       |                     10 |                  nan     |                      0.579 |
| S3 SYN   |                    300 |                    0.542 |                      0.055 |
| S3 LFR   |                    300 |                  nan     |                      0.055 |
| S3 LST   |                   1000 |                  nan     |                      0.000 |

## Taluks

- [Tirthahalli](thirthahalli/report.md)
