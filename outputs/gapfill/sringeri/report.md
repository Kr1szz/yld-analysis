# Monsoon cloud gaps (Sringeri)

June to September is almost always cloudy. Three layers, kept apart; the published results are unchanged.

## 1. Recovery of real observations (40 m monthly composites)

Standard rule: scenes below 80 % cloud, the 4 clearest dates. Recovery: every acquisition, pixel-level SCL masking, plus a one-pixel (40 m) buffer around cloud and shadow on scenes above 80 % cloud. Composites in `data/imagery/<taluk>/monthly_recovered/`.

|   year |   month |   valid_fraction_standard |   n_dates_standard |   valid_fraction_recovered |   n_dates_recovered |
|-------:|--------:|--------------------------:|-------------------:|---------------------------:|--------------------:|
|   2023 |       6 |                     0.28  |                  4 |                      0.543 |                   6 |
|   2023 |       7 |                     0     |                  3 |                      0.074 |                   6 |
|   2023 |       8 |                     0.418 |                  3 |                      0.419 |                   6 |
|   2023 |       9 |                     0.03  |                  4 |                      0.218 |                   5 |
|   2024 |       6 |                     0.17  |                  1 |                      0.17  |                   6 |
|   2024 |       7 |                     0     |                  0 |                      0.002 |                   5 |
|   2024 |       8 |                     0.094 |                  2 |                      0.164 |                   5 |
|   2024 |       9 |                     0.334 |                  3 |                      0.334 |                   5 |
|   2025 |       6 |                     0     |                  2 |                      0.012 |                   6 |
|   2025 |       7 |                     0     |                  2 |                      0     |                   7 |
|   2025 |       8 |                     0.038 |                  1 |                      0.038 |                   6 |
|   2025 |       9 |                     0.137 |                  4 |                      0.148 |                   7 |

Mean clear share over these months: 13% -> 18%. Figure: `figures/monsoon_recovery_coverage.png`.

## 2-3. Estimates for months that stay cloudy (labelled points)

Held-out real monsoon observations (none used to train the method that predicts them):

| index   | method     |   n_validation |   rmse |    mae |   bias |      r |
|:--------|:-----------|---------------:|-------:|-------:|-------:|-------:|
| NDRE    | point mean |            229 | 0.0602 | 0.0455 | 0.0321 | 0.7413 |
| NDRE    | harmonic   |            229 | 0.061  | 0.0484 | 0.0076 | 0.6554 |
| NDRE    | radar      |            229 | 0.0543 | 0.0414 | 0.0171 | 0.734  |
| NDVI    | point mean |            229 | 0.0976 | 0.0742 | 0.0626 | 0.6555 |
| NDVI    | harmonic   |            229 | 0.0898 | 0.0715 | 0.0122 | 0.5281 |
| NDVI    | radar      |            229 | 0.0765 | 0.0598 | 0.0245 | 0.6774 |

Every gap is filled with the method that did best here (fallback down the ranking when its inputs are missing). Table: `data/raw/sringeri_points_gapfilled.csv` (columns `NDRE_filled`, `source_NDRE` = observed / radar / harmonic / point mean, `est_rmse_NDRE`, same for NDVI).

**Use:** continuity, display and seasonal summaries. The estimation error is larger than the typical month-to-month change at a point, so estimated months must not drive labels or month-level change detection; the classifier and labels keep using observed values only.

Figures: `figures/monsoon_fill_validation.png`, `figures/monsoon_example_series.png`.

## Limits

- July is above 95 % scene cloud in every year; recovery adds little there and estimates dominate.
- Wall-to-wall monthly estimates would need monthly Sentinel-1 rasters (only seasonal radar composites exist); the pixel maps show recovered real data only.
- The radar model learns the dry-season optical-radar relation plus the other years' monsoon observations; C-band saturates over dense canopy, which limits what it can see.
