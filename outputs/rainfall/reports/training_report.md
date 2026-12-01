# Rainfall pipeline training report

## Data and unit caveat

The source workbooks contain monthly values in a Year-by-month table and name WRD-SMS as the source. The official Karnataka WRIS Rainfall Analytics page offers WRD-SMS and labels the rainfall measures in mm; values are already mm and were not converted. The page marks the data provisional and subject to revision. See [Karnataka WRIS Rainfall Analytics](https://kwris.aciwrm.org/RainfallAnalytics.aspx).
Blank cells were kept missing, zeros were preserved, and no target imputation was used.

## Data quality

- **Sringeri:** observed months 2021-01-01 to 2026-10-01 (61 valid values); 11 missing calendar months in table coverage 2021-01-01 to 2026-12-01.
- **Sulya:** observed months 2021-01-01 to 2026-10-01 (61 valid values); 11 missing calendar months in table coverage 2021-01-01 to 2026-12-01.

See [`data_quality_report.json`](../data/data_quality_report.json) for exact missing-month lists, duplicate handling, and high observations listed for manual review.

## Holdout and cross-validation results

| location   | model             | evaluation                        | unit   |     mae |    rmse |         r2 |   n_train |   n_test | parameters                                                                              |
|:-----------|:------------------|:----------------------------------|:-------|--------:|--------:|-----------:|----------:|---------:|:----------------------------------------------------------------------------------------|
| Sringeri   | RandomForest      | holdout                           | mm     | 253.231 | 344.23  |  0.563488  |        49 |       12 | {"max_depth": 3, "min_samples_leaf": 3, "min_samples_split": 2, "n_estimators": 300}    |
| Sringeri   | SVR               | holdout                           | mm     | 282.145 | 535.53  | -0.056487  |        49 |       12 | {"C": 10.0, "epsilon": 0.1, "gamma": 0.1}                                               |
| Sringeri   | RandomForest      | cross_validation_mean_best_config | mm     | 290.881 | 441.37  | -1.58453   |        49 |       36 | {"max_depth": 3, "min_samples_leaf": 3, "min_samples_split": 2, "n_estimators": 300}    |
| Sringeri   | SVR               | cross_validation_mean_best_config | mm     | 305.525 | 496.544 | -0.087159  |        49 |       36 | {"C": 10.0, "epsilon": 0.1, "gamma": 0.1}                                               |
| Sringeri   | seasonal_naive_12 | holdout                           | mm     | 258.1   | 404.897 |  0.396069  |        49 |       12 | {}                                                                                      |
| Sringeri   | persistence_1     | holdout                           | mm     | 284.577 | 531.995 | -0.0425854 |        49 |       12 | {}                                                                                      |
| Sulya      | RandomForest      | holdout                           | mm     | 203.234 | 287.497 |  0.441052  |        49 |       12 | {"max_depth": null, "min_samples_leaf": 1, "min_samples_split": 2, "n_estimators": 300} |
| Sulya      | SVR               | holdout                           | mm     | 235.137 | 367.254 |  0.0879067 |        49 |       12 | {"C": 10.0, "epsilon": 1.0, "gamma": 0.1}                                               |
| Sulya      | RandomForest      | cross_validation_mean_best_config | mm     | 160.124 | 234.4   |  0.655408  |        49 |       36 | {"max_depth": null, "min_samples_leaf": 1, "min_samples_split": 2, "n_estimators": 300} |
| Sulya      | SVR               | cross_validation_mean_best_config | mm     | 287.928 | 421.036 | -0.0795169 |        49 |       36 | {"C": 10.0, "epsilon": 1.0, "gamma": 0.1}                                               |
| Sulya      | seasonal_naive_12 | holdout                           | mm     | 233.283 | 313.718 |  0.334444  |        49 |       12 | {}                                                                                      |
| Sulya      | persistence_1     | holdout                           | mm     | 219.917 | 364.587 |  0.101106  |        49 |       12 | {}                                                                                      |

### Best holdout MAE model per location

- **Sringeri: RandomForest** (MAE 253.231, RMSE 344.230, R² 0.563; n=12).
- **Sulya: RandomForest** (MAE 203.234, RMSE 287.497, R² 0.441; n=12).

The table separates cross-validation from holdout rows. Baselines are evaluated only where their lag is available.

### Selected-model cross-validation folds

Fold validation uses 12 observed target rows per fold. Missing months mean a fold can cover different calendar spans; the dates below make that explicit.

| location   | model        |   fold | validation               |   n |   MAE (mm) |   RMSE (mm) |         R2 |
|:-----------|:-------------|-------:|:-------------------------|----:|-----------:|------------:|-----------:|
| Sringeri   | RandomForest |      1 | 2022-02-01 to 2023-01-01 |  12 |    377.093 |     629.02  |  0.158263  |
| Sringeri   | RandomForest |      2 | 2023-02-01 to 2024-10-01 |  12 |    245.82  |     316.14  | -5.49859   |
| Sringeri   | RandomForest |      3 | 2024-11-01 to 2025-10-01 |  12 |    249.729 |     378.95  |  0.586746  |
| Sringeri   | SVR          |      1 | 2022-02-01 to 2023-01-01 |  12 |    417.244 |     698.566 | -0.038156  |
| Sringeri   | SVR          |      2 | 2023-02-01 to 2024-10-01 |  12 |    103.192 |     119.236 |  0.075572  |
| Sringeri   | SVR          |      3 | 2024-11-01 to 2025-10-01 |  12 |    396.139 |     671.832 | -0.298893  |
| Sulya      | RandomForest |      1 | 2022-02-01 to 2023-01-01 |  12 |    206.748 |     304.438 |  0.501392  |
| Sulya      | RandomForest |      2 | 2023-02-01 to 2024-10-01 |  12 |    156.09  |     212.207 |  0.664568  |
| Sulya      | RandomForest |      3 | 2024-11-01 to 2025-10-01 |  12 |    117.534 |     186.555 |  0.800264  |
| Sulya      | SVR          |      1 | 2022-02-01 to 2023-01-01 |  12 |    288.333 |     439.46  | -0.0389605 |
| Sulya      | SVR          |      2 | 2023-02-01 to 2024-10-01 |  12 |    265.965 |     352.056 |  0.0767765 |
| Sulya      | SVR          |      3 | 2024-11-01 to 2025-10-01 |  12 |    309.487 |     471.593 | -0.276367  |

Fold results show period sensitivity: Sringeri SVR has a much lower MAE in fold 2 than folds 1 and 3; Sringeri Random Forest also has its largest error in fold 1. Sulya Random Forest improves across folds, while Sulya SVR is more similar across folds. These three folds are too few to establish stable generalization.

### Random Forest peak-month check

The table lists the three largest observed rainfall months in each holdout. Positive prediction error means overprediction; negative means underprediction.

| location   | date    |   observed (mm) |   predicted (mm) |   prediction error (mm) |
|:-----------|:--------|----------------:|-----------------:|------------------------:|
| Sringeri   | 2026-08 |         1588.23 |          1115.47 |                 -472.76 |
| Sringeri   | 2026-07 |         1256.07 |          1035.24 |                 -220.83 |
| Sringeri   | 2026-06 |          302.80 |           693.18 |                  390.38 |
| Sulya      | 2026-08 |         1181.80 |           780.88 |                 -400.92 |
| Sulya      | 2026-07 |          949.40 |          1033.85 |                   84.45 |
| Sulya      | 2026-06 |          461.60 |           866.97 |                  405.37 |

The August maximum is underestimated at both locations. June is overestimated at both, and July error changes sign by location, so the evidence supports underprediction of the single largest peak rather than a uniform underestimation of every heavy-rainfall month.

## Limitations

Each location has only a short historical series with multi-month gaps. Validation results are exploratory and cannot establish reliable future generalization. The WRIS source labels WRD-SMS rainfall in mm but marks values provisional; the workbook does not document measurement method, quality flags, or reporting cutoff. No rainfall-only model detects invasive species.

## Plots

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