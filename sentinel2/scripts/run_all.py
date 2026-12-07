"""Run the Sentinel-2 arecanut / YLD pipeline for one or more taluks.

    python scripts/run_all.py --aoi all --step all
    python scripts/run_all.py --aoi sringeri --step train --repeats 2
    python scripts/run_all.py --aoi sulya --step maps
    python scripts/run_all.py --aoi all --step plantation --reference-file labelled_points.csv
    python scripts/run_all.py --aoi sringeri --step train --yld-labels-file field_yld.csv
    python scripts/run_all.py --step maps --boundaries-file data/boundaries/kgis_taluks.shp

Steps (in order): extract, boundaries, imagery, ancillary, plantation, train, maps, report.
"plantation" also writes the labelling kit and, with --reference-file, the accuracy assessment.
"train" (YLD models) and the YLD maps run only for AOIs with GEE sample points (Sringeri).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import joblib  # noqa: E402
import pandas as pd  # noqa: E402

from s2yld import config as C  # noqa: E402

STEPS = ["extract", "boundaries", "imagery", "ancillary", "plantation", "train", "maps", "report"]
# Opt-in steps, never part of "all" (each downloads data on first use; with none of them the published
# Sentinel-2 results are reproduced exactly): monthly animations and the multi-sensor extension.
OPT_IN_STEPS = ["s1", "s3", "experiments", "comparison", "animate", "features", "temporal", "monsoon", "sensors_monthly", "rain_yld",
                 "yld_spread", "fieldplan", "ordinal", "gardens", "next-visits", "qfield"]


def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] [{C.AOI}] {msg}", flush=True)


def points_or_none():
    from s2yld.extract import load_points
    return load_points() if C.HAS_POINTS else None


def step_extract():
    from s2yld.extract import extract
    _, rep = extract()
    log(f"extracted {rep['rows']} rows / {rep['points']} points -> {C.POINTS_CSV.relative_to(ROOT.parent)}")


def step_boundaries(args):
    from s2yld.boundaries import load_boundaries, points_inside_taluk
    L = load_boundaries(taluk_file=args.boundaries_file or C.BOUNDARY_FILE)
    inside = None
    pts = points_or_none()
    if pts is not None:
        inside = points_inside_taluk(pts, L["taluk"])
        inside.to_csv(C.TABLES / "points_in_taluk.csv", index=False)
    msg = f"boundaries: {C.TALUK_NAME} taluk in {C.DISTRICT_NAME}"
    if inside is not None:
        msg += f"; {int(inside.inside.sum())}/{len(inside)} points inside the taluk"
    log(msg)
    return L, inside


def step_imagery(L):
    from s2yld.imagery import run_imagery
    r = run_imagery(L, points_or_none(), years=C.YEARS)
    if len(r["calibration"]):
        log("imagery calibration (raster vs GEE):\n" + r["calibration"].round(4).to_string(index=False))
    else:
        log("imagery done (no GEE points for calibration in this AOI)")


def step_ancillary():
    from s2yld.ancillary import run_ancillary
    r = run_ancillary(C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif")
    log("ancillary layers: " + ", ".join(f"{k}={'ok' if v else 'missing'}" for k, v in r.items()))


def step_plantation(L, args):
    from s2yld.labelkit import assess, build_labelkit
    from s2yld.plantation import run_plantation
    r = run_plantation(L)
    base = r.pop("base")
    log("plantation acreage (ha):\n" + r["area_table"].to_string(index=False))
    log("arecanut confidence (ha):\n" + r["conf_table"].to_string(index=False))
    kit = build_labelkit(r["final_cls"], r["conf"], r["prob_rf"], base.meta)
    log(f"labelling kit: {kit['n_points']} points -> {kit['dir'].relative_to(ROOT.parent)}")
    est = None
    if args.reference_file:
        est = assess(args.reference_file, r["final_cls"], r["conf"], base.meta)
        if est:
            log(f"reference assessment (n={est['n']}): OA {est['overall_accuracy']:.3f} "
                f"(+/- {1.96 * est['overall_accuracy_se']:.3f}), kappa {est['kappa']:.3f}\n"
                + est["area"].round(1).to_string(index=False))
    state = {**{k: v for k, v in r.items() if k not in ("maps",)}, "meta": base.meta, "res": base.res,
             "inside": base.inside, "kit": {k: v for k, v in kit.items() if k != "chips"}, "assessment": est,
             "model_maps": {k: {"path": v["path"], "stride": v["stride"]} for k, v in r["maps"].items()}}
    joblib.dump(state, C.MODELS / "_plantation_state.joblib")
    return state


def step_train(args, inside):
    from s2yld.extract import load_points
    from s2yld.features import classification_features, clean, regression_frame
    from s2yld.labels import derive_labels
    from s2yld.models import run_classification, run_regression, save_bundle

    if C.POINT_SOURCE == "pc":  # Phase A: the Planetary Computer table (never mixed with the GEE export)
        from s2yld.temporal import pc_points
        df = clean(pc_points())
        # label base year to final year only: the table also holds 2018-2022, which must not enter (and change)
        # the weather adjustment of a 2023-to-2025 run
        df = df[df.year.between(C.LABEL_BASE_YEAR, C.FINAL_YEAR)]
    else:
        df = clean(load_points())
    labels, info = derive_labels(df)
    X = classification_features(df)
    info["label_source"] = "proxy (weather-adjusted NDRE decline)"
    if args.yld_labels_file:
        from s2yld.yld_labels import features_table_as_inputs, load_yld_file, match_to_points
        kind, tab = load_yld_file(args.yld_labels_file)
        if kind in ("points", "field"):
            matched = match_to_points(tab, df, drop_unmatched=(kind == "field"))
            keep = ["point_id", "class"] + (["yld_severity"] if "yld_severity" in matched.columns else [])
            labels = labels.drop(columns=["class"]).merge(matched[keep], on="point_id", how="inner")
            info["label_source"] = f"field labels from {Path(args.yld_labels_file).name} (matched to GEE points)"
            if kind == "field":
                info["label_source"] += (f"; {len(matched)} of {len(tab)} visits within 30 m of a point, "
                                         f"at risk = severity >= {C.FIELD_SEVERITY_THRESHOLD}")
        else:
            X, labels = features_table_as_inputs(tab)
            info["label_source"] = f"notebook feature table {Path(args.yld_labels_file).name}"
        info["class_counts"] = labels["class"].value_counts().to_dict()
    if inside is not None and "point_id" in labels:
        labels = labels.merge(inside[["point_id", "inside"]], on="point_id", how="left")
        labels["taluk"] = labels["inside"].map({True: C.TALUK_NAME, False: "outside (neighbouring taluk)"})
    labels.to_csv(C.TABLES / "labels.csv", index=False)
    log(f"labels ({info['label_source']}): {info['class_counts']}")
    X.to_csv(C.TABLES / "classification_features.csv")
    blocks = None
    if C.CV_BLOCKS == "range":   # Phase F: grid blocks the size of the variogram range (evaluation step first)
        from s2yld import evaluation as Ev
        blocks = Ev.range_blocks(labels)
        log(f"CV blocks: {blocks.nunique()} grid blocks of the variogram range")
    clf = run_classification(X, labels, repeats=args.repeats, blocks=blocks)
    clf["summary"].to_csv(C.TABLES / "classification_metrics.csv", index=False)
    clf["folds"].to_csv(C.TABLES / "classification_folds.csv", index=False)
    clf["oof"].to_csv(C.TABLES / "classification_oof_predictions.csv", index=False)
    clf["permutation"].to_csv(C.TABLES / "classification_permutation_importance.csv")
    pd.DataFrame({"feature": clf["features"], "kept_by_corr_filter": [f in clf["corr_kept"] for f in clf["features"]],
                  "rf_importance_if_selected": [clf["rf_selected"].get(f) for f in clf["features"]]}
                 ).to_csv(C.TABLES / "feature_selection.csv", index=False)
    log("classification:\n" + clf["summary"][["model", "OA_mean", "Kappa_mean", "F1_macro_mean", "ROC_AUC_mean"]]
        .round(3).to_string(index=False))
    # Merged pipeline: WRD-SMS gauge features from the rainfall-analysis stage (origin month only).
    from s2yld.features import regression_features
    from s2yld.weather import load_gauge_features
    gauge = load_gauge_features(C.TALUK_NAME) if args.rainfall_features == "on" else None
    use_gauge = gauge is not None
    R = regression_frame(df, gauge=gauge)
    reg = run_regression(R, feats=regression_features(use_gauge))
    info["regression_rainfall_features"] = ("WRD-SMS gauge features from the rainfall-analysis pipeline"
                                            if use_gauge else "none (ERA5 point weather only)")
    if use_gauge:
        base = run_regression(R, feats=regression_features(False))
        abl = pd.concat([reg["metrics"].assign(features="with_gauge_rainfall"),
                         base["metrics"].assign(features="without_gauge_rainfall")], ignore_index=True)
        abl[["features", "model", "n_train", "n_test", "MAE", "RMSE", "R2"]].to_csv(
            C.TABLES / "regression_metrics_gauge_ablation.csv", index=False)
        reg["ablation"] = abl
        log("gauge-rainfall ablation:\n" + abl[["features", "model", "MAE", "RMSE", "R2"]].round(4)
            .to_string(index=False))
    elif args.rainfall_features == "on":
        log("rainfall-analysis outputs not found for this taluk; regression uses ERA5 point weather only")
    reg["metrics"].to_csv(C.TABLES / "regression_metrics.csv", index=False)
    reg["predictions"].to_csv(C.TABLES / "regression_holdout_predictions.csv", index=False)
    log("regression:\n" + reg["metrics"][["model", "MAE", "RMSE", "R2"]].round(4).to_string(index=False))
    for name, m in clf["final"].items():
        save_bundle(m, C.MODELS / f"clf_{name}.joblib", clf["features"], "classifier",
                    {"target": "At-risk", "label_source": info["label_source"],
                     "validation": "repeated spatial GroupKFold"}, data=X)
    for name, m in reg["final"].items():
        save_bundle(m, C.MODELS / f"reg_{name}.joblib", reg["features"], "regressor",
                    {"target": "next-month NDRE", "trained_on": "2023-2024 origins",
                     "rainfall_features": info["regression_rainfall_features"]}, data=R[reg["features"]])
    state = {"df": df, "labels": labels, "label_info": info, "X": X, "clf": clf, "reg": reg}
    joblib.dump(state, C.MODELS / "_train_state.joblib")
    return state


def step_maps(L, inside):
    from s2yld import maps as M
    from s2yld import plots as P
    from s2yld.features import season_summary
    from s2yld.imagery import _utm_to_lonlat_bbox, read_stack, study_extent
    from s2yld.osm import load_osm

    points = points_or_none()
    Lu = M.project_layers(L)
    extent = study_extent(L, points)
    M.set_extent_aspect(extent)
    figs, maps, risk, rel_stats = [], [], None, None
    pstate_p = C.MODELS / "_plantation_state.joblib"
    pstate = joblib.load(pstate_p) if pstate_p.exists() else None
    tstate_p = C.MODELS / "_train_state.joblib"
    tstate = joblib.load(tstate_p) if (C.HAS_POINTS and tstate_p.exists()) else None

    maps.append(M.study_area_map(Lu, points, extent, inside))
    # Calendar-complete rainfall (ERA5 + gauge) for every AOI
    try:
        if points is not None:
            from s2yld.features import clean
            from s2yld.weather import monthly_rainfall
            rain, _ = monthly_rainfall(clean(points))
            rain = rain.assign(n_grid_points=points["point_id"].nunique())
        else:
            from s2yld.weather import taluk_rainfall
            rain = taluk_rainfall(L["taluk"])
        figs.append(P.rainfall_figure(rain))
    except Exception as exc:  # network unavailable
        log(f"rainfall figure skipped ({exc!s:.80})")
    if pstate is not None:
        figs += P.run_plantation_plots(pstate)
    stacks = {y: C.IMAGERY / f"s2_{y}_dry.tif" for y in C.YEARS}
    have = {y: p for y, p in stacks.items() if p.exists()}
    have = {y: have[y] for y in C.shown_years(have)}   # more than three years: first, middle and last
    idx = {y: {n: p.with_name(p.stem + f"_{n}.tif") for n in ("NDVI", "NDRE", "NDMI")} for y, p in have.items()}
    if have:
        maps += M.composite_maps(Lu, have, extent, points)
        maps += M.index_maps(Lu, idx, extent)
    areca_mask = None
    if pstate is not None:
        final = pstate["final_cls"]
        areca_mask = final == 1
        maps.append(M.landcover_map(Lu, final, pstate["meta"], extent,
                                    pstate["area_table"].query("map.str.startswith('Final')", engine="python"),
                                    "map_11_landcover_final",
                                    f"Land cover and arecanut plantations, {C.TALUK_NAME} taluk",
                                    f"Random Forest on Sentinel-2 (Jan-Apr {C.PLANTATION_YEAR} + Oct-Dec "
                                    f"{C.PLANTATION_YEAR - 1}), Sentinel-1 and texture; confidence-graded"))
        maps.append(M.arecanut_confidence_map(Lu, pstate["conf"], pstate["meta"], extent, pstate["conf_table"]))
        roads, places = load_osm(_utm_to_lonlat_bbox(extent))
        a = pstate["area_table"].query("map.str.startswith('Final')", engine="python").set_index("class")["area_ha"]
        info = {"areca_ha": float(a["Arecanut"]), "taluk_ha": pstate["taluk_ha"],
                "areca_pct": 100 * float(a["Arecanut"]) / pstate["taluk_ha"],
                "highlights": pstate["highlights"]["text"]}
        maps.append(M.taluk_sheet(Lu, C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif", final, pstate["meta"], extent,
                                  info, roads, places))
        if min(have, default=None) in idx and max(have, default=None) in idx and len(have) > 1:
            y0, y1 = min(have), max(have)
            p, rel_stats = M.relative_dndre_map(Lu, idx[y0]["NDRE"], idx[y1]["NDRE"], areca_mask, extent, (y0, y1),
                                                mask_meta=pstate["meta"])
            maps.append(p)
    if tstate is not None:
        figs += P.run_plots(tstate["df"], tstate["X"], tstate["labels"], tstate["label_info"], tstate["clf"],
                            tstate["reg"])
        backdrop = read_stack(have[max(have)]) if have else None
        maps.append(M.class_point_map(Lu, tstate["labels"], extent, backdrop))
        maps.append(M.prediction_point_maps(Lu, tstate["clf"]["oof"], tstate["labels"], extent))
        if C.BASELINE_YEAR in have and C.MID_YEAR in have and set(tstate["clf"]["features"]) <= set(
                tstate["X"].columns) and "point_id" in tstate["labels"] and \
                str(tstate["labels"]["point_id"].iloc[0]).startswith("P"):
            wx = {y: season_summary(tstate["df"], y, months=C.DRY_MONTHS)[C.WEATHER_COLS]
                  for y in (C.BASELINE_YEAR, C.MID_YEAR)}
            feat_stacks = {y: have[y] for y in (C.BASELINE_YEAR, C.MID_YEAR)}
            R = M.raster_features_at_points(feat_stacks, wx, points, tstate["clf"]["features"])
            M.feature_consistency(tstate["X"], R, tstate["clf"]["final"])
            risk = M.predict_risk_rasters(tstate["clf"]["final"], tstate["clf"]["features"], feat_stacks, wx, points,
                                          Lu, mask10=areca_mask)
            maps += M.risk_maps(Lu, risk, extent, tstate["labels"])
            log(f"risk priority area (ha), mask = {risk['masked_to']}:\n" + risk["area"].to_string(index=False))
        else:
            log("wall-to-wall risk map skipped (needs 2023+2024 composites and GEE-point feature models)")
    log(f"{len(figs)} figures, {len(maps)} maps written")
    joblib.dump({"figures": figs, "maps": maps, "risk_area": None if risk is None else risk["area"],
                 "risk_resolution": None if risk is None else risk["resolution_m"],
                 "risk_mask": None if risk is None else risk["masked_to"], "rel_dndre": rel_stats},
                C.MODELS / "_maps_state.joblib")


def step_report(inside):
    from s2yld.report import write_aoi_report
    ld = lambda p: joblib.load(p) if p.exists() else None  # noqa: E731
    q_p = C.TABLES / "data_quality.json"
    cal_p = C.TABLES / "raster_vs_points.csv"
    p = write_aoi_report(
        quality=json.loads(q_p.read_text()) if q_p.exists() else None, inside=inside,
        train=ld(C.MODELS / "_train_state.joblib") if C.HAS_POINTS else None,
        plantation=ld(C.MODELS / "_plantation_state.joblib"), maps=ld(C.MODELS / "_maps_state.joblib"),
        calibration=pd.read_csv(cal_p) if cal_p.exists() else None)
    log(f"report -> {p.relative_to(ROOT.parent)}")


def map_context(L):
    """Projected layers and the extent of this taluk's Sentinel-2 maps (shared by every new map)."""
    from s2yld import maps as M
    from s2yld.imagery import study_extent
    Lu = M.project_layers(L)
    extent = study_extent(L, points_or_none())
    M.set_extent_aspect(extent)
    return Lu, extent


def step_s1(L):
    """Sentinel-1 seasonal composites (20 m) and, where GEE points exist, the monthly point table."""
    from s2yld import s1 as S1
    from s2yld.ancillary import reference_grid
    stack = C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif"
    if not stack.exists():
        log(f"S1 skipped: {stack.name} missing (run the imagery step first)")
        return
    inv = S1.build_seasonal(reference_grid(stack), log=log)
    tables = C.S1_OUT / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    inv.to_csv(tables / "s1_composite_inventory.csv", index=False)
    if C.HAS_POINTS:
        pm = S1.point_monthly(points_or_none(), log=log)
        log(f"S1 point table: {pm['date'].nunique()} months x {pm['point_id'].nunique()} points")
    from s2yld import msfigures, msmaps, msreport
    Lu, extent = map_context(L)
    maps = msmaps.s1_maps(Lu, extent, C.S1_OUT / "maps")
    figs = msfigures.s1_figures(C.S1_OUT / "figures")
    msreport.sentinel1_report()
    msreport.write_indices()
    log(f"S1: {len(maps)} maps, {len(figs)} figures -> {C.S1_OUT.relative_to(ROOT.parent)}")


def step_s3(L, point_table: bool = True):
    """Sentinel-3 SYN/LFR/LST seasonal composites, SYN indices, monsoon counts and the LST point table.

    About 300 m (optical) and 1 km (LST): covariates and comparison only, never garden-level maps.
    ``point_table=False`` (--s3-point-table off) leaves the LST point table as it is: extending it reads full-orbit
    granules for 2018-2022 and can take a day, while the composites, maps and reports need only the seasons."""
    from s2yld import s3 as S3
    if not (C.IMAGERY / "landcover_final.tif").exists():
        log("S3 skipped: landcover_final.tif missing (run the plantation step first)")
        return
    res = S3.run_s3(points_or_none() if point_table else None, log=log)
    n = sum(p is not None for p in res["composites"].values())
    log(f"S3: {n}/{len(res['composites'])} composites -> {C.IMAGERY.relative_to(ROOT.parent)}")
    from s2yld import msfigures, msmaps, msreport
    Lu, extent = map_context(L)
    maps = msmaps.s3_maps(Lu, extent, C.S3_OUT / "maps")
    figs = msfigures.s3_figures(C.S3_OUT / "figures")
    msreport.sentinel3_report()
    msreport.write_indices()
    log(f"S3: {len(maps)} maps, {len(figs)} figures -> {C.S3_OUT.relative_to(ROOT.parent)}")


def step_experiments(L, args):
    """Sensor ablations: plantation (both taluks); YLD, regression and fusion where GEE points exist."""
    from s2yld import experiments as E
    variants = None if args.variants in (None, "all") else [v.strip() for v in args.variants.split(",")]
    res = E.run(L, variants=variants, repeats=args.repeats, log=log)
    from s2yld import msfigures, msmaps, msreport
    Lu, extent = map_context(L)
    for v in C.VARIANT_SETS:
        if C.variant_dir(v).exists():
            msmaps.experiment_maps(Lu, extent, v)
            msfigures.experiment_figures(v)
            msreport.variant_report(v)
    msfigures.regression_grid_figure(C.EXP_OUT / "figures")
    cov = C.combined_variant_dir("dry+monsoon", "forecast") / "tables" / "forecast_coverage.csv"
    if C.HAS_POINTS and cov.exists():
        import pandas as pd
        msfigures.rainfall_coverage_figure(pd.read_csv(cov), C.TALUK_NAME, C.OUTPUTS / "rainfall" / "figures")
    msreport.experiments_taluk_report()
    msreport.write_indices()
    if len(res.get("primary", [])):
        log("primary comparisons:\n" + res["primary"].drop(columns=["description", "interpretation"])
            .round(3).to_string(index=False))


def step_comparison(L):
    """Quantitative sensor comparison (M1-M7) from the cached rasters and the experiment tables."""
    from s2yld import comparison as M
    res = M.run(log=log)
    from s2yld import msfigures, msmaps, msreport
    Lu, extent = map_context(L)
    msmaps.comparison_maps(Lu, extent, C.CMP_OUT / "maps")
    msfigures.comparison_figures(C.CMP_OUT / "figures")
    msreport.comparison_taluk_report()
    msreport.write_indices()
    if len(res["summary"]):
        log("sensor comparison summary:\n" + res["summary"].drop(columns=["bias_disclosure", "product"])
            .round(3).to_string(index=False))


def step_animate(L, workers: int, preview: bool = False):
    from s2yld import animate as A
    from s2yld import maps as M
    res = A.run(M.project_layers(L), log=log, workers=workers, preview=preview)
    for name, path in res["gifs"].items():
        log(f"animation {name} -> {path.relative_to(ROOT.parent)}")
    log(f"monthly summary -> {res['summary'].relative_to(ROOT.parent)}")


def step_features(L):
    """Improvements C-E: drainage and soil rasters (DEM, OSM waterways, SoilGrids), time-series features from the
    cached monthly composites, then maps, figures, hotspot tables and outputs/features/<taluk>/report.md."""
    from s2yld import featreport, hydro, soil, timeseries, waterways
    from s2yld.ancillary import reference_grid
    from s2yld.imagery import _utm_to_lonlat_bbox
    stack = C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif"
    if not (stack.exists() and (C.IMAGERY / "anc_dem.tif").exists()):
        log("features skipped: run the imagery and ancillary steps first")
        return
    grid = reference_grid(stack)
    bbox = _utm_to_lonlat_bbox(grid["bounds"])
    streams = waterways.load(bbox)
    if streams is None:
        log("  OSM waterways unreachable: dist_stream_m skipped (dist_drainage_m still built)")
    log(f"hydro -> {hydro.build_hydro(streams=streams, log=log).name}")
    soil.build_soil(grid, bbox, log=log)
    try:
        timeseries.build_raster(log=log)
    except FileNotFoundError as exc:
        log(f"  time-series features skipped: {exc}")
    Lu, extent = map_context(L)
    featreport.run(Lu, extent, log)


def step_temporal(L):
    """Phase A: PC vs GEE consistency, train on labels 2023->2025, test on 2024->2026 (outputs/temporal/)."""
    from s2yld import temporal
    Lu, extent = map_context(L)
    res = temporal.run(Lu, extent, log=log)
    log(f"temporal validation -> {res['report'].relative_to(ROOT.parent)}")


def step_monsoon(L):
    """Monsoon cloud gaps: rebuild Jun-Sep composites with every scene plus an SCL buffer (data/imagery/<aoi>/
    monthly_recovered/), then radar/harmonic estimates for the remaining point-month gaps (outputs/gapfill/)."""
    from s2yld import monsoon
    Lu, extent = map_context(L)
    monsoon.recover_monthly(Lu, log=log)
    res = monsoon.run(Lu, extent, log=log)
    log(f"monsoon gaps -> {res['report'].relative_to(ROOT.parent)}")


def step_sensors_monthly(L):
    """Monthly Sentinel-1 composites (monsoon included; Sentinel-3 too with SM.S3_MONTHLY) and the monthly animation."""
    from s2yld import sensors_monthly as SM
    Lu, _ = map_context(L)
    res = SM.run(Lu, log=log)
    log(f"monthly sensors -> {res['paths']['gif'].relative_to(ROOT.parent)}")


def step_rain_yld(L, args):
    """Rainfall-YLD association: CHIRPS (cached fetch), the rain feature raster, then every design the data allow."""
    from s2yld import chirps, rain_features, rain_yld
    chirps.fetch_monthly(log=log)
    chirps.fetch_daily_monsoon(log=log)
    rain_features.build_raster(log=log)
    Lu, _ = map_context(L)
    res = rain_yld.run(Lu, labels_file=args.yld_labels_file, log=log)
    log(f"rain-YLD -> {res['report'].relative_to(ROOT.parent)}")


def step_yld_spread(L):
    """YLD-like decline spreading (outputs/yld_spread/<aoi>/): on its own and beside CHIRPS rainfall. Needs the
    monthly composites of the animate step; the rainfall part also needs the CHIRPS monthly cache."""
    from s2yld import maps as M
    from s2yld import yldspread
    res = yldspread.run(M.project_layers(L), log=log)
    log(f"YLD spread -> {res['paths']['report'].relative_to(ROOT.parent)}")


def step_fieldplan(L, args):
    """Improvements B: stratified field-visit plan (priority band x uncertainty tercile, minimum spacing, optional
    road limit) -> outputs/fieldwork/<taluk>/; with a --yld-labels-file in the field schema, also compares the
    proxy labels and priority bands with the field severity."""
    from s2yld import fieldplan
    from s2yld.imagery import _utm_to_lonlat_bbox
    from s2yld.osm import load_osm
    Lu, extent = map_context(L)
    roads, _ = load_osm(_utm_to_lonlat_bbox(Lu["taluk"].total_bounds))   # cached; road distance per visit
    fieldplan.run(Lu, extent, roads=roads, per_stratum=args.fieldplan_per_stratum,
                  min_spacing_m=args.fieldplan_spacing_m, max_road_m=args.fieldplan_max_road_m,
                  labels_file=args.yld_labels_file, log=log)


def step_ordinal(L):
    """Improvements G: ordinal severity models (Frank & Hall RF, ordinal logistic, nominal RF reference) on the
    published folds -> outputs/ordinal/<taluk>/ (Sringeri; needs the train step's tables)."""
    from s2yld import ordinal
    Lu, extent = map_context(L)
    res = ordinal.run(Lu, extent, log=log)
    if res is not None:
        log(f"ordinal -> {res['report'].relative_to(ROOT.parent)}")


def step_gardens(L, args):
    """Improvements H: garden objects (segmented arecanut patches or --gardens-file), per-garden features, pixel- vs
    garden-level models on the same labels and folds, garden priority -> outputs/gardens/<taluk>/."""
    from s2yld import gardens
    Lu, extent = map_context(L)
    res = gardens.run(Lu, extent, gardens_file=args.gardens_file, log=log)
    log(f"gardens -> {res['report'].relative_to(ROOT.parent)}")


def step_next_visits(args):
    """Improvements J, active learning: unvisited gardens ranked by P(at-risk) x uncertainty with minimum spacing ->
    outputs/fieldwork/<taluk>/next_visits.csv (Phase B form). Gardens holding a visit in --yld-labels-file are skipped."""
    from s2yld import fieldplan
    fieldplan.next_visits(args.next_visits_n, args.fieldplan_spacing_m, args.yld_labels_file, log=log)


def step_qfield(args):
    """Improvements J: QField GeoPackage + project (outputs/fieldwork/<taluk>/qfield/); --qfield-import merges an
    edited GeoPackage back into outputs/fieldwork/<taluk>/field_labels.csv."""
    from s2yld import qfield
    qfield.run(log=log, import_file=args.qfield_import)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--aoi", choices=list(C.AOIS) + ["all"], default="all")
    ap.add_argument("--step", choices=STEPS + OPT_IN_STEPS + ["all"], default="all")
    ap.add_argument("--rainfall-features", choices=["on", "off"], default="on",
                    help="use WRD-SMS gauge features from the rainfall-analysis pipeline in the NDRE regression")
    ap.add_argument("--repeats", type=int, default=C.CV_REPEATS, help="spatial-CV repeats for YLD classification")
    ap.add_argument("--boundaries-file", type=Path, default=None,
                    help="optional KGIS/other taluk polygons replacing the geoBoundaries ADM3 layer")
    ap.add_argument("--reference-file", type=Path, default=None,
                    help="labelled reference points (CSV/KML/GeoJSON) for the plantation accuracy assessment")
    ap.add_argument("--yld-labels-file", type=Path, default=None,
                    help="field YLD labels (lon,lat,label CSV or the notebook's YLD_Hotspot_Flag feature table)")
    ap.add_argument("--workers", type=int, default=3, help="months downloaded in parallel by the animate step")
    ap.add_argument("--years", default=None, metavar="Y1,Y2",
                    help="limit the data years of this run (imagery step), e.g. 2025 for the plantation season "
                         "(2025 dry + 2024 post-monsoon)")
    ap.add_argument("--preview", action="store_true",
                    help="animate: render from the cached months while downloads run (no download; GIFs to "
                         "animations_preview/; months not on disk drawn as 'not downloaded yet')")
    ap.add_argument("--label-years", default=None, metavar="BASE,FINAL",
                    help="proxy-label years (default 2023,2025 = the published run); predictors are the two years "
                         "before FINAL. Non-default years or --point-source pc write to outputs/temporal/<taluk>/")
    ap.add_argument("--point-source", choices=["gee", "pc"], default="gee",
                    help="point-month table: the GEE export (published) or the Planetary Computer rebuild (Phase A)")
    ap.add_argument("--temporal-validation", choices=["on", "off"], default="off",
                    help="train on labels 2023->2025, test on 2024->2026 (Planetary Computer table, Sringeri)")
    ap.add_argument("--rain-source", choices=["auto", "chirps"], default="auto",
                    help="rain_yld step: rainfall for the association designs (auto = CHIRPS v3, 5 km)")
    ap.add_argument("--cv-blocks", choices=["kmeans", "range"], default="kmeans",
                    help="spatial-CV blocks: KMeans on coordinates (published) or grid cells the size of the "
                         "variogram range from the evaluation step (train only; outputs/evaluation/<taluk>/cv_range/)")
    ap.add_argument("--variants", default="all",
                    help="experiments step: comma list of variants from SENSOR_SETS or FEATURE_SETS (default all sensor sets)")
    ap.add_argument("--fieldplan-per-stratum", type=int, default=None,
                    help=f"fieldplan step: visits per stratum (9 strata; default {C.FIELDPLAN_PER_STRATUM})")
    ap.add_argument("--fieldplan-spacing-m", type=float, default=None,
                    help=f"fieldplan step: minimum distance between visits (default {C.FIELDPLAN_MIN_SPACING_M:.0f} m)")
    ap.add_argument("--fieldplan-max-road-m", type=float, default=None,
                    help="fieldplan step: only visit gardens within this distance of an OSM road (default: no limit)")
    ap.add_argument("--use-manifest", action="store_true",
                    help="replay the STAC items recorded in data/manifests/<taluk>/ instead of searching again")
    ap.add_argument("--next-visits-n", type=int, default=30, help="next-visits step: gardens to list (default 30)")
    ap.add_argument("--s3-point-table", choices=["on", "off"], default="on",
                    help="s3 step: build or extend the monthly LST table at the GEE points (off: keep it as it is)")
    ap.add_argument("--qfield-import", type=Path, default=None,
                    help="qfield step: merge this edited QField GeoPackage into outputs/fieldwork/<taluk>/field_labels.csv")
    ap.add_argument("--gardens-file", type=Path, default=None,
                    help="gardens step: digitised garden polygons (any vector format) instead of the segmentation")
    ap.add_argument("--severity-threshold", type=int, default=None,
                    help=f"field labels: yld_severity >= this counts as at risk (default {C.FIELD_SEVERITY_THRESHOLD})")
    args = ap.parse_args(argv)
    C.USE_MANIFEST = args.use_manifest
    if args.severity_threshold is not None:
        C.FIELD_SEVERITY_THRESHOLD = args.severity_threshold
    warnings.filterwarnings("ignore", category=UserWarning)
    warnings.filterwarnings("ignore", category=FutureWarning)
    steps = STEPS if args.step == "all" else [args.step]
    aois = list(C.ALL_AOIS) if args.aoi == "all" else [args.aoi]
    if args.label_years:
        base, final = (int(v) for v in args.label_years.split(","))
        C.set_label_years(base, final)
    C.POINT_SOURCE = args.point_source
    C.CV_BLOCKS = args.cv_blocks
    if C.run_tag() and set(steps) - {"train"}:
        ap.error("--label-years other than 2023,2025, --point-source pc and --cv-blocks range run the train step "
                 "only (--step train); the other steps belong to the published setting")
    for aoi in aois:
        C.set_aoi(aoi)
        if args.years:                 # e.g. the plantation season first: --step imagery --years 2025
            C.YEARS = tuple(int(y) for y in args.years.split(","))
        C.ensure_dirs()
        if C.HAS_POINTS and ("extract" in steps or not C.POINTS_CSV.exists()):
            step_extract()
        L, inside = step_boundaries(args)
        if "imagery" in steps:
            step_imagery(L)
        if "ancillary" in steps:
            step_ancillary()
        if "plantation" in steps:
            step_plantation(L, args)
        if "train" in steps and C.HAS_POINTS:
            step_train(args, inside)
        if "maps" in steps:
            step_maps(L, inside)
        if "report" in steps:
            step_report(inside)
        if "s1" in steps:
            step_s1(L)
        if "s3" in steps:
            step_s3(L, point_table=args.s3_point_table == "on")
        if "experiments" in steps:
            step_experiments(L, args)
        if "comparison" in steps:
            step_comparison(L)
        if "animate" in steps:
            step_animate(L, args.workers, args.preview)
        if "features" in steps:
            step_features(L)
        if "monsoon" in steps:
            step_monsoon(L)
        if "sensors_monthly" in steps:
            step_sensors_monthly(L)
        if "rain_yld" in steps:
            step_rain_yld(L, args)
        if "yld_spread" in steps:
            step_yld_spread(L)
        if "fieldplan" in steps:
            step_fieldplan(L, args)
        if "ordinal" in steps:
            step_ordinal(L)
        if "gardens" in steps:
            step_gardens(L, args)
        if "next-visits" in steps:
            step_next_visits(args)
        if "qfield" in steps:
            step_qfield(args)
        if ("temporal" in steps or args.temporal_validation == "on") and C.HAS_POINTS:
            step_temporal(L)
    if "report" in steps:
        from s2yld.report import write_index
        write_index()


if __name__ == "__main__":
    main()
