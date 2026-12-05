# Combined rainfall and YLD experiment

The rainfall Random Forest produces one-month-ahead predictions from earlier observations. The YLD classifiers receive satellite features plus the monthly co-variation of NDRE, NDMI and NDVI with those rainfall forecasts. Six additional features connect the two model stages.

Predictor cutoff: 2024-09-30. Outcome year: 2025. Labels: proxy: weather-adjusted 2023-to-2025 NDRE decline. Included points: 72. Outside Sringeri excluded: 23.

## Paired comparison

Both variants use the same labelled locations, spatial folds and classifier grids. The baseline also receives monthly satellite means and coverage counts. Only the fused variant receives the forecast interactions. This compares the added forecast features, not a new cohort against old saved scores.

| variant            | model        |   OA_mean |   Kappa_mean |   F1_macro_mean |   Recall_atrisk_mean |   ROC_AUC_mean |
|:-------------------|:-------------|----------:|-------------:|----------------:|---------------------:|---------------:|
| satellite_baseline | AdaBoost     |    0.5639 |       0.0641 |          0.5281 |               0.4522 |         0.5429 |
| satellite_baseline | RandomForest |    0.5833 |       0.0992 |          0.5461 |               0.4696 |         0.6048 |
| satellite_baseline | SVM          |    0.6806 |       0.0881 |          0.5030 |               0.1304 |         0.5471 |
| rainfall_fused     | AdaBoost     |    0.5583 |       0.0637 |          0.5254 |               0.4696 |         0.5348 |
| rainfall_fused     | RandomForest |    0.5722 |       0.0857 |          0.5382 |               0.4696 |         0.5807 |
| rainfall_fused     | SVM          |    0.6583 |       0.0594 |          0.4991 |               0.1565 |         0.5618 |

![Baseline vs fused metrics](figures/metric_comparison.png)

For context, predicting Healthy everywhere would achieve 68.1% accuracy and 0% At-risk recall. Accuracy alone is therefore a poor way to judge this imbalanced task. This run uses 5 spatial repeat(s) with five held-out geographic groups per repeat.

Changes below are fused minus baseline. A positive change is better for these metrics. These are descriptive results, not a statistical significance claim.

| model        |   delta_macro_F1 |   delta_kappa |   delta_recall_atrisk |
|:-------------|-----------------:|--------------:|----------------------:|
| AdaBoost     |          -0.0027 |       -0.0004 |                0.0174 |
| RandomForest |          -0.0079 |       -0.0135 |                0.0000 |
| SVM          |          -0.0039 |       -0.0287 |                0.0261 |

![Out-of-fold ROC curves](figures/roc_baseline_vs_fused.png)

## Forecast audit

![Rainfall forecasts used as features](figures/rainfall_forecasts.png)

No rainfall model uses observations from its target month or later. No forecast overwrites an observed value. The audit shows stale observations and missing lag inputs caused by gaps.

| date                |   predicted_rainfall_mm | model_training_end   |   n_train |   months_since_observation |   missing_input_features |
|:--------------------|------------------------:|:---------------------|----------:|---------------------------:|-------------------------:|
| 2023-01-01 00:00:00 |                   58.80 | 2022-12-01           |        24 |                          1 |                        0 |
| 2023-02-01 00:00:00 |                   57.16 | 2023-01-01           |        25 |                          1 |                        0 |
| 2023-03-01 00:00:00 |                  125.15 | 2023-02-01           |        26 |                          1 |                        0 |
| 2023-04-01 00:00:00 |                  290.52 | 2023-03-01           |        27 |                          1 |                        0 |
| 2023-06-01 00:00:00 |                  313.08 | 2023-05-01           |        29 |                          1 |                        0 |
| 2023-07-01 00:00:00 |                  516.75 | 2023-06-01           |        30 |                          1 |                        0 |
| 2023-08-01 00:00:00 |                  719.83 | 2023-07-01           |        31 |                          1 |                        0 |
| 2023-09-01 00:00:00 |                  285.62 | 2023-08-01           |        32 |                          1 |                        0 |
| 2024-01-01 00:00:00 |                   28.02 | 2023-12-01           |        36 |                          1 |                        0 |
| 2024-02-01 00:00:00 |                   96.72 | 2024-01-01           |        37 |                          1 |                        0 |
| 2024-03-01 00:00:00 |                   46.62 | 2024-02-01           |        38 |                          1 |                        0 |
| 2024-04-01 00:00:00 |                   85.44 | 2024-03-01           |        39 |                          1 |                        0 |
| 2024-06-01 00:00:00 |                  559.53 | 2024-05-01           |        41 |                          1 |                        0 |
| 2024-07-01 00:00:00 |                  774.92 | 2024-06-01           |        42 |                          1 |                        0 |
| 2024-08-01 00:00:00 |                  549.39 | 2024-07-01           |        43 |                          1 |                        0 |
| 2024-09-01 00:00:00 |                  448.82 | 2024-08-01           |        44 |                          1 |                        0 |

## Forecast features selected in final fits

| variant        | model        | feature              | uses_rainfall_forecast   |
|:---------------|:-------------|:---------------------|:-------------------------|
| rainfall_fused | RandomForest | rain_cov_NDRE_2024   | True                     |
| rainfall_fused | RandomForest | rain_cov_NDVI_2024   | True                     |
| rainfall_fused | RandomForest | rain_cov_S1VHVV_2024 | True                     |
| rainfall_fused | SVM          | rain_cov_NDRE_2024   | True                     |
| rainfall_fused | SVM          | rain_cov_NDVI_2024   | True                     |
| rainfall_fused | SVM          | rain_cov_S1VHVV_2024 | True                     |
| rainfall_fused | AdaBoost     | rain_cov_NDRE_2024   | True                     |
| rainfall_fused | AdaBoost     | rain_cov_NDVI_2024   | True                     |
| rainfall_fused | AdaBoost     | rain_cov_S1VHVV_2024 | True                     |

![Fusion features by class](figures/rain_cov_by_class.png)

Selected features describe the final fits, not the features selected in every validation fold. A classifier may discard forecast features when they add no useful signal.

## Interpretation and limits

- Proxy agreement is not disease diagnosis accuracy.
- Proxy construction uses the full study population; these are not independently collected outcomes.
- Only Sringeri has paired satellite training data.
- Monthly observations are assumed available at month end; publication vintages are unavailable.
- Rainfall is taluk-level context, not a measurement at each plant.
- The 2023 rainfall gap leaves some forecast lag inputs missing.
- Features cover Jan-Apr 2023/2024; outcomes refer to 2025.
- One outcome year and a small spatial sample cannot establish temporal generalization.
- Historical rainfall measurements may have been revised after their nominal month.
- The cached 2018 boundary defines the included study area.

## Files

- `tables/`: forecasts, fusion audit, baseline and combined feature tables, labels, metrics, folds, out-of-fold and final-fit predictions, selected features
- `models/`: `combined_model.joblib` (both stages) and `metadata.json`
- `figures/metric_comparison.png`
- `figures/roc_baseline_vs_fused.png`
- `figures/rainfall_forecasts.png`
- `figures/rain_cov_by_class.png`
- `figures/forecast_coverage.png`

Use `tables/oof_predictions.csv` for held-out results. `tables/final_fit_predictions.csv` comes from models fitted on all labelled locations and must not be scored as an independent test. The bundle preserves both stages for prediction at new locations within Sringeri using the same historical time window. Later windows require retraining.
