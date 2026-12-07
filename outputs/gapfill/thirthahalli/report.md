# Monsoon cloud gaps (Tirthahalli)

June to September is almost always cloudy. Three layers, kept apart; the published results are unchanged.

## 1. Recovery of real observations (40 m monthly composites)

Standard rule: scenes below 80 % cloud, the 4 clearest dates. Recovery: every acquisition, pixel-level SCL masking, plus a one-pixel (40 m) buffer around cloud and shadow on scenes above 80 % cloud. Composites in `data/imagery/<taluk>/monthly_recovered/`.

|   year |   month |   valid_fraction_standard |   n_dates_standard |   valid_fraction_recovered |   n_dates_recovered |
|-------:|--------:|--------------------------:|-------------------:|---------------------------:|--------------------:|
|   2018 |       6 |                     0.811 |                  3 |                      0.825 |                   6 |
|   2018 |       7 |                     0.047 |                  2 |                      0.091 |                   7 |
|   2018 |       8 |                     0.045 |                  3 |                      0.156 |                   6 |
|   2018 |       9 |                     0.998 |                  4 |                      1     |                   6 |
|   2019 |       6 |                     0.747 |                  3 |                      0.899 |                   6 |
|   2019 |       7 |                     0.552 |                  4 |                      0.564 |                   6 |
|   2019 |       8 |                     0.094 |                  4 |                      0.195 |                   6 |
|   2019 |       9 |                     0.852 |                  3 |                      0.853 |                   5 |
|   2020 |       6 |                     0.928 |                  4 |                      0.934 |                   6 |
|   2020 |       7 |                     0.003 |                  3 |                      0.008 |                   6 |
|   2020 |       8 |                     0.001 |                  1 |                      0.102 |                   6 |
|   2020 |       9 |                     0.926 |                  4 |                      0.946 |                   6 |
|   2021 |       6 |                     0.878 |                  3 |                      0.888 |                   6 |
|   2021 |       7 |                     0.144 |                  4 |                      0.164 |                   6 |
|   2021 |       8 |                     0.427 |                  3 |                      0.433 |                   6 |
|   2021 |       9 |                     0.778 |                  3 |                      0.797 |                   6 |
|   2022 |       6 |                     0.991 |                  1 |                      0.992 |                   6 |
|   2022 |       7 |                     0.521 |                  3 |                      0.561 |                   6 |
|   2022 |       8 |                     0     |                  1 |                      0.009 |                   6 |
|   2022 |       9 |                     0.432 |                  4 |                      0.568 |                   6 |
|   2023 |       6 |                     0.544 |                  4 |                      0.567 |                   6 |
|   2023 |       7 |                     0.002 |                  3 |                      0.11  |                   6 |
|   2023 |       8 |                     0.516 |                  3 |                      0.604 |                   6 |
|   2023 |       9 |                     0.283 |                  4 |                      0.354 |                   5 |
|   2024 |       6 |                     0.061 |                  1 |                      0.066 |                   6 |
|   2024 |       7 |                     0     |                  0 |                      0.002 |                   5 |
|   2024 |       8 |                     0.003 |                  2 |                      0.218 |                   5 |
|   2024 |       9 |                     0.47  |                  3 |                      0.496 |                   5 |
|   2025 |       6 |                     0     |                  2 |                      0.1   |                   6 |
|   2025 |       7 |                     0     |                  2 |                      0     |                   7 |
|   2025 |       8 |                     0     |                  1 |                      0     |                   6 |
|   2025 |       9 |                     0.001 |                  4 |                      0.09  |                   7 |
|   2026 |       6 |                     0.987 |                  2 |                      0.987 |                   7 |
|   2026 |       7 |                     0.139 |                  4 |                      0.19  |                   7 |
|   2026 |       8 |                     0.181 |                  4 |                      0.378 |                   8 |
|   2026 |       9 |                     0.995 |                  4 |                      0.997 |                   7 |

Mean clear share over these months: 40% -> 45%. Figure: `figures/monsoon_recovery_coverage.png`.

## Limits

- July is above 95 % scene cloud in every year; recovery adds little there and estimates dominate.
- Wall-to-wall monthly estimates would need monthly Sentinel-1 rasters (only seasonal radar composites exist); the pixel maps show recovered real data only.
- The radar model learns the dry-season optical-radar relation plus the other years' monsoon observations; C-band saturates over dense canopy, which limits what it can see.
