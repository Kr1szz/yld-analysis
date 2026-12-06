"""Offline training, paired evaluation and inference for rainfall/YLD fusion."""
from __future__ import annotations

import argparse
import hashlib
import json
import platform
from pathlib import Path

import geopandas as gpd
import joblib
import numpy as np
import pandas as pd
import sklearn

from rainfall_analysis.model.core import load_all, prepare
from rainfall_analysis.model.forecast import DEFAULT_PARAMS, forecast_months
from . import config as C
from .features import clean
from .fusion import (AS_OF, WINDOWS, build_features, era5_history, forecast_coverage, forecast_dates,
                     predict_combined, restrict_to_boundary, validate_points)
from .combined_plots import draw_all
from .labels import derive_labels
from .models import run_classification

PROJECT = C.ROOT.parent
DEFAULT_OUTPUT = PROJECT / "outputs" / "combined" / "sringeri"
DEFAULT_BOUNDARY = C.BOUNDARY_DIR / "admin_boundaries_sringeri.gpkg"


def load_rainfall(path: Path | None = None) -> pd.DataFrame:
    if path is None:
        raw, _ = load_all()
    else:
        raw = pd.read_csv(path, parse_dates=["date"])
    return prepare(raw)[0]


def _fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


SRINGERI_IMAGERY = C.DATA / "imagery" / "sringeri"


def sensor_tables(window: str, sensors) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """Point-month Sentinel-1 / LST tables needed by a fusion variant (clear error if a step was not run)."""
    s1m = lstm = None
    if WINDOWS[window].monsoon:
        p = SRINGERI_IMAGERY / "s1_points_monthly.csv"
        if not p.exists():
            raise FileNotFoundError(f"{p.name} is missing: run the s1 step (--sentinel-step s1) first")
        s1m = pd.read_csv(p, parse_dates=["date"])
    if "lst" in sensors:
        p = SRINGERI_IMAGERY / "s3_lst_points_monthly.csv"
        if not p.exists():
            raise FileNotFoundError(f"{p.name} is missing: run the s3 step (--sentinel-step s3) first")
        lstm = pd.read_csv(p, parse_dates=["date"])
    return s1m, lstm


def prepare_inputs(points_path: Path = C.POINTS_CSV, rainfall_path: Path | None = None,
                   boundary_path: Path = DEFAULT_BOUNDARY, labels_path: Path | None = None, *,
                   window: str = "dry", rain_source: str = "forecast", sensors=("s2",)) -> dict:
    """Load and align everything the fusion experiment needs (shared by ``train`` and the experiments).

    Returns the raw and in-boundary points, rainfall history, forecasts and their models, the paired
    baseline/fused feature tables restricted to labelled canopy points, the labels and their provenance.
    The defaults (dry window, gauge forecasts, Sentinel-2) reproduce the published experiment exactly.
    """
    if window not in WINDOWS or rain_source not in C.FUSION_RAIN_SOURCES:
        raise ValueError(f"window must be one of {list(WINDOWS)} and rain_source one of {C.FUSION_RAIN_SOURCES}")
    raw = validate_points(pd.read_csv(points_path, parse_dates=["date"]))
    boundary = gpd.read_file(boundary_path, layer="taluk")
    rainfall = era5_history("Sringeri", boundary) if rain_source == "era5" else load_rainfall(rainfall_path)
    points, excluded = restrict_to_boundary(raw, boundary)
    forecasts, rain_models = forecast_months(rainfall, "Sringeri", forecast_dates(window))
    s1m, lstm = sensor_tables(window, sensors)
    base, fused, monthly = build_features(points, forecasts, window=window, s1_monthly=s1m, lst_monthly=lstm)

    if labels_path is None:
        # Label construction may inspect the outcome year, predictor construction
        # above may not. Keep the existing project-wide proxy definition.
        outcome = raw[raw.date < pd.Timestamp(C.FINAL_YEAR + 1, 1, 1)]
        if not {C.LABEL_BASE_YEAR, C.FINAL_YEAR} <= set(outcome.year):
            raise ValueError(f"Proxy training requires both {C.LABEL_BASE_YEAR} baseline and {C.FINAL_YEAR} "
                             "outcome observations")
        labels, info = derive_labels(clean(outcome))
        label_source = f"proxy: weather-adjusted {C.LABEL_BASE_YEAR}-to-{C.FINAL_YEAR} NDRE decline"
    else:
        from .yld_labels import load_yld_file, match_to_points
        kind, source = load_yld_file(labels_path)
        if kind != "points":
            raise ValueError("Combined training needs 2025 lon/lat/label points, not a precomputed feature table")
        labels = match_to_points(source, raw)
        info = {}
        label_source = f"user-supplied 2025 point labels: {labels_path.name}"
    labels = labels[labels.point_id.isin(fused.index) & labels["class"].ne("Non-canopy")].copy()
    eligible = labels.point_id.sort_values().tolist()
    base, fused = base.reindex(eligible), fused.reindex(eligible)
    if len(labels) < 30 or labels["class"].eq("Healthy").sum() < 10 or labels["class"].ne("Healthy").sum() < 10:
        raise ValueError("Too few labelled points/classes for the nested spatial comparison (need >=30 and >=10 per class)")
    return {"raw": raw, "points": points, "excluded": excluded, "rainfall": rainfall, "boundary": boundary,
            "forecasts": forecasts, "rain_models": rain_models, "base": base, "fused": fused, "monthly": monthly,
            "labels": labels, "info": info, "label_source": label_source, "eligible": eligible,
            "window": window, "rain_source": rain_source, "sensors": tuple(sensors), "s1_monthly": s1m,
            "lst_monthly": lstm, "coverage": forecast_coverage(forecasts, rainfall, "Sringeri")}


def train(*, points_path: Path = C.POINTS_CSV, rainfall_path: Path | None = None,
          boundary_path: Path = DEFAULT_BOUNDARY, labels_path: Path | None = None,
          output: Path = DEFAULT_OUTPUT, repeats: int = 1, jobs: int = 2,
          model_names=("RandomForest", "SVM", "AdaBoost"), window: str = "dry", rain_source: str = "forecast",
          sensors=("s2",)) -> dict:
    if repeats < 1 or jobs == 0:
        raise ValueError("repeats must be positive and jobs must be nonzero")
    # A failed or later experiment must not silently replace evaluated artifacts.
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output directory is not empty: {output}. Choose a new --output directory.")
    is_variant = (window, rain_source, tuple(sensors)) != ("dry", "forecast", ("s2",))
    if is_variant and output.resolve() == DEFAULT_OUTPUT.resolve():
        raise ValueError("Variants must not write into the published flat folder; use combined_variant_dir()")
    d = prepare_inputs(points_path, rainfall_path, boundary_path, labels_path, window=window,
                       rain_source=rain_source, sensors=sensors)
    points, excluded, rainfall, boundary = d["points"], d["excluded"], d["rainfall"], d["boundary"]
    forecasts, rain_models, monthly = d["forecasts"], d["rain_models"], d["monthly"]
    base, fused, labels, eligible = d["base"], d["fused"], d["labels"], d["eligible"]
    info, label_source = d["info"], d["label_source"]
    # Same layout as the Sentinel-2 outputs: tables/, models/, figures/ and a report.md at the top.
    tables, models_dir = output / "tables", output / "models"
    for folder in (tables, models_dir):
        folder.mkdir(parents=True, exist_ok=True)
    forecasts.to_csv(tables / "rainfall_forecasts.csv", index=False)
    monthly.to_csv(tables / "monthly_fusion_audit.csv", index=False)
    base.to_csv(tables / "baseline_features.csv", index_label="point_id")
    fused.to_csv(tables / "combined_features.csv", index_label="point_id")
    labels.to_csv(tables / "labels.csv", index=False)
    if is_variant:
        d["coverage"].to_csv(tables / "forecast_coverage.csv", index=False)

    results = {}
    for name, X in (("satellite_baseline", base), ("rainfall_fused", fused)):
        print(f"Training {name}: {len(X)} points, {len(X.columns)} features, {repeats} spatial repeat(s)", flush=True)
        results[name] = run_classification(X, labels, repeats, model_names=model_names, n_jobs=jobs)
    metrics = pd.concat([r["summary"].assign(variant=name) for name, r in results.items()], ignore_index=True)
    folds = pd.concat([r["folds"].assign(variant=name) for name, r in results.items()], ignore_index=True)
    oof = pd.concat([r["oof"].assign(variant=name) for name, r in results.items()], ignore_index=True)
    metrics.to_csv(tables / "classification_comparison.csv", index=False)
    folds.to_csv(tables / "classification_folds.csv", index=False)
    oof.to_csv(tables / "oof_predictions.csv", index=False)

    # Store feature selection so it is visible whether models actually retained
    # the forecast interactions. Training importances are not validation metrics.
    selections = []
    for variant, result in results.items():
        for name, model in result["final"].items():
            names = np.array(result["features"])[model.named_steps["corr"].get_support()]
            names = names[model.named_steps["select"].get_support()]
            selections.extend({"variant": variant, "model": name, "feature": f,
                               "uses_rainfall_forecast": f.startswith("rain_cov_")} for f in names)
    pd.DataFrame(selections).to_csv(tables / "selected_features.csv", index=False)
    meta = {"kind": "rainfall_yld_fusion", "schema_version": 2 if is_variant else 1, "location": "Sringeri",
            "feature_as_of": WINDOWS[window].as_of.strftime("%Y-%m-%d"), "label_year": C.FINAL_YEAR,
            "label_source": label_source, "label_info": info,
            "n_points": len(labels), "outside_taluk_excluded": excluded,
            "class_counts": labels["class"].value_counts().to_dict(),
            "rainfall_params": DEFAULT_PARAMS, "repeats": repeats, "seed": C.SEED,
            "source_points_sha256": _fingerprint(points_path),
            "source_boundary_sha256": _fingerprint(boundary_path),
            "source_labels_sha256": _fingerprint(labels_path) if labels_path else None,
            "feature_sha256": hashlib.sha256(pd.util.hash_pandas_object(fused, index=True).values.tobytes()).hexdigest(),
            "versions": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                         "numpy": np.__version__, "pandas": pd.__version__},
            "validation": "paired nested spatial GroupKFold, same points and geographic folds",
            "limitations": ["Proxy agreement is not disease diagnosis accuracy.",
                            "Proxy construction uses the full study population; these are not independently collected outcomes.",
                            "Only Sringeri has paired satellite training data.",
                            "Monthly observations are assumed available at month end; publication vintages are unavailable.",
                            "Rainfall is taluk-level context, not a measurement at each plant.",
                            "The 2023 rainfall gap leaves some forecast lag inputs missing.",
                            "Features cover Jan-Apr 2023/2024; outcomes refer to 2025.",
                            "One outcome year and a small spatial sample cannot establish temporal generalization.",
                            "Historical rainfall measurements may have been revised after their nominal month.",
                            "The cached 2018 boundary defines the included study area."]}
    if is_variant:
        meta.update(window=window, rain_source=rain_source, sensors=list(sensors),
                    rain_source_note=("taluk-mean ERA5 reanalysis (available by each month's end)"
                                      if rain_source == "era5" else "WRD-SMS gauge, one-month-ahead forecasts"))
    bundle = {**meta, "rainfall_models": rain_models, "features": list(fused.columns),
              "classifiers": results["rainfall_fused"]["final"],
              "boundary_wkb": boundary.to_crs(C.WGS84).union_all().wkb_hex}
    joblib.dump(bundle, models_dir / "combined_model.joblib")
    (models_dir / "metadata.json").write_text(json.dumps(meta, indent=2))
    # Final-fit predictions are explicitly separate from held-out evaluation.
    predictions = predict_combined(models_dir / "combined_model.joblib",
                                   points[points.point_id.isin(eligible)], rainfall, rain_source=rain_source,
                                   s1_monthly=d["s1_monthly"], lst_monthly=d["lst_monthly"])
    predictions["evaluation"] = "final_fit_on_training_locations_not_holdout"
    predictions.to_csv(tables / "final_fit_predictions.csv", index=False)
    figures = draw_all(output, rainfall)
    _report(output, meta, metrics, forecasts, pd.DataFrame(selections), figures)
    return {"output": output, "metrics": metrics, "metadata": meta}


def _report(output, meta, metrics, forecasts, selections, figures=()):
    cols = ["variant", "model", "OA_mean", "Kappa_mean", "F1_macro_mean", "Recall_atrisk_mean", "ROC_AUC_mean"]
    b = metrics[metrics.variant.eq("satellite_baseline")].set_index("model")
    f = metrics[metrics.variant.eq("rainfall_fused")].set_index("model")
    delta = pd.DataFrame({"model": f.index, "delta_macro_F1": f.F1_macro_mean - b.F1_macro_mean,
                          "delta_kappa": f.Kappa_mean - b.Kappa_mean,
                          "delta_recall_atrisk": f.Recall_atrisk_mean - b.Recall_atrisk_mean}).reset_index(drop=True)
    healthy_fraction = meta["class_counts"].get("Healthy", 0) / meta["n_points"]
    lines = ["# Combined rainfall and YLD experiment", "",
             "The rainfall Random Forest produces one-month-ahead predictions from earlier observations. "
             "The YLD classifiers receive satellite features plus the monthly co-variation of NDRE, NDMI and NDVI "
             "with those rainfall forecasts. Six additional features connect the two model stages.", "",
             f"Predictor cutoff: {meta['feature_as_of']}. Outcome year: {meta['label_year']}. "
             f"Labels: {meta['label_source']}. Included points: {meta['n_points']}. "
             f"Outside Sringeri excluded: {meta['outside_taluk_excluded']}.", "",
             "## Paired comparison", "",
             "Both variants use the same labelled locations, spatial folds and classifier grids. The baseline also "
             "receives monthly satellite means and coverage counts. Only the fused variant receives the forecast "
             "interactions. This compares the added forecast features, not a new cohort against old saved scores.", "",
             metrics[cols].to_markdown(index=False, floatfmt=".4f"), "",
             "![Baseline vs fused metrics](figures/metric_comparison.png)", "",
             f"For context, predicting Healthy everywhere would achieve {healthy_fraction:.1%} accuracy "
             "and 0% At-risk recall. Accuracy alone is therefore a poor way to judge this imbalanced task. "
             f"This run uses {meta['repeats']} spatial repeat(s) with five held-out geographic groups per repeat.", "",
             "Changes below are fused minus baseline. A positive change is better for these metrics. "
             "These are descriptive results, not a statistical significance claim.", "",
             delta.to_markdown(index=False, floatfmt=".4f"), "",
             "![Out-of-fold ROC curves](figures/roc_baseline_vs_fused.png)", "",
             "## Forecast audit", "",
             "![Rainfall forecasts used as features](figures/rainfall_forecasts.png)", "",
             "No rainfall model uses observations from its target month or later. No forecast overwrites an observed value. "
             "The audit shows stale observations and missing lag inputs caused by gaps.", "",
             forecasts[["date", "predicted_rainfall_mm", "model_training_end", "n_train",
                        "months_since_observation", "missing_input_features"]].to_markdown(index=False, floatfmt=".2f"), "",
             "## Forecast features selected in final fits", "",
             selections[selections.uses_rainfall_forecast].to_markdown(index=False), "",
             "![Fusion features by class](figures/rain_cov_by_class.png)", "",
             "Selected features describe the final fits, not the features selected in every validation fold. "
             "A classifier may discard forecast features when they add no useful signal.", "",
             "## Interpretation and limits", "",
             *[f"- {x}" for x in meta["limitations"]], "",
             "## Files", "",
             "- `tables/`: forecasts, fusion audit, baseline and combined feature tables, labels, metrics, folds, "
             "out-of-fold and final-fit predictions, selected features",
             "- `models/`: `combined_model.joblib` (both stages) and `metadata.json`",
             *[f"- `figures/{Path(f).name}`" for f in figures], "",
             "Use `tables/oof_predictions.csv` for held-out results. `tables/final_fit_predictions.csv` comes from models fitted on "
             "all labelled locations and must not be scored as an independent test. The bundle preserves both stages "
             "for prediction at new locations within Sringeri using the same historical time window. Later windows require retraining.", ""]
    (output / "report.md").write_text("\n".join(lines))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    training = sub.add_parser("train", help="Train rainfall and YLD stages and compare against satellite baseline")
    training.add_argument("--points", type=Path, default=C.POINTS_CSV)
    training.add_argument("--rainfall", type=Path, help="Observed location,date,rainfall CSV in mm; defaults to supplied workbooks")
    training.add_argument("--boundary", type=Path, default=DEFAULT_BOUNDARY, help="GeoPackage containing a taluk layer")
    training.add_argument("--yld-labels-file", type=Path, help="2025 lon,lat,label CSV; omitted uses the documented proxy")
    training.add_argument("--output", type=Path, default=None,
                          help="default: outputs/combined/sringeri (published) or, for a variant, "
                               "outputs/combined/sringeri/variants/<window>_<rain_source>")
    training.add_argument("--combined-window", choices=list(WINDOWS), default="dry",
                          help="dry (published) or dry+monsoon (adds Jun-Sep Sentinel-1 x rain covariances)")
    training.add_argument("--fusion-rain-source", choices=list(C.FUSION_RAIN_SOURCES), default="forecast",
                          help="forecast (gauge, published) or era5 (taluk-mean ERA5 history)")
    training.add_argument("--sensors", default="s2", help="comma list; 'lst' adds LST x rain features")
    training.add_argument("--repeats", type=int, default=1)
    training.add_argument("--jobs", type=int, default=2)
    training.add_argument("--models", nargs="+", choices=["RandomForest", "SVM", "AdaBoost"],
                          default=["RandomForest", "SVM", "AdaBoost"])
    prediction = sub.add_parser("predict", help="Run both saved stages on monthly histories from the trained time window")
    prediction.add_argument("--bundle", type=Path, required=True)
    prediction.add_argument("--points", type=Path, required=True)
    prediction.add_argument("--rainfall", type=Path)
    prediction.add_argument("--output", type=Path, required=True)
    prediction.add_argument("--fusion-rain-source", choices=list(C.FUSION_RAIN_SOURCES), default="forecast")
    exp = sub.add_parser("experiments", help="Robustness and significance of the fusion gain "
                         "(repeats, bootstrap, McNemar, ERA5/oracle variants, shuffled-rainfall control)")
    exp.add_argument("--output", type=Path, default=DEFAULT_OUTPUT / "experiments")
    exp.add_argument("--repeats", type=int, default=5)
    exp.add_argument("--permutations", type=int, default=19)
    exp.add_argument("--perm-repeats", type=int, default=2)
    exp.add_argument("--jobs", type=int, default=2)
    exp.add_argument("--boundary", type=Path, default=DEFAULT_BOUNDARY)
    drawing = sub.add_parser("figures", help="Redraw the figures of a finished training run from its tables")
    drawing.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    drawing.add_argument("--rainfall", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "train":
            sensors = tuple(s.strip() for s in args.sensors.split(",") if s.strip())
            if "s2" not in sensors:
                sensors = ("s2",) + sensors
            output = args.output
            if output is None:
                default = (args.combined_window, args.fusion_rain_source, sensors) == ("dry", "forecast", ("s2",))
                C.set_aoi("sringeri")
                output = DEFAULT_OUTPUT if default else C.combined_variant_dir(args.combined_window,
                                                                               args.fusion_rain_source)
                if not default and sensors != ("s2",):
                    output = output.with_name(output.name + "_" + "_".join(s for s in sensors if s != "s2"))
            result = train(points_path=args.points, rainfall_path=args.rainfall, boundary_path=args.boundary,
                           labels_path=args.yld_labels_file, output=output, repeats=args.repeats,
                           jobs=args.jobs, model_names=args.models, window=args.combined_window,
                           rain_source=args.fusion_rain_source, sensors=sensors)
            print(result["metrics"].to_string(index=False))
            print(f"Saved combined model and report to {result['output']}")
        elif args.command == "experiments":
            from .fusion_experiments import run as run_experiments
            r = run_experiments(output=args.output, repeats=args.repeats, permutations=args.permutations,
                                perm_repeats=args.perm_repeats, jobs=args.jobs, boundary_path=args.boundary)
            print(r["summary"].to_string(index=False))
            print(f"Permutation p = {r['permutation']['p_value']:.3f}; saved to {r['output']}")
        elif args.command == "figures":
            for path in draw_all(args.output, load_rainfall(args.rainfall)):
                print(f"Wrote {path}")
        else:
            if args.output.exists():
                raise ValueError(f"Output exists: {args.output}. Choose a new filename.")
            points = pd.read_csv(args.points, parse_dates=["date"])
            bundle = joblib.load(args.bundle)
            window, sensors = bundle.get("window", "dry"), tuple(bundle.get("sensors", ("s2",)))
            s1m, lstm = sensor_tables(window, sensors)
            if args.fusion_rain_source == "era5":
                rain = era5_history("Sringeri", gpd.read_file(DEFAULT_BOUNDARY, layer="taluk"))
            else:
                rain = load_rainfall(args.rainfall)
            result = predict_combined(args.bundle, points, rain, rain_source=args.fusion_rain_source,
                                      s1_monthly=s1m, lst_monthly=lstm)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            result.to_csv(args.output, index=False)
            print(f"Saved {len(result)} predictions to {args.output}; "
                  f"excluded {result.attrs['outside_taluk_excluded']} points outside the taluk")
    except (ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))
