"""Second outcome year (2026) and temporal validation (Improvements, Phase A).

So far every YLD result is a spatial cross-validation inside one outcome year (labels 2023 -> 2025). Here the
classifier is trained on one outcome year and tested on the next, on the same points:

- train: predictors 2023-24 (dry-season medians), proxy labels 2023 -> 2025, all labelled points;
- test:  predictors 2024-25, proxy labels 2024 -> 2026, same points.

One source throughout: the Planetary Computer point table (``pcpoints``) with ERA5 weather
(``weather.fetch_era5_weather``); the GEE table ends in 2025 and is never mixed with it. The two sources are
compared for 2023-2025 first (``consistency``).

Leakage rules: training labels are derived from data up to 2025 only (the weather adjustment never sees 2026);
predictors stop before each label's final year; the spread features of a test point come from the *training*
(2025) labels of the other points, never from any 2026 label.

Pre-declared primary results (reported first):
  T1  temporal hold-out kappa and at-risk recall (baseline Sentinel-2 features);
  T2  the change in T1 from the drainage + spread features (variant ``hydro_spread``).
Everything else is exploratory. Feature columns are renamed to predictor-relative names (``_p1``, ``_p2``,
``_p1_p2``) so a model trained on 2023-24 applies to 2024-25.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

TRAIN_YEARS = (2023, 2025)    # (label base, label final); predictors are the two years before final
TEST_YEARS = (2024, 2026)
VARIANTS = ("baseline", "hydro", "spread", "hydro_spread")
PRIMARY_VARIANT = "hydro_spread"
MATERIAL_R = 0.8              # PC vs GEE: r below this (bands/indices) = material disagreement
MATERIAL_BIAS_SD = 0.5        # |bias| above this many GEE SDs = material disagreement
N_BOOT = 2000


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "temporal" / C.AOI
    return base / kind if kind else base


@contextmanager
def label_years(base: int, final: int):
    old = (C.BASELINE_YEAR, C.MID_YEAR, C.FINAL_YEAR, C.LABEL_BASE_YEAR)
    C.set_label_years(base, final)
    try:
        yield
    finally:
        C.BASELINE_YEAR, C.MID_YEAR, C.FINAL_YEAR, C.LABEL_BASE_YEAR = old


# ----------------------------------------------------------------------------- data
def pc_points(end: str = "2026-11-30") -> pd.DataFrame:
    """Planetary Computer point table in the GEE schema (bands, indices, ERA5 weather), rows with a clear
    observation only, as in the GEE export."""
    from .pcpoints import table_path
    from .weather import fetch_era5_weather
    pc = pd.read_csv(table_path(), parse_dates=["date"])
    wx = fetch_era5_weather(pc, f"{min(2023, int(pc.year.min()))}-01-01", end)   # 2023 onward as before; earlier when the table has it
    pc = pc.merge(wx, on=["point_id", "date"], how="left", validate="one_to_one")
    pc = pc[pc.n_obs > 0]
    cols = ["point_id", "date", "year", "month", "lon", "lat", *C.POINT_BANDS, *C.PDF_INDEX_COLS, *C.WEATHER_COLS,
            "n_obs", "source"]
    return pc[cols].sort_values(["point_id", "date"]).reset_index(drop=True)


def consistency(gee: pd.DataFrame, pc: pd.DataFrame, years=(2023, 2025)) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per variable: n, Pearson r, RMSE, bias (PC - GEE), OLS slope of PC on GEE, on point-months both have."""
    m = gee.merge(pc, on=["point_id", "date"], suffixes=("_gee", "_pc"))
    m = m[m["year_gee"].between(*years)]
    rows = []
    for v in [*C.POINT_BANDS, *C.PDF_INDEX_COLS, *C.WEATHER_COLS]:
        a, b = m[f"{v}_gee"], m[f"{v}_pc"]
        ok = a.notna() & b.notna()
        a, b = a[ok].to_numpy(float), b[ok].to_numpy(float)
        if len(a) < 3:
            continue
        r = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 and b.std() > 0 else np.nan
        bias = float(np.mean(b - a))
        spectral = v not in C.WEATHER_COLS
        rows.append({"variable": v, "kind": "spectral" if spectral else "weather", "n": int(len(a)),
                     "r": r, "rmse": float(np.sqrt(np.mean((b - a) ** 2))), "bias_pc_minus_gee": bias,
                     "slope": float(np.polyfit(a, b, 1)[0]) if a.std() > 0 else np.nan, "sd_gee": float(a.std()),
                     "material": bool(spectral and ((np.isfinite(r) and r < MATERIAL_R)
                                                      or abs(bias) > MATERIAL_BIAS_SD * max(a.std(), 1e-12)))})
    return pd.DataFrame(rows), m


def relative(X: pd.DataFrame, y1: int) -> pd.DataFrame:
    """<f>_<y1> -> <f>_p1, <f>_<y1+1> -> <f>_p2, d<ix>_<yy1>_<yy2> -> d<ix>_p1_p2."""
    y2 = y1 + 1
    names = {}
    for c in X.columns:
        n = c
        if c.endswith(f"_{y1 % 100:02d}_{y2 % 100:02d}"):
            n = c[: -6] + "_p1_p2"
        elif c.endswith(f"_{y1}"):
            n = c[: -5] + "_p1"
        elif c.endswith(f"_{y2}"):
            n = c[: -5] + "_p2"
        names[c] = n
    return X.rename(columns=names)


def fold_data(raw: pd.DataFrame, years) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """Predictor-relative features and proxy labels for one (base, final) label pair. Cleaning (the cloud-residue
    flag uses each point's median NDVI) and labels see data up to ``final`` only; features up to ``final - 1``."""
    from .features import classification_features, clean
    from .labels import derive_labels
    base, final = years
    df = clean(raw[raw.year <= final])
    with label_years(base, final):
        lab, info = derive_labels(df)
        X = classification_features(df[df.year <= final - 1])
    return relative(X, final - 2), lab, info


def static_features(points: pd.DataFrame) -> pd.DataFrame:
    from .drainage_features import point_features
    return point_features(points)


def spread_features(train: pd.DataFrame, query: pd.DataFrame) -> pd.DataFrame:
    """Neighbourhood at-risk context of ``query`` points from the labelled ``train`` points (never the same
    point). Both frames: point_id, lon, lat; ``train`` also y."""
    import geopandas as gpd

    from .spread import neighbour_features

    def utm(f):
        g = gpd.GeoSeries(gpd.points_from_xy(f.lon, f.lat), crs=C.WGS84).to_crs(C.UTM)
        return np.column_stack([g.x, g.y])
    same = query.point_id.to_numpy()[:, None] == train.point_id.to_numpy()[None, :]
    nb = neighbour_features(utm(train), train.y.to_numpy(), utm(query), exclude=same)
    nb.index = pd.Index(query.point_id, name="point_id")
    return nb


def design(X: pd.DataFrame, lab: pd.DataFrame, variant: str, static: pd.DataFrame | None,
           train_lab: pd.DataFrame | None = None) -> tuple[pd.DataFrame, np.ndarray, pd.DataFrame]:
    """Feature matrix, at-risk target and point frame for the canopy points of one fold and variant.

    ``train_lab`` (point_id, lon, lat, y) is the source of the spread features; None = this fold's own labels
    (training: every point sees the others' labels, not its own)."""
    L = lab[lab["class"] != "Non-canopy"].set_index("point_id")
    data = X.join(L[["lon", "lat", "class"]], how="inner")
    y = data["class"].isin(["Stressed", "Suspected YLD"]).astype(int).to_numpy()
    pts = data[["lon", "lat"]].reset_index()
    Xv = data[list(X.columns)]
    if variant in ("hydro", "hydro_spread"):
        Xv = Xv.join(static, how="left")
    if variant in ("spread", "hydro_spread"):
        src = train_lab if train_lab is not None else pts.assign(y=y)
        Xv = Xv.join(spread_features(src, pts))
    return Xv, y, pts.assign(y=y)


def fit(Xv: pd.DataFrame, y: np.ndarray, pts: pd.DataFrame, n_jobs: int = 4) -> dict:
    """Final models on all training points, tuned with spatial GroupKFold (as models.run_classification)."""
    from sklearn.base import clone
    from sklearn.model_selection import GridSearchCV, GroupKFold

    from .models import _fit_params, classifier_pipelines, spatial_groups
    groups = spatial_groups(pts[["lon", "lat"]].to_numpy())
    out = {}
    for name, (pipe, grid) in classifier_pipelines().items():
        gs = GridSearchCV(clone(pipe), grid, scoring="f1_macro", cv=GroupKFold(n_splits=C.N_SPATIAL_GROUPS),
                          n_jobs=n_jobs)
        gs.fit(Xv, y, groups=groups, **_fit_params(name, y))
        out[name] = gs.best_estimator_
    return out


def evaluate(models: dict, Xt: pd.DataFrame, yt: np.ndarray, ids, variant: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    from sklearn.metrics import brier_score_loss

    from .models import classification_metrics
    rows, preds = [], []
    for name, m in models.items():
        prob = m.predict_proba(Xt)[:, 1]
        pred = m.predict(Xt)
        rows.append({"variant": variant, "model": name, "setting": "temporal hold-out (labels 2024->2026)",
                     "n_test": len(yt), "n_atrisk": int(yt.sum()), **classification_metrics(yt, pred, prob),
                     "Brier": float(brier_score_loss(yt, prob))})
        preds.append(pd.DataFrame({"variant": variant, "model": name, "repeat": 0, "point_id": list(ids),
                                   "y_true": yt, "y_pred": pred, "prob_atrisk": prob}))
    return pd.DataFrame(rows), pd.concat(preds, ignore_index=True)


def bootstrap_ci(pred: pd.DataFrame, metric: str, n_boot: int = N_BOOT, seed: int = C.SEED) -> tuple[float, float]:
    from .experiments import _metric
    y, p = pred.y_true.to_numpy(), pred.y_pred.to_numpy()
    rng = np.random.default_rng(seed)
    draws = [_metric(metric, y[i], p[i]) for i in (rng.integers(0, len(y), len(y)) for _ in range(n_boot))]
    return float(np.quantile(draws, 0.025)), float(np.quantile(draws, 0.975))


def label_stability(l1: pd.DataFrame, l2: pd.DataFrame) -> pd.DataFrame:
    m = l1[["point_id", "class"]].merge(l2[["point_id", "class"]], on="point_id", suffixes=("_2025", "_2026"))
    order = [*C.CLASS_ORDER, "Non-canopy"]
    tab = pd.crosstab(pd.Categorical(m.class_2025, order), pd.Categorical(m.class_2026, order), dropna=False)
    tab.index.name, tab.columns.name = "class_2025", "class_2026"
    return tab


# ----------------------------------------------------------------------------- run
def run(L=None, extent=None, n_jobs: int = 4, log=print) -> dict:
    """Consistency check, T1/T2, exploratory variants, label stability, figures, map and report."""
    import joblib

    from .experiments import paired_bootstrap
    from .extract import load_points
    from .features import clean
    if not C.HAS_POINTS:
        raise ValueError("temporal validation needs the GEE sample points (Sringeri only)")
    for k in ("tables", "figures", "models", "maps"):
        out_dir(k).mkdir(parents=True, exist_ok=True)
    gee = load_points()
    pc_raw = pc_points()
    have = set(pc_raw.date.dt.strftime("%Y-%m"))
    need = {f"{y}-{m:02d}" for y in range(2023, 2027) for m in C.DRY_MONTHS}
    if missing := sorted(need - have):
        raise FileNotFoundError(f"PC point table lacks dry-season months {missing} (run pcpoints.build)")
    cons, merged = consistency(gee, pc_raw)
    cons.to_csv(out_dir("tables") / "pc_vs_gee_consistency.csv", index=False)
    res = {"consistency": cons, "merged": merged}
    if cons.material.any():
        bad = ", ".join(cons.loc[cons.material, "variable"])
        log(f"  PC and GEE disagree materially for {bad}: temporal validation stopped (see pc_vs_gee_consistency)")
        res["stopped"] = bad
        res["report"] = write_report(res)
        return res
    df = clean(pc_raw)                        # all years: weather of the 2026 map only
    X1, lab1, info1 = fold_data(pc_raw, TRAIN_YEARS)
    X2, lab2, info2 = fold_data(pc_raw, TEST_YEARS)
    static = static_features(gee)
    lab1.to_csv(out_dir("tables") / "labels_2023_2025_pc.csv", index=False)
    lab2.to_csv(out_dir("tables") / "labels_2024_2026_pc.csv", index=False)
    stab = label_stability(lab1, lab2)
    stab.to_csv(out_dir("tables") / "label_stability.csv")
    metrics, preds, models_all = [], [], {}
    for v in VARIANTS:
        Xtr, ytr, ptr = design(X1, lab1, v, static)
        Xte, yte, pte = design(X2, lab2, v, static, train_lab=ptr)
        Xte = Xte[list(Xtr.columns)]
        log(f"  temporal {v}: train {len(ytr)} points ({ytr.sum()} at risk), test {len(yte)} ({yte.sum()} at risk), "
            f"{Xtr.shape[1]} features")
        models = fit(Xtr, ytr, ptr, n_jobs)
        models_all[v] = models
        joblib.dump({"models": models, "features": list(Xtr.columns), "train_years": TRAIN_YEARS,
                     "test_years": TEST_YEARS, "source": "Planetary Computer point table + ERA5"},
                    out_dir("models") / f"temporal_{v}.joblib")
        m, p = evaluate(models, Xte, yte, pte.point_id, v)
        for metric in ("Kappa", "Recall_atrisk"):
            lo, hi = zip(*[bootstrap_ci(p[p.model.eq(n)], metric) for n in m.model])
            m[f"{metric}_ci_low"], m[f"{metric}_ci_high"] = lo, hi
        metrics.append(m)
        preds.append(p)
        # spatial CV inside the training year, same features and points (context for the temporal drop)
        from .models import run_classification
        from .experiments import spread_hook
        hook = spread_hook() if v in ("spread", "hydro_spread") else None
        Xcv = Xtr.drop(columns=[c for c in Xtr if c.startswith("nb_")])
        Xcv.index = ptr.point_id
        cv = run_classification(Xcv, lab1, C.CV_REPEATS, n_jobs=n_jobs, fit_final=False, fold_features=hook)
        s = cv["summary"]
        metrics.append(pd.DataFrame({"variant": v, "model": s.model, "setting": "spatial CV (labels 2023->2025)",
                                     "n_test": s.n_points, "n_atrisk": s.n_atrisk, "OA": s.OA_mean,
                                     "Kappa": s.Kappa_mean, "F1_macro": s.F1_macro_mean,
                                     "Recall_atrisk": s.Recall_atrisk_mean, "ROC_AUC": s.get("ROC_AUC_mean")}))
    metrics = pd.concat(metrics, ignore_index=True)
    preds = pd.concat(preds, ignore_index=True)
    metrics.to_csv(out_dir("tables") / "temporal_metrics.csv", index=False)
    preds.to_csv(out_dir("tables") / "temporal_predictions.csv", index=False)
    base = preds[preds.variant.eq("baseline")]
    boots = [{**paired_bootstrap(base, preds[preds.variant.eq(v)], model, metric), "variant": v}
             for v in VARIANTS if v != "baseline" for model in models_all[v] for metric in ("Kappa", "Recall_atrisk")]
    boots = pd.DataFrame(boots)
    boots.to_csv(out_dir("tables") / "temporal_variant_bootstrap.csv", index=False)
    res.update(metrics=metrics, preds=preds, boots=boots, stability=stab, labels=(lab1, lab2),
               info=(info1, info2), models=models_all, X=(X1, X2))
    figs = [pc_vs_gee_scatter(merged, cons), temporal_metric_figure(metrics), stability_figure(stab)]
    if L is not None:
        figs.append(priority_map_2026(L, extent, df, models_all["baseline"]["RandomForest"],
                                      [c for c in X1.columns], lab2, gee))
    res["paths"] = [f for f in figs if f is not None]
    res["report"] = write_report(res)
    return res


# ----------------------------------------------------------------------------- figures and map
def pc_vs_gee_scatter(m: pd.DataFrame, cons: pd.DataFrame) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    vs = ["NDVI", "NDRE", "NDMI", "B4", "B8", "B11"]
    fig, axes = plt.subplots(2, 3, figsize=(11.5, 7.4))
    c = cons.set_index("variable")
    for ax, v in zip(axes.flat, vs):
        a, b = m[f"{v}_gee"], m[f"{v}_pc"]
        ax.scatter(a, b, s=6, alpha=0.45, color=S.SERIES[0], linewidths=0)
        lo, hi = np.nanpercentile(np.r_[a, b], [0.5, 99.5])
        ax.plot([lo, hi], [lo, hi], color=S.MUTED, lw=1, ls="--")
        ax.set_xlim(lo, hi)
        ax.set_ylim(lo, hi)
        ax.set_aspect("equal")
        r = c.loc[v]
        ax.set_title(f"{v}: r = {r.r:.2f}, bias {r.bias_pc_minus_gee:+.3f}", fontsize=10, loc="left")
        ax.set_xlabel("GEE export")
        ax.set_ylabel("Planetary Computer")
    fig.suptitle(f"Point-month values from the two Sentinel-2 sources, 2023-2025, {C.TALUK_NAME}", x=0.01,
                 ha="left", fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.04, 1, 0.96))
    S.note(fig, "Same points and months; PC = median of the clear SCL-masked observations of the nearest 10 m pixel "
                "(4 clearest dates per month). Dashed: 1:1.")
    return save(fig, out_dir("figures"), "pc_vs_gee_scatter")


def temporal_metric_figure(metrics: pd.DataFrame) -> Path:
    """Kappa and at-risk recall per model and variant: spatial CV (training year) vs temporal hold-out, two
    aligned panels sharing the y axis."""
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    models = [m for m in S.MODEL_ORDER if m in set(metrics.model)]
    rows = [(v, m) for v in VARIANTS for m in models]
    fig, axes = plt.subplots(1, 2, figsize=(11.5, 0.42 * len(rows) + 1.8), sharey=True)
    ypos = np.arange(len(rows))[::-1]
    settings = {"spatial CV (labels 2023->2025)": ("o", S.MUTED), "temporal hold-out (labels 2024->2026)":
                ("D", S.SERIES[0])}
    for ax, metric, label in ((axes[0], "Kappa", "Cohen's kappa"), (axes[1], "Recall_atrisk", "At-risk recall")):
        for (setting, (mk, col)) in settings.items():
            sub = metrics[metrics.setting.eq(setting)].set_index(["variant", "model"])
            for y, key in zip(ypos, rows):
                if key not in sub.index:
                    continue
                r = sub.loc[key]
                ax.scatter(r[metric], y, marker=mk, color=col, s=36, zorder=3,
                           label=setting if key == rows[0] else None)
                lo, hi = r.get(f"{metric}_ci_low"), r.get(f"{metric}_ci_high")
                if pd.notna(lo):
                    ax.plot([lo, hi], [y, y], color=col, lw=1.2, zorder=2)
        ax.axvline(0, color=S.AXIS, lw=0.8)
        ax.set_xlabel(label)
        ax.grid(axis="x", color=S.GRID)
    axes[0].set_yticks(ypos, [f"{v} / {m}" for v, m in rows])
    for k in range(1, len(VARIANTS)):
        for ax in axes:
            ax.axhline(ypos[k * len(models)] + 0.5, color=S.GRID, lw=0.8)
    axes[1].legend(loc="lower right", fontsize=8.5)
    fig.suptitle(f"Does the classifier carry over to the next outcome year? {C.TALUK_NAME}", x=0.01, ha="left",
                 fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    S.note(fig, "Temporal: trained on predictors 2023-24 / labels 2023->2025, tested on predictors 2024-25 / labels "
                "2024->2026, same points; bars = 95 % point-bootstrap intervals. Spatial CV: mean of 5 repeats.")
    return save(fig, out_dir("figures"), "temporal_metric_comparison")


def stability_figure(tab: pd.DataFrame) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    fig, ax = plt.subplots(figsize=(6.8, 5.6))
    a = tab.to_numpy()
    ax.imshow(a, cmap=S.SEQ_BLUE, vmin=0, vmax=max(a.max(), 1))
    for i in range(a.shape[0]):
        for j in range(a.shape[1]):
            ax.text(j, i, int(a[i, j]), ha="center", va="center", fontsize=11,
                    color="white" if a[i, j] > a.max() * 0.55 else S.INK)
    ax.set_xticks(range(a.shape[1]), tab.columns, rotation=20)
    ax.set_yticks(range(a.shape[0]), tab.index)
    ax.set_xlabel("Proxy class, labels 2024 -> 2026")
    ax.set_ylabel("Proxy class, labels 2023 -> 2025")
    agree = np.trace(a) / a.sum() if a.sum() else np.nan
    ax.set_title(f"Same class in both years: {agree:.0%} of points", fontsize=10, loc="left")
    fig.suptitle(f"Label stability between outcome years, {C.TALUK_NAME}", x=0.01, ha="left", fontsize=13,
                 weight="bold")
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    S.note(fig, "Both from the Planetary Computer point table; each label compares a year with the year two before.")
    return save(fig, out_dir("figures"), "label_stability_matrix")


def priority_map_2026(L, extent, df, model, feats, lab2, gee) -> Path | None:
    """map_08 for the 2026 outcome year: the Random Forest trained on 2023 -> 2025 applied to the 2024-25
    composites (arecanut only), within-taluk priority bands."""
    import geopandas as gpd
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from . import maps as M
    from . import style as S
    from .features import season_summary
    from .msmaps import save
    from .plantation import CLASS_IDS
    y1, y2 = TEST_YEARS[1] - 2, TEST_YEARS[1] - 1
    stacks = {y: C.IMAGERY / f"s2_{y}_dry.tif" for y in (y1, y2)}
    if not all(p.exists() for p in stacks.values()):
        return None
    from .msmaps import read
    cls, _ = read(C.IMAGERY / "landcover_final.tif")
    areca = np.nan_to_num(cls) == CLASS_IDS["Arecanut"]
    g = gpd.GeoDataFrame(gee.drop_duplicates("point_id").set_index("point_id"),
                         geometry=gpd.points_from_xy(gee.drop_duplicates("point_id").lon,
                                                     gee.drop_duplicates("point_id").lat), crs=C.WGS84).to_crs(C.UTM)
    pts_utm = np.c_[g.geometry.x, g.geometry.y]
    wx = {y: season_summary(df, y, months=C.DRY_MONTHS)[C.WEATHER_COLS].reindex(g.index) for y in stacks}
    X, valid, meta, inside = M.raster_feature_frame(stacks, wx, pts_utm, L, 2, mask10=areca)
    X = relative(X, y1)
    missing = [f for f in feats if f not in X]
    if missing:
        raise ValueError(f"pixel frame lacks {missing}")
    prob = np.concatenate([model.predict_proba(X[feats].iloc[i:i + 200_000])[:, 1]
                           for i in range(0, len(X), 200_000)])
    band = M.priority_bands(prob)
    pr = np.full(meta["shape"][0] * meta["shape"][1], np.nan, "float32")
    pr[valid] = band
    pr = pr.reshape(meta["shape"])
    grid = np.full(meta["shape"][0] * meta["shape"][1], np.nan, "float32")
    grid[valid] = prob
    import rasterio
    with rasterio.open(C.IMAGERY / "risk_probability_RandomForest_temporal2026.tif", "w", driver="GTiff",
                       height=meta["shape"][0], width=meta["shape"][1], count=1, dtype="float32", crs=meta["crs"],
                       transform=meta["transform"], nodata=np.nan, compress="deflate") as dst:
        dst.write(grid.reshape(meta["shape"]), 1)
        dst.set_band_description(1, f"P(At-risk) RandomForest, outcome 2026; {C.PROXY_NOTE}")
    pix = abs(meta["transform"].a * meta["transform"].e) / 1e4
    cols = ["#b5302f", "#eb6834", "#fbe3d9"]
    fig, (ax,), inset, lax = M.map_figure(1, f"YLD field-check priority for the 2026 outcome year, {C.TALUK_NAME}",
                                         f"Random Forest trained on labels 2023->2025, applied to the {y1}-{y2} "
                                         "dry-season composites; percentile rank among arecanut pixels")
    ax.set_facecolor("#f0efec")
    b = rasterio.transform.array_bounds(meta["shape"][0], meta["shape"][1], meta["transform"])
    ax.imshow(pr, extent=[b[0], b[2], b[1], b[3]], cmap=ListedColormap(cols), vmin=-0.5, vmax=2.5,
              interpolation="nearest")
    lab = lab2[lab2["class"] != "Non-canopy"].copy()
    gl = M._points_gdf(lab)
    for c in C.CLASS_ORDER:
        sub = gl[gl["class"] == c]
        if len(sub):
            sub.plot(ax=ax, color=C.CLASS_COLORS[c], marker=C.CLASS_MARKERS[c], markersize=40, edgecolor=S.INK,
                     linewidth=0.6, zorder=8)
    M.finish_frame(ax, L, extent)
    M.add_locator(inset, L, extent)
    h = [Patch(facecolor=c, edgecolor="none", label=f"{lab_}: {(band == i).sum() * pix:,.0f} ha")
         for i, (c, (_, _, lab_)) in enumerate(zip(cols, C.PRIORITY_BANDS))]
    h.append(Patch(facecolor="#f0efec", edgecolor=S.AXIS, label="Not arecanut / outside"))
    h += M._class_legend(C.CLASS_ORDER)
    lax.legend(handles=h + M.boundary_legend_handles(), loc="upper left",
               title="Priority band and 2026 proxy points", alignment="left", fontsize=8.5)
    S.note(fig, C.PROXY_NOTE + ". Points: proxy classes for labels 2024->2026 (Planetary Computer point table).")
    return save(fig, out_dir("maps"), "map_08_risk_priority_rf_2026")


# ----------------------------------------------------------------------------- report
def write_report(res: dict) -> Path:
    cons = res["consistency"]
    lines = [f"# Temporal validation: second outcome year ({C.TALUK_NAME})", "",
             "Improvements round, Phase A. Proxy labels (weather-adjusted NDRE decline over two years), not field "
             "diagnoses. Source: Sentinel-2 L2A point-month table from Microsoft Planetary Computer at the 100 GEE "
             "point coordinates (`data/raw/sringeri_points_pc.csv`) with ERA5 weather (Open-Meteo); the GEE export "
             "is used only for the consistency check below.", ""]
    if "stopped" in res:
        lines += [f"**Stopped:** the two sources disagree materially for {res['stopped']} (r < {MATERIAL_R} or "
                  f"|bias| > {MATERIAL_BIAS_SD} SD). Temporal validation was not run.", ""]
    if "metrics" in res:
        m = res["metrics"]
        t = m[m.setting.str.startswith("temporal")]
        prim = t[t.variant.eq("baseline")][["model", "n_test", "n_atrisk", "Kappa", "Kappa_ci_low", "Kappa_ci_high",
                                            "Recall_atrisk", "Recall_atrisk_ci_low", "Recall_atrisk_ci_high"]]
        lines += ["## Primary results", "",
                  "**T1: temporal hold-out kappa and at-risk recall** (train: predictors 2023-24, labels 2023->2025; "
                  "test: predictors 2024-25, labels 2024->2026; same points; 95 % point-bootstrap intervals).", "",
                  prim.round(3).to_markdown(index=False), ""]
        b = res["boots"]
        t2 = b[b.variant.eq(PRIMARY_VARIANT)][["model", "metric", "delta", "ci_low", "ci_high", "n_points"]]
        lines += [f"**T2: change in T1 from the drainage + spread features** (`{PRIMARY_VARIANT}` minus baseline, "
                  "paired point bootstrap on the same test points; descriptive, not a significance test).", "",
                  t2.round(3).to_markdown(index=False), ""]
        lines += ["## Exploratory", "", "All variants, both settings:", "",
                  m[["variant", "model", "setting", "OA", "Kappa", "F1_macro", "Recall_atrisk", "ROC_AUC", "Brier"]]
                  .round(3).to_markdown(index=False), "",
                  "Paired differences for every variant:", "",
                  b[["variant", "model", "metric", "delta", "ci_low", "ci_high"]].round(3).to_markdown(index=False),
                  "", "### Label stability", "",
                  res["stability"].to_markdown(), "",
                  "Rows: class from labels 2023->2025; columns: class from labels 2024->2026. The two labels share "
                  "a year (2024 is the predictor/label boundary), so they are not independent. Figure: "
                  "`figures/label_stability_matrix.png`.", ""]
        i1, i2 = res["info"]
        lines += [f"Class counts: 2023->2025 {i1['class_counts']}; 2024->2026 {i2['class_counts']}.", ""]
    lines += ["## Planetary Computer vs GEE (2023-2025)", "", cons.round(4).to_markdown(index=False), "",
              f"Material = spectral variable with r < {MATERIAL_R} or |bias| > {MATERIAL_BIAS_SD} GEE SDs. Figure: "
              "`figures/pc_vs_gee_scatter.png`.", "",
              "## Notes", "",
              "- One source per experiment: both folds use the Planetary Computer table; the published GEE results "
              "are unchanged.",
              "- The training labels are derived from data up to 2025 only; the 2026 test labels use all data.",
              "- Spread features of a test point come from the 2025 training labels of the other points.",
              "- Predictor-relative names (`_p1`, `_p2`, `_p1_p2`) let the 2023-24 model score 2024-25 predictors.",
              "- 2026 has data up to November; the label season (Jan-May, Oct-Dec) lacks December 2026.", ""]
    p = out_dir() / "report.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines))
    return p
