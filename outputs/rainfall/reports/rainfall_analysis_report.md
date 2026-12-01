# Rainfall Exploratory and Temporal Analysis Report

## Scope and unit audit

This report analyzes only the supplied Sringeri and Sulya monthly rainfall Excel reports. It does not process satellite data and does not claim rainfall-only species detection.

The workbook headings contain `Year` and Jan–Dec and do not name a unit. Both workbook metadata blocks name WRD-SMS. The official [Karnataka WRIS Rainfall Analytics](https://kwris.aciwrm.org/RainfallAnalytics.aspx) page offers WRD-SMS and labels rainfall measures in mm, so values are treated as mm without conversion. The page marks data provisional and subject to revision.

## Source audit and data quality

| Location | District | Sheet | Data source | Unit in workbook heading? |
|---|---|---|---|---|
| Sringeri | Chikkamagaluru | RainfallConsolidatedReport | WRD-SMS | False |
| Sulya | Dakshina Kannada | RainfallConsolidatedReport | WRD-SMS | False |

| Location | Calendar coverage | Observed coverage | Valid months | Missing months | Duplicates removed | Min (mm) | Max (mm) |
|---|---|---|---:|---:|---:|---:|---:|
| Sringeri | 2021-01-01 to 2026-12-01 | 2021-01-01 to 2026-10-01 | 61 | 11 | 0 | 0.00 | 2376.70 |
| Sulya | 2021-01-01 to 2026-12-01 | 2021-01-01 to 2026-10-01 | 61 | 11 | 0 | 0.00 | 1561.40 |

Both locations have 61 observed values out of 72 calendar months. Missing months are April–December 2023 and November–December 2026. No duplicate month records or negative rainfall values were found. Zeros are retained as recorded; blanks are not converted to zero or imputed. High observations are retained and listed for review in `eda/source_audit.json`.

## Annual rainfall totals

Incomplete years show their observed partial sum in `observed_sum_mm`; `annual_total_mm` is populated only for complete 12-month years.

| location   |   year |   observed_months |   expected_months |   coverage_fraction |   observed_sum_mm |   annual_total_mm | is_complete_year   | status                     |
|:-----------|-------:|------------------:|------------------:|--------------------:|------------------:|------------------:|:-------------------|:---------------------------|
| Sringeri   |   2021 |                12 |                12 |                1.00 |           5143.58 |           5143.58 | True               | complete                   |
| Sringeri   |   2022 |                12 |                12 |                1.00 |           4616.04 |           4616.04 | True               | complete                   |
| Sringeri   |   2023 |                 3 |                12 |                0.25 |              2.67 |            nan    | False              | incomplete; sum is partial |
| Sringeri   |   2024 |                12 |                12 |                1.00 |           1184.67 |           1184.67 | True               | complete                   |
| Sringeri   |   2025 |                12 |                12 |                1.00 |           5310.91 |           5310.91 | True               | complete                   |
| Sringeri   |   2026 |                10 |                12 |                0.83 |           3371.17 |            nan    | False              | incomplete; sum is partial |
| Sulya      |   2021 |                12 |                12 |                1.00 |           3839.20 |           3839.20 | True               | complete                   |
| Sulya      |   2022 |                12 |                12 |                1.00 |           3958.80 |           3958.80 | True               | complete                   |
| Sulya      |   2023 |                 3 |                12 |                0.25 |              0.00 |            nan    | False              | incomplete; sum is partial |
| Sulya      |   2024 |                12 |                12 |                1.00 |           3239.00 |           3239.00 | True               | complete                   |
| Sulya      |   2025 |                12 |                12 |                1.00 |           4663.40 |           4663.40 | True               | complete                   |
| Sulya      |   2026 |                10 |                12 |                0.83 |           2983.20 |            nan    | False              | incomplete; sum is partial |

The 2023 and 2026 sums are partial, not annual totals. In particular, 2026 has observed months only through October.

## Monthly seasonal profile and distributions

Monthly means, medians, standard deviations, and sample counts are computed from real observed values by calendar month. The per-location line profiles and boxplots are saved under `figures/`.

| location   |   month |   observations |   mean_mm |   median_mm |   std_mm |   minimum_mm |   maximum_mm |
|:-----------|--------:|---------------:|----------:|------------:|---------:|-------------:|-------------:|
| Sringeri   |       1 |              6 |     25.75 |        4.20 |    53.60 |         0.00 |       135.00 |
| Sringeri   |       2 |              6 |      7.32 |        0.00 |    17.77 |         0.00 |        43.60 |
| Sringeri   |       3 |              6 |     15.54 |       15.66 |    15.27 |         0.00 |        34.03 |
| Sringeri   |       4 |              5 |     52.85 |       39.20 |    47.48 |         0.00 |       125.03 |
| Sringeri   |       5 |              5 |    161.47 |       97.70 |   170.42 |         0.00 |       403.47 |
| Sringeri   |       6 |              5 |    584.22 |      302.80 |   572.51 |        71.47 |      1379.47 |
| Sringeri   |       7 |              5 |   1462.46 |     1476.38 |   725.57 |       406.33 |      2376.70 |
| Sringeri   |       8 |              5 |   1006.07 |     1072.37 |   515.58 |       187.87 |      1588.23 |
| Sringeri   |       9 |              5 |    331.04 |      327.60 |   195.89 |        93.33 |       581.47 |
| Sringeri   |      10 |              5 |    180.36 |      151.57 |   130.35 |        31.07 |       360.50 |
| Sringeri   |      11 |              4 |     80.22 |       38.77 |   110.29 |         0.00 |       243.37 |
| Sringeri   |      12 |              4 |     31.03 |       21.33 |    37.05 |         0.00 |        81.47 |
| Sulya      |       1 |              6 |     18.67 |        0.00 |    36.34 |         0.00 |        90.80 |
| Sulya      |       2 |              6 |      1.10 |        0.00 |     1.76 |         0.00 |         4.00 |
| Sulya      |       3 |              6 |     20.80 |       21.20 |    20.57 |         0.00 |        42.40 |
| Sulya      |       4 |              5 |     82.32 |       93.00 |    69.20 |         0.00 |       168.00 |
| Sulya      |       5 |              5 |    354.20 |      412.80 |   297.79 |         0.00 |       781.00 |
| Sulya      |       6 |              5 |    584.08 |      542.00 |   214.46 |       369.20 |       930.40 |
| Sulya      |       7 |              5 |   1187.48 |     1178.40 |   269.44 |       917.00 |      1561.40 |
| Sulya      |       8 |              5 |    762.32 |      692.60 |   247.73 |       573.20 |      1181.80 |
| Sulya      |       9 |              5 |    366.44 |      444.60 |   146.95 |       119.60 |       464.20 |
| Sulya      |      10 |              5 |    210.64 |      199.80 |   150.51 |        24.60 |       426.60 |
| Sulya      |      11 |              4 |    136.75 |      136.80 |    81.17 |        37.60 |       235.80 |
| Sulya      |      12 |              4 |     38.95 |       23.80 |    49.83 |         0.00 |       108.20 |

## Matched-period comparison

|   matched_months | start      | end        |   pearson_correlation |   mean_sringeri_mm |   mean_sulya_mm |   mean_difference_mm |   median_absolute_difference_mm |
|-----------------:|:-----------|:-----------|----------------------:|-------------------:|----------------:|---------------------:|--------------------------------:|
|               61 | 2021-01-01 | 2026-10-01 |                 0.895 |            321.788 |         306.289 |               15.499 |                          42.200 |

Matched comparisons use dates with observations at both locations. The Pearson correlation is descriptive and does not imply causality.

## Temporal dependence and accumulations

Autocorrelation uses values exactly `k` calendar months apart. Missing months are preserved in the calendar alignment rather than dropped and compressed. Correlations are reported only where at least 15 valid pairs and nonzero variance are available; no significance test is claimed. See `analysis/autocorrelation_by_lag.csv`.

| location   |   lag_months |   valid_pairs |   pearson_correlation | status               | unit                   |
|:-----------|-------------:|--------------:|----------------------:|:---------------------|:-----------------------|
| Sringeri   |            1 |            59 |                 0.565 | descriptive estimate | correlation (unitless) |
| Sringeri   |            2 |            57 |                 0.104 | descriptive estimate | correlation (unitless) |
| Sringeri   |            3 |            55 |                -0.128 | descriptive estimate | correlation (unitless) |
| Sringeri   |            4 |            53 |                -0.258 | descriptive estimate | correlation (unitless) |
| Sringeri   |            5 |            51 |                -0.333 | descriptive estimate | correlation (unitless) |
| Sringeri   |            6 |            49 |                -0.354 | descriptive estimate | correlation (unitless) |
| Sringeri   |            7 |            47 |                -0.331 | descriptive estimate | correlation (unitless) |
| Sringeri   |            8 |            45 |                -0.244 | descriptive estimate | correlation (unitless) |
| Sringeri   |            9 |            43 |                -0.111 | descriptive estimate | correlation (unitless) |
| Sringeri   |           10 |            42 |                 0.059 | descriptive estimate | correlation (unitless) |
| Sringeri   |           11 |            41 |                 0.308 | descriptive estimate | correlation (unitless) |
| Sringeri   |           12 |            40 |                 0.651 | descriptive estimate | correlation (unitless) |
| Sulya      |            1 |            59 |                 0.611 | descriptive estimate | correlation (unitless) |
| Sulya      |            2 |            57 |                 0.209 | descriptive estimate | correlation (unitless) |
| Sulya      |            3 |            55 |                -0.148 | descriptive estimate | correlation (unitless) |
| Sulya      |            4 |            53 |                -0.402 | descriptive estimate | correlation (unitless) |
| Sulya      |            5 |            51 |                -0.539 | descriptive estimate | correlation (unitless) |
| Sulya      |            6 |            49 |                -0.566 | descriptive estimate | correlation (unitless) |
| Sulya      |            7 |            47 |                -0.515 | descriptive estimate | correlation (unitless) |
| Sulya      |            8 |            45 |                -0.326 | descriptive estimate | correlation (unitless) |
| Sulya      |            9 |            43 |                -0.044 | descriptive estimate | correlation (unitless) |
| Sulya      |           10 |            42 |                 0.333 | descriptive estimate | correlation (unitless) |
| Sulya      |           11 |            41 |                 0.591 | descriptive estimate | correlation (unitless) |
| Sulya      |           12 |            40 |                 0.794 | descriptive estimate | correlation (unitless) |

Three- and six-month accumulations sum only prior observed months and remain missing until the full window is present. The export includes prior-window observation counts and a current-rainfall missingness flag. Seasonal totals are reported only for fully observed seasons; incomplete seasons are blank.

| location   |   year | season            |   observed_months |   expected_months |   observed_sum_mm |   season_total_mm | is_complete_season   |
|:-----------|-------:|:------------------|------------------:|------------------:|------------------:|------------------:|:---------------------|
| Sringeri   |   2021 | Post-monsoon      |                 3 |                 3 |             610.7 |             610.7 | True                 |
| Sringeri   |   2021 | Pre-monsoon       |                 3 |                 3 |             346.0 |             346.0 | True                 |
| Sringeri   |   2021 | Southwest monsoon |                 4 |                 4 |            4008.3 |            4008.3 | True                 |
| Sringeri   |   2021 | Winter            |                 2 |                 2 |             178.6 |             178.6 | True                 |
| Sringeri   |   2022 | Post-monsoon      |                 3 |                 3 |             225.6 |             225.6 | True                 |
| Sringeri   |   2022 | Pre-monsoon       |                 3 |                 3 |             256.8 |             256.8 | True                 |
| Sringeri   |   2022 | Southwest monsoon |                 4 |                 4 |            4130.7 |            4130.7 | True                 |
| Sringeri   |   2022 | Winter            |                 2 |                 2 |               2.9 |               2.9 | True                 |
| Sringeri   |   2023 | Post-monsoon      |                 0 |                 3 |             nan   |             nan   | False                |
| Sringeri   |   2023 | Pre-monsoon       |                 1 |                 3 |               0.0 |             nan   | False                |
| Sringeri   |   2023 | Southwest monsoon |                 0 |                 4 |             nan   |             nan   | False                |
| Sringeri   |   2023 | Winter            |                 2 |                 2 |               2.7 |               2.7 | True                 |
| Sringeri   |   2024 | Post-monsoon      |                 3 |                 3 |             221.4 |             221.4 | True                 |
| Sringeri   |   2024 | Pre-monsoon       |                 3 |                 3 |               0.0 |               0.0 | True                 |
| Sringeri   |   2024 | Southwest monsoon |                 4 |                 4 |             963.3 |             963.3 | True                 |
| Sringeri   |   2024 | Winter            |                 2 |                 2 |               0.0 |               0.0 | True                 |
| Sringeri   |   2025 | Post-monsoon      |                 3 |                 3 |             258.1 |             258.1 | True                 |
| Sringeri   |   2025 | Pre-monsoon       |                 3 |                 3 |             468.1 |             468.1 | True                 |
| Sringeri   |   2025 | Southwest monsoon |                 4 |                 4 |            4576.2 |            4576.2 | True                 |
| Sringeri   |   2025 | Winter            |                 2 |                 2 |               8.5 |               8.5 | True                 |
| Sringeri   |   2026 | Post-monsoon      |                 1 |                 3 |              31.1 |             nan   | False                |
| Sringeri   |   2026 | Pre-monsoon       |                 3 |                 3 |              93.9 |              93.9 | True                 |
| Sringeri   |   2026 | Southwest monsoon |                 4 |                 4 |            3240.4 |            3240.4 | True                 |
| Sringeri   |   2026 | Winter            |                 2 |                 2 |               5.7 |               5.7 | True                 |
| Sulya      |   2021 | Post-monsoon      |                 3 |                 3 |             662.4 |             662.4 | True                 |
| Sulya      |   2021 | Pre-monsoon       |                 3 |                 3 |             587.6 |             587.6 | True                 |
| Sulya      |   2021 | Southwest monsoon |                 4 |                 4 |            2494.4 |            2494.4 | True                 |
| Sulya      |   2021 | Winter            |                 2 |                 2 |              94.8 |              94.8 | True                 |
| Sulya      |   2022 | Post-monsoon      |                 3 |                 3 |             334.2 |             334.2 | True                 |
| Sulya      |   2022 | Pre-monsoon       |                 3 |                 3 |             581.0 |             581.0 | True                 |
| Sulya      |   2022 | Southwest monsoon |                 4 |                 4 |            3043.6 |            3043.6 | True                 |
| Sulya      |   2022 | Winter            |                 2 |                 2 |               0.0 |               0.0 | True                 |
| Sulya      |   2023 | Post-monsoon      |                 0 |                 3 |             nan   |             nan   | False                |
| Sulya      |   2023 | Pre-monsoon       |                 1 |                 3 |               0.0 |             nan   | False                |
| Sulya      |   2023 | Southwest monsoon |                 0 |                 4 |             nan   |             nan   | False                |
| Sulya      |   2023 | Winter            |                 2 |                 2 |               0.0 |               0.0 | True                 |
| Sulya      |   2024 | Post-monsoon      |                 3 |                 3 |             386.6 |             386.6 | True                 |
| Sulya      |   2024 | Pre-monsoon       |                 3 |                 3 |               0.0 |               0.0 | True                 |
| Sulya      |   2024 | Southwest monsoon |                 4 |                 4 |            2852.4 |            2852.4 | True                 |
| Sulya      |   2024 | Winter            |                 2 |                 2 |               0.0 |               0.0 | True                 |
| Sulya      |   2025 | Post-monsoon      |                 3 |                 3 |             348.2 |             348.2 | True                 |
| Sulya      |   2025 | Pre-monsoon       |                 3 |                 3 |             916.4 |             916.4 | True                 |
| Sulya      |   2025 | Southwest monsoon |                 4 |                 4 |            3398.8 |            3398.8 | True                 |
| Sulya      |   2025 | Winter            |                 2 |                 2 |               0.0 |               0.0 | True                 |
| Sulya      |   2026 | Post-monsoon      |                 1 |                 3 |              24.6 |             nan   | False                |
| Sulya      |   2026 | Pre-monsoon       |                 3 |                 3 |             222.4 |             222.4 | True                 |
| Sulya      |   2026 | Southwest monsoon |                 4 |                 4 |            2712.4 |            2712.4 | True                 |
| Sulya      |   2026 | Winter            |                 2 |                 2 |              23.8 |              23.8 | True                 |

The series cover about five years, with a nine-month contiguous gap. Annual/interannual comparisons and autocorrelations are descriptive and highly sample-limited; do not interpret them as stable climate trends or inferential evidence.

## Existing model evaluation audit

The existing Random Forest and RBF-SVR remain the only learned regressors. Model selection uses expanding-window `TimeSeriesSplit` on pre-holdout observations; the final holdout is not used for tuning. Imputation (and SVR scaling) is fit within each training fold. The latest 12 calendar months, November 2025–October 2026, are the final holdout (49 earlier observations for training; 12 observed holdout targets). This is rolling one-month-ahead evaluation: actual rainfall from an earlier holdout month may be used as a lag for a later month, so it is not a fixed-origin 12-month forecast.

Feature audit: lags are computed by calendar shift within location. Rolling means and sums first shift rainfall by one month and require a complete prior window. A changed target cannot affect that month’s own predictors; it becomes available only to later months. Automated tests cover these alignment and leakage checks.

Holdout and cross-validation metrics (all in mm; CV values are means over the selected configuration’s three folds):

| location   | model             | evaluation                        | unit   |     mae |    rmse |     r2 |   n_train |   n_test | parameters                                                                              |
|:-----------|:------------------|:----------------------------------|:-------|--------:|--------:|-------:|----------:|---------:|:----------------------------------------------------------------------------------------|
| Sringeri   | RandomForest      | holdout                           | mm     | 253.231 | 344.230 |  0.563 |        49 |       12 | {"max_depth": 3, "min_samples_leaf": 3, "min_samples_split": 2, "n_estimators": 300}    |
| Sringeri   | SVR               | holdout                           | mm     | 282.145 | 535.530 | -0.056 |        49 |       12 | {"C": 10.0, "epsilon": 0.1, "gamma": 0.1}                                               |
| Sringeri   | RandomForest      | cross_validation_mean_best_config | mm     | 290.881 | 441.370 | -1.585 |        49 |       36 | {"max_depth": 3, "min_samples_leaf": 3, "min_samples_split": 2, "n_estimators": 300}    |
| Sringeri   | SVR               | cross_validation_mean_best_config | mm     | 305.525 | 496.544 | -0.087 |        49 |       36 | {"C": 10.0, "epsilon": 0.1, "gamma": 0.1}                                               |
| Sringeri   | seasonal_naive_12 | holdout                           | mm     | 258.100 | 404.897 |  0.396 |        49 |       12 | {}                                                                                      |
| Sringeri   | persistence_1     | holdout                           | mm     | 284.577 | 531.995 | -0.043 |        49 |       12 | {}                                                                                      |
| Sulya      | RandomForest      | holdout                           | mm     | 203.234 | 287.497 |  0.441 |        49 |       12 | {"max_depth": null, "min_samples_leaf": 1, "min_samples_split": 2, "n_estimators": 300} |
| Sulya      | SVR               | holdout                           | mm     | 235.137 | 367.254 |  0.088 |        49 |       12 | {"C": 10.0, "epsilon": 1.0, "gamma": 0.1}                                               |
| Sulya      | RandomForest      | cross_validation_mean_best_config | mm     | 160.124 | 234.400 |  0.655 |        49 |       36 | {"max_depth": null, "min_samples_leaf": 1, "min_samples_split": 2, "n_estimators": 300} |
| Sulya      | SVR               | cross_validation_mean_best_config | mm     | 287.928 | 421.036 | -0.080 |        49 |       36 | {"C": 10.0, "epsilon": 1.0, "gamma": 0.1}                                               |
| Sulya      | seasonal_naive_12 | holdout                           | mm     | 233.283 | 313.718 |  0.334 |        49 |       12 | {}                                                                                      |
| Sulya      | persistence_1     | holdout                           | mm     | 219.917 | 364.587 |  0.101 |        49 |       12 | {}                                                                                      |

### Selected-configuration fold details

Each validation fold contains 12 observed target rows. Missing months make the calendar span unequal; fold 2 runs February 2023–October 2024 because it crosses the 2023 gap.

| location   | model        |   fold | train_end   | validation               |   n |   MAE_mm |   RMSE_mm |     R2 |
|:-----------|:-------------|-------:|:------------|:-------------------------|----:|---------:|----------:|-------:|
| Sringeri   | RandomForest |      1 | 2022-01-01  | 2022-02-01 to 2023-01-01 |  12 |  377.093 |   629.020 |  0.158 |
| Sringeri   | RandomForest |      2 | 2023-01-01  | 2023-02-01 to 2024-10-01 |  12 |  245.820 |   316.140 | -5.499 |
| Sringeri   | RandomForest |      3 | 2024-10-01  | 2024-11-01 to 2025-10-01 |  12 |  249.729 |   378.950 |  0.587 |
| Sringeri   | SVR          |      1 | 2022-01-01  | 2022-02-01 to 2023-01-01 |  12 |  417.244 |   698.566 | -0.038 |
| Sringeri   | SVR          |      2 | 2023-01-01  | 2023-02-01 to 2024-10-01 |  12 |  103.192 |   119.236 |  0.076 |
| Sringeri   | SVR          |      3 | 2024-10-01  | 2024-11-01 to 2025-10-01 |  12 |  396.139 |   671.832 | -0.299 |
| Sulya      | RandomForest |      1 | 2022-01-01  | 2022-02-01 to 2023-01-01 |  12 |  206.748 |   304.438 |  0.501 |
| Sulya      | RandomForest |      2 | 2023-01-01  | 2023-02-01 to 2024-10-01 |  12 |  156.090 |   212.207 |  0.665 |
| Sulya      | RandomForest |      3 | 2024-10-01  | 2024-11-01 to 2025-10-01 |  12 |  117.534 |   186.555 |  0.800 |
| Sulya      | SVR          |      1 | 2022-01-01  | 2022-02-01 to 2023-01-01 |  12 |  288.333 |   439.460 | -0.039 |
| Sulya      | SVR          |      2 | 2023-01-01  | 2023-02-01 to 2024-10-01 |  12 |  265.965 |   352.056 |  0.077 |
| Sulya      | SVR          |      3 | 2024-10-01  | 2024-11-01 to 2025-10-01 |  12 |  309.487 |   471.593 | -0.276 |

Fold MAEs vary: Sringeri SVR’s middle fold is much easier than its first and third folds; the mean is helped by that period. Sringeri Random Forest has a substantially harder first fold. Sulya Random Forest errors decrease over the three folds, while Sulya SVR errors are more similar. Three folds are not enough to establish stable generalization.

Seasonal-naive (12-month lag) and persistence (1-month lag) baselines are retained in all comparisons wherever their lag is available. Their holdout rows are present in `models/model_metrics.csv`, `models/holdout_predictions.csv`, and actual-versus-predicted/residual plots.

The Random Forest underpredicts the August 2026 maximum at both locations, while June is overpredicted at both and July errors differ by site. This indicates peak-specific error, not uniform underestimation of all heavy-rainfall months. See the actual-versus-predicted plots and holdout predictions.

## Future-integration export

`analysis/rainfall_monthly_integration.csv` contains location, year, month, date, observed rainfall in mm, explicit observed/missing indicators, calendar-aligned lags, prior rolling means, prior 3/6-month accumulation totals, and counts of observed values in each prior window. Predictions are kept in the separate holdout-predictions file.

## Reproducibility and limitations

Run `python scripts/analyze_rainfall.py` from the `rainfall/` folder (or `python run_pipeline.py --stage rainfall` from the repository root) to regenerate the analysis and model artifacts; run `python -m pytest -q` for the tests. Random Forest uses seed 42. Installed versions are saved in each model metadata bundle.

The datasets are short, the source flags provisional data, the measurement completeness convention is undocumented, and the long gap limits temporal analysis. No rainfall-only model detects invasive species. The outputs are environmental rainfall features for a separate future research workflow.

## Figures

- [actual_vs_predicted_sringeri_persistence_1.png](../figures/actual_vs_predicted_sringeri_persistence_1.png)
- [actual_vs_predicted_sringeri_randomforest.png](../figures/actual_vs_predicted_sringeri_randomforest.png)
- [actual_vs_predicted_sringeri_seasonal_naive_12.png](../figures/actual_vs_predicted_sringeri_seasonal_naive_12.png)
- [actual_vs_predicted_sringeri_svr.png](../figures/actual_vs_predicted_sringeri_svr.png)
- [actual_vs_predicted_sulya_persistence_1.png](../figures/actual_vs_predicted_sulya_persistence_1.png)
- [actual_vs_predicted_sulya_randomforest.png](../figures/actual_vs_predicted_sulya_randomforest.png)
- [actual_vs_predicted_sulya_seasonal_naive_12.png](../figures/actual_vs_predicted_sulya_seasonal_naive_12.png)
- [actual_vs_predicted_sulya_svr.png](../figures/actual_vs_predicted_sulya_svr.png)
- [eda_annual_observation_coverage.png](../figures/eda_annual_observation_coverage.png)
- [eda_annual_totals_sringeri.png](../figures/eda_annual_totals_sringeri.png)
- [eda_annual_totals_sulya.png](../figures/eda_annual_totals_sulya.png)
- [eda_matched_period_comparison.png](../figures/eda_matched_period_comparison.png)
- [eda_missingness_heatmap.png](../figures/eda_missingness_heatmap.png)
- [eda_monthly_boxplot_sringeri.png](../figures/eda_monthly_boxplot_sringeri.png)
- [eda_monthly_boxplot_sulya.png](../figures/eda_monthly_boxplot_sulya.png)
- [eda_monthly_rainfall_sringeri.png](../figures/eda_monthly_rainfall_sringeri.png)
- [eda_monthly_rainfall_sulya.png](../figures/eda_monthly_rainfall_sulya.png)
- [eda_seasonal_profile_sringeri.png](../figures/eda_seasonal_profile_sringeri.png)
- [eda_seasonal_profile_sulya.png](../figures/eda_seasonal_profile_sulya.png)
- [feature_importance_sringeri.png](../figures/feature_importance_sringeri.png)
- [feature_importance_sulya.png](../figures/feature_importance_sulya.png)
- [historical_sringeri.png](../figures/historical_sringeri.png)
- [historical_sulya.png](../figures/historical_sulya.png)
- [missing_data.png](../figures/missing_data.png)
- [model_comparison_mae.png](../figures/model_comparison_mae.png)
- [model_comparison_rmse.png](../figures/model_comparison_rmse.png)
- [monthly_distribution_sringeri.png](../figures/monthly_distribution_sringeri.png)
- [monthly_distribution_sulya.png](../figures/monthly_distribution_sulya.png)
- [residuals_sringeri_persistence_1.png](../figures/residuals_sringeri_persistence_1.png)
- [residuals_sringeri_randomforest.png](../figures/residuals_sringeri_randomforest.png)
- [residuals_sringeri_seasonal_naive_12.png](../figures/residuals_sringeri_seasonal_naive_12.png)
- [residuals_sringeri_svr.png](../figures/residuals_sringeri_svr.png)
- [residuals_sulya_persistence_1.png](../figures/residuals_sulya_persistence_1.png)
- [residuals_sulya_randomforest.png](../figures/residuals_sulya_randomforest.png)
- [residuals_sulya_seasonal_naive_12.png](../figures/residuals_sulya_seasonal_naive_12.png)
- [residuals_sulya_svr.png](../figures/residuals_sulya_svr.png)
- [temporal_autocorrelation_sringeri.png](../figures/temporal_autocorrelation_sringeri.png)
- [temporal_autocorrelation_sulya.png](../figures/temporal_autocorrelation_sulya.png)
- [temporal_prior_accumulation_sringeri.png](../figures/temporal_prior_accumulation_sringeri.png)
- [temporal_prior_accumulation_sulya.png](../figures/temporal_prior_accumulation_sulya.png)
- [temporal_seasonal_interannual_comparison.png](../figures/temporal_seasonal_interannual_comparison.png)
- [temporal_selected_lag_relationships.png](../figures/temporal_selected_lag_relationships.png)
- [time_series_holdout_sringeri.png](../figures/time_series_holdout_sringeri.png)
- [time_series_holdout_sulya.png](../figures/time_series_holdout_sulya.png)
