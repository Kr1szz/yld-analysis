# Combined rainfall and YLD experiment

The rainfall Random Forest produces one-month-ahead predictions from earlier observations. The YLD classifiers receive satellite features plus the monthly co-variation of NDRE, NDMI and NDVI with those rainfall forecasts. Six additional features connect the two model stages.

Predictor cutoff: 2024-04-30. Outcome year: 2025. Labels: proxy: weather-adjusted 2023-to-2025 NDRE decline. Included points: 72. Outside Sringeri excluded: 23.

## Paired comparison

Both variants use the same labelled locations, spatial folds and classifier grids. The baseline also receives monthly satellite means and coverage counts. Only the fused variant receives the forecast interactions. This compares the added forecast features, not a new cohort against old saved scores.

| variant            | model        |   OA_mean |   Kappa_mean |   F1_macro_mean |   Recall_atrisk_mean |   ROC_AUC_mean |
|:-------------------|:-------------|----------:|-------------:|----------------:|---------------------:|---------------:|
| satellite_baseline | AdaBoost     |    0.5889 |       0.1123 |          0.5523 |               0.4783 |         0.5939 |
| satellite_baseline | RandomForest |    0.6056 |       0.1627 |          0.5766 |               0.5391 |         0.6171 |
| satellite_baseline | SVM          |    0.6750 |       0.0795 |          0.5028 |               0.1391 |         0.6034 |
| rainfall_fused     | AdaBoost     |    0.5611 |       0.0637 |          0.5236 |               0.4609 |         0.5600 |
| rainfall_fused     | RandomForest |    0.6111 |       0.1715 |          0.5813 |               0.5391 |         0.6110 |
| rainfall_fused     | SVM          |    0.6417 |       0.0143 |          0.4789 |               0.1304 |         0.5975 |

![Baseline vs fused metrics](figures/metric_comparison.png)

For context, predicting Healthy everywhere would achieve 68.1% accuracy and 0% At-risk recall. Accuracy alone is therefore a poor way to judge this imbalanced task. This run uses 5 spatial repeat(s) with five held-out geographic groups per repeat.

Changes below are fused minus baseline. A positive change is better for these metrics. These are descriptive results, not a statistical significance claim.

| model        |   delta_macro_F1 |   delta_kappa |   delta_recall_atrisk |
|:-------------|-----------------:|--------------:|----------------------:|
| AdaBoost     |          -0.0287 |       -0.0486 |               -0.0174 |
| RandomForest |           0.0047 |        0.0088 |                0.0000 |
| SVM          |          -0.0239 |       -0.0652 |               -0.0087 |

![Out-of-fold ROC curves](figures/roc_baseline_vs_fused.png)

## Forecast audit

![Rainfall forecasts used as features](figures/rainfall_forecasts.png)

No rainfall model uses observations from its target month or later. No forecast overwrites an observed value. The audit shows stale observations and missing lag inputs caused by gaps.

| date                |   predicted_rainfall_mm | model_training_end   |   n_train |   months_since_observation |   missing_input_features |
|:--------------------|------------------------:|:---------------------|----------:|---------------------------:|-------------------------:|
| 2023-01-01 00:00:00 |                   47.48 | 2022-12-01           |        24 |                          1 |                        0 |
| 2023-02-01 00:00:00 |                   93.93 | 2023-01-01           |        25 |                          1 |                        0 |
| 2023-03-01 00:00:00 |                   51.76 | 2023-02-01           |        26 |                          1 |                        0 |
| 2023-04-01 00:00:00 |                  160.42 | 2023-03-01           |        27 |                          1 |                        0 |
| 2024-01-01 00:00:00 |                   69.44 | 2023-03-01           |        27 |                         10 |                        6 |
| 2024-02-01 00:00:00 |                   30.75 | 2024-01-01           |        28 |                          1 |                        5 |
| 2024-03-01 00:00:00 |                   22.22 | 2024-02-01           |        29 |                          1 |                        4 |
| 2024-04-01 00:00:00 |                  168.99 | 2024-03-01           |        30 |                          1 |                        3 |

## Forecast features selected in final fits

| variant        | model        | feature            | uses_rainfall_forecast   |
|:---------------|:-------------|:-------------------|:-------------------------|
| rainfall_fused | RandomForest | rain_cov_NDRE_2023 | True                     |
| rainfall_fused | RandomForest | rain_cov_NDVI_2023 | True                     |
| rainfall_fused | RandomForest | rain_cov_NDVI_2024 | True                     |
| rainfall_fused | SVM          | rain_cov_NDRE_2023 | True                     |
| rainfall_fused | SVM          | rain_cov_NDVI_2023 | True                     |
| rainfall_fused | SVM          | rain_cov_NDVI_2024 | True                     |
| rainfall_fused | AdaBoost     | rain_cov_NDRE_2023 | True                     |
| rainfall_fused | AdaBoost     | rain_cov_NDVI_2023 | True                     |
| rainfall_fused | AdaBoost     | rain_cov_NDVI_2024 | True                     |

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

Use `tables/oof_predictions.csv` for held-out results. `tables/final_fit_predictions.csv` comes from models fitted on all labelled locations and must not be scored as an independent test. The bundle preserves both stages for prediction at new locations within Sringeri using the same historical time window. Later windows require retraining.
