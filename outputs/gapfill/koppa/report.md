# Monsoon cloud gaps (Koppa)

June to September is almost always cloudy. Three layers, kept apart; the published results are unchanged.

## 1. Recovery of real observations (40 m monthly composites)

Standard rule: scenes below 80 % cloud, the 4 clearest dates. Recovery: every acquisition, pixel-level SCL masking, plus a one-pixel (40 m) buffer around cloud and shadow on scenes above 80 % cloud. Composites in `data/imagery/<taluk>/monthly_recovered/`.

|   year |   month |   valid_fraction_standard |   n_dates_standard |   valid_fraction_recovered |   n_dates_recovered |
|-------:|--------:|--------------------------:|-------------------:|---------------------------:|--------------------:|
|   2018 |       6 |                     0.47  |                  2 |                      0.613 |                   6 |
|   2018 |       7 |                     0.067 |                  1 |                      0.082 |                   7 |
|   2018 |       8 |                     0.058 |                  2 |                      0.138 |                   5 |
|   2018 |       9 |                     0.999 |                  4 |                      1     |                   6 |
|   2019 |       6 |                     0.792 |                  2 |                      0.805 |                   6 |
|   2019 |       7 |                     0.198 |                  2 |                      0.205 |                   6 |
|   2019 |       8 |                     0.583 |                  3 |                      0.657 |                   6 |
|   2019 |       9 |                     0.89  |                  3 |                      0.895 |                   5 |
|   2020 |       6 |                     0.658 |                  4 |                      0.685 |                   6 |
|   2020 |       7 |                     0.002 |                  1 |                      0.034 |                   5 |
|   2020 |       8 |                     0     |                  0 |                      0.556 |                   6 |
|   2020 |       9 |                     0.902 |                  4 |                      0.904 |                   6 |
|   2021 |       6 |                     0.776 |                  3 |                      0.785 |                   6 |
|   2021 |       7 |                     0.108 |                  2 |                      0.162 |                   6 |
|   2021 |       8 |                     0.083 |                  2 |                      0.1   |                   6 |
|   2021 |       9 |                     0.769 |                  3 |                      0.817 |                   6 |
|   2022 |       6 |                     0.999 |                  1 |                      0.999 |                   5 |
|   2022 |       7 |                     0.737 |                  2 |                      0.753 |                   6 |
|   2022 |       8 |                     0     |                  0 |                      0.073 |                   6 |
|   2022 |       9 |                     0.424 |                  2 |                      0.638 |                   6 |
|   2023 |       6 |                     0.697 |                  4 |                      0.759 |                   6 |
|   2023 |       7 |                     0     |                  0 |                      0.086 |                   6 |
|   2023 |       8 |                     0.598 |                  3 |                      0.623 |                   6 |
|   2023 |       9 |                     0.115 |                  2 |                      0.25  |                   5 |
|   2024 |       6 |                     0.048 |                  1 |                      0.05  |                   6 |
|   2024 |       7 |                     0     |                  0 |                      0     |                   5 |
|   2024 |       8 |                     0.255 |                  1 |                      0.36  |                   5 |
|   2024 |       9 |                     0.39  |                  3 |                      0.398 |                   5 |
|   2025 |       6 |                     0     |                  0 |                      0.024 |                   6 |
|   2025 |       7 |                     0     |                  0 |                      0     |                   7 |
|   2025 |       8 |                     0.023 |                  1 |                      0.023 |                   6 |
|   2025 |       9 |                     0.118 |                  1 |                      0.197 |                   7 |
|   2026 |       6 |                     0.93  |                  2 |                      0.948 |                   7 |
|   2026 |       7 |                     0.078 |                  2 |                      0.139 |                   6 |
|   2026 |       8 |                     0.254 |                  3 |                      0.313 |                   8 |
|   2026 |       9 |                     0.997 |                  4 |                      0.998 |                   7 |

Mean clear share over these months: 39% -> 45%. Figure: `figures/monsoon_recovery_coverage.png`.

## Limits

- July is above 95 % scene cloud in every year; recovery adds little there and estimates dominate.
- Wall-to-wall monthly estimates would need monthly Sentinel-1 rasters (only seasonal radar composites exist); the pixel maps show recovered real data only.
- The radar model learns the dry-season optical-radar relation plus the other years' monsoon observations; C-band saturates over dense canopy, which limits what it can see.
