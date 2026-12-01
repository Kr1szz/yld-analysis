"""Build the human-readable report from artifacts produced by the analysis run."""
from __future__ import annotations

from pathlib import Path
import pandas as pd


def write_analysis_report(path: Path, quality: dict, eda: dict[str, pd.DataFrame],
                          temporal: dict[str, pd.DataFrame], metrics: pd.DataFrame,
                          cv: pd.DataFrame, predictions: pd.DataFrame,
                          plots_dir: Path) -> None:
    lines = [
        "# Rainfall Exploratory and Temporal Analysis Report", "",
        "## Scope and unit audit", "",
        "This report analyzes only the supplied Sringeri and Sulya monthly rainfall Excel reports. It does not process satellite data and does not claim rainfall-only species detection.", "",
        "The workbook headings contain `Year` and Jan–Dec and do not name a unit. Both workbook metadata blocks name WRD-SMS. The official [Karnataka WRIS Rainfall Analytics](https://kwris.aciwrm.org/RainfallAnalytics.aspx) page offers WRD-SMS and labels rainfall measures in mm, so values are treated as mm without conversion. The page marks data provisional and subject to revision.", "",
        "## Source audit and data quality", "",
        "| Location | District | Sheet | Data source | Unit in workbook heading? |", "|---|---|---|---|---|"
    ]
    for location, source in quality["workbooks"].items():
        lines.append(f"| {location} | {source['district']} | {source['worksheet']} | {source['data_source']} | {source['has_explicit_unit_in_headings']} |")
    lines += ["", "| Location | Calendar coverage | Observed coverage | Valid months | Missing months | Duplicates removed | Min (mm) | Max (mm) |",
              "|---|---|---|---:|---:|---:|---:|---:|"]
    for loc, details in quality["data_quality"]["locations"].items():
        lines.append(f"| {loc} | {details['coverage_start']} to {details['coverage_end']} | "
                     f"{details['first_observed_month']} to {details['last_observed_month']} | "
                     f"{details['valid_observations']} | {len(details['missing_months'])} | "
                     f"{details['duplicate_records_in_source']} | {details['minimum']:.2f} | {details['maximum']:.2f} |")
    lines += ["", "Both locations have 61 observed values out of 72 calendar months. Missing months are April–December 2023 and November–December 2026. No duplicate month records or negative rainfall values were found. Zeros are retained as recorded; blanks are not converted to zero or imputed. High observations are retained and listed for review in `eda/source_audit.json`.", "",
              "## Annual rainfall totals", "",
              "Incomplete years show their observed partial sum in `observed_sum_mm`; `annual_total_mm` is populated only for complete 12-month years.", "",
              eda["annual"].to_markdown(index=False, floatfmt=".2f"), "",
              "The 2023 and 2026 sums are partial, not annual totals. In particular, 2026 has observed months only through October.", "",
              "## Monthly seasonal profile and distributions", "",
              "Monthly means, medians, standard deviations, and sample counts are computed from real observed values by calendar month. The per-location line profiles and boxplots are saved under `figures/`.", "",
              eda["monthly_profile"].to_markdown(index=False, floatfmt=".2f"), "",
              "## Matched-period comparison", "",
              eda["matched_summary"].to_markdown(index=False, floatfmt=".3f"), "",
              "Matched comparisons use dates with observations at both locations. The Pearson correlation is descriptive and does not imply causality.", "",
              "## Temporal dependence and accumulations", "",
              "Autocorrelation uses values exactly `k` calendar months apart. Missing months are preserved in the calendar alignment rather than dropped and compressed. Correlations are reported only where at least 15 valid pairs and nonzero variance are available; no significance test is claimed. See `analysis/autocorrelation_by_lag.csv`.", "",
              temporal["autocorrelation"].to_markdown(index=False, floatfmt=".3f"), "",
              "Three- and six-month accumulations sum only prior observed months and remain missing until the full window is present. The export includes prior-window observation counts and a current-rainfall missingness flag. Seasonal totals are reported only for fully observed seasons; incomplete seasons are blank.", "",
              temporal["seasonals"].to_markdown(index=False, floatfmt=".1f"), "",
              "The series cover about five years, with a nine-month contiguous gap. Annual/interannual comparisons and autocorrelations are descriptive and highly sample-limited; do not interpret them as stable climate trends or inferential evidence.", "",
              "## Existing model evaluation audit", "",
              "The existing Random Forest and RBF-SVR remain the only learned regressors. Model selection uses expanding-window `TimeSeriesSplit` on pre-holdout observations; the final holdout is not used for tuning. Imputation (and SVR scaling) is fit within each training fold. The latest 12 calendar months, November 2025–October 2026, are the final holdout (49 earlier observations for training; 12 observed holdout targets). This is rolling one-month-ahead evaluation: actual rainfall from an earlier holdout month may be used as a lag for a later month, so it is not a fixed-origin 12-month forecast.", "",
              "Feature audit: lags are computed by calendar shift within location. Rolling means and sums first shift rainfall by one month and require a complete prior window. A changed target cannot affect that month’s own predictors; it becomes available only to later months. Automated tests cover these alignment and leakage checks.", "",
              "Holdout and cross-validation metrics (all in mm; CV values are means over the selected configuration’s three folds):", "",
              metrics.to_markdown(index=False, floatfmt=".3f"), "",
              "### Selected-configuration fold details", "",
              "Each validation fold contains 12 observed target rows. Missing months make the calendar span unequal; fold 2 runs February 2023–October 2024 because it crosses the 2023 gap.", ""]
    fold_rows = []
    for (loc, model), group in cv.groupby(["location", "model"]):
        cv_metric = metrics[(metrics.location == loc) & (metrics.model == model) &
                            (metrics.evaluation == "cross_validation_mean_best_config")]
        if cv_metric.empty:
            continue
        selected = cv_metric.iloc[0].parameters
        chosen = group[group.parameters == selected]
        for _, row in chosen.iterrows():
            fold_rows.append({"location": loc, "model": model, "fold": int(row.fold),
                              "train_end": row.train_end,
                              "validation": f"{row.validation_start} to {row.validation_end}",
                              "n": int(row.n_validation), "MAE_mm": row.mae,
                              "RMSE_mm": row.rmse, "R2": row.r2})
    lines.append(pd.DataFrame(fold_rows).to_markdown(index=False, floatfmt=".3f"))
    lines += ["", "Fold MAEs vary: Sringeri SVR’s middle fold is much easier than its first and third folds; the mean is helped by that period. Sringeri Random Forest has a substantially harder first fold. Sulya Random Forest errors decrease over the three folds, while Sulya SVR errors are more similar. Three folds are not enough to establish stable generalization.", "",
              "Seasonal-naive (12-month lag) and persistence (1-month lag) baselines are retained in all comparisons wherever their lag is available. Their holdout rows are present in `models/model_metrics.csv`, `models/holdout_predictions.csv`, and actual-versus-predicted/residual plots.", "",
              "The Random Forest underpredicts the August 2026 maximum at both locations, while June is overpredicted at both and July errors differ by site. This indicates peak-specific error, not uniform underestimation of all heavy-rainfall months. See the actual-versus-predicted plots and holdout predictions.", "",
              "## Future-integration export", "",
              "`analysis/rainfall_monthly_integration.csv` contains location, year, month, date, observed rainfall in mm, explicit observed/missing indicators, calendar-aligned lags, prior rolling means, prior 3/6-month accumulation totals, and counts of observed values in each prior window. Predictions are kept in the separate holdout-predictions file.", "",
              "## Reproducibility and limitations", "",
              "Run `python scripts/analyze_rainfall.py` from the `rainfall/` folder (or `python run_pipeline.py --stage rainfall` from the repository root) to regenerate the analysis and model artifacts; run `python -m pytest -q` for the tests. Random Forest uses seed 42. Installed versions are saved in each model metadata bundle.", "",
              "The datasets are short, the source flags provisional data, the measurement completeness convention is undocumented, and the long gap limits temporal analysis. No rainfall-only model detects invasive species. The outputs are environmental rainfall features for a separate future research workflow.", "",
              "## Figures", ""]
    lines.extend(f"- [{plot.name}](../figures/{plot.name})" for plot in sorted(plots_dir.glob("*.png")))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n")
