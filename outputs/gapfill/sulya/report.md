# Monsoon cloud gaps (Sulya)

June to September is almost always cloudy. Three layers, kept apart; the published results are unchanged.

## 1. Recovery of real observations (40 m monthly composites)

Standard rule: scenes below 80 % cloud, the 4 clearest dates. Recovery: every acquisition, pixel-level SCL masking, plus a one-pixel (40 m) buffer around cloud and shadow on scenes above 80 % cloud. Composites in `data/imagery/<taluk>/monthly_recovered/`.

|   year |   month |   valid_fraction_standard |   n_dates_standard |   valid_fraction_recovered |   n_dates_recovered |
|-------:|--------:|--------------------------:|-------------------:|---------------------------:|--------------------:|
|   2023 |       6 |                     0.674 |                  3 |                      0.716 |                   6 |
|   2023 |       7 |                     0.018 |                  1 |                      0.044 |                   6 |
|   2023 |       8 |                     0.513 |                  3 |                      0.519 |                   6 |
|   2023 |       9 |                     0.239 |                  1 |                      0.361 |                   6 |
|   2024 |       6 |                     0.539 |                  2 |                      0.593 |                   6 |
|   2024 |       7 |                     0     |                  0 |                      0.005 |                   6 |
|   2024 |       8 |                     0.62  |                  3 |                      0.823 |                   6 |
|   2024 |       9 |                     0.23  |                  2 |                      0.307 |                   5 |
|   2025 |       6 |                     0.189 |                  1 |                      0.538 |                   6 |
|   2025 |       7 |                     0.004 |                  1 |                      0.01  |                   8 |
|   2025 |       8 |                     0.196 |                  1 |                      0.441 |                   7 |
|   2025 |       9 |                     0.392 |                  4 |                      0.425 |                   8 |

Mean clear share over these months: 30% -> 40%. Figure: `figures/monsoon_recovery_coverage.png`.

## Limits

- July is above 95 % scene cloud in every year; recovery adds little there and estimates dominate.
- Wall-to-wall monthly estimates would need monthly Sentinel-1 rasters (only seasonal radar composites exist); the pixel maps show recovered real data only.
- The radar model learns the dry-season optical-radar relation plus the other years' monsoon observations; C-band saturates over dense canopy, which limits what it can see.
