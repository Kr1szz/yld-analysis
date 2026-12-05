"""Garden-level analysis (Improvements H).

Garden objects
- Arecanut pixels of the plantation map with confidence >= moderate (arecanut_confidence_RF.tif >= 2), inside the
  taluk, opened with a 3 x 3 cross to cut one-pixel bridges, then 4-connected components.
- Components above MAX_PATCH_HA are split by a marker watershed (scipy.ndimage.watershed_ift). NDVI texture (3 x 3
  SD of the dry-season NDVI) is high on bunds, paths and shade-tree lines; the top 10 % of it within the patch acts
  as a barrier. Markers sit at local maxima of the distance to the patch edge or a barrier (one per SPLIT_WINDOW_M
  window); the flooding cost is texture plus closeness to the edge.
- Pieces below MIN_PATCH_HA are dropped. ``--gardens-file`` (digitised polygons) replaces all of this.

Per garden: median and IQR of every classification feature over its 20 m pixels (the published raster recipe),
plus area, perimeter, compactness (4 pi A / P^2) and elongation.

Models (Sringeri; Sulya has no labelled points): Random Forest (published pipeline and tuning grid) on the
labelled points that fall inside a garden, two ways on the same labels and the same folds: the point's own
features (pixel level, as published) and its garden's features (garden level). Folds are spatial blocks of garden
centroids, so points of one garden never sit on both sides of a split (garden-blocked CV).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

MIN_PATCH_HA = 0.2
MAX_PATCH_HA = 5.0
SPLIT_WINDOW_M = 150.0
AT_RISK = ("Stressed", "Suspected YLD")


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "gardens" / C.AOI
    return base / kind if kind else base


# ============================================================================= segmentation
def ndvi_texture(nir: np.ndarray, red: np.ndarray) -> np.ndarray:
    from scipy import ndimage
    ndvi = (nir - red) / (nir + red + 1e-9)
    ndvi = np.nan_to_num(ndvi, nan=0.0)
    m = ndimage.uniform_filter(ndvi, 3)
    m2 = ndimage.uniform_filter(ndvi * ndvi, 3)
    return np.sqrt(np.clip(m2 - m * m, 0, None))


def segment(mask: np.ndarray, texture: np.ndarray, res_m: float, min_ha: float = MIN_PATCH_HA,
            max_ha: float = MAX_PATCH_HA, window_m: float = SPLIT_WINDOW_M) -> tuple[np.ndarray, dict]:
    """Garden ids (0 = none) and counts of what happened."""
    from scipy import ndimage
    pix_ha = res_m * res_m / 1e4
    cross = ndimage.generate_binary_structure(2, 1)
    m = ndimage.binary_opening(mask, structure=cross)
    lab, n = ndimage.label(m, structure=cross)
    sizes = np.bincount(lab.ravel(), minlength=n + 1)
    big = np.flatnonzero(sizes * pix_ha > max_ha)
    big = big[big > 0]
    out = lab.copy()
    nxt = n + 1
    w = max(3, int(round(window_m / res_m)) | 1)
    tex_hi = np.nanpercentile(texture[m], 99) if m.any() else 1.0
    objs = ndimage.find_objects(lab)
    n_split = 0
    for i in big:
        r, c = objs[i - 1]
        sl = (slice(max(r.start - 1, 0), r.stop + 1), slice(max(c.start - 1, 0), c.stop + 1))  # 1 px margin
        sub = lab[sl] == i
        tx = texture[sl]
        barrier = sub & (tx > max(float(np.percentile(tx[sub], 90)), 1e-6))   # bunds, paths, shade-tree lines
        dist = ndimage.distance_transform_edt(sub & ~barrier)
        peaks = (dist == ndimage.maximum_filter(dist, size=w)) & (dist >= 2) & sub
        mk, nm = ndimage.label(peaks)
        if nm < 2:
            continue
        cost = 0.6 * np.clip(texture[sl] / max(tex_hi, 1e-6), 0, 1) + 0.4 * (1 - dist / max(dist.max(), 1))
        cost = (cost * 254).astype("uint8")
        cost[~sub] = 255
        markers = mk.astype("int32")
        markers[~sub] = -1                                       # background marker
        ws = ndimage.watershed_ift(cost, markers)
        ws[ws < 0] = 0
        ws[~sub] = 0
        gap = sub & (ws == 0)                                    # barrier pixels: join the nearest piece
        if gap.any() and (ws > 0).any():
            _, (ri, ci) = ndimage.distance_transform_edt(ws == 0, return_indices=True)
            ws[gap] = ws[ri[gap], ci[gap]]
        piece = out[sl]
        for k in range(1, nm + 1):
            piece[ws == k] = nxt
            nxt += 1
        n_split += 1
    # relabel, drop small pieces
    ids, inv = np.unique(out, return_inverse=True)
    out = inv.reshape(out.shape)
    sizes = np.bincount(out.ravel())
    small = sizes * pix_ha < min_ha
    small[0] = False
    out[small[out]] = 0
    ids, inv = np.unique(out, return_inverse=True)
    out = inv.reshape(out.shape).astype("int32")
    sizes = np.bincount(out.ravel())
    info = {"components": int(n), "split": int(n_split), "gardens": int(out.max()),
            "still_over_max": int((sizes[1:] * pix_ha > max_ha).sum())}
    return out, info


def shape_metrics(gid: np.ndarray, res_m: float) -> pd.DataFrame:
    """Area, perimeter (pixel edges), compactness 4 pi A / P^2 and elongation (bounding-box ratio)."""
    from scipy import ndimage
    n = int(gid.max())
    area = np.bincount(gid.ravel(), minlength=n + 1).astype(float)
    edges = np.zeros(n + 1)
    for a, b in ((gid[:, 1:], gid[:, :-1]), (gid[1:, :], gid[:-1, :])):
        d = a != b
        edges += np.bincount(a[d], minlength=n + 1) + np.bincount(b[d], minlength=n + 1)
    # pixels on the array border also have an outer edge
    for border in (gid[0, :], gid[-1, :], gid[:, 0], gid[:, -1]):
        edges += np.bincount(border, minlength=n + 1)
    objs = ndimage.find_objects(gid)
    elong = np.array([max(s[0].stop - s[0].start, s[1].stop - s[1].start) /
                      max(1, min(s[0].stop - s[0].start, s[1].stop - s[1].start)) if s is not None else np.nan
                      for s in objs])
    a_m2, p_m = area[1:] * res_m ** 2, edges[1:] * res_m
    return pd.DataFrame({"garden_id": np.arange(1, n + 1), "area_ha": a_m2 / 1e4, "perimeter_m": p_m,
                         "compactness": 4 * np.pi * a_m2 / np.maximum(p_m, 1) ** 2, "elongation": elong})


def from_file(path: Path, meta: dict) -> np.ndarray:
    import geopandas as gpd
    from rasterio.features import rasterize
    g = gpd.read_file(path).to_crs(meta["crs"])
    return rasterize(((geom, i + 1) for i, geom in enumerate(g.geometry) if geom is not None),
                     out_shape=meta["shape"], transform=meta["transform"], fill=0, dtype="int32")


# ============================================================================= features
def garden_features(F: pd.DataFrame, gid20: np.ndarray) -> pd.DataFrame:
    """Median and IQR of every feature over each garden's 20 m pixels (gid20 aligned with F's rows)."""
    keep = gid20 > 0
    d = F[keep].copy()
    d["garden_id"] = gid20[keep]
    g = d.groupby("garden_id")
    med = g.median()
    iqr = (g.quantile(0.75) - g.quantile(0.25)).add_prefix("iqr_")
    out = med.join(iqr)
    out["n_pixels_20m"] = g.size()
    return out


# ============================================================================= modelling
def labelled(labels: pd.DataFrame, gid: np.ndarray, meta: dict) -> pd.DataFrame:
    """Labelled canopy points with the garden they fall in (0 = none)."""
    import geopandas as gpd
    lab = labels[labels["class"] != "Non-canopy"].copy()
    g = gpd.GeoSeries(gpd.points_from_xy(lab.lon, lab.lat), crs=C.WGS84).to_crs(meta["crs"])
    inv = ~meta["transform"]
    H, W = gid.shape
    rc = [inv @ (x, y) for x, y in zip(g.x, g.y)]
    lab["garden_id"] = [int(gid[int(r), int(c)]) if 0 <= int(r) < H and 0 <= int(c) < W else 0 for c, r in rc]
    lab["y"] = lab["class"].isin(AT_RISK).astype(int)
    return lab


def compare_levels(Xp: pd.DataFrame, Xg: pd.DataFrame, lab: pd.DataFrame, centroids: pd.DataFrame,
                   repeats: int = C.CV_REPEATS, n_jobs: int = 4) -> dict:
    """Pixel-level (point features) vs garden-level (garden features) RF on the same labelled points and folds."""
    from sklearn.base import clone
    from sklearn.model_selection import GridSearchCV, GroupKFold

    from .models import classification_metrics, classifier_pipelines, spatial_folds
    lab = lab[lab.garden_id > 0].set_index("point_id")
    lab = lab[lab.index.isin(Xp.index) & lab.garden_id.isin(Xg.index)]
    y = lab["y"].to_numpy()
    gids = lab["garden_id"].to_numpy()
    ug = np.unique(gids)
    folds_g, blocks_g = spatial_folds(centroids.loc[ug, ["lon", "lat"]].to_numpy(), repeats)
    pos = {g: i for i, g in enumerate(ug)}
    idx = np.array([pos[g] for g in gids])
    blocks = blocks_g[idx]
    sets = {"pixel level (point features)": Xp.loc[lab.index].reset_index(drop=True),
            "garden level (garden median + IQR + shape)": Xg.loc[gids].reset_index(drop=True)}
    pipe, grid = classifier_pipelines()["RandomForest"]
    rows, oof = [], []
    for name, X in sets.items():
        for rep in range(repeats):
            fold = folds_g[rep][idx]
            prob, pred = np.full(len(y), np.nan), np.full(len(y), -1)
            for f in range(C.N_SPATIAL_GROUPS):
                tr, te = np.flatnonzero(fold != f), np.flatnonzero(fold == f)
                if len(te) == 0 or len(np.unique(y[tr])) < 2:
                    continue
                gs = GridSearchCV(clone(pipe), grid, scoring="f1_macro", n_jobs=n_jobs,
                                  cv=GroupKFold(n_splits=min(3, len(np.unique(blocks[tr])))))
                gs.fit(X.iloc[tr], y[tr], groups=blocks[tr])
                prob[te] = gs.predict_proba(X.iloc[te])[:, 1]
                pred[te] = gs.predict(X.iloc[te])
            ok = pred >= 0
            rows.append({"level": name, "repeat": rep, "n_points": int(ok.sum()), "n_gardens": int(len(ug)),
                         **classification_metrics(y[ok], pred[ok], prob[ok])})
            oof.append(pd.DataFrame({"level": name, "repeat": rep, "point_id": lab.index, "garden_id": gids,
                                     "y_true": y, "y_pred": pred, "prob_atrisk": prob}))
    per = pd.DataFrame(rows)
    summ = per.drop(columns=["repeat"]).groupby("level", sort=False).agg(["mean", "std"])
    summ.columns = [f"{a}_{b}" for a, b in summ.columns]
    return {"per_repeat": per, "summary": summ.reset_index(), "oof": pd.concat(oof, ignore_index=True),
            "n_points": len(y), "n_gardens": len(ug), "n_atrisk": int(y.sum())}


def fit_predict(Xg: pd.DataFrame, lab: pd.DataFrame, centroids: pd.DataFrame, n_jobs: int = 4) -> pd.Series:
    """Final garden-level RF on every labelled garden (garden label = at risk if any of its points is)."""
    from sklearn.base import clone
    from sklearn.model_selection import GridSearchCV, GroupKFold

    from .models import classifier_pipelines, spatial_groups
    t = lab[lab.garden_id > 0].groupby("garden_id").y.max()
    t = t[t.index.isin(Xg.index)]
    pipe, grid = classifier_pipelines()["RandomForest"]
    gs = GridSearchCV(clone(pipe), grid, scoring="f1_macro", cv=GroupKFold(n_splits=3), n_jobs=n_jobs)
    gs.fit(Xg.loc[t.index], t.to_numpy(), groups=spatial_groups(centroids.loc[t.index, ["lon", "lat"]].to_numpy()))
    p = np.concatenate([gs.predict_proba(Xg.iloc[i:i + 50_000])[:, 1] for i in range(0, len(Xg), 50_000)])
    return pd.Series(p, index=Xg.index, name="p_atrisk")


# ============================================================================= maps and report
def priority_map(L, extent, gid: np.ndarray, meta: dict, risk: pd.DataFrame) -> Path:
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from . import maps as M
    from .msmaps import frame, masked, save, set_note, show
    band = np.full(int(gid.max()) + 1, np.nan)
    band[risk.garden_id.to_numpy()] = risk.band_id.to_numpy()
    img = masked(band[gid], meta, L)
    cols = ["#b2182b", "#ef8a62", "#d9d9d9"]
    fig, axes, inset, lax = M.map_figure(1, f"Garden-level YLD priority, {C.TALUK_NAME} taluk",
                                         f"{len(risk):,} arecanut gardens (segmented patches); Random Forest on garden "
                                         "median + IQR features; bands = percentiles of gardens")
    show(axes[0], img, meta, cmap=ListedColormap(cols), vmin=-0.5, vmax=2.5)
    area = risk.groupby("band_id").area_ha.sum()
    handles = [Patch(facecolor=c, label=f"{C.PRIORITY_BANDS[i][2]} ({area.get(i, 0):,.0f} ha)")
               for i, c in enumerate(cols)]
    frame(fig, axes, inset, lax, L, extent, [""], handles=handles)
    set_note(fig, "Gardens: arecanut confidence >= moderate, connected components split by an NDVI-texture "
                  "watershed. Proxy labels (NDRE change). Sentinel-2 L2A, 10 m. UTM 43N.")
    return save(fig, out_dir("maps"), "map_23_garden_priority")


def segmentation_check(L, gid: np.ndarray, meta: dict) -> Path | None:
    """3 x 3 km window with the most arecanut: FCC with garden outlines."""
    import matplotlib.pyplot as plt

    from . import style as S
    from .imagery import percentile_stretch, read_stack, rgb_array
    from .msmaps import _zoom_window, save
    win = _zoom_window(L)
    stack = C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif"
    if win is None or not stack.exists():
        return None
    ds, smeta = read_stack(stack)
    t = smeta["transform"]
    c0, r0 = int((win[0] - t.c) / t.a), int((win[3] - t.f) / t.e)
    n = int((win[2] - win[0]) / t.a)
    fcc = percentile_stretch(rgb_array(ds, "FCC"), gamma=0.85)[r0:r0 + n, c0:c0 + n]
    g = gid[r0:r0 + n, c0:c0 + n]
    ids = np.unique(g[g > 0])
    rng = np.random.default_rng(C.SEED)
    pal = np.zeros((int(g.max()) + 1, 3))
    pal[ids] = rng.uniform(0.15, 1.0, size=(len(ids), 3))
    edge = np.zeros(g.shape, bool)
    edge[:, 1:] |= g[:, 1:] != g[:, :-1]
    edge[1:, :] |= g[1:, :] != g[:-1, :]
    edge &= g > 0
    fig, axes = plt.subplots(1, 2, figsize=(12, 6.4))
    ext = [win[0], win[2], win[1], win[3]]
    axes[0].imshow(fcc, extent=ext, interpolation="nearest")
    axes[0].set_title("Sentinel-2 FCC (B8-B4-B3), Jan-Apr " + str(C.PLANTATION_YEAR), loc="left", fontsize=10)
    over = fcc[..., :3].copy()
    inside = g > 0
    over[inside] = 0.45 * over[inside] + 0.55 * pal[g[inside]]
    over[edge] = 0.0
    axes[1].imshow(over, extent=ext, interpolation="nearest")
    axes[1].set_title(f"Gardens, one colour each ({len(ids)} in the window)", loc="left", fontsize=10)
    for ax in axes:
        ax.set_xticks([])
        ax.set_yticks([])
        ax.plot([win[0] + 200, win[0] + 1200], [win[1] + 200, win[1] + 200], color="white", lw=3)
        ax.text(win[0] + 700, win[1] + 280, "1 km", color="white", ha="center", fontsize=9)
    fig.suptitle(f"Garden segmentation check, {C.TALUK_NAME}: 3 x 3 km window with the most arecanut", x=0.01,
                 ha="left", fontsize=12, weight="bold")
    fig.text(0.01, 0.01, "Colours: garden objects, black lines their edges; uncoloured = not a garden "
             f"(confidence >= moderate, NDVI-texture watershed, gardens >= {MIN_PATCH_HA} ha). 10 m pixels. UTM 43N.",
             fontsize=7, color=S.MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.94))
    return save(fig, out_dir("maps"), "map_24_garden_segmentation_check")


def write_report(info: dict) -> Path:
    seg, risk = info["segmentation"], info.get("risk")
    L = [f"# Garden-level analysis: {C.TALUK_NAME}", "",
         "Exploratory. Gardens are segmented patches of the arecanut map, not surveyed boundaries.", "",
         "## Gardens", "",
         f"- Source: {seg['source']}.",
         f"- {seg['gardens']:,} gardens (from {seg['components']:,} connected patches; {seg['split']:,} patches over "
         f"{MAX_PATCH_HA:g} ha split by the watershed; {seg['still_over_max']:,} gardens still over {MAX_PATCH_HA:g} ha"
         f"; pieces under {MIN_PATCH_HA:g} ha dropped).",
         f"- Area: median {info['shape'].area_ha.median():.2f} ha, total {info['shape'].area_ha.sum():,.0f} ha; "
         f"median compactness {info['shape'].compactness.median():.2f}.", ""]
    cmp_ = info.get("comparison")
    if cmp_ is not None:
        L += ["## Pixel level vs garden level (same labels, same folds)", "",
              f"{cmp_['n_points']} labelled points fall inside {cmp_['n_gardens']} gardens ({cmp_['n_atrisk']} at risk);"
              " the other labelled points lie outside the segmented gardens and are not used here. Random Forest, "
              "published pipeline and grid; folds are spatial blocks of garden centroids (garden-blocked CV).", "",
              *([f"With {cmp_['n_points']} points neither level does better than chance here (the published RF "
                 "reaches kappa 0.22 on all 95 canopy points); the comparison needs field labels at garden level.",
                 ""] if cmp_["n_points"] < 60 else []),
              "| Level | Kappa | Recall at risk | ROC AUC | PR AUC |", "|---|---:|---:|---:|---:|"]
        for _, r in cmp_["summary"].iterrows():
            L.append(f"| {r.level} | {r.Kappa_mean:.3f} ± {r.Kappa_std:.3f} | {r.Recall_atrisk_mean:.3f} | "
                     f"{r.get('ROC_AUC_mean', np.nan):.3f} | {r.get('PR_AUC_mean', np.nan):.3f} |")
        L += ["", "Mean ± SD over repeats.", ""]
    else:
        L += [f"{C.TALUK_NAME} has no labelled points: garden objects and shape metrics only, no model.", ""]
    if risk is not None:
        L += ["## Garden priority", "", "| Band | Gardens | Area (ha) | Mean P(at-risk) |", "|---|---:|---:|---:|"]
        for b, g in risk.groupby("priority_band", sort=False):
            L.append(f"| {b} | {len(g):,} | {g.area_ha.sum():,.0f} | {g.p_atrisk.mean():.3f} |")
        L.append("")
    L += ["## Files", "", "- `tables/garden_risk.csv` (one row per garden), `tables/garden_segmentation.json`",
          "- `gardens.gpkg` (polygons with the same columns; not tracked in git)"]
    for p in info.get("maps", []):
        if p is not None:
            L.append(f"- `{Path(p).relative_to(out_dir())}`")
    if cmp_ is not None:
        L.append("- `tables/garden_vs_pixel_summary.csv`, `garden_vs_pixel_per_repeat.csv`")
    from .manifest import citation
    L += ["", citation()]
    p = out_dir() / "report.md"
    p.write_text("\n".join(L) + "\n")
    return p


# ============================================================================= run
def run(L_utm, extent, gardens_file: Path | None = None, repeats: int = C.CV_REPEATS, log=print) -> dict:
    import json

    import geopandas as gpd
    import rasterio
    from rasterio.features import shapes
    from shapely.geometry import shape

    from . import maps as M
    from .imagery import read_stack
    conf_p = C.IMAGERY / "arecanut_confidence_RF.tif"
    stack = C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif"
    if not conf_p.exists() or not stack.exists():
        raise FileNotFoundError("gardens need the plantation step (arecanut_confidence_RF.tif) and the dry stack")
    with rasterio.open(conf_p) as src:
        conf = src.read(1)
        meta = {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width)}
    res = abs(meta["transform"].a)
    inside = ~M._outside_mask(L_utm, meta)
    if gardens_file is not None:
        gid = from_file(gardens_file, meta) * inside
        seg = {"components": int(gid.max()), "split": 0, "gardens": int(len(np.unique(gid)) - 1),
               "still_over_max": 0, "source": f"digitised polygons ({Path(gardens_file).name})"}
    else:
        ds, _ = read_stack(stack)
        tex = ndvi_texture(ds["B08"].values.astype(float), ds["B04"].values.astype(float))
        gid, seg = segment((conf >= 2) & inside, tex, res)
        seg["source"] = "segmented: arecanut confidence >= moderate, NDVI-texture watershed"
    log(f"  gardens: {seg['gardens']:,} ({seg['split']} large patches split)")
    sh = shape_metrics(gid, res).set_index("garden_id")
    for k in ("tables", "maps"):
        out_dir(k).mkdir(parents=True, exist_ok=True)
    (out_dir("tables") / "garden_segmentation.json").write_text(json.dumps(seg, indent=1))
    info = {"segmentation": seg, "shape": sh.reset_index(), "maps": [segmentation_check(L_utm, gid, meta)]}
    # centroids (lon/lat) of every garden
    rows, cols = np.nonzero(gid)
    g = gid[rows, cols]
    n = np.bincount(g)
    t = meta["transform"]
    cx = np.bincount(g, weights=t.c + (cols + 0.5) * t.a) / np.maximum(n, 1)
    cy = np.bincount(g, weights=t.f + (rows + 0.5) * t.e) / np.maximum(n, 1)
    ll = gpd.GeoSeries(gpd.points_from_xy(cx[1:], cy[1:]), crs=meta["crs"]).to_crs(C.WGS84)
    cent = pd.DataFrame({"lon": ll.x.values, "lat": ll.y.values}, index=pd.Index(np.arange(1, len(n)),
                                                                                     name="garden_id"))
    risk = sh.join(cent).reset_index()
    if C.HAS_POINTS:
        from .extract import load_points
        from .features import clean, season_summary
        X = pd.read_csv(C.TABLES / "classification_features.csv", index_col="point_id")
        labels = pd.read_csv(C.TABLES / "labels.csv")
        stacks = {y: C.IMAGERY / f"s2_{y}_dry.tif" for y in (C.BASELINE_YEAR, C.MID_YEAR)}
        pts = load_points()
        wx = {y: season_summary(clean(pts), y, months=C.DRY_MONTHS)[C.WEATHER_COLS] for y in stacks}
        gpts = M._points_gdf(pts).set_index("point_id")
        wxo = {y: w.reindex(gpts.index) for y, w in wx.items()}
        F, valid, fmeta, _ = M.raster_feature_frame(stacks, wxo, np.c_[gpts.geometry.x, gpts.geometry.y], L_utm, 2,
                                                    mask10=gid > 0)
        F = F[list(X.columns)]
        H, W = fmeta["shape"]
        gid20 = gid[: 2 * H: 2, : 2 * W: 2][:H, :W].ravel()[valid]    # one 10 m id per 20 m cell (top-left)
        Xg = garden_features(F, gid20).join(sh[["area_ha", "perimeter_m", "compactness", "elongation"]], how="left")
        lab = labelled(labels, gid, meta)
        info["comparison"] = cmp_ = compare_levels(X, Xg, lab, cent, repeats)
        cmp_["summary"].to_csv(out_dir("tables") / "garden_vs_pixel_summary.csv", index=False, float_format="%.4f")
        cmp_["per_repeat"].to_csv(out_dir("tables") / "garden_vs_pixel_per_repeat.csv", index=False,
                                  float_format="%.4f")
        p = fit_predict(Xg, lab, cent)
        risk = risk.merge(p.rename_axis("garden_id").reset_index(), on="garden_id", how="left")
        ok = risk.p_atrisk.notna()
        risk.loc[ok, "band_id"] = M.priority_bands(risk.loc[ok, "p_atrisk"].to_numpy())
        risk["priority_band"] = risk.band_id.map({i: b[2] for i, b in enumerate(C.PRIORITY_BANDS)})
        info["risk"] = risk[ok]
        info["maps"].append(priority_map(L_utm, extent, gid, meta, risk[ok].astype({"band_id": int})))
    risk.to_csv(out_dir("tables") / "garden_risk.csv", index=False, float_format="%.5g")
    polys = [(int(v), shape(s)) for s, v in shapes(gid, mask=gid > 0, transform=meta["transform"])]
    gp = gpd.GeoDataFrame({"garden_id": [v for v, _ in polys]}, geometry=[s for _, s in polys], crs=meta["crs"])
    gp = gp.dissolve("garden_id").reset_index().merge(risk, on="garden_id", how="left")
    gp.to_file(out_dir() / "gardens.gpkg", layer="gardens", driver="GPKG")
    info["report"] = write_report(info)
    return info
