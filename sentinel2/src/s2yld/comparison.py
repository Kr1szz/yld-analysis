"""Quantitative sensor comparison per taluk (multi-sensor extension, phase 5; stage "comparison").

M1 availability, M2 spatial fitness for arecanut, M3 cross-sensor consistency, M4 class separability,
M5 predictive performance by sensor set (from the phase-4 experiments), M6 map agreement with the Sentinel-2
baseline, M7 bias disclosure. Writes outputs/comparison/<taluk>/tables/ with sensor_comparison_summary.csv
(one row per sensor or product, one column per metric) and the detailed tables.

Scale honesty: Sentinel-3 optical (~300 m) and LST (~1 km) are compared as covariates; they are never treated
as garden-level maps.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

BIAS_DISCLOSURE = ("YLD proxy labels come from Sentinel-2 NDRE decline and plantation weak labels from Sentinel-2 "
                   "NDVI rules plus DEM, so both favour Sentinel-2. Only comparisons against field or reference "
                   "labels (--yld-labels-file / --reference-file) are a fair test.")
SENSORS = {"S2": {"res_m": 10, "product": "Sentinel-2 L2A (SCL-masked)"},
           "S1": {"res_m": 10, "product": "Sentinel-1 RTC IW VV/VH"},
           "S3 SYN": {"res_m": 300, "product": "Sentinel-3 SYN surface reflectance"},
           "S3 LFR": {"res_m": 300, "product": "Sentinel-3 OLCI land (OTCI, GIFAPAR)"},
           "S3 LST": {"res_m": 1000, "product": "Sentinel-3 SLSTR land surface temperature"}}


# ----------------------------------------------------------------------------- metric cores (pure)
def longest_gap_days(months_with_obs: pd.DatetimeIndex, start: str, end: str) -> float:
    """Longest run of calendar months without a valid observation, in days (month resolution)."""
    months = pd.date_range(start, end, freq="MS")
    have = set(pd.DatetimeIndex(months_with_obs).to_period("M"))
    run = best = 0
    for m in months:
        run = 0 if m.to_period("M") in have else run + 1
        best = max(best, run)
    return round(best * 30.44, 1)


def coverage_shares(months_with_obs, start: str, end: str) -> dict:
    """Share of months with at least one valid observation: annual, dry (Jan-Apr), monsoon (Jun-Sep)."""
    months = pd.date_range(start, end, freq="MS")
    have = set(pd.DatetimeIndex(months_with_obs).to_period("M"))
    flag = pd.Series([m.to_period("M") in have for m in months], index=months)
    return {"months_with_obs_annual": float(flag.mean()),
            "months_with_obs_dry": float(flag[flag.index.month.isin(C.DRY_MONTHS)].mean()),
            "months_with_obs_monsoon": float(flag[flag.index.month.isin(C.MONSOON_MONTHS)].mean())}


def pure_pixel_share(areca10: np.ndarray, valid10: np.ndarray, factor: int, threshold: float = 0.8) -> dict:
    """Among cells of ``factor`` x ``factor`` 10 m pixels that contain arecanut, the share that is >= 80% arecanut."""
    h, w = areca10.shape
    H, W = int(np.ceil(h / factor)), int(np.ceil(w / factor))
    pad = lambda a, v: np.pad(a, ((0, H * factor - h), (0, W * factor - w)), constant_values=v)  # noqa: E731
    a = pad(areca10.astype(float), 0).reshape(H, factor, W, factor).sum(axis=(1, 3))
    n = pad(valid10.astype(float), 0).reshape(H, factor, W, factor).sum(axis=(1, 3))
    with np.errstate(invalid="ignore", divide="ignore"):
        frac = np.where(n > 0, a / n, np.nan)
    has = (a > 0) & (n >= 0.5 * factor * factor)
    return {"cells_with_arecanut": int(has.sum()),
            "pure_cell_share": float((frac[has] >= threshold).mean()) if has.any() else np.nan,
            "mean_arecanut_fraction": float(np.nanmean(frac[has])) if has.any() else np.nan}


def patch_sizes_ha(areca10: np.ndarray, res: float = 10.0) -> pd.Series:
    """Areas (ha) of 8-connected arecanut patches."""
    from scipy import ndimage
    lab, n = ndimage.label(areca10, structure=np.ones((3, 3)))
    if n == 0:
        return pd.Series(dtype=float)
    sizes = np.bincount(lab.ravel())[1:] * res ** 2 / 1e4
    return pd.Series(sizes, name="patch_ha")


def enl(linear: np.ndarray, homogeneous: np.ndarray, window: int = 7, max_windows: int = 2000,
        seed: int = C.SEED) -> float:
    """Equivalent number of looks, median of mean^2/var over windows that are entirely homogeneous."""
    rng = np.random.default_rng(seed)
    h, w = linear.shape
    r = window // 2
    from scipy import ndimage
    full = ndimage.minimum_filter(homogeneous.astype(np.uint8), size=window).astype(bool)
    full[:r], full[-r:], full[:, :r], full[:, -r:] = False, False, False, False
    ys, xs = np.nonzero(full)
    if len(ys) == 0:
        return np.nan
    pick = rng.choice(len(ys), min(max_windows, len(ys)), replace=False)
    vals = []
    for i in pick:
        win = linear[ys[i] - r:ys[i] + r + 1, xs[i] - r:xs[i] + r + 1]
        win = win[np.isfinite(win) & (win > 0)]
        if win.size > 5 and win.var() > 0:
            vals.append(win.mean() ** 2 / win.var())
    return float(np.median(vals)) if vals else np.nan


def box3(a: np.ndarray) -> np.ndarray:
    """3 x 3 moving mean ignoring NaN (the point-table window, applied to a raster)."""
    from scipy import ndimage
    ok = np.isfinite(a)
    s = ndimage.uniform_filter(np.where(ok, a, 0.0), size=3)
    n = ndimage.uniform_filter(ok.astype(float), size=3)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(n > 0, s / n, np.nan)


def agreement_stats(x: np.ndarray, y: np.ndarray) -> dict:
    """Pearson r, Spearman rho, RMSE, bias (y - x), OLS slope/intercept of y on x, n."""
    from scipy import stats
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = np.asarray(x)[ok], np.asarray(y)[ok]
    if len(x) < 3:
        return {"n": int(len(x)), "pearson_r": np.nan, "spearman_rho": np.nan, "rmse": np.nan, "bias": np.nan,
                "slope": np.nan, "intercept": np.nan}
    slope, intercept = np.polyfit(x, y, 1)
    return {"n": int(len(x)), "pearson_r": float(stats.pearsonr(x, y)[0]),
            "spearman_rho": float(stats.spearmanr(x, y)[0]), "rmse": float(np.sqrt(np.mean((y - x) ** 2))),
            "bias": float(np.mean(y - x)), "slope": float(slope), "intercept": float(intercept)}


def jm_distance(a: np.ndarray, b: np.ndarray, ridge: float = 1e-6) -> float:
    """Jeffries-Matusita distance between two classes under a Gaussian assumption (0 .. 2)."""
    a, b = np.atleast_2d(np.asarray(a, float)), np.atleast_2d(np.asarray(b, float))
    if a.shape[0] == 1 and a.shape[1] > 1 and b.shape[0] == 1:
        a, b = a.T, b.T
    a, b = a[np.isfinite(a).all(axis=1)], b[np.isfinite(b).all(axis=1)]
    if len(a) < 3 or len(b) < 3:
        return np.nan
    ma, mb = a.mean(0), b.mean(0)
    k = a.shape[1]
    sa = np.atleast_2d(np.cov(a, rowvar=False)) + ridge * np.eye(k)
    sb = np.atleast_2d(np.cov(b, rowvar=False)) + ridge * np.eye(k)
    s = (sa + sb) / 2
    d = ma - mb
    _, ld = np.linalg.slogdet(s)
    _, lda = np.linalg.slogdet(sa)
    _, ldb = np.linalg.slogdet(sb)
    bh = d @ np.linalg.solve(s, d) / 8 + 0.5 * (ld - 0.5 * (lda + ldb))
    return float(2 * (1 - np.exp(-bh)))


def cohens_d(a: np.ndarray, b: np.ndarray) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    a, b = a[np.isfinite(a)], b[np.isfinite(b)]
    if len(a) < 2 or len(b) < 2:
        return np.nan
    sp = np.sqrt(((len(a) - 1) * a.var(ddof=1) + (len(b) - 1) * b.var(ddof=1)) / (len(a) + len(b) - 2))
    return float((a.mean() - b.mean()) / sp) if sp > 0 else np.nan


def jaccard(a: np.ndarray, b: np.ndarray) -> float:
    a, b = np.asarray(a, bool), np.asarray(b, bool)
    u = (a | b).sum()
    return float((a & b).sum() / u) if u else np.nan


def separability(X: pd.DataFrame, y: pd.Series, groups: dict[str, list[str]], seed: int = C.SEED) -> tuple:
    """Per feature (JM, Cohen's d, mutual information) and per sensor feature set (multivariate JM) for every
    class pair. Missing values are dropped pairwise, never imputed."""
    from itertools import combinations

    from sklearn.feature_selection import mutual_info_classif
    classes = sorted(pd.unique(y.dropna()))
    feat_rows, set_rows = [], []
    for c1, c2 in combinations(classes, 2):
        m = y.isin([c1, c2])
        for sensor, feats in groups.items():
            for f in feats:
                if f not in X:
                    continue
                a, b = X.loc[m & (y == c1), f].values, X.loc[m & (y == c2), f].values
                ok = X.loc[m, f].notna()
                mi = (float(mutual_info_classif(X.loc[m, [f]][ok], (y[m][ok] == c1).astype(int),
                                                random_state=seed)[0]) if ok.sum() > 10 else np.nan)
                feat_rows.append({"class_pair": f"{c1} vs {c2}", "sensor": sensor, "feature": f,
                                  "jm": jm_distance(a, b), "cohens_d": cohens_d(a, b), "mutual_info": mi})
            cols = [f for f in feats if f in X]
            if cols:
                sub = X.loc[m, cols].dropna(axis=1, thresh=int(0.5 * m.sum()))
                set_rows.append({"class_pair": f"{c1} vs {c2}", "sensor": sensor, "n_features": sub.shape[1],
                                 "jm_set": jm_distance(sub[y[m] == c1].values, sub[y[m] == c2].values)})
    return pd.DataFrame(feat_rows), pd.DataFrame(set_rows)


def priority_change(prob_base: np.ndarray, prob_var: np.ndarray) -> dict:
    """Top-10% Jaccard and pixels changing priority band between two P(At-risk) grids (same mask)."""
    from .maps import priority_bands
    ok = np.isfinite(prob_base) & np.isfinite(prob_var)
    if not ok.any():
        return {"top10_jaccard": np.nan, "pixels_changing_band": 0, "pixels_compared": 0}
    bb, bv = priority_bands(prob_base[ok]), priority_bands(prob_var[ok])
    return {"top10_jaccard": jaccard(bb == 0, bv == 0), "pixels_changing_band": int((bb != bv).sum()),
            "pixels_compared": int(ok.sum())}


# ----------------------------------------------------------------------------- per-taluk orchestration
def _read(path, band=None):
    import rasterio
    with rasterio.open(path) as src:
        i = list(src.descriptions).index(band) + 1 if band else 1
        a = src.read(i).astype("float64")
        if src.nodata is not None and np.isfinite(src.nodata):
            a[a == src.nodata] = np.nan
        return a, {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width)}


def m1_availability(log=print) -> pd.DataFrame:
    rows = []
    start, end = f"{min(C.YEARS)}-01-01", f"{C.LAST_MONTH}-01"
    s2 = C.TABLES / "monthly_raster_summary.csv"
    if s2.exists():
        t = pd.read_csv(s2, parse_dates=["date"])
        m = t.loc[t.clear_data, "date"]
        rows.append({"sensor": "S2", **coverage_shares(m, start, end), "longest_gap_days": longest_gap_days(m, start, end),
                     "mean_taluk_valid_share": float(t.valid_fraction.mean()), "platforms": "S2A,S2B,S2C"})
    s1p = C.IMAGERY / "s1_points_monthly.csv"
    inv = C.S1_OUT / "tables" / "s1_composite_inventory.csv"
    if s1p.exists():
        t = pd.read_csv(s1p, parse_dates=["date"])
        per = t.groupby("date").n_scenes.max()
        m = per.index[per > 0]
        plats = ",".join(sorted({p for v in t.platforms.dropna() for p in str(v).split(",") if p}))
        rows.append({"sensor": "S1", **coverage_shares(m, start, end), "longest_gap_days": longest_gap_days(m, start, end),
                     "mean_taluk_valid_share": 1.0, "mean_scenes_per_month": float(per.mean()), "platforms": plats})
    elif inv.exists():
        rows.append({"sensor": "S1", "platforms": ",".join(pd.read_csv(inv).platforms.dropna().unique())})
    used = C.S3_OUT / "tables" / "s3_scenes_used.csv"
    if used.exists():
        u = pd.read_csv(used, parse_dates=["datetime"])
        for key, name in (("syn", "S3 SYN"), ("lfr", "S3 LFR"), ("lst", "S3 LST")):
            if key not in C.S3_PRODUCTS:   # not built for this taluk (aois.yaml s3_products): no row, not a gap
                continue
            g = u[u["product"].eq(key) & (u.valid_obs_in_grid > 0)]
            m = g.datetime.dt.to_period("M").dt.to_timestamp().unique()
            rows.append({"sensor": name, **coverage_shares(m, start, end),
                         "longest_gap_days": longest_gap_days(m, start, end),
                         "scenes_used": int(len(u[u["product"].eq(key)])),
                         "platforms": ",".join(sorted(u.loc[u["product"].eq(key), "platform"].dropna().unique())),
                         "note": "scenes capped at the clearest per season; months outside built seasons not sampled"})
    lstp = C.IMAGERY / "s3_lst_points_monthly.csv"
    if lstp.exists():
        t = pd.read_csv(lstp, parse_dates=["date"])
        m = t.groupby("date").lst_day_n_obs.max()
        r = {"sensor": "S3 LST (points, monthly)", **coverage_shares(m.index[m > 0], start, end),
             "longest_gap_days": longest_gap_days(m.index[m > 0], start, end)}
        rows.append(r)
    return pd.DataFrame(rows)


def m2_spatial_fitness(log=print) -> tuple[pd.DataFrame, pd.Series]:
    lc, meta = _read(C.IMAGERY / "landcover_final.tif")
    areca, valid = lc == 1, lc > 0
    rows = [{"sensor": s, "resolution_m": r, **pure_pixel_share(areca, valid, max(1, r // 10))}
            for s, r in (("S2", 10), ("S1 (seasonal composite)", 20), ("S3 SYN/LFR", 300), ("S3 LST", 1000))]
    t = pd.DataFrame(rows)
    p = None
    s1 = C.IMAGERY / f"anc_s1_{C.MID_YEAR}_dry.tif"
    if s1.exists():
        vh_db, m1 = _read(s1, "s1_vh_db")
        lin = 10 ** (vh_db / 10)
        from .sensor_features import to_grid
        lc20 = to_grid(lc.astype(float), meta, m1)
        homog = lc20 == 2  # forest & other tree crops: the largest homogeneous class
        t["s1_enl_composite"] = enl(lin, homog)
        t["s1_enl_after_3x3"] = enl(box3(lin), homog)
        t["enl_note"] = "from the 20 m seasonal median composite (multi-temporal), not single scenes"
    p = patch_sizes_ha(areca, abs(meta["transform"].a))
    return t, p


def _aggregate(fine: np.ndarray, fmeta: dict, cmeta: dict, min_valid: float = 0.8) -> np.ndarray:
    """Mean of fine pixels in each coarse cell (cells with < min_valid valid fine pixels are NaN)."""
    t, g = fmeta["transform"], cmeta["transform"]
    h, w = fine.shape
    rows, cols = np.indices((h, w))
    x = t.c + (cols + 0.5) * t.a
    y = t.f + (rows + 0.5) * t.e
    c = np.floor((x - g.c) / g.a).astype(int)
    r = np.floor((y - g.f) / g.e).astype(int)
    H, W = cmeta["shape"]
    inb = (r >= 0) & (r < H) & (c >= 0) & (c < W)
    idx = (r * W + c)[inb]
    v = fine[inb]
    ok = np.isfinite(v)
    s = np.bincount(idx[ok], weights=v[ok], minlength=H * W)
    n = np.bincount(idx[ok], minlength=H * W)
    tot = np.bincount(idx, minlength=H * W)
    with np.errstate(invalid="ignore", divide="ignore"):
        out = np.where((tot > 0) & (n >= min_valid * tot), s / n, np.nan)
    return out.reshape(H, W)


def m3_consistency(log=print) -> pd.DataFrame:
    from .indices import raster_indices
    from .imagery import read_stack
    from .s3 import composite_path
    from .s3indices import index_path
    rows = []
    lc, lmeta = _read(C.IMAGERY / "landcover_final.tif")
    for y in (C.MID_YEAR, C.FINAL_YEAR):
        for ix in ("NDVI", "NDRE", "NDMI"):
            s2p, s3p = C.IMAGERY / f"s2_{y}_dry_{ix}.tif", index_path(y, "dry", ix)
            if not (s2p.exists() and s3p.exists()):
                continue
            fine, fm = _read(s2p)
            coarse, cm = _read(s3p, ix)
            agg = _aggregate(fine, fm, cm)
            rows.append({"comparison": f"S2 {ix} at 300 m vs S3 SYN {ix}", "year": y, **agreement_stats(agg, coarse)})
        stack, lfr = C.IMAGERY / f"s2_{y}_dry.tif", composite_path("lfr", y, "dry")
        if stack.exists() and lfr.exists():
            ds, meta = read_stack(stack)
            mt = np.asarray(raster_indices(ds)["MTCI"].values, float)
            otci, om = _read(lfr, "OTCI")
            rows.append({"comparison": "S2 MTCI at 300 m vs OLCI OTCI", "year": y,
                         **agreement_stats(_aggregate(mt, {"transform": meta["transform"], "shape": mt.shape}, om), otci)})
    lstp = C.IMAGERY / "s3_lst_points_monthly.csv"
    if lstp.exists() and C.HAS_POINTS:
        from .extract import load_points
        pts = load_points()[["point_id", "date", "Temp_Mean_C"]]
        lst = pd.read_csv(lstp, parse_dates=["date"]).merge(pts, on=["point_id", "date"], how="inner")
        rows.append({"comparison": "S3 LST day (points, monthly) vs ERA5 mean air temperature", "year": "2023-2025",
                     **agreement_stats(lst.Temp_Mean_C.values, lst.lst_day_mean_c.values),
                     "note": "different quantities (skin vs 2 m air, ~10:00 vs daily mean): bias is expected"})
    from . import s1 as S1
    for y in (C.MID_YEAR,):
        s1f, ndvi_p = S1.seasonal_file(y, "dry"), C.IMAGERY / f"s2_{y}_dry_NDVI.tif"
        if not (s1f.exists() and ndvi_p.exists()):
            continue
        for s2ix in ("NDVI", "NDRE"):
            fine, fm = _read(C.IMAGERY / f"s2_{y}_dry_{s2ix}.tif")
            for band in ("s1_vh_db", "s1_rvi"):
                v, vm = _read(s1f, band)
                agg = _aggregate(fine, fm, vm)
                areca20 = _aggregate((lc == 1).astype(float), lmeta, vm) >= 0.8
                rows.append({"comparison": f"S1 {band[3:]} vs S2 {s2ix} on arecanut (20 m)", "year": y,
                             **agreement_stats(agg[areca20], v[areca20]),
                             "note": "structure (radar) vs greenness (optical): weak correlation is expected"})
    return pd.DataFrame(rows)


def m4_separability(log=print) -> tuple[pd.DataFrame, pd.DataFrame]:
    """YLD proxy classes on the point features of every sensor (Sringeri); plantation map classes on a sample
    of pixels (both taluks; the map classes stand in for weak labels, which are drawn from the same rules)."""
    from .sensor_features import feature_names
    feats, sets = [], []
    if C.HAS_POINTS:
        allv = C.variant_dir("all", "tables") / "classification_features.csv"
        s1v = C.variant_dir("s1", "tables") / "classification_features.csv"
        src = allv if allv.exists() else s1v if s1v.exists() else C.TABLES / "classification_features.csv"
        X = pd.read_csv(src, index_col="point_id")
        lab = pd.read_csv(C.TABLES / "labels.csv").set_index("point_id")["class"]
        lab = lab[lab != "Non-canopy"].replace({"Suspected YLD": "At-risk", "Stressed": "At-risk"})
        X = X.reindex(lab.index)
        s2 = [c for c in X.columns if not c.startswith(("s1_", "ds1_", "s3_", "ds3_", "lst_", "dlst_"))]
        groups = {"S2": s2, "S1": [f for f in feature_names(("s1",)) if f in X],
                  "S3 optical": [f for f in feature_names(("s3opt",)) if f in X],
                  "S3 LST": [f for f in feature_names(("lst",)) if f in X]}
        f, s = separability(X, lab, {k: v for k, v in groups.items() if v})
        feats.append(f.assign(labels="YLD proxy (Healthy vs At-risk)"))
        sets.append(s.assign(labels="YLD proxy (Healthy vs At-risk)"))
    out_f = pd.concat(feats, ignore_index=True) if feats else pd.DataFrame()
    out_s = pd.concat(sets, ignore_index=True) if sets else pd.DataFrame()
    return out_f, out_s


def m5_performance() -> pd.DataFrame:
    rows = []
    ysum = C.EXP_OUT / "tables" / "yld_variant_summary.csv"
    if ysum.exists():
        s = pd.read_csv(ysum)
        boot = pd.read_csv(C.EXP_OUT / "tables" / "yld_bootstrap_ci.csv") if \
            (C.EXP_OUT / "tables" / "yld_bootstrap_ci.csv").exists() else pd.DataFrame()
        for _, r in s.iterrows():
            row = {"task": "YLD risk (Sringeri)", "sensor_set": r.variant, "model": r.model,
                   "kappa_mean": r.Kappa_mean, "kappa_sd": r.Kappa_std, "f1_macro_mean": r.F1_macro_mean,
                   "recall_atrisk_mean": r.Recall_atrisk_mean, "roc_auc_mean": r.ROC_AUC_mean}
            if len(boot):
                b = boot[(boot.variant == r.variant) & (boot.model == r.model) & (boot.metric == "Kappa")]
                if len(b):
                    row.update(delta_kappa_vs_s2=b.delta.iloc[0], ci_low=b.ci_low.iloc[0], ci_high=b.ci_high.iloc[0])
            rows.append(row)
    psum = C.EXP_OUT / "tables" / "plantation_variant_summary.csv"
    if psum.exists():
        for _, r in pd.read_csv(psum).iterrows():
            rows.append({"task": f"Plantation map ({C.TALUK_NAME})", "sensor_set": r.variant, "model": "RandomForest",
                         "rule_agreement_OA": r.rule_agreement_OA, "rule_agreement_kappa": r.rule_agreement_kappa,
                         "f1_arecanut": r.get("F1_Arecanut", np.nan), "map_kappa_vs_published": r.agreement_kappa,
                         "arecanut_area_difference_ha": r.arecanut_area_difference_ha})
    return pd.DataFrame(rows)


def m6_map_agreement() -> pd.DataFrame:
    rows = []
    psum = C.EXP_OUT / "tables" / "plantation_variant_summary.csv"
    if psum.exists():
        p = pd.read_csv(psum)
        for _, r in p.iterrows():
            rows.append({"map": "arecanut (final)", "variant": r.variant, "kappa_vs_s2_baseline": r.agreement_kappa,
                         "arecanut_area_difference_ha": r.arecanut_area_difference_ha})
    base = C.IMAGERY / "risk_probability_RandomForest.tif"
    if base.exists():
        pb, _ = _read(base)
        for v in C.SENSOR_SETS:
            f = C.IMAGERY / f"risk_probability_RandomForest_{v}.tif"
            if f.exists():
                pv, _ = _read(f)
                rows.append({"map": "YLD priority (RF)", "variant": v, **priority_change(pb, pv)})
    return pd.DataFrame(rows)


def summary_table(m1: pd.DataFrame, m2: pd.DataFrame, m3: pd.DataFrame, m5: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, spec in SENSORS.items():
        row = {"sensor": name, "product": spec["product"], "nominal_resolution_m": spec["res_m"]}
        a = m1[m1.sensor.eq(name)] if len(m1) else pd.DataFrame()
        if len(a):
            row.update({k: a.iloc[0][k] for k in ("months_with_obs_annual", "months_with_obs_dry",
                                                  "months_with_obs_monsoon", "longest_gap_days", "platforms")
                        if k in a})
        res_key = {"S2": "S2", "S1": "S1 (seasonal composite)", "S3 SYN": "S3 SYN/LFR", "S3 LFR": "S3 SYN/LFR",
                   "S3 LST": "S3 LST"}[name]
        b = m2[m2.sensor.eq(res_key)] if len(m2) else pd.DataFrame()
        if len(b):
            row["pure_arecanut_cell_share"] = b.iloc[0]["pure_cell_share"]
        if len(m3) and name == "S3 SYN":
            c = m3[m3.comparison.str.contains("S3 SYN NDVI")]
            if len(c):
                row["r_vs_s2_ndvi_300m"] = c.pearson_r.mean()
        if len(m3) and name == "S3 LFR":
            c = m3[m3.comparison.str.contains("OTCI")]
            if len(c):
                row["r_vs_s2_mtci_300m"] = c.pearson_r.mean()
        var = {"S2": "baseline", "S1": "s1", "S3 SYN": "s3opt", "S3 LFR": "s3opt", "S3 LST": "lst"}[name]
        if len(m5):
            y = m5[(m5.task.str.startswith("YLD")) & (m5.sensor_set == var) & (m5.model == "RandomForest")]
            if len(y):
                row["yld_rf_kappa_with_s2"] = y.kappa_mean.iloc[0]
                if "delta_kappa_vs_s2" in y and pd.notna(y.delta_kappa_vs_s2.iloc[0]):
                    row["yld_rf_delta_kappa_vs_s2"] = y.delta_kappa_vs_s2.iloc[0]
            p = m5[(m5.task.str.startswith("Plantation")) & (m5.sensor_set == (var if var != "baseline" else "s2_only"))]
            if len(p):
                row["plantation_rule_kappa"] = p.rule_agreement_kappa.iloc[0]
        row["scale_note"] = "" if spec["res_m"] <= 20 else "covariate only; not a garden-level map"
        row["bias_disclosure"] = BIAS_DISCLOSURE
        rows.append(row)
    return pd.DataFrame(rows)


def run(log=print) -> dict:
    out_dir = C.CMP_OUT / "tables"
    out_dir.mkdir(parents=True, exist_ok=True)
    m1 = m1_availability(log)
    m2, patches = m2_spatial_fitness(log)
    m3 = m3_consistency(log)
    m4f, m4s = m4_separability(log)
    m5 = m5_performance()
    m6 = m6_map_agreement()
    summ = summary_table(m1, m2, m3, m5)
    for name, df in (("m1_availability", m1), ("m2_spatial_fitness", m2), ("m3_cross_sensor_consistency", m3),
                     ("m4_separability_features", m4f), ("m4_separability_sets", m4s),
                     ("m5_performance_by_sensor_set", m5), ("m6_map_agreement", m6),
                     ("sensor_comparison_summary", summ)):
        if df is not None and len(df):
            df.to_csv(out_dir / f"{name}.csv", index=False)
    if len(patches):
        patches.describe(percentiles=[0.1, 0.25, 0.5, 0.75, 0.9]).to_frame().to_csv(out_dir / "m2_patch_size_ha.csv")
    (out_dir / "m7_bias_disclosure.txt").write_text(BIAS_DISCLOSURE + "\n")
    log(f"comparison tables -> {out_dir.relative_to(C.OUTPUTS)}")
    return {"m1": m1, "m2": m2, "m3": m3, "m4_features": m4f, "m4_sets": m4s, "m5": m5, "m6": m6,
            "summary": summ, "patches": patches}
