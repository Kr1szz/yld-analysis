# Rainfall analysis and machine learning pipeline

This project builds a reproducible monthly rainfall data set and exploratory rainfall regression baselines for the supplied Sringeri and Sulya Excel reports. It addresses rainfall only. It does not process satellite imagery, classify invasive species, or make ecological intervention recommendations.

## Inputs and limitations

The only inputs are the two Excel workbooks in `data/raw/`. Each has one worksheet, `RainfallConsolidatedReport`, with a report title, district/taluk/source metadata, and a `Year` column followed by Jan–Dec columns. The sheets name WRD-SMS as the source. There are entries for 2021–2026. Although the Excel headings do not state units, the official [Karnataka WRIS Rainfall Analytics](https://kwris.aciwrm.org/RainfallAnalytics.aspx) page offers `WRD-SMS` as its source and labels rainfall measures in `mm`; the workbook values are therefore treated as millimetres without conversion. The page marks the data provisional and subject to revision. Zero values are retained as recorded observations. Blank cells remain missing; no missing target values are imputed.

The supplied report has missing months, including a long gap for April–December 2023 in both locations, and an incomplete 2026 year. A monthly workbook value is interpreted as that month's total, but its completeness/reporting cutoff is undocumented. These issues constrain model evidence and can make a holdout too small or unrepresentative. Suspicious high positive values are retained and listed as requiring subject-matter review rather than automatically deleted; negative values are rejected.

## Layout

| Path | Contents |
|---|---|
| `src/rainfall_analysis/` | Package: `pipeline.py` (training and reporting), `eda.py`, `temporal_analysis.py`, `analysis_report.py`, `imd_rainfall.py`, `inference.py`, and `model/` (shared cleaning, features, estimators and the month-by-month forecaster used by the fusion stage) |
| `scripts/` | `analyze_rainfall.py` (full run), `train_rainfall.py` (same run, shorter log), `ingest_imd_rainfall.py` (separate IMD path) |
| `data/raw/` | The two source workbooks (never modified) |
| `docs/` | `rainfall_mathematical_implementation.tex`, `imd_data_acquisition_report.md`, `data_dictionary.md` |
| `tests/` | Offline tests |
| `../outputs/rainfall/` | Everything the pipeline writes (see [Files](#files)) |

## Setup and run

Use Python 3.10 or newer. From the repository root:

```bash
python3 -m venv .venv
.venv/bin/pip install -r rainfall/requirements.txt
.venv/bin/python pipeline/run_pipeline.py --stage rainfall    # or: cd rainfall && ../.venv/bin/python scripts/analyze_rainfall.py
```

The run regenerates the EDA, temporal analysis, integration CSV, models and both Markdown reports under `outputs/rainfall/`. Original Excel files are never modified.

## Cleaning and feature definitions

The loader detects the `Year` header and month columns from the worksheet instead of assuming fixed data row numbers. It converts each populated year/month cell to a first-of-month timestamp. Identical duplicate location-month rows are collapsed; conflicting duplicate values stop the run for review. Each location is reindexed to its full monthly calendar. Empty cells are not treated as zeros. The unit source and provisional-data caveat are recorded in the quality report.

The feature export includes month/year, sine and cosine month encodings, rainfall lags at 1, 2, 3, 6, and 12 months, and 3- and 6-month prior rainfall means. Rolling summaries are shifted one month first and require a complete window. Features are computed independently per location over the actual monthly calendar. Missing prior rainfall remains missing and is handled inside the model pipeline using median imputation fit on each training fold; targets are never imputed.

## Models and validation

Each location is modelled separately. Candidates are a seeded Random Forest and RBF Support Vector Regressor. The small documented parameter grids are selected using expanding-window `TimeSeriesSplit`, with imputers and SVR scaling fitted inside each fold. The latest 12 calendar months form the final holdout; only observed targets in those months are scored. The holdout is not used to select parameters. This is a rolling one-month-ahead evaluation: a prediction later within the holdout can use actual rainfall from an earlier holdout month once observed. It is not a fixed-origin 12-month forecast. Seasonal-naive (12-month lag) and persistence (1-month lag) predictions are included wherever the needed prior observation exists. A run with inadequate history leaves metrics empty rather than reporting training scores as test performance.

Metrics include MAE and RMSE in mm; R² is NaN when fewer than two nonconstant test observations make it undefined. Holdout and cross-validation rows are distinguished. Cross-validation folds split ordered observed target rows; because missing months are omitted from model fitting, folds contain 12 observations but can span different calendar durations. The report records each validation range. A very short or gappy series cannot support claims of reliable generalization; even a favorable holdout is exploratory.

## Files

All paths are relative to `outputs/rainfall/` at the repository root.

| Folder | Files |
|---|---|
| `data/` | `cleaned_rainfall.csv` (one chronological row per calendar month and location, with quality and unit markers); `rainfall_features.csv` (modelling features); `rainfall_monthly_features.csv` (join-friendly export; predictions are never written into the observed-rainfall field); `data_quality_report.json` (coverage, gaps, duplicate handling, assumptions) |
| `eda/` | `source_audit.json`, `annual_rainfall_totals.csv`, `observation_coverage_by_year.csv`, `monthly_seasonal_profiles.csv`, matched-period tables |
| `analysis/` | `autocorrelation_by_lag.csv`, `selected_lag_relationships.csv`, `prior_rainfall_accumulations.csv`, `annual_seasonal_totals.csv`, `rainfall_monthly_integration.csv` (read by the Sentinel-2 stage) |
| `models/` | `model_metrics.csv`, `holdout_predictions.csv`, `cross_validation_results.csv`, and `*_holdout.pkl` joblib bundles with feature order, date span, hyperparameters, validation method, data fingerprint and dependency versions |
| `figures/` | Historical series, missingness and coverage, monthly distributions, hold-out comparisons, residuals, temporal diagnostics, feature importance, model comparison |
| `reports/` | `rainfall_analysis_report.md` (audit, EDA, temporal, folds, hold-out, baselines, limitations) and `training_report.md` |
| `imd/` | Written only by `ingest_imd_rainfall.py`: normalised IMD files, metadata, comparison plots, `source_catalogue.csv` |

Use `rainfall_analysis.inference.predict(model_path, feature_rows)` to reload a bundle and obtain predictions in mm. Models are fitted only on the pre-holdout data; the holdout is reserved for the recorded evaluation. A separate all-data deployment fit has not been created.

## Tests and reproducibility

Run `../.venv/bin/python -m pytest -q` from this folder (or `.venv/bin/python -m pytest -q` from the repository root, which also runs the fusion tests). Tests cover workbook parsing, gaps, duplicate behavior, unit-preserving zero behavior, location separation, feature alignment/leakage, metric behavior, and prediction shape. Random Forest uses seed 42. Compatible dependency minimums are specified in `requirements.txt`; exact versions used for training are saved with each model. The training data SHA-256 fingerprint is saved with each model.

## Mathematical implementation and usage guide

See [`docs/rainfall_mathematical_implementation.tex`](docs/rainfall_mathematical_implementation.tex) for the mathematical definitions of the features, imputation and scaling, Random Forest, RBF-SVR, baselines, chronological validation, and evaluation metrics. It also documents the actual run results and shows training and inference commands. From `rainfall/docs/`, compile it with:

```bash
pdflatex -interaction=nonstopmode -halt-on-error rainfall_mathematical_implementation.tex
pdflatex -interaction=nonstopmode -halt-on-error rainfall_mathematical_implementation.tex
```

The second pass fills the table of contents. To use a trained bundle from Python, import `predict` from `rainfall_analysis.inference` (with `rainfall/src` on `sys.path`) and pass a model path plus a DataFrame containing the recorded feature columns. It returns rainfall predictions in mm.

## Consumers of the rainfall outputs

The rainfall stage is the single source of rainfall for the rest of the repository. `forecast_months` (one-month-ahead forecasts fitted only on earlier observations) feeds the fusion stage, including the multi-sensor dry+monsoon window (`--combined-window dry+monsoon`: Jun–Sep forecasts for 2023 and 2024, coverage in `../outputs/rainfall/figures/forecast_coverage_monsoon_sringeri.png`). `outputs/rainfall/analysis/rainfall_monthly_integration.csv` feeds the gauge features of the next-month NDRE regression and its multi-sensor grid, and `outputs/rainfall/data/cleaned_rainfall.csv` feeds the monthly animations. Stages that need these files stop with a clear message if this stage has not been run.

## Separate official IMD rainfall ingestion

The WRD-SMS Sringeri/Sulya workbooks remain the primary modelling dataset. IMD observations are ingested by a separate path and are never implicitly joined into the existing Random Forest/SVR training tables. Consult [`docs/imd_data_acquisition_report.md`](docs/imd_data_acquisition_report.md) for the source audit, actual network failures, local download procedure, units, limitations, and exact commands. The current source inventory and field definitions are written to `outputs/rainfall/imd/source_catalogue.csv`; the field rules are in [`docs/data_dictionary.md`](docs/data_dictionary.md).

After downloading official files manually, put untouched originals in `rainfall/data/external/` (git-ignored). First inventory a NWDP file without assuming its schema:

```bash
python scripts/ingest_imd_rainfall.py inspect-csv data/external/rainfall_districtwise_daily_imd.csv
```

Only after reviewing its real headers, source metadata, date coverage, unit, and missing-value convention, ingest with explicit source columns. See the acquisition report for full example syntax. District/state-level rows remain at their native level and are never assigned to a taluk. If the district-wise file contains station rows, verify station identifiers and coordinates before any site mapping. IMD gridded daily data is in mm according to its official source; extraction requires verified coordinates and explicit binary byte order and uses the nearest 0.25-degree cell center without interpolation. The grid cell is an areal estimate, not a gauge reading. Comparison plots are emitted only for matched complete monthly totals and retain the spatial-support caveat.

The NWDP dataset page and both CSV resource links were inspected, but the available web retrieval tool could not return `text/csv`, and shell access could not resolve the host. No NWDP file was downloaded, and no new source result is claimed. Run `python -m pytest -q` to execute the added date, missing-value, unit, source-separation, and duplicate-key tests along with the original project tests.
