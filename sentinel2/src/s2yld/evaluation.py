"""Evaluation upgrades (Improvements, Phase F): variogram-based CV blocks, a logistic baseline, calibration and
uncertainty.

- Variogram: empirical semivariance of the at-risk target, dNDRE_adj and the top features at the labelled points
  (distance bins, Matheron estimator), with a spherical model fitted by least squares; the range sets the CV block
  size (``--cv-blocks range``; the default ``kmeans`` keeps the published folds). Both blockings are reported.
- Logistic regression (standardised, L2, balanced) beside RF/SVM/AdaBoost here only; the published model set is
  unchanged.
- Calibration: reliability diagrams and Brier scores for every model from the out-of-fold probabilities;
  isotonic calibration fitted inside each CV training fold (inner spatial OOF probabilities), never on test points.
- Uncertainty: per-pixel SD of P(at-risk) across the three models and across the five fold refits of the Random
  Forest, plus the predictive entropy of the mean probability; maps 20 (uncertainty) and 21 (priority x uncertainty).

Outputs: outputs/evaluation/<taluk>/{maps,figures,tables,report.md}. Sringeri only (labelled points).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

N_BINS = 12
TOP_FEATURES = 5
MIN_BLOCKS_PER_FOLD = 2


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "evaluation" / C.AOI
    return base / kind if kind else base


# ----------------------------------------------------------------------------- variogram
def empirical_variogram(xy: np.ndarray, v: np.ndarray, n_bins: int = N_BINS, max_dist: float | None = None
                        ) -> pd.DataFrame:
    """Matheron semivariance per distance bin (pairs within half the maximum distance by default)."""
    from scipy.spatial.distance import pdist
    ok = np.isfinite(v)
    xy, v = xy[ok], np.asarray(v, float)[ok]
    d = pdist(xy)
    g = 0.5 * pdist(v[:, None], "sqeuclidean")
    max_dist = max_dist or d.max() / 2
    edges = np.linspace(0, max_dist, n_bins + 1)
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        sel = (d > lo) & (d <= hi)
        if sel.sum() >= 10:
            rows.append({"lag_m": float(d[sel].mean()), "gamma": float(g[sel].mean()), "n_pairs": int(sel.sum())})
    return pd.DataFrame(rows)


def spherical(h, nugget, psill, rng):
    h = np.asarray(h, float)
    s = np.where(h < rng, 1.5 * h / rng - 0.5 * (h / rng) ** 3, 1.0)
    return nugget + psill * s


def fit_spherical(vg: pd.DataFrame) -> dict:
    """Weighted (by pair count) least-squares spherical fit; range capped at the largest lag."""
    from scipy.optimize import curve_fit
    if len(vg) < 4:
        return {"nugget": np.nan, "psill": np.nan, "range_m": np.nan, "converged": False}
    h, g, w = vg.lag_m.to_numpy(), vg.gamma.to_numpy(), vg.n_pairs.to_numpy()
    p0 = [g.min(), max(g.max() - g.min(), 1e-12), h.max() / 2]
    try:
        p, _ = curve_fit(spherical, h, g, p0=p0, sigma=1 / np.sqrt(w), maxfev=20000,
                         bounds=([0, 0, h.min()], [np.inf, np.inf, h.max()]))
        return {"nugget": float(p[0]), "psill": float(p[1]), "range_m": float(p[2]), "converged": True}
    except RuntimeError:
        return {"nugget": np.nan, "psill": np.nan, "range_m": np.nan, "converged": False}


def grid_blocks(xy: np.ndarray, size_m: float) -> np.ndarray:
    """Square blocks of ``size_m`` aligned to the minimum corner; ids renumbered 0..n-1."""
    ij = np.floor((xy - xy.min(0)) / size_m).astype(int)
    _, ids = np.unique(ij[:, 0] * 100_000 + ij[:, 1], return_inverse=True)
    return ids


def range_blocks(labels: pd.DataFrame, size_m: float | None = None) -> pd.Series:
    """Grid-block id per labelled canopy point (index point_id) for ``--cv-blocks range``. ``size_m`` defaults to
    the block size the evaluation step chose (tables/variogram_fits.csv); the grid is aligned exactly as there."""
    import geopandas as gpd
    if size_m is None:
        fp = out_dir("tables") / "variogram_fits.csv"
        if not fp.exists():
            raise FileNotFoundError(f"{fp} missing: run evaluation.run (Phase F) before --cv-blocks range")
        size_m = float(pd.read_csv(fp).block_size_m.iloc[0])
    if not np.isfinite(size_m) or size_m <= 0:
        raise ValueError("no usable variogram block size")
    lab = labels[labels["class"] != "Non-canopy"].drop_duplicates("point_id")
    g = gpd.GeoSeries(gpd.points_from_xy(lab.lon, lab.lat), crs=C.WGS84).to_crs(C.UTM)
    return pd.Series(grid_blocks(np.column_stack([g.x, g.y]), size_m), index=lab.point_id.to_numpy(), name="block")


def block_size(ranges: list[float], xy: np.ndarray, k: int = C.N_SPATIAL_GROUPS) -> tuple[float, str]:
    """The largest finite range, shrunk (by 10 % steps) until there are >= MIN_BLOCKS_PER_FOLD blocks per fold."""
    r = [x for x in ranges if np.isfinite(x)]
    if not r:
        return np.nan, "no range could be estimated"
    size = max(r)
    note = "largest variogram range"
    while len(np.unique(grid_blocks(xy, size))) < MIN_BLOCKS_PER_FOLD * k:
        size *= 0.9
        note = f"largest range shrunk to leave >= {MIN_BLOCKS_PER_FOLD} blocks per fold"
    return float(size), note


# ----------------------------------------------------------------------------- calibration and uncertainty
def reliability(y: np.ndarray, p: np.ndarray, n_bins: int = 8) -> pd.DataFrame:
    edges = np.linspace(0, 1, n_bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1]), 0, n_bins - 1)
    rows = []
    for b in range(n_bins):
        s = idx == b
        if s.any():
            rows.append({"bin": b, "p_mean": float(p[s].mean()), "observed": float(y[s].mean()), "n": int(s.sum())})
    return pd.DataFrame(rows)


def entropy(p: np.ndarray) -> np.ndarray:
    q = np.clip(p, 1e-9, 1 - 1e-9)
    return -(q * np.log2(q) + (1 - q) * np.log2(1 - q))


def bivariate_class(priority: np.ndarray, unc: np.ndarray, unc_cuts) -> np.ndarray:
    """3 x 3 class index: priority band (0 top .. 2 rest) x uncertainty tercile (0 low .. 2 high); -1 = none."""
    t = np.digitize(unc, unc_cuts)
    return np.where((priority >= 0) & np.isfinite(unc), priority * 3 + t, -1)


def logistic_pipeline():
    """Standardised L2 logistic regression with balanced class weights, same imputation/filter/selection steps."""
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    from .models import CorrelationFilter, _selector
    pipe = Pipeline([("impute", SimpleImputer(strategy="median")), ("corr", CorrelationFilter()),
                     ("select", _selector()), ("scale", StandardScaler()),
                     ("model", LogisticRegression(class_weight="balanced", max_iter=2000))])
    return pipe, {"model__C": [0.03, 0.1, 0.3, 1.0, 3.0]}


# ----------------------------------------------------------------------------- run
def run(L=None, extent=None, repeats: int = C.CV_REPEATS, n_jobs: int = 4, log=print) -> dict:
    import geopandas as gpd

    from .models import run_classification
    if not C.HAS_POINTS:
        raise ValueError("evaluation needs the labelled points (Sringeri only)")
    for k in ("tables", "figures", "maps"):
        out_dir(k).mkdir(parents=True, exist_ok=True)
    X = pd.read_csv(C.TABLES / "classification_features.csv", index_col="point_id")
    labels = pd.read_csv(C.TABLES / "labels.csv")
    lab = labels[labels["class"] != "Non-canopy"].set_index("point_id").loc[lambda d: d.index.isin(X.index)]
    g = gpd.GeoSeries(gpd.points_from_xy(lab.lon, lab.lat), crs=C.WGS84).to_crs(C.UTM)
    xy = np.column_stack([g.x, g.y])
    y = lab["class"].isin(["Stressed", "Suspected YLD"]).astype(float).to_numpy()

    # 1. variograms
    imp = pd.read_csv(C.TABLES / "classification_permutation_importance.csv", index_col=0)["RandomForest"]
    top = [f for f in imp.sort_values(ascending=False).index if f in X][:TOP_FEATURES]
    series = {"at_risk (target)": y, "dNDRE_adj": lab["dNDRE_adj"].to_numpy(float)}
    series.update({f: X.loc[lab.index, f].to_numpy(float) for f in top})
    vgs, fits = {}, []
    for name, v in series.items():
        vg = empirical_variogram(xy, v)
        vgs[name] = vg
        fits.append({"variable": name, **fit_spherical(vg), "n_points": int(np.isfinite(v).sum())})
    fits = pd.DataFrame(fits)
    pd.concat([vg.assign(variable=k) for k, vg in vgs.items()]).to_csv(out_dir("tables") / "variogram_bins.csv",
                                                                         index=False)
    size, note = block_size(fits.range_m.tolist(), xy)
    fits["block_size_m"], fits["block_size_rule"] = size, note
    fits.to_csv(out_dir("tables") / "variogram_fits.csv", index=False)
    log(f"  variogram ranges: {fits.set_index('variable').range_m.round(0).to_dict()}; block size {size:.0f} m ({note})")

    # 2. blocking comparison with the logistic baseline (same folds for every model within a blocking)
    extra = {"Logistic": logistic_pipeline()}
    blocks = range_blocks(labels, size)
    res_k = run_classification(X, labels, repeats, n_jobs=n_jobs, fit_final=False, extra_models=extra)
    res_r = run_classification(X, labels, repeats, n_jobs=n_jobs, fit_final=False, extra_models=extra,
                               blocks=blocks)
    rows = [r["summary"].assign(blocking=b) for b, r in (("kmeans (published)", res_k),
                                                          (f"range grid {size / 1000:.1f} km", res_r))]
    blk = pd.concat(rows, ignore_index=True)
    blk.to_csv(out_dir("tables") / "blocking_comparison.csv", index=False)

    # 3. calibration: reliability + Brier from the out-of-fold probabilities; isotonic inside training folds
    res_c = run_classification(X, labels, repeats, n_jobs=n_jobs, fit_final=False, extra_models=extra,
                               calibrate="isotonic")
    cal_rows, rel = [], []
    for setting, r in (("uncalibrated", res_k), ("isotonic (training folds)", res_c)):
        for m, o in r["oof"].groupby("model"):
            cal_rows.append({"model": m, "setting": setting, "Brier": float(np.mean((o.prob_atrisk - o.y_true) ** 2)),
                             "Kappa_mean": float(r["summary"].set_index("model").loc[m, "Kappa_mean"])})
            rel.append(reliability(o.y_true.to_numpy(), o.prob_atrisk.to_numpy()).assign(model=m, setting=setting))
    cal = pd.DataFrame(cal_rows)
    cal.to_csv(out_dir("tables") / "calibration.csv", index=False)
    rel = pd.concat(rel, ignore_index=True)
    rel.to_csv(out_dir("tables") / "reliability_bins.csv", index=False)
    res = {"fits": fits, "vgs": vgs, "blocking": blk, "calibration": cal, "reliability": rel, "block_size": size}
    paths = [variogram_figure(vgs, fits), blocking_figure(blk), reliability_figure(rel, cal)]

    # 4. uncertainty
    if L is not None:
        unc = uncertainty(X, labels, res_k, L, log)
        if unc is not None:
            res["uncertainty"] = unc["summary"]
            paths += uncertainty_maps(L, extent, unc)
    res["paths"] = [p for p in paths if p is not None]
    res["report"] = write_report(res)
    return res


def write_model_sd(paths: dict | None = None, out: Path | None = None) -> Path | None:
    """SD of P(at-risk) across the three published models as a GeoTIFF (``risk_sd_models.tif``, for QGIS)."""
    import rasterio
    paths = paths or {m: C.IMAGERY / f"risk_probability_{m}.tif" for m in ("RandomForest", "SVM", "AdaBoost")}
    if not all(Path(p).exists() for p in paths.values()):
        return None
    grids = []
    for p in paths.values():
        with rasterio.open(p) as src:
            grids.append(src.read(1).astype("float64"))
            profile = src.profile
    G = np.stack(grids)
    ok = np.isfinite(G).all(axis=0)
    sd = np.full(G.shape[1:], np.nan, dtype="float32")
    sd[ok] = G[:, ok].std(axis=0)
    out = out or C.IMAGERY / "risk_sd_models.tif"
    profile.update(dtype="float32", count=1, nodata=np.nan, compress="deflate")
    with rasterio.open(out, "w", **profile) as dst:
        dst.write(sd, 1)
        dst.set_band_description(1, "sd_p_atrisk_across_models")
        dst.update_tags(source="SD of P(at-risk) across RandomForest, SVM, AdaBoost (evaluation.write_model_sd)")
    return out


def uncertainty(X, labels, res_k, L, log=print) -> dict | None:
    """SD of P(at-risk) across the three published models and across RF refits on the five folds of repeat 0."""
    import rasterio
    from sklearn.base import clone
    from sklearn.model_selection import GridSearchCV, GroupKFold

    from . import maps as M
    from .extract import load_points
    from .features import clean, season_summary
    from .models import _fit_params, classifier_pipelines, spatial_folds
    paths = {m: C.IMAGERY / f"risk_probability_{m}.tif" for m in ("RandomForest", "SVM", "AdaBoost")}
    if not all(p.exists() for p in paths.values()):
        log("  uncertainty skipped: published risk rasters missing")
        return None
    grids, meta = [], None
    for p in paths.values():
        with rasterio.open(p) as src:
            grids.append(src.read(1).astype("float64"))
            meta = {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width)}
    G = np.stack(grids)
    sd_models = np.nanstd(G, axis=0)
    write_model_sd(paths)
    mean_p = np.nanmean(G, axis=0)
    ent = entropy(mean_p)
    # fold refits (Random Forest, repeat 0 folds, tuned within each training fold as in the CV)
    stacks = {y: C.IMAGERY / f"s2_{y}_dry.tif" for y in (C.BASELINE_YEAR, C.MID_YEAR)}
    pts = load_points()
    df = clean(pts)
    wx = {y: season_summary(df, y, months=C.DRY_MONTHS)[C.WEATHER_COLS] for y in stacks}
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        mask10 = src.read(1) == 1
    gpts = M._points_gdf(pts).set_index("point_id")
    wxo = {y: w.reindex(gpts.index) for y, w in wx.items()}
    F, valid, fmeta, _ = M.raster_feature_frame(stacks, wxo, np.c_[gpts.geometry.x, gpts.geometry.y], L, 2,
                                                mask10=mask10)
    F = F[list(X.columns)]
    lab = labels[labels["class"] != "Non-canopy"].set_index("point_id")
    data = X.join(lab[["lon", "lat", "class"]], how="inner")
    yv = data["class"].isin(["Stressed", "Suspected YLD"]).astype(int).to_numpy()
    folds, blocks = spatial_folds(data[["lon", "lat"]].to_numpy(), 1)
    pipe, grid = classifier_pipelines()["RandomForest"]
    probs = []
    for f in range(C.N_SPATIAL_GROUPS):
        tr = np.flatnonzero(folds[0] != f)
        gs = GridSearchCV(clone(pipe), grid, scoring="f1_macro", cv=GroupKFold(n_splits=3), n_jobs=4)
        gs.fit(data[list(X.columns)].iloc[tr], yv[tr], groups=blocks[tr], **_fit_params("RandomForest", yv[tr]))
        probs.append(np.concatenate([gs.predict_proba(F.iloc[i:i + 200_000])[:, 1]
                                     for i in range(0, len(F), 200_000)]))
    sd_f = np.full(fmeta["shape"][0] * fmeta["shape"][1], np.nan)
    sd_f[valid] = np.std(np.stack(probs), axis=0)
    sd_folds = sd_f.reshape(fmeta["shape"])
    rf = grids[0]
    ok = np.isfinite(rf)
    pr = np.full(rf.shape, -1)
    pr[ok] = M.priority_bands(rf[ok])
    summary = pd.DataFrame([{"layer": n, "median": float(np.nanmedian(a)), "p90": float(np.nanpercentile(a, 90))}
                            for n, a in (("sd_across_models", sd_models), ("sd_across_fold_refits", sd_folds),
                                         ("entropy_mean_p", ent))])
    summary.to_csv(out_dir("tables") / "uncertainty_summary.csv", index=False)
    return {"sd_models": sd_models, "sd_folds": sd_folds, "entropy": ent, "priority": pr, "meta": meta,
            "fmeta": fmeta, "summary": summary}


# ----------------------------------------------------------------------------- figures and maps
def variogram_figure(vgs: dict, fits: pd.DataFrame) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    n = len(vgs)
    ncol = 4
    nrow = int(np.ceil(n / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.2 * ncol, 2.7 * nrow + 0.9), squeeze=False)
    f = fits.set_index("variable")
    for ax, (name, vg) in zip(axes.flat, vgs.items()):
        ax.scatter(vg.lag_m / 1000, vg.gamma, s=np.clip(vg.n_pairs / 10, 8, 60), color=S.SERIES[0], zorder=3)
        r = f.loc[name]
        if r.converged:
            h = np.linspace(0, vg.lag_m.max(), 200)
            ax.plot(h / 1000, spherical(h, r.nugget, r.psill, r.range_m), color=S.INK_2, lw=1.4)
            ax.axvline(r.range_m / 1000, color=S.MUTED, ls="--", lw=1)
        ax.set_title(f"{name}\nrange {r.range_m / 1000:.1f} km" if np.isfinite(r.range_m) else name, fontsize=9,
                     loc="left")
        ax.set_xlabel("Lag (km)")
        ax.set_ylabel("Semivariance")
        ax.set_ylim(bottom=0)
    for ax in list(axes.flat)[n:]:
        ax.set_axis_off()
    size = fits.block_size_m.iloc[0]
    fig.suptitle(f"Empirical variograms at the labelled points, {C.TALUK_NAME}", x=0.01, ha="left", fontsize=13,
                 weight="bold")
    fig.tight_layout(rect=(0, 0.04, 1, 0.96))
    S.note(fig, f"Matheron estimator, {N_BINS} bins to half the maximum distance; spherical fit weighted by pairs "
                f"(dot size). CV block size from the ranges: {size / 1000:.1f} km.")
    return save(fig, out_dir("figures"), "variogram")


def blocking_figure(blk: pd.DataFrame) -> Path:
    """Kappa and at-risk recall per model under the two blockings (two aligned panels)."""
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    models = [m for m in S.MODEL_ORDER if m in set(blk.model)]
    settings = list(dict.fromkeys(blk.blocking))
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 0.55 * len(models) * len(settings) + 1.6), sharey=True)
    ypos = {}
    k = 0
    for m in models:
        for s in settings:
            ypos[(m, s)] = k
            k += 1
        k += 0.6
    cols = [S.MUTED, S.SERIES[0]]
    for ax, metric, label in ((axes[0], "Kappa", "Cohen's kappa"), (axes[1], "Recall_atrisk", "At-risk recall")):
        for (m, s), yv in ypos.items():
            r = blk[(blk.model == m) & (blk.blocking == s)].iloc[0]
            c = cols[settings.index(s)]
            ax.errorbar(r[f"{metric}_mean"], -yv, xerr=r[f"{metric}_std"], fmt="o", color=c, ms=6, capsize=3,
                        label=s if m == models[0] else None)
        ax.axvline(0, color=S.AXIS, lw=0.8)
        ax.set_xlabel(f"{label} (mean +/- SD over repeats)")
        ax.grid(axis="x", color=S.GRID)
    axes[0].set_yticks([-ypos[(m, settings[0])] - 0.5 for m in models], models)
    axes[1].legend(loc="lower right", fontsize=8.5)
    fig.suptitle(f"Spatial CV with k-means blocks vs variogram-range blocks, {C.TALUK_NAME}", x=0.01, ha="left",
                 fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.05, 1, 0.94))
    S.note(fig, "Same points, repeats and models; only the spatial blocks differ. Logistic = standardised L2 "
                "logistic regression, evaluated here only.")
    return save(fig, out_dir("figures"), "blocking_comparison")


def reliability_figure(rel: pd.DataFrame, cal: pd.DataFrame) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    models = [m for m in S.MODEL_ORDER if m in set(rel.model)]
    fig, axes = plt.subplots(1, len(models), figsize=(3.3 * len(models), 3.9), sharey=True)
    c = cal.set_index(["model", "setting"])
    for ax, m in zip(np.atleast_1d(axes), models):
        ax.plot([0, 1], [0, 1], color=S.AXIS, ls="--", lw=1)
        for s, col in (("uncalibrated", S.MUTED), ("isotonic (training folds)", S.SERIES[0])):
            r = rel[(rel.model == m) & (rel.setting == s)]
            ax.plot(r.p_mean, r.observed, "o-", color=col, ms=4, label=f"{s}: Brier {c.loc[(m, s), 'Brier']:.3f}")
        ax.set_title(m, fontsize=10, loc="left")
        ax.set_xlabel("Mean predicted P(at risk)")
        ax.set_xlim(0, 1)
        ax.set_ylim(0, 1)
        ax.set_aspect("equal")
        ax.legend(fontsize=7, loc="upper left")
    np.atleast_1d(axes)[0].set_ylabel("Observed at-risk share")
    fig.suptitle(f"Reliability of out-of-fold probabilities, {C.TALUK_NAME}", x=0.01, ha="left", fontsize=13,
                 weight="bold")
    fig.tight_layout(rect=(0, 0.1, 1, 0.92))
    S.note(fig, "Pooled over CV repeats, 8 probability bins. Isotonic calibration is fitted on inner spatial "
                "out-of-fold probabilities of each training fold, never on the test fold.")
    return save(fig, out_dir("figures"), "reliability_diagrams")


def uncertainty_maps(L, extent, u: dict) -> list[Path]:
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from . import maps as M
    from . import style as S
    from .msmaps import frame, save, set_note, show
    out = []
    fig, axes, inset, lax = M.map_figure(2, f"Uncertainty of the YLD risk map, {C.TALUK_NAME} arecanut",
                                         "SD of P(at-risk) across the three models (left) and across Random Forest "
                                         "refits on the five CV training folds (right)")
    vmax = float(np.nanpercentile(np.r_[u["sd_models"][np.isfinite(u["sd_models"])],
                                        u["sd_folds"][np.isfinite(u["sd_folds"])]], 98))
    for ax in axes:
        ax.set_facecolor("#f0efec")
    im = show(axes[0], u["sd_models"], u["meta"], cmap=S.SEQ_BLUE, vmin=0, vmax=vmax)
    show(axes[1], u["sd_folds"], u["fmeta"], cmap=S.SEQ_BLUE, vmin=0, vmax=vmax)
    frame(fig, axes, inset, lax, L, extent, ["Across models", "Across fold refits"], cbar=im,
          cbar_label="SD of P(at-risk)",
          handles=[Patch(facecolor="#f0efec", edgecolor=S.AXIS, label="Not arecanut / outside")])
    set_note(fig, C.PROXY_NOTE + ". 20 m; arecanut pixels of the published map.")
    out.append(save(fig, out_dir("maps"), "map_20_risk_uncertainty"))

    unc = u["sd_models"]
    ok = (u["priority"] >= 0) & np.isfinite(unc)
    cuts = np.nanpercentile(unc[ok], [100 / 3, 200 / 3])
    cls = bivariate_class(u["priority"], unc, cuts).astype(float)
    cls[cls < 0] = np.nan
    # rows: priority (top, next, rest); columns: uncertainty (low, mid, high)
    pal = ["#7a1d1d", "#b5302f", "#e88b8b",
           "#c4521c", "#eb6834", "#f6b896",
           "#9c9a92", "#c9c7bf", "#ecebe6"]
    fig, axes, inset, lax = M.map_figure(1, f"Field-check priority and its uncertainty, {C.TALUK_NAME} arecanut",
                                         "Random Forest priority band crossed with the across-model SD tercile; "
                                         "dark = confident, light = uncertain")
    axes[0].set_facecolor("#f0efec")
    show(axes[0], cls, u["meta"], cmap=ListedColormap(pal), vmin=-0.5, vmax=8.5)
    pix = abs(u["meta"]["transform"].a * u["meta"]["transform"].e) / 1e4
    bands = [lab for _, _, lab in C.PRIORITY_BANDS]
    handles = [Patch(facecolor=pal[i * 3 + j], label=f"{bands[i]}, {t} uncertainty: {np.nansum(cls == i * 3 + j) * pix:,.0f} ha")
               for i in range(3) for j, t in enumerate(("low", "mid", "high"))]
    frame(fig, axes, inset, lax, L, extent, [""], handles=handles)
    set_note(fig, f"Uncertainty terciles: SD <= {cuts[0]:.3f}, <= {cuts[1]:.3f}, above. " + C.PROXY_NOTE + ".")
    out.append(save(fig, out_dir("maps"), "map_21_priority_with_uncertainty"))
    return out


def write_report(res: dict) -> Path:
    f = res["fits"]
    lines = [f"# Evaluation upgrades ({C.TALUK_NAME})", "",
             "Improvements round, Phase F. Proxy labels throughout; descriptive comparisons.", "",
             "## Variograms and CV block size", "",
             f[["variable", "n_points", "nugget", "psill", "range_m", "converged"]].round(4).to_markdown(index=False),
             "", f"Block size: **{res['block_size'] / 1000:.1f} km** ({f.block_size_rule.iloc[0]}). "
             "`--cv-blocks range` uses square blocks of this size; the default `kmeans` keeps the published folds. "
             "Figure: `figures/variogram.png`.", "",
             "## Blocking comparison (with a logistic baseline)", "",
             res["blocking"][["blocking", "model", "Kappa_mean", "Kappa_std", "Recall_atrisk_mean", "F1_macro_mean",
                              "ROC_AUC_mean"]].round(3).to_markdown(index=False), "",
             "Figure: `figures/blocking_comparison.png`. The logistic model is evaluated here only; the published "
             "model set (RF, SVM, AdaBoost) is unchanged.", "",
             "## Calibration", "", res["calibration"].round(4).to_markdown(index=False), "",
             "Isotonic calibration is fitted inside each training fold (inner spatial out-of-fold probabilities). "
             "Calibration is monotone, so the within-taluk percentile priority bands are unchanged by it (up to "
             "ties); it matters for reading probabilities as risks. Figure: `figures/reliability_diagrams.png`.", ""]
    if "uncertainty" in res:
        lines += ["## Uncertainty", "", res["uncertainty"].round(4).to_markdown(index=False), "",
                  "Maps: `maps/map_20_risk_uncertainty.png` (SD across models and across fold refits), "
                  "`maps/map_21_priority_with_uncertainty.png` (priority band x uncertainty tercile).", ""]
    p = out_dir() / "report.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines))
    return p
