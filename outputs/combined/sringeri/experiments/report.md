# Fusion robustness and significance

72 labelled points (proxy: weather-adjusted 2023-to-2025 NDRE decline); 5 spatial repeats with the same seeded geographic folds for every variant. Deltas are variant minus satellite-only baseline.

## Per-repeat deltas

| variant         | model        |   repeats |   Kappa_mean |   Kappa_std |   kappa_positive_repeats |   F1_macro_mean |   Recall_atrisk_mean |   ROC_AUC_mean |
|:----------------|:-------------|----------:|-------------:|------------:|-------------------------:|----------------:|---------------------:|---------------:|
| era5_filled     | RandomForest |         5 |       -0.004 |       0.091 |                        2 |          -0.002 |               -0.009 |         -0.006 |
| forecast        | AdaBoost     |         5 |       -0.049 |       0.109 |                        1 |          -0.029 |               -0.017 |         -0.034 |
| forecast        | RandomForest |         5 |        0.009 |       0.066 |                        3 |           0.005 |                0.000 |         -0.006 |
| forecast        | SVM          |         5 |       -0.065 |       0.100 |                        1 |          -0.024 |               -0.009 |         -0.006 |
| observed_oracle | RandomForest |         5 |        0.078 |       0.052 |                        5 |           0.038 |                0.061 |          0.013 |

## Bootstrap 95% intervals (points resampled, B = 2000)

| variant         | model        |   delta_kappa |   kappa_ci_low |   kappa_ci_high |   p_boot_kappa_le_0 |   delta_f1_macro |   f1_ci_low |   f1_ci_high |
|:----------------|:-------------|--------------:|---------------:|----------------:|--------------------:|-----------------:|------------:|-------------:|
| forecast        | AdaBoost     |        -0.049 |         -0.169 |           0.068 |               0.775 |           -0.029 |      -0.092 |        0.032 |
| forecast        | RandomForest |         0.009 |         -0.108 |           0.112 |               0.426 |            0.005 |      -0.051 |        0.055 |
| forecast        | SVM          |        -0.065 |         -0.151 |           0.021 |               0.926 |           -0.024 |      -0.071 |        0.022 |
| era5_filled     | RandomForest |        -0.004 |         -0.132 |           0.110 |               0.509 |           -0.002 |      -0.066 |        0.055 |
| observed_oracle | RandomForest |         0.078 |         -0.040 |           0.193 |               0.090 |            0.038 |      -0.020 |        0.097 |

![Delta kappa by variant](figures/delta_kappa_by_variant.png)

## McNemar test (majority vote over repeats)

| variant         | model        |   baseline_only_correct |   variant_only_correct |   both_correct |   both_wrong |   p_value_exact |
|:----------------|:-------------|------------------------:|-----------------------:|---------------:|-------------:|----------------:|
| forecast        | AdaBoost     |                       9 |                      5 |             35 |           23 |           0.424 |
| forecast        | RandomForest |                       3 |                      3 |             41 |           25 |           1.000 |
| forecast        | SVM          |                       4 |                      2 |             43 |           23 |           0.688 |
| era5_filled     | RandomForest |                       3 |                      3 |             41 |           25 |           1.000 |
| observed_oracle | RandomForest |                       3 |                      4 |             41 |           24 |           1.000 |

## Shuffled-rainfall control

Random Forest, repeats 0–1: real Δκ = -0.008; 19 shuffled forecasts give Δκ -0.028 ± 0.070; permutation p = 0.350.

![Permutation control](figures/permutation_null.png)

## Notes

- `era5_filled` fills these gauge months with taluk-mean ERA5 for forecast inputs only: 2023-04-01, 2023-05-01, 2023-06-01, 2023-07-01, 2023-08-01, 2023-09-01, 2023-10-01, 2023-11-01, 2023-12-01.
- `observed_oracle` uses same-month observed rainfall: an upper bound that is not available at forecast time and must not be deployed.
- Labels are proxies; these tests measure agreement with the proxy, not disease detection.
