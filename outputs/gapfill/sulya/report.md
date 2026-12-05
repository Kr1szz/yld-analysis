# Monsoon cloud gaps (Sulya)

June to September is almost always cloudy. Three layers, kept apart; the published results are unchanged.

## 1. Recovery of real observations (40 m monthly composites)

Standard rule: scenes below 80 % cloud, the 4 clearest dates. Recovery: every acquisition, pixel-level SCL masking, plus a one-pixel (40 m) buffer around cloud and shadow on scenes above 80 % cloud. Composites in `data/imagery/<taluk>/monthly_recovered/`.

|   year |   month |   valid_fraction_standard |   n_dates_standard |   valid_fraction_recovered |   n_dates_recovered |
|-------:|--------:|--------------------------:|-------------------:|---------------------------:|--------------------:|
|   2018 |       6 |                     0.792 |                  2 |                      0.796 |                   6 |
|   2018 |       7 |                     0.219 |                  2 |                      0.542 |                   7 |
|   2018 |       8 |                     0.254 |                  2 |                      0.368 |                   6 |
|   2018 |       9 |                     0.997 |                  4 |                      0.997 |                   6 |
|   2019 |       6 |                     0.939 |                  3 |                      0.947 |                   6 |
|   2019 |       7 |                     0.865 |                  3 |                      0.882 |                   6 |
|   2019 |       8 |                     0.536 |                  4 |                      0.545 |                   6 |
|   2019 |       9 |                     0.891 |                  4 |                      0.892 |                   5 |
|   2020 |       6 |                     0.753 |                  3 |                      0.852 |                   6 |
|   2020 |       7 |                     0.918 |                  2 |                      0.949 |                   6 |
|   2020 |       8 |                     0.073 |                  1 |                      0.129 |                   6 |
|   2020 |       9 |                     0.947 |                  4 |                      0.956 |                   6 |
|   2021 |       6 |                     0.661 |                  4 |                      0.672 |                   6 |
|   2021 |       7 |                     0.698 |                  3 |                      0.831 |                   6 |
|   2021 |       8 |                     0.8   |                  3 |                      0.868 |                   6 |
|   2021 |       9 |                     0.95  |                  3 |                      0.956 |                   6 |
|   2022 |       6 |                     0.674 |                  2 |                      0.675 |                   5 |
|   2022 |       7 |                     0.994 |                  2 |                      0.996 |                   6 |
|   2022 |       8 |                     0     |                  0 |                      0.024 |                   6 |
|   2022 |       9 |                     0.626 |                  4 |                      0.636 |                   6 |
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
|   2026 |       6 |                     0.949 |                  1 |                      0.953 |                   7 |
|   2026 |       7 |                     0.21  |                  3 |                      0.379 |                   8 |
|   2026 |       8 |                     0.533 |                  2 |                      0.601 |                   8 |
|   2026 |       9 |                     1     |                  4 |                      1     |                   7 |

Mean clear share over these months: 55% -> 62%. Figure: `figures/monsoon_recovery_coverage.png`.

## Limits

- July is above 95 % scene cloud in every year; recovery adds little there and estimates dominate.
- Wall-to-wall monthly estimates would need monthly Sentinel-1 rasters (only seasonal radar composites exist); the pixel maps show recovered real data only.
- The radar model learns the dry-season optical-radar relation plus the other years' monsoon observations; C-band saturates over dense canopy, which limits what it can see.
