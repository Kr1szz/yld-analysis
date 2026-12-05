"""Per-taluk sensor ablations (multi-sensor extension, phase 4).

Every variant of :data:`config.SENSOR_SETS` is compared with the published Sentinel-2 baseline on identical
points, spatial folds, repeats, seeds, parameter grids and feature-selection pipeline (the existing correlation
filter + Random Forest SelectFromModel); only the predictors differ.

* YLD-risk classifier (Sringeri; Sulya has no GEE points): run_classification on the published feature table
  joined with the extra-sensor point features. The baseline is re-run from the published table and must
  reproduce the published metrics, which checks the pairing itself.
* Plantation map (both taluks): the Random Forest is retrained per variant on the same weak-label samples and
  spatial blocks, with that variant's feature groups, then refined and confidence-graded like the published
  map, and compared with the published final map (agreement kappa, area differences, class-change raster).
* Fusion (Sringeri): the published dry/forecast run plus the dry+monsoon window and the ERA5 rain source.
* Next-month NDRE regression grid (Sringeri): :mod:`s2yld.regression_grid`.

Primary comparisons (reported first; everything else is exploratory):
P1 YLD classifier, baseline vs s1 (Random Forest kappa and At-risk recall);
P2 fusion, dry vs dry+monsoon window (fused Random Forest kappa and At-risk recall, each against its own
baseline). Uncertainty: mean +/- SD over repeats, paired per-fold differences and a point-bootstrap 95% CI of the
paired difference. These are descriptive results on proxy labels, never significance claims.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

# The rainfall stage (rainfall/src) is the single source of forecasts; fusion code imports it, and run_all.py only
# puts sentinel2/src on the path.
_RAIN_SRC = str(C.ROOT.parent / "rainfall" / "src")
if _RAIN_SRC not in __import__("sys").path:
    __import__("sys").path.insert(0, _RAIN_SRC)

YLD_VARIANTS = ("baseline", "s1", "s3opt", "lst", "s1_lst", "all", "s1_only", "s3opt_only")
PLANT_VARIANTS = ("s2_only", "s1", "s3opt", "lst", "s1_lst", "all", "s1_only", "s3opt_only")
FUSION_RUNS = (("dry", "forecast", ("s2",)), ("dry+monsoon", "forecast", ("s2",)),
               ("dry", "era5", ("s2",)), ("dry+monsoon", "era5", ("s2",)), ("dry", "forecast", ("s2", "lst")))
DESCRIPTIVE = "Descriptive comparison on proxy labels; not a significance test."


def log_default(msg: str) -> None:
    print(msg, flush=True)


def write_merged(df: pd.DataFrame, path: Path, order=None) -> pd.DataFrame:
    """Write a per-variant table, keeping rows of variants that this run did not recompute."""
    if path.exists():
        old = pd.read_csv(path)
        if "variant" in old:
            df = pd.concat([old[~old.variant.isin(df.variant.unique())], df], ignore_index=True)
    if order is not None:
        df = df.sort_values("variant", kind="stable", key=lambda s: s.map(
            {v: i for i, v in enumerate(order)}).fillna(len(order))).reset_index(drop=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)
    return df


# ----------------------------------------------------------------------------- statistics
def _metric(name: str, y, pred) -> float:
    from sklearn.metrics import cohen_kappa_score, f1_score, recall_score
    if name == "Kappa":
        return float(cohen_kappa_score(y, pred))
    if name == "Recall_atrisk":
        return float(recall_score(y, pred, zero_division=0))
    if name == "F1_macro":
        return float(f1_score(y, pred, average="macro", zero_division=0))
    raise ValueError(name)


def paired_bootstrap(oof_base: pd.DataFrame, oof_var: pd.DataFrame, model: str, metric: str,
                     n_boot: int = 2000, seed: int = C.SEED) -> dict:
    """Point bootstrap of (variant - baseline) for one metric, averaged over repeats (same points required)."""
    from .fusion_experiments import _aligned
    y, pb, ids_b = _aligned(oof_base, model)
    y2, pv, ids_v = _aligned(oof_var, model)
    if ids_b != ids_v or not np.array_equal(y, y2):
        raise ValueError("Baseline and variant must be evaluated on the same points")
    reps = min(len(pb), len(pv))
    rng = np.random.default_rng(seed)
    n = len(y)
    draws = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        draws[b] = np.mean([_metric(metric, y[idx], pv[r, idx]) - _metric(metric, y[idx], pb[r, idx])
                            for r in range(reps)])
    point = np.mean([_metric(metric, y, pv[r]) - _metric(metric, y, pb[r]) for r in range(reps)])
    return {"model": model, "metric": metric, "delta": float(point), "ci_low": float(np.quantile(draws, 0.025)),
            "ci_high": float(np.quantile(draws, 0.975)), "repeats": reps, "n_points": n, "n_boot": n_boot}


def paired_fold_deltas(folds_base: pd.DataFrame, folds_var: pd.DataFrame,
                       metrics=("Kappa", "Recall_atrisk", "F1_macro")) -> pd.DataFrame:
    """Per (model, repeat, fold) differences variant - baseline; folds are identical by construction."""
    keys = ["model", "repeat", "fold"]
    m = folds_var.merge(folds_base, on=keys, suffixes=("_var", "_base"), validate="one_to_one")
    if not (m["n_test_var"] == m["n_test_base"]).all():
        raise ValueError("Variant folds differ from the baseline folds")
    out = m[keys].copy()
    for k in metrics:
        if f"{k}_var" in m:
            out[f"delta_{k}"] = m[f"{k}_var"] - m[f"{k}_base"]
    return out


def missingness_train_test(X: pd.DataFrame, labels: pd.DataFrame, features, repeats: int) -> pd.DataFrame:
    """Share of points missing each feature in the training vs test part of every spatial fold (averaged)."""
    from .models import spatial_folds
    lab = labels.set_index("point_id")
    lab = lab[lab["class"] != "Non-canopy"]
    data = X.join(lab[["lon", "lat"]], how="inner")
    folds, _ = spatial_folds(data[["lon", "lat"]].values, repeats)
    rows = []
    for f in features:
        miss = data[f].isna().values
        tr = [miss[fo != k].mean() for fo in folds for k in range(C.N_SPATIAL_GROUPS)]
        te = [miss[fo == k].mean() for fo in folds for k in range(C.N_SPATIAL_GROUPS)]
        rows.append({"feature": f, "missing_train": float(np.mean(tr)), "missing_test": float(np.mean(te)),
                     "missing_overall": float(miss.mean())})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- YLD classifier
def yld_inputs() -> dict:
    """Published Sentinel-2 feature table, labels and point history (the variants' common base)."""
    from .extract import load_points
    from .features import clean
    X = pd.read_csv(C.TABLES / "classification_features.csv", index_col="point_id")
    labels = pd.read_csv(C.TABLES / "labels.csv")
    points = load_points()
    canopy = labels.loc[labels["class"] != "Non-canopy", "point_id"].tolist()
    return {"X": X, "labels": labels, "points": points, "df": clean(points), "canopy_ids": canopy}


def yld_variant_X(variant: str, X_base: pd.DataFrame, points: pd.DataFrame, canopy_ids) -> pd.DataFrame:
    from .sensor_features import add_derived, point_features
    sensors = C.VARIANT_SETS[variant][0]
    extra = point_features(sensors, points, canopy_ids)
    if "s2" in sensors:
        X = X_base.join(extra) if extra is not None else X_base.copy()
        return add_derived(X)
    return extra.reindex(X_base.index)  # same point order as the baseline -> identical folds


def spread_hook():
    """Per-fold neighbourhood features from training labels only (coordinates projected to metres)."""
    import geopandas as gpd

    from .spread import fold_features

    def hook(coords_lonlat, y, tr, te):
        g = gpd.GeoSeries(gpd.points_from_xy(coords_lonlat[:, 0], coords_lonlat[:, 1]), crs=C.WGS84).to_crs(C.UTM)
        return fold_features(np.column_stack([g.x, g.y]), np.asarray(y), tr, te)
    return hook


def run_yld(variants=YLD_VARIANTS, repeats: int = C.CV_REPEATS, jobs: int = -1, log=log_default) -> dict:
    """Every YLD variant on identical points/folds; per-variant tables and paired comparisons with the baseline."""
    from .models import run_classification
    from .sensor_features import extra_sensors, feature_names
    inp = yld_inputs()
    X0, labels = inp["X"], inp["labels"]
    log(f"YLD baseline: {X0.shape[1]} features, {repeats} repeats")
    base = run_classification(X0, labels, repeats, n_jobs=jobs)
    published = pd.read_csv(C.TABLES / "classification_metrics.csv").set_index("model")
    check = base["summary"].set_index("model")
    reproduced = bool(np.allclose(check.loc[published.index, "Kappa_mean"], published["Kappa_mean"], atol=1e-9))
    results, rows, deltas, boots, missing = {"baseline": base}, [], [], [], []
    for v in variants:
        if v == "baseline":
            res, X = base, X0
        else:
            try:
                X = yld_variant_X(v, X0, inp["points"], inp["canopy_ids"])
            except FileNotFoundError as exc:
                log(f"  YLD {v}: skipped ({exc})")
                continue
            hook = spread_hook() if set(C.VARIANT_SETS[v][0]) & set(C.FOLD_FEATURE_GROUPS) else None
            log(f"YLD {v}: {X.shape[1]} features" + (" + neighbourhood context inside each fold" if hook else ""))
            res = run_classification(X, labels, repeats, n_jobs=jobs, fold_features=hook)
        results[v] = res
        tdir = C.variant_dir(v, "tables")
        tdir.mkdir(parents=True, exist_ok=True)
        res["summary"].assign(variant=v).to_csv(tdir / "classification_metrics.csv", index=False)
        res["folds"].assign(variant=v).to_csv(tdir / "classification_folds.csv", index=False)
        res["oof"].assign(variant=v).to_csv(tdir / "classification_oof_predictions.csv", index=False)
        X.to_csv(tdir / "classification_features.csv", index_label="point_id")
        if "permutation" in res and res["permutation"] is not None:
            res["permutation"].to_csv(tdir / "classification_permutation_importance.csv")
        new = [f for f in feature_names(C.VARIANT_SETS[v][0]) if f in X] if extra_sensors(C.VARIANT_SETS[v][0]) else []
        if new:
            mt = missingness_train_test(X, labels, new, repeats).assign(variant=v)
            mt.to_csv(tdir / "missingness_train_vs_test.csv", index=False)
            missing.append(mt)
        rows.append(res["summary"].assign(variant=v))
        if v != "baseline":
            deltas.append(paired_fold_deltas(base["folds"], res["folds"]).assign(variant=v))
            for model in res["summary"]["model"]:
                for metric in ("Kappa", "Recall_atrisk", "F1_macro"):
                    boots.append({**paired_bootstrap(base["oof"], res["oof"], model, metric), "variant": v})
    out = C.EXP_OUT / "tables"
    out.mkdir(parents=True, exist_ok=True)
    order = YLD_VARIANTS + tuple(C.FEATURE_SETS)  # earlier runs of other variants are kept (same folds)
    summary = write_merged(pd.concat(rows, ignore_index=True), out / "yld_variant_summary.csv", order)
    if deltas:
        write_merged(pd.concat(deltas, ignore_index=True), out / "yld_paired_fold_deltas.csv", order)
    boot = write_merged(pd.DataFrame(boots), out / "yld_bootstrap_ci.csv", order) if boots else pd.DataFrame(boots)
    if missing:
        write_merged(pd.concat(missing, ignore_index=True), out / "yld_missingness_train_vs_test.csv", order)
    return {"results": results, "summary": summary, "bootstrap": boot, "baseline_reproduces_published": reproduced,
            "inputs": inp}


def yld_risk_maps(results: dict, inputs: dict, L, log=log_default) -> dict:
    """Wall-to-wall P(At-risk) per variant on the arecanut mask (Sringeri), same recipe as the published map."""
    import rasterio

    from .features import season_summary
    from .maps import predict_risk_rasters
    stacks = {y: C.IMAGERY / f"s2_{y}_dry.tif" for y in (C.BASELINE_YEAR, C.MID_YEAR)}
    if not all(p.exists() for p in stacks.values()):
        log("risk maps skipped: dry composites missing")
        return {}
    df = inputs["df"]
    wx = {y: season_summary(df, y, months=C.DRY_MONTHS)[C.WEATHER_COLS] for y in stacks}
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        mask10 = src.read(1) == 1
    out = {}
    for v, res in results.items():
        if v == "baseline" or not res.get("final"):
            continue
        sensors = C.VARIANT_SETS[v][0]
        if set(sensors) & set(C.FOLD_FEATURE_GROUPS):
            log(f"  risk maps {v}: skipped (label-derived neighbourhood features have no wall-to-wall layer)")
            continue
        try:
            out[v] = predict_risk_rasters(res["final"], res["features"], stacks, wx, inputs["points"], L,
                                          mask10=mask10, sensors=sensors, out_dir=C.variant_dir(v, "tables"),
                                          suffix=f"_{v}")
            log(f"  risk maps {v}: {out[v]['resolution_m']:.0f} m")
        except (FileNotFoundError, ValueError) as exc:
            log(f"  risk maps {v}: skipped ({exc})")
    return out


# ----------------------------------------------------------------------------- plantation map
S2_GROUP_PREFIXES = ("dry_", "post_", "diff_", "tex_")
HYDRO_PREFIXES = ("twi", "flow_acc_log", "hand", "dist_drainage_m", "dist_stream_m", "soil_")


def plantation_extra_layers(sensors, grid: dict) -> dict[str, np.ndarray]:
    """Extra-sensor layers on the 10 m plantation grid (coarse cells repeated, never smoothed).

    The plantation map is for the 2025 dry season (with post-monsoon 2024), so radar uses monsoon and
    post-monsoon 2024 plus dry 2025; Sentinel-3 uses dry 2025. The arecanut purity covariate is never used
    here: it is derived from the plantation map itself."""
    from . import s1 as S1
    from .s3 import composite_path
    from .s3indices import index_path
    from .sensor_features import _read, to_grid
    layers = {}

    def add(name, path, band):
        if not path.exists():
            raise FileNotFoundError(f"{path.name} is missing")
        arr, meta = _read(path, band)
        layers[name] = to_grid(arr, meta, grid).astype("float32")

    if "s1" in sensors:
        for season, tag in (("monsoon", "s1m"), ("post", "s1p")):
            p = S1.seasonal_file(C.PLANTATION_YEAR - 1, season)
            for band in ("s1_vh_db", "s1_vh_vv_db", "s1_rvi"):
                add(f"{tag}_{band[3:]}", p, band)
        add("s1_rvi", S1.seasonal_file(C.PLANTATION_YEAR, "dry"), "s1_rvi")
    if "s3opt" in sensors:
        for ix in ("NDVI", "NDRE", "NDMI", "MTCI"):
            add(f"s3_{ix.lower()}", index_path(C.PLANTATION_YEAR, "dry", ix), ix)
        for b in ("OTCI", "GIFAPAR"):
            add(f"s3_{b.lower()}", composite_path("lfr", C.PLANTATION_YEAR, "dry"), b)
    if "hydro" in sensors:
        from .drainage_features import layers as hydro_layers
        if not hydro_layers():
            raise FileNotFoundError("anc_hydro.tif is missing")
        for name, path, band in hydro_layers():
            add(name, path, band)
    if "lst" in sensors:
        p = composite_path("lst", C.PLANTATION_YEAR, "dry")
        add("lst_mean", p, "LST")
        add("lst_max", p, "LST_max")
    return layers


def plantation_columns(all_columns, sensors) -> list[str]:
    """Model features of a sensor set: S2 spectral/texture group, radar (published S1 + extra), S3, LST."""
    cols = []
    for c in all_columns:
        if c.startswith(S2_GROUP_PREFIXES):
            keep = "s2" in sensors
        elif c.startswith(("s1_", "s1m_", "s1p_")):
            keep = "s1" in sensors
        elif c.startswith("s3_"):
            keep = "s3opt" in sensors
        elif c.startswith("lst_"):
            keep = "lst" in sensors
        elif c.startswith(HYDRO_PREFIXES):
            keep = "hydro" in sensors
        else:
            keep = "s2" in sensors  # any other spectral-derived column travels with Sentinel-2
        if keep:
            cols.append(c)
    return cols


def map_agreement(base_cls: np.ndarray, var_cls: np.ndarray, inside: np.ndarray, res: float) -> dict:
    """Cohen's kappa of two class maps inside the taluk, and class areas (ha) of both."""
    from .plantation import ID_CLASS
    ok = inside & (base_cls > 0) & (var_cls > 0)
    a, b = base_cls[ok].astype(int), var_cls[ok].astype(int)
    k = int(max(a.max(), b.max())) + 1
    cm = np.bincount(a * k + b, minlength=k * k).reshape(k, k).astype(float)
    n = cm.sum()
    po = np.trace(cm) / n
    pe = (cm.sum(0) * cm.sum(1)).sum() / n ** 2
    pix_ha = res ** 2 / 1e4
    out = {"agreement_kappa": float((po - pe) / (1 - pe)) if pe < 1 else 1.0, "agreement_OA": float(po),
           "n_pixels": int(n)}
    for cid, name in ID_CLASS.items():
        if cid == 0:
            continue
        out[f"area_ha_baseline_{name}"] = round(float((a == cid).sum() * pix_ha), 1)
        out[f"area_ha_variant_{name}"] = round(float((b == cid).sum() * pix_ha), 1)
    out["arecanut_area_difference_ha"] = round(out["area_ha_variant_Arecanut"] - out["area_ha_baseline_Arecanut"], 1)
    return out


def run_plantation_variant(boundaries: dict, variant: str, log=log_default) -> dict:
    """Retrain the plantation Random Forest for one sensor set and compare with the published final map."""
    import rasterio

    from .plantation import (CLASS_IDS, Base, acreage, base_weak_labels, features_at, grade_arecanut, predict_map,
                             refine, sample_training, train_models, write_class_raster, write_conf_raster)
    sensors = C.VARIANT_SETS[variant][0]
    dry = C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif"
    post = C.IMAGERY / f"s2_{C.PLANTATION_YEAR - 1}_post.tif"
    s1_pub = C.IMAGERY / f"anc_s1_{C.PLANTATION_YEAR}_dry.tif"
    anc = {"dem": C.IMAGERY / "anc_dem.tif", "worldcover": C.IMAGERY / "anc_worldcover.tif",
           "s1": s1_pub if ("s1" in sensors and s1_pub.exists()) else None}
    taluk = boundaries["taluk"].to_crs(C.UTM)
    with rasterio.open(dry) as src:
        grid = {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width)}
    base = Base(dry, post, anc, taluk, extra_layers=plantation_extra_layers(sensors, grid))
    weak = base_weak_labels(base)               # Sentinel-2 + DEM rules: identical for every variant
    samp = sample_training(weak)
    Xall = features_at(base, samp)
    cols = plantation_columns(Xall.columns, sensors)
    y, groups = samp["cls"].values.astype(int), samp["block"].values
    res = train_models(Xall[cols], y, groups, names=("RandomForest",))
    model = res["final"]["RandomForest"]
    cls, prob = predict_map(base, model, columns=cols)
    cls_r = refine(cls, prob, base.res)
    conf, final = grade_arecanut(cls_r, prob[CLASS_IDS["Arecanut"] - 1], base.terrain["slope"],
                                 base.terrain["relelev"])
    del prob
    final_path = C.IMAGERY / f"landcover_final_{variant}.tif"
    write_class_raster(final, base.meta, final_path)
    write_conf_raster(conf, base.meta, C.IMAGERY / f"arecanut_confidence_RF_{variant}.tif")
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        published = src.read(1)
    agree = map_agreement(published, final, base.inside, base.res)
    change = np.where(base.inside, published.astype("uint8") * 10 + final.astype("uint8"), 0).astype("uint8")
    with rasterio.open(C.IMAGERY / f"landcover_change_{variant}.tif", "w", driver="GTiff", height=change.shape[0],
                       width=change.shape[1], count=1, dtype="uint8", crs=base.meta["crs"],
                       transform=base.meta["transform"], nodata=0, compress="deflate") as dst:
        dst.write(change, 1)
        dst.update_tags(encoding="published_class*10 + variant_class (1 Arecanut, 2 Forest, 3 Other veg, 4 Non-veg)")
    tdir = C.variant_dir(variant, "tables")
    tdir.mkdir(parents=True, exist_ok=True)
    res["metrics"].assign(variant=variant).to_csv(tdir / "plantation_rule_agreement.csv", index=False)
    res["rf_importance"].rename("importance").to_csv(tdir / "plantation_rf_importance.csv")
    acreage(final, base.res, base.inside, f"Final (RF, {variant})").to_csv(tdir / "plantation_acreage.csv",
                                                                          index=False)
    row = {"variant": variant, "sensors": "+".join(sensors), "n_features": len(cols),
           **res["metrics"].iloc[0].drop("model").to_dict(), **agree}
    pd.DataFrame([row]).to_csv(tdir / "map_agreement_vs_baseline.csv", index=False)
    log(f"  plantation {variant}: {len(cols)} features, rule-agreement kappa "
        f"{row['rule_agreement_kappa']:.3f}, map kappa vs published {agree['agreement_kappa']:.3f}")
    return row


def run_plantation(boundaries: dict, variants=PLANT_VARIANTS, log=log_default) -> pd.DataFrame:
    rows = []
    for v in variants:
        try:
            rows.append(run_plantation_variant(boundaries, v, log))
        except FileNotFoundError as exc:
            log(f"  plantation {v}: skipped ({exc})")
    out = pd.DataFrame(rows)
    if len(out):
        t = C.EXP_OUT / "tables"
        t.mkdir(parents=True, exist_ok=True)
        out = write_merged(out, t / "plantation_variant_summary.csv", PLANT_VARIANTS + tuple(C.FEATURE_SETS))
    return out


# ----------------------------------------------------------------------------- fusion and regression
def run_fusion(repeats: int = C.CV_REPEATS, jobs: int = 4, runs=FUSION_RUNS, log=log_default) -> list[Path]:
    """Train each fusion variant into outputs/combined/sringeri/variants/... (the published run is reused)."""
    from .combined import DEFAULT_OUTPUT, train
    done = []
    for window, source, sensors in runs:
        if (window, source, sensors) == ("dry", "forecast", ("s2",)):
            done.append(DEFAULT_OUTPUT)
            continue
        out = C.combined_variant_dir(window, source)
        if sensors != ("s2",):
            out = out.with_name(out.name + "_" + "_".join(s for s in sensors if s != "s2"))
        if out.exists() and any(out.iterdir()):
            log(f"  fusion {out.name}: exists, reused")
            done.append(out)
            continue
        try:
            log(f"  fusion {window} / {source} / {'+'.join(sensors)}")
            train(output=out, repeats=repeats, jobs=jobs, window=window, rain_source=source, sensors=sensors)
            done.append(out)
        except (FileNotFoundError, ValueError) as exc:
            log(f"  fusion {out.name}: skipped ({exc!s:.150})")
    return done


def fusion_comparison(dirs) -> pd.DataFrame:
    """Fused minus baseline per fusion run, with bootstrap CIs (each run against its own baseline)."""
    rows = []
    for d in dirs:
        oof = pd.read_csv(d / "tables" / "oof_predictions.csv")
        meta = pd.read_json(d / "models" / "metadata.json", typ="series")
        b, f = oof[oof.variant.eq("satellite_baseline")], oof[oof.variant.eq("rainfall_fused")]
        comp = pd.read_csv(d / "tables" / "classification_comparison.csv")
        for model in sorted(oof.model.unique()):
            for metric in ("Kappa", "Recall_atrisk"):
                bt = paired_bootstrap(b, f, model, metric)
                cb = comp[(comp.variant == "satellite_baseline") & (comp.model == model)].iloc[0]
                cf = comp[(comp.variant == "rainfall_fused") & (comp.model == model)].iloc[0]
                rows.append({"run": d.name if d.name != "sringeri" else "dry_forecast (published)",
                             "window": meta.get("window", "dry"), "rain_source": meta.get("rain_source", "forecast"),
                             "model": model, "metric": metric,
                             "baseline_mean": cb[f"{metric}_mean"], "baseline_sd": cb[f"{metric}_std"],
                             "fused_mean": cf[f"{metric}_mean"], "fused_sd": cf[f"{metric}_std"],
                             "delta": bt["delta"], "ci_low": bt["ci_low"], "ci_high": bt["ci_high"]})
    return pd.DataFrame(rows)


def run_regression_grid(log=log_default) -> dict | None:
    from .regression_grid import run_grid
    from .weather import GAUGE_FEATURES_CSV, load_gauge_features, require_rainfall_outputs
    from .extract import load_points
    from .features import clean
    require_rainfall_outputs(GAUGE_FEATURES_CSV)
    df = clean(load_points())
    s1p, lstp = C.IMAGERY / "s1_points_monthly.csv", C.IMAGERY / "s3_lst_points_monthly.csv"
    res = run_grid(df, load_gauge_features(C.TALUK_NAME),
                   pd.read_csv(s1p, parse_dates=["date"]) if s1p.exists() else None,
                   pd.read_csv(lstp, parse_dates=["date"]) if lstp.exists() else None, log=log)
    t = C.EXP_OUT / "tables"
    t.mkdir(parents=True, exist_ok=True)
    res["metrics"].to_csv(t / "regression_ablation_grid.csv", index=False)
    if len(res["missing"]):
        res["missing"].to_csv(t / "regression_missingness_train_vs_test.csv", index=False)
    return res


# ----------------------------------------------------------------------------- primary comparisons
def primary_comparisons(yld_boot: pd.DataFrame | None, yld_summary: pd.DataFrame | None,
                        fusion: pd.DataFrame | None) -> pd.DataFrame:
    """P1 and P2 in one table (Random Forest, kappa and At-risk recall)."""
    rows = []
    if yld_boot is not None and len(yld_boot) and yld_summary is not None:
        s = yld_summary[yld_summary.model.eq("RandomForest")].set_index("variant")
        for metric in ("Kappa", "Recall_atrisk"):
            b = yld_boot[(yld_boot.variant.eq("s1")) & (yld_boot.model.eq("RandomForest")) & (yld_boot.metric.eq(metric))]
            if b.empty or "s1" not in s.index:
                continue
            rows.append({"comparison": "P1", "description": C.PRIMARY_COMPARISONS["P1"], "metric": metric,
                         "reference": f"{s.loc['baseline', f'{metric}_mean']:.3f} +/- {s.loc['baseline', f'{metric}_std']:.3f}",
                         "variant": f"{s.loc['s1', f'{metric}_mean']:.3f} +/- {s.loc['s1', f'{metric}_std']:.3f}",
                         "delta": b.delta.iloc[0], "ci_low": b.ci_low.iloc[0], "ci_high": b.ci_high.iloc[0]})
    if fusion is not None and len(fusion):
        f = fusion[fusion.model.eq("RandomForest") & fusion.rain_source.eq("forecast")]
        for w in ("dry", "dry+monsoon"):
            for metric in ("Kappa", "Recall_atrisk"):
                r = f[f.window.eq(w) & f.metric.eq(metric) & ~f.run.str.contains("lst")]
                if r.empty:
                    continue
                r = r.iloc[0]
                rows.append({"comparison": "P2", "description": C.PRIMARY_COMPARISONS["P2"] + f" [{w}]",
                             "metric": metric, "reference": f"{r.baseline_mean:.3f} +/- {r.baseline_sd:.3f}",
                             "variant": f"{r.fused_mean:.3f} +/- {r.fused_sd:.3f}", "delta": r.delta,
                             "ci_low": r.ci_low, "ci_high": r.ci_high})
    out = pd.DataFrame(rows)
    if len(out):
        out["interpretation"] = DESCRIPTIVE
    return out


def run(L: dict, variants=None, repeats: int = C.CV_REPEATS, log=log_default, parts=("plantation", "yld",
                                                                                         "fusion", "regression")) -> dict:
    """All experiments for the current taluk (YLD, fusion and regression only where GEE points exist)."""
    out = {}
    pv = [v for v in (variants or PLANT_VARIANTS) if v in PLANT_VARIANTS]
    yv = [v for v in (variants or YLD_VARIANTS) if v in YLD_VARIANTS]
    if "plantation" in parts:
        out["plantation"] = run_plantation(L, pv, log)
    if not C.HAS_POINTS:
        log(f"{C.TALUK_NAME}: no GEE sample points, so YLD, regression and fusion experiments are Sringeri-only")
        return out
    if "yld" in parts:
        y = run_yld(["baseline"] + [v for v in yv if v != "baseline"], repeats, log=log)
        log(f"  baseline reproduces published metrics: {y['baseline_reproduces_published']}")
        out["yld"] = y
        out["risk"] = yld_risk_maps(y["results"], y["inputs"], L, log)
    if "regression" in parts:
        out["regression"] = run_regression_grid(log)
    if "fusion" in parts:
        dirs = run_fusion(repeats, log=log)
        out["fusion"] = fusion_comparison(dirs)
        out["fusion"].to_csv(C.EXP_OUT / "tables" / "fusion_window_comparison.csv", index=False)
    prim = primary_comparisons(out.get("yld", {}).get("bootstrap"), out.get("yld", {}).get("summary"),
                               out.get("fusion"))
    if len(prim):
        (C.EXP_OUT / "tables").mkdir(parents=True, exist_ok=True)
        prim.to_csv(C.EXP_OUT / "tables" / "primary_comparisons.csv", index=False)
    out["primary"] = prim
    return out
