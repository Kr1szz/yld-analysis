# Rainfall and Yellow Leaf Disease analysis

Python research pipelines for rainfall forecasting, arecanut plantation mapping, and Yellow Leaf Disease (YLD) risk in Karnataka. The combined pipeline connects rainfall predictions to the satellite YLD classifiers. Its current training data supports **Sringeri**. The separate rainfall and plantation pipelines also cover Sulya.

## Run the combined model

Use Python 3.10 or newer from this repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-combined.txt
python run_combined.py train --jobs 2 --repeats 1
```

The command uses the supplied rainfall workbooks, cached satellite point CSV and Sringeri boundary. It does not download imagery or require Google Earth Engine access. All outputs go to `outputs/combined/sringeri/`. Existing output directories must be empty so a later run cannot silently replace an evaluated experiment. Use `--output outputs/combined/experiment-2` for a new run.

The default compares Random Forest, calibrated SVM and AdaBoost. `--models RandomForest` runs a smaller comparison. `--repeats 3` repeats the spatial validation with three geographic cluster seeds. `--jobs 1` disables process parallelism. Training time depends on these options.

## How the models are connected

1. **Rainfall stage:** reuse the original rainfall loader, calendar features, imputation and Random Forest estimator. Fit a separate model before each January–April month in 2023 and 2024, using only observations dated before that target month. The configuration is fixed for this experiment. The later, 2026 holdout-trained models are not reused.
2. **Monthly join:** pair each forecast with satellite observations from the same month, only at points inside the Sringeri boundary. Rainfall remains taluk-level context. Missing rainfall observations remain missing and forecasts never replace them.
3. **Combined features:** for each point and year, calculate how NDRE, NDMI and NDVI vary with the predicted rainfall across January–April. These six extra features allow different vegetation histories to respond differently to a shared rainfall series.
4. **YLD stage:** train the existing classifier families with satellite features and the six forecast interaction features. The final target remains Healthy versus At-risk, where At-risk combines Stressed and Suspected YLD.
5. **Paired evaluation:** train a satellite baseline on the same locations and geographic folds. Both variants get the same monthly satellite means and observation counts. Only the combined variant gets the rainfall interactions.

Each interaction is the population covariance of the monthly vegetation index and predicted rainfall divided by 100 mm:

```text
rain_cov = mean((vegetation - mean(vegetation))
                * (predicted_rainfall_mm - mean(predicted_rainfall_mm)) / 100)
```

A summary needs at least three valid observations in a four-month season. Otherwise it remains missing for imputation inside each training fold. This feature describes co-variation; it is not an estimated causal effect of rainfall on disease. A forecast copied unchanged onto every point would provide no spatial discrimination, which is why the integration uses monthly vegetation histories.

## Outputs and interpretation

| File | Purpose |
| --- | --- |
| `report.md` | Baseline versus combined results, forecast audit and limitations |
| `classification_comparison.csv` | Held-out spatial metrics for each model and variant |
| `classification_folds.csv` | Fold sizes, scores and selected parameters |
| `oof_predictions.csv` | Predictions made while each location was held out |
| `rainfall_forecasts.csv` | Predictions, training cutoffs, history counts, stale-observation ages and hashes |
| `monthly_fusion_audit.csv` | Monthly satellite/forecast joins used to build features |
| `baseline_features.csv`, `combined_features.csv` | Exact classifier inputs |
| `selected_features.csv` | Whether each final classifier retained rainfall features |
| `combined_model.joblib` | Both stages, feature order, boundary and metadata |
| `metadata.json` | Data fingerprints, versions, seeds, dates and label provenance |
| `final_fit_predictions.csv` | Predictions from models fitted on all labelled training locations; not independent evaluation |

Use the held-out metrics to assess whether fusion helps. The pipeline reports losses as well as gains and does not assume the combined model is superior. Model selection and feature selection occur inside nested spatial validation. The final fitted models may discard rainfall features if they are redundant.

## Prediction with the saved combined model

```bash
python run_combined.py predict \
  --bundle outputs/combined/sringeri/combined_model.joblib \
  --points "sentinel-2 mappings/data/raw/sringeri_points.csv" \
  --output outputs/combined/sringeri/predictions-reloaded.csv
```

This executes the saved rainfall models, rebuilds the combined features, and returns each classifier's At-risk probability and category. The example uses training locations to check the saved pipeline. For spatial inference, supply new locations inside Sringeri with the same monthly input schema and the **same 2023–2024 history window**. Prediction input does not require 2025 outcome observations or labels. The bundle stores the boundary and excludes outside points.

Prediction rows include a `prediction_status`. Locations with fewer than three usable observations in either season, or baseline NDVI below the existing canopy threshold, receive `Not scored` and no probability.

This model's feature cutoff is **30 April 2024**, and its labels refer to **2025**. It is a historical early-warning experiment, not a current-date disease diagnosis service. Later prediction windows require later labelled data and retraining. Probabilities refer to the training categories, not confirmed infection probabilities.

Optional `--rainfall observed.csv` takes original observations with `location,date,rainfall` columns and rainfall in mm. Without it, the supplied workbooks are loaded. Values must be monthly totals with first-of-month dates. The standalone forecast helper rejects duplicate monthly keys. Workbook preparation retains the original duplicate-resolution rules.

For independently collected 2025 YLD labels:

```bash
python run_combined.py train \
  --yld-labels-file field-labels-2025.csv \
  --output outputs/combined/field-label-experiment
```

The file must contain `lon,lat,label`, with Healthy/0, Stressed, or YLD/1 labels, matched within 30 m of satellite sample points. A precomputed notebook feature table cannot substitute for the monthly histories needed by fusion. The pipeline records supplied label provenance; it cannot verify how those labels were collected.

## Evidence limits

- The default labels are proxies derived from weather-adjusted NDRE decline between 2023 and 2025. Spatial scores measure agreement with those proxies, not field-confirmed disease accuracy. Proxy construction uses the full study population, so this is not an independent prospective disease evaluation.
- Only Sringeri has paired satellite samples. Sulya rainfall cannot validate a Sulya disease classifier without corresponding satellite histories and labels.
- The rainfall data has a long 2023 gap. The January 2024 forecast uses a latest observation ten months earlier; missing lag features are imputed and explicitly reported.
- Historical forecasts obey observation-month cutoffs. Actual publication times and historical data revisions are unavailable, so this is a retrospective simulation rather than a fully vintage-aware backtest.
- The experiment contains one outcome year and relatively few labelled locations. It cannot establish performance in future years or other regions.
- The combined model operates on monthly point histories. The existing raster maps continue to use their original satellite models. Applying the combined model to whole rasters requires matching monthly raster histories; seasonal composite rasters alone cannot reproduce these features.

## Existing pipelines

- [Rainfall analysis](rainfall%20analysis/README.md): independent rainfall training, EDA, temporal analysis and optional IMD ingestion. Run `python train_rainfall.py` from that directory after installing its requirements.
- [Sentinel-2 mapping](sentinel-2%20mappings/README.md): imagery processing, plantation mapping, satellite-only models and maps. Run its `scripts/run_all.py` after installing its requirements.

The original outputs and saved models are separate from the combined experiment. `rainfall analysis/rainfall_model/core.py` now provides the shared rainfall implementation; the original `pipeline.py` continues to expose its public helper functions.

## Tests

```bash
python -m pytest tests/test_combined.py -q
```

With the requirements for both original pipelines also installed, `python -m pytest -q` runs all suites from the repository root. Tests cover future-data exclusion, monthly alignment, duplicate joins, location separation, missing history, feature dependence on rainfall predictions, saved-model inference and boundary filtering.
