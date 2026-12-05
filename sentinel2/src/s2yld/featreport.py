"""Maps, figures, hotspot tables and the report for the feature-extraction phases (Improvements C, D, E).

Everything goes to ``outputs/features/<taluk>/`` (maps/, figures/, tables/, report.md); the classifier variants
themselves live under ``outputs/experiments/<taluk>/<variant>/`` like the sensor variants.

- C, drainage/waterlogging: map_15_twi (TWI and HAND), map_16_dist_stream (OSM waterways and DEM drainage lines),
  map_17_soil_clay (SoilGrids clay and sand drawn as 250 m cells); figures hydro_by_class and
  twi_partial_dependence.
- D, spread: Gi* hotspots of the relative dNDRE change on a 100 m arecanut grid and at the labelled points
  (map_18_dndre_hotspots, tables/hotspot_summary.csv and per-location tables), local Moran's I at the points.
- E, time series: map_19_ndre_trend_arecanut; figures ts_example_curves and ts_importance.

All descriptive: labels are proxies derived from NDRE change, so feature-label association is not validation.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import config as C
from . import maps as M
from . import style as S
from .msmaps import frame, masked, read, save, set_note, show

BAND_POINTS_M = 2000.0   # Gi*/Moran distance band at the labelled points (until Phase F estimates a range)
BAND_GRID_M = 500.0      # on the 100 m arecanut grid
GRID_M = 100.0
MIN_ARECA_SHARE = 0.5
AT_RISK = ("Stressed", "Suspected YLD")
HYDRO_NOTE = ("Terrain: Copernicus DEM GLO-30 (hydrology at 30 m: priority-flood fill, D8, TWI = ln(a/tan b), "
              "HAND above D8 drainage cells with >= 0.5 km2 upstream). UTM 43N.")


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "features" / C.AOI
    return base / kind if kind else base


def _areca_mask() -> tuple[np.ndarray, dict]:
    from .plantation import CLASS_IDS
    cls, meta = read(C.IMAGERY / "landcover_final.tif")
    return np.nan_to_num(cls) == CLASS_IDS["Arecanut"], meta


def _at_risk(labels: pd.DataFrame) -> pd.Series:
    return labels["class"].isin(AT_RISK)


# ----------------------------------------------------------------------------- Phase C maps
def hydro_maps(L, extent) -> list[Path]:
    import geopandas as gpd
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    hp = C.IMAGERY / "anc_hydro.tif"
    if not hp.exists():
        return []
    mdir, out = out_dir("maps"), []
    twi, meta = read(hp, "twi")
    hand, _ = read(hp, "hand")
    twi, hand = masked(twi, meta, L), masked(hand, meta, L)
    fig, axes, inset, lax = M.map_figure(2, f"Wetness and drainage position, {C.TALUK_NAME}",
                                         "Topographic wetness index (left) and height above nearest drainage (right); "
                                         "high TWI and low HAND = where water collects")
    lo, hi = np.nanpercentile(twi, [2, 98])
    im = show(axes[0], twi, meta, cmap=S.SEQ_BLUE, vmin=lo, vmax=hi)
    im2 = show(axes[1], hand, meta, cmap=S.SEQ_BLUE.reversed(), vmin=0, vmax=float(np.nanpercentile(hand, 95)))
    frame(fig, axes, inset, lax, L, extent, ["TWI", "HAND (m)"], cbar=im, cbar_label="TWI (left)", legend_y=0.40)
    cax = lax.inset_axes([0.05, 0.64, 0.8, 0.05])
    fig.colorbar(im2, cax=cax, orientation="horizontal", label="HAND, m (right; dark = low)")
    set_note(fig, HYDRO_NOTE)
    out.append(save(fig, mdir, "map_15_twi"))

    names = set(_bands(hp))
    dd, _ = read(hp, "dist_drainage_m")
    dl, _ = read(hp, "drainage_line") if "drainage_line" in names else (None, None)
    panels = [("dist_drainage_m", masked(dd, meta, L), "Distance to DEM drainage lines (m)")]
    if "dist_stream_m" in names:
        ds, _ = read(hp, "dist_stream_m")
        panels.insert(0, ("dist_stream_m", masked(ds, meta, L), "Distance to OSM waterways (m)"))
    fig, axes, inset, lax = M.map_figure(len(panels), f"Distance to streams and drainage lines, {C.TALUK_NAME}",
                                         "OpenStreetMap waterways (river, stream, canal, drain) are incomplete here; "
                                         "DEM drainage lines cover every valley")
    vmax = float(np.nanpercentile(np.concatenate([p[1][np.isfinite(p[1])] for p in panels]), 98))
    handles = []
    for ax, (name, arr, _) in zip(axes, panels):
        im = show(ax, arr, meta, cmap=S.SEQ_BLUE.reversed(), vmin=0, vmax=vmax)
        if name == "dist_stream_m":
            gp = C.BOUNDARY_DIR / f"osm_waterways_{C.AOI}.gpkg"
            if gp.exists():
                ww = gpd.read_file(gp).to_crs(C.UTM)
                ww.plot(ax=ax, color=S.INK, linewidth=0.4, zorder=3)
                handles = [Line2D([], [], color=S.INK, lw=1, label=f"OSM waterways ({len(ww):,} lines)")]
        elif dl is not None:
            lines = masked(np.where(np.nan_to_num(dl) > 0, 1.0, np.nan), meta, L)
            ax.imshow(lines, extent=M._raster_extent(meta), interpolation="nearest", zorder=3,
                      cmap=plt.matplotlib.colors.ListedColormap([S.INK]), vmin=0, vmax=1)
            handles.append(Patch(facecolor=S.INK, label="DEM drainage cells"))
    frame(fig, axes, inset, lax, L, extent, [p[2] for p in panels], cbar=im, cbar_label="Distance (m)",
          handles=handles)
    set_note(fig, HYDRO_NOTE + " Waterways: OpenStreetMap contributors (ODbL).")
    out.append(save(fig, mdir, "map_16_dist_stream"))

    soil = _soil_cells()
    if soil is not None:
        (clay, sand), smeta = soil
        clay, sand = masked(clay, smeta, L), masked(sand, smeta, L)
        fig, axes, inset, lax = M.map_figure(2, f"Topsoil texture, {C.TALUK_NAME}",
                                             "SoilGrids 2.0 clay and sand, 0-30 cm thickness-weighted; each square is "
                                             "a 250 m cell (a regional estimate, not a field measurement)")
        lo = float(np.nanmin([np.nanpercentile(clay, 2), np.nanpercentile(sand, 2)]))
        hi = float(np.nanmax([np.nanpercentile(clay, 98), np.nanpercentile(sand, 98)]))
        im = show(axes[0], clay, smeta, cmap=S.SEQ_BLUE, vmin=lo, vmax=hi)
        show(axes[1], sand, smeta, cmap=S.SEQ_BLUE, vmin=lo, vmax=hi)
        frame(fig, axes, inset, lax, L, extent, ["Clay (%)", "Sand (%)"], cbar=im, cbar_label="% of fine earth")
        set_note(fig, "Soil: ISRIC SoilGrids 2.0, 250 m (CC BY 4.0), WCS mean; cells reprojected nearest-neighbour "
                      "to UTM 43N.")
        out.append(save(fig, mdir, "map_17_soil_clay"))
    return out


def _bands(path: Path) -> list[str]:
    import rasterio
    with rasterio.open(path) as src:
        return list(src.descriptions)


def _soil_cells():
    """Clay and sand (%) on a 250 m UTM grid from the cached native SoilGrids tiles (no resampling blur)."""
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject

    from .soil import DEPTHS, PROPERTIES, weighted_depth_mean
    cache = C.IMAGERY / "soilgrids"
    if not all((cache / f"{p}_{d}.tif").exists() for p in ("clay", "sand") for d in DEPTHS):
        return None
    _, ref = read(C.IMAGERY / "anc_hydro.tif", "twi")
    b = ref["bounds"]
    w = int(np.ceil((b.right - b.left) / 250))
    h = int(np.ceil((b.top - b.bottom) / 250))
    tr = from_origin(b.left, b.top, 250, 250)
    res = []
    for prop in ("clay", "sand"):
        layers = {}
        for d in DEPTHS:
            with rasterio.open(cache / f"{prop}_{d}.tif") as src:
                raw = src.read(1).astype("float64")
                arr = np.where((raw <= 0) | (raw == (src.nodata if src.nodata is not None else -1e30)), np.nan,
                               raw * PROPERTIES[prop])
                dst = np.full((h, w), np.nan)
                reproject(arr, dst, src_transform=src.transform, src_crs=src.crs, dst_transform=tr, dst_crs=C.UTM,
                          resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
            layers[d] = dst
        res.append(weighted_depth_mean(layers))
    return res, {"transform": tr, "crs": C.UTM, "shape": (h, w), "bounds": b}


# ----------------------------------------------------------------------------- Phase C figures
def hydro_by_class(labels: pd.DataFrame, feats: pd.DataFrame) -> tuple[Path, pd.DataFrame]:
    from scipy.stats import mannwhitneyu
    df = feats.join(labels.set_index("point_id")["class"], how="inner")
    df = df[df["class"] != "Non-canopy"]
    risk = df["class"].isin(AT_RISK)
    cols = list(feats.columns)
    ncol = 4
    nrow = int(np.ceil(len(cols) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(3.1 * ncol, 2.9 * nrow + 0.9), squeeze=False)
    rows = []
    rng = np.random.default_rng(0)
    for ax, c in zip(axes.flat, cols):
        a, b = df.loc[~risk, c].dropna(), df.loc[risk, c].dropna()
        p = float(mannwhitneyu(a, b).pvalue) if len(a) > 2 and len(b) > 2 else np.nan
        rows.append({"feature": c, "n_healthy": len(a), "n_at_risk": len(b), "median_healthy": a.median(),
                     "median_at_risk": b.median(), "mannwhitney_p": p})
        for k, (vals, col) in enumerate(((a, S.SERIES[0]), (b, S.SERIES[1]))):
            ax.boxplot([vals], positions=[k], widths=0.5, showfliers=False,
                       medianprops={"color": S.INK}, boxprops={"color": S.AXIS}, whiskerprops={"color": S.AXIS},
                       capprops={"color": S.AXIS})
            ax.scatter(k + rng.uniform(-0.15, 0.15, len(vals)), vals, s=9, color=col, alpha=0.75, zorder=3)
        ax.set_xticks([0, 1], [f"Healthy\n(n={len(a)})", f"At risk\n(n={len(b)})"])
        ax.set_title(f"{c}\nMann-Whitney p = {p:.2f}", fontsize=9, loc="left")
    for ax in list(axes.flat)[len(cols):]:
        ax.set_axis_off()
    fig.suptitle(f"Drainage and soil covariates by proxy class, {C.TALUK_NAME}", x=0.01, ha="left",
                 fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.03, 1, 0.97))
    S.note(fig, "Labelled canopy points; at risk = Stressed + Suspected YLD (proxy labels from NDRE change). "
                "Uncorrected p-values, descriptive only.")
    return save(fig, out_dir("figures"), "hydro_by_class"), pd.DataFrame(rows)


def twi_partial_dependence(labels: pd.DataFrame) -> Path | None:
    """Partial dependence of the at-risk probability on TWI for an RF refit on the 'hydro' variant table."""
    from ast import literal_eval

    from .models import _fit_params, classifier_pipelines
    tdir = C.variant_dir("hydro", "tables")
    if not (tdir / "classification_features.csv").exists():
        return None
    X = pd.read_csv(tdir / "classification_features.csv", index_col="point_id")
    lab = labels.set_index("point_id")
    lab = lab[lab["class"] != "Non-canopy"]
    X = X.loc[X.index.intersection(lab.index)]
    y = lab.loc[X.index, "class"].isin(AT_RISK).astype(int).values
    folds = pd.read_csv(tdir / "classification_folds.csv")
    best = literal_eval(folds[folds.model.eq("RandomForest")].best_params.mode().iloc[0])
    pipe, _ = classifier_pipelines()["RandomForest"]
    pipe.set_params(**best).fit(X, y, **_fit_params("RandomForest", y))
    kept = np.array(X.columns)[pipe.named_steps["corr"].get_support()]
    used = "twi" in kept[pipe.named_steps["select"].get_support()]
    grid = np.linspace(*np.nanpercentile(X["twi"], [5, 95]), 25)
    pd_vals, ice = [], []
    for g in grid:
        Xg = X.copy()
        Xg["twi"] = g
        p = pipe.predict_proba(Xg)[:, 1]
        pd_vals.append(p.mean())
        ice.append(p)
    ice = np.array(ice)
    fig, (ax, ax2) = plt.subplots(2, 1, figsize=(7.5, 6.2), sharex=True, gridspec_kw={"height_ratios": [3, 1]})
    for j in range(ice.shape[1]):
        ax.plot(grid, ice[:, j], color=S.GRID, lw=0.6)
    ax.plot(grid, pd_vals, color=S.SERIES[0], lw=2.2, label="Partial dependence (mean)")
    ax.set_ylabel("P(at risk)")
    ax.legend(loc="upper left")
    ax.set_title("Thin lines: individual points (ICE)", fontsize=9, loc="left", color=S.INK_2)
    risk = y == 1
    ax2.scatter(X["twi"][~risk], np.zeros((~risk).sum()), s=12, color=S.SERIES[0], alpha=0.7, label="Healthy")
    ax2.scatter(X["twi"][risk], np.ones(risk.sum()), s=12, color=S.SERIES[1], alpha=0.7, label="At risk")
    ax2.set_yticks([0, 1], ["Healthy", "At risk"])
    ax2.set_ylim(-0.6, 1.6)
    ax2.set_xlabel("Topographic wetness index (TWI)")
    fig.suptitle(f"How the 'hydro' Random Forest responds to TWI, {C.TALUK_NAME}", x=0.01, ha="left",
                 fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    S.note(fig, "RF refit on all labelled points with the most frequent CV hyper-parameters. "
           + ("TWI is among the selected features." if used else
              "TWI was dropped by the correlation/feature-selection steps, so the curve is flat by construction."))
    return save(fig, out_dir("figures"), "twi_partial_dependence")


# ----------------------------------------------------------------------------- Phase D hotspots
def dndre_grid(cell_m: float = GRID_M) -> tuple[pd.DataFrame, dict] | None:
    """Relative dNDRE (robust z over arecanut, as map_04b) averaged on a 100 m grid of mostly-arecanut cells."""
    p0 = C.IMAGERY / f"s2_{C.BASELINE_YEAR}_dry_NDRE.tif"
    p1 = C.IMAGERY / f"s2_{C.FINAL_YEAR}_dry_NDRE.tif"
    if not (p0.exists() and p1.exists() and (C.IMAGERY / "landcover_final.tif").exists()):
        return None
    a0, meta = read(p0)
    a1, _ = read(p1)
    areca, _ = _areca_mask()
    d = a1 - a0
    sel = areca & np.isfinite(d)
    med = float(np.median(d[sel]))
    mad = float(np.median(np.abs(d[sel] - med)) * 1.4826)
    z = np.where(sel, (d - med) / (mad + 1e-9), np.nan)
    f = int(round(cell_m / abs(meta["transform"].a)))
    H, W = (z.shape[0] // f) * f, (z.shape[1] // f) * f
    zb = z[:H, :W].reshape(H // f, f, W // f, f)
    share = sel[:H, :W].reshape(H // f, f, W // f, f).mean(axis=(1, 3))
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)      # cells without arecanut: all-NaN
        zm = np.nanmean(zb, axis=(1, 3))
    rr, cc = np.nonzero((share >= MIN_ARECA_SHARE) & np.isfinite(zm))
    t = meta["transform"]
    x = t.c + (cc + 0.5) * f * t.a
    y = t.f + (rr + 0.5) * f * t.e
    gmeta = {"transform": t @ t.scale(f, f), "crs": meta["crs"], "shape": (H // f, W // f)}
    return pd.DataFrame({"row": rr, "col": cc, "x": x, "y": y, "dndre_z": zm[rr, cc],
                         "areca_share": share[rr, cc]}), gmeta


def hotspots(labels: pd.DataFrame | None) -> dict:
    """Gi* (grid and points) and local Moran's I (points) with Benjamini-Hochberg FDR at 5 %."""
    import geopandas as gpd

    from . import spread as SP
    tdir = out_dir("tables")
    tdir.mkdir(parents=True, exist_ok=True)
    summary, res = [], {}
    g = dndre_grid()
    if g is not None:
        cells, gmeta = g
        xy = cells[["x", "y"]].to_numpy()
        gi = SP.getis_ord_gi_star(cells.dndre_z.to_numpy(), xy, BAND_GRID_M)
        cells = pd.concat([cells, gi], axis=1)
        cells["gi_q"] = SP.fdr_bh(cells.gi_p.to_numpy())
        # value = relative dNDRE: a "cold" spot is a cluster of stronger-than-typical decline
        cells["hotspot"] = SP.hotspot_class(cells.gi_z.to_numpy(), cells.gi_q.to_numpy())
        cells.round(5).to_csv(tdir / "hotspots_grid_100m.csv", index=False)
        res["grid"], res["grid_meta"] = cells, gmeta
        summary.append(_summ("arecanut grid 100 m", "Gi*", cells, BAND_GRID_M))
    if labels is not None and "dNDRE_adj" in labels:
        pts = labels[(labels["class"] != "Non-canopy") & labels["dNDRE_adj"].notna()].reset_index(drop=True)
        gp = gpd.GeoSeries(gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84).to_crs(C.UTM)
        xy = np.column_stack([gp.x, gp.y])
        v = pts.dNDRE_adj.to_numpy()
        gi = SP.getis_ord_gi_star(v, xy, BAND_POINTS_M)
        lm = SP.local_moran(v, xy, BAND_POINTS_M).drop(columns="n_neighbours")
        P = pd.concat([pts[["point_id", "lon", "lat", "class", "dNDRE_adj"]], gi, lm], axis=1)
        P["gi_q"], P["moran_q"] = SP.fdr_bh(P.gi_p.to_numpy()), SP.fdr_bh(P.moran_p.to_numpy())
        P["hotspot"] = SP.hotspot_class(P.gi_z.to_numpy(), P.gi_q.to_numpy())
        P.round(5).to_csv(tdir / "hotspots_points.csv", index=False)
        res["points"] = P
        summary.append(_summ("labelled points", "Gi*", P, BAND_POINTS_M))
        sig = P.moran_q <= 0.05
        summary.append({"level": "labelled points", "statistic": "local Moran's I", "band_m": BAND_POINTS_M,
                        "n": len(P), "n_significant_q05": int(sig.sum()),
                        "n_HH": int((sig & P.quadrant.eq("HH")).sum()), "n_LL": int((sig & P.quadrant.eq("LL")).sum()),
                        "median_neighbours": float(P.n_neighbours.median()),
                        "global_moran_I": float(_global_moran(v, xy, BAND_POINTS_M))})
    if summary:
        pd.DataFrame(summary).to_csv(tdir / "hotspot_summary.csv", index=False)
    res["summary"] = pd.DataFrame(summary)
    return res


def _summ(level, stat, df, band):
    return {"level": level, "statistic": stat, "band_m": band, "n": len(df),
            "n_significant_q05": int((df.gi_q <= 0.05).sum()),
            "n_decline_cluster": int(df.hotspot.eq("cold").sum()), "n_gain_cluster": int(df.hotspot.eq("hot").sum()),
            "median_neighbours": float(df.n_neighbours.median())}


def _global_moran(v, xy, band):
    from .spread import band_weights
    z = (v - v.mean()) / v.std()
    w = band_weights(xy, band, self_weight=False)
    return float(len(z) / w.sum() * (z @ (w @ z)) / (z @ z))


def hotspot_map(L, extent, res: dict) -> Path | None:
    from matplotlib.colors import ListedColormap
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    if "grid" not in res:
        return None
    cells, gm = res["grid"], res["grid_meta"]
    code = {"cold": 0, "not significant": 1, "hot": 2}
    arr = np.full(gm["shape"], np.nan)
    arr[cells.row, cells.col] = cells.hotspot.map(code)
    cols = ["#b5302f", "#d6d5ce", "#1c5cab"]
    fig, axes, inset, lax = M.map_figure(1, f"Clusters of NDRE decline on arecanut, {C.TALUK_NAME}",
                                         f"Getis-Ord Gi* on the relative dNDRE ({C.BASELINE_YEAR} to {C.FINAL_YEAR} "
                                         f"dry season), 100 m cells, {BAND_GRID_M:.0f} m band, FDR q <= 0.05")
    show(axes[0], arr, gm, cmap=ListedColormap(cols), vmin=-0.5, vmax=2.5)
    ha = (GRID_M ** 2) / 1e4
    n = cells.hotspot.value_counts()
    handles = [Patch(facecolor=cols[0], label=f"Decline cluster: {n.get('cold', 0) * ha:,.0f} ha"),
               Patch(facecolor=cols[2], label=f"Gain cluster: {n.get('hot', 0) * ha:,.0f} ha"),
               Patch(facecolor=cols[1], label=f"Not significant: {n.get('not significant', 0) * ha:,.0f} ha")]
    if "points" in res:
        import geopandas as gpd
        P = res["points"]
        gp = gpd.GeoSeries(gpd.points_from_xy(P.lon, P.lat), crs=C.WGS84).to_crs(C.UTM)
        sig = P.hotspot.ne("not significant").to_numpy()
        axes[0].scatter(gp.x[~sig], gp.y[~sig], s=14, facecolor="white", edgecolor=S.INK, lw=0.6, zorder=4)
        axes[0].scatter(gp.x[sig], gp.y[sig], s=22, facecolor=S.INK, edgecolor="white", lw=0.6, zorder=5)
        handles += [Line2D([], [], marker="o", ls="", mfc="white", mec=S.INK, label="Point: not significant"),
                    Line2D([], [], marker="o", ls="", mfc=S.INK, mec="white",
                           label=f"Point: significant ({BAND_POINTS_M / 1000:.0f} km band)")]
    frame(fig, axes, inset, lax, L, extent, [""], handles=handles)
    set_note(fig, "Cells with >= 50 % arecanut (published map). Descriptive: Gi* finds clusters of similar values, "
                  "not causes. Sentinel-2 L2A via Microsoft Planetary Computer. UTM 43N.")
    return save(fig, out_dir("maps"), "map_18_dndre_hotspots")


# ----------------------------------------------------------------------------- Phase E
def trend_map(L, extent) -> Path | None:
    from rasterio.warp import Resampling, reproject
    from matplotlib.patches import Patch

    from .timeseries import raster_path
    tp = raster_path()
    if not tp.exists() or not (C.IMAGERY / "landcover_final.tif").exists():
        return None
    tr, meta = read(tp, "ts_ndre_theilsen")
    areca, am = _areca_mask()
    share = np.full(meta["shape"], np.nan)
    reproject(areca.astype("float32"), share, src_transform=am["transform"], src_crs=am["crs"],
              dst_transform=meta["transform"], dst_crs=meta["crs"], resampling=Resampling.average)
    tr = np.where(share >= MIN_ARECA_SHARE, tr, np.nan)
    tr = masked(tr, meta, L)
    lim = float(np.nanpercentile(np.abs(tr), 98))
    fig, axes, inset, lax = M.map_figure(1, f"NDRE trend on arecanut before the label period, {C.TALUK_NAME}",
                                         f"Theil-Sen slope of monthly NDRE, {C.BASELINE_YEAR}-01 to "
                                         f"{C.MID_YEAR}-04 (40 m cells with >= 50 % arecanut); red = declining")
    axes[0].set_facecolor("#f0efec")
    im = show(axes[0], tr, meta, cmap=S.DIVERGING, vmin=-lim, vmax=lim)
    frame(fig, axes, inset, lax, L, extent, [""], cbar=im, cbar_label="NDRE change per year",
          cbar_ticks=[-round(lim, 2), 0, round(lim, 2)],
          handles=[Patch(facecolor="#f0efec", edgecolor=S.AXIS, label="Not arecanut / too few months")])
    set_note(fig, "Monthly SCL-masked Sentinel-2 medians (40 m; Microsoft Planetary Computer); median of pairwise "
                  "slopes, >= 3 valid months (cells with < 8 months are shown but less reliable). UTM 43N.")
    return save(fig, out_dir("maps"), "map_19_ndre_trend_arecanut")


def ts_example_curves(labels: pd.DataFrame, ts: pd.DataFrame) -> Path | None:
    """Monthly NDRE at six labelled points with the fitted harmonic model."""
    import rasterio

    from .imagery import monthly_paths
    from .sensor_features import _point_xy, sample_points
    from .timeseries import decimal_years, design, harmonic_fit, months
    lab = labels.set_index("point_id")
    df = ts.join(lab["class"], how="inner")
    df = df[(df["class"] != "Non-canopy") & (df.ts_n_obs >= 10)]
    if df.empty:
        return None
    risk = df[df["class"].isin(AT_RISK)].sort_values("ts_ndre_trend")
    ok = df[df["class"].eq("Healthy")]
    ok = ok.iloc[(ok.ts_ndre_trend - ok.ts_ndre_trend.median()).abs().argsort()]
    pick = list(risk.index[:3]) + list(ok.index[:3])
    pts = labels.drop_duplicates("point_id").set_index("point_id").loc[pick].reset_index()
    ids, x, y = _point_xy(pts)
    dates = months()
    Y = np.full((len(dates), len(pick)), np.nan)
    for i, d in enumerate(dates):
        p = monthly_paths(d.year, d.month)["NDRE"]
        if p.exists():
            with rasterio.open(p) as src:
                a = src.read(1).astype("float64")
                if src.nodata is not None and np.isfinite(src.nodata):
                    a[a == src.nodata] = np.nan
                Y[i] = sample_points(a, {"transform": src.transform, "shape": a.shape}, x, y)
    t = decimal_years(dates)
    tf = np.linspace(t[0], t[-1], 200)
    fit = harmonic_fit(t, Y)
    fig, axes = plt.subplots(2, 3, figsize=(12, 6.4), sharex=True, sharey=True)
    for k, (ax, pid) in enumerate(zip(axes.flat, ids)):
        beta = np.array([fit["mean"][k], fit["trend"][k]])
        Xf = design(np.concatenate([t, tf]))[len(t):]
        Xf[:, 1] = tf - t.mean()
        coef = np.linalg.lstsq(design(t)[np.isfinite(Y[:, k])], Y[np.isfinite(Y[:, k]), k], rcond=None)[0]
        col = S.SERIES[1] if k < 3 else S.SERIES[0]
        curve = Xf @ coef
        ax.plot(tf, curve, color=col, lw=1.6)
        ax.plot(tf, curve.mean() + beta[1] * (tf - tf.mean()), color=S.MUTED, lw=1, ls="--")
        ax.scatter(t, Y[:, k], s=14, color=S.INK, zorder=3)
        ax.set_title(f"{pid} ({lab.loc[pid, 'class']})\ntrend {fit['trend'][k]:+.3f}/yr, "
                     f"{int(fit['n_obs'][k])} months", fontsize=9, loc="left")
    for ax in axes[1]:
        ax.set_xlabel("Year")
    for ax in axes[:, 0]:
        ax.set_ylabel("NDRE (monthly median)")
    fig.suptitle(f"Monthly NDRE and harmonic fits before the label period, {C.TALUK_NAME}", x=0.01, ha="left",
                 fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    S.note(fig, "Top row: the three at-risk points with the steepest fitted decline; bottom row: healthy points "
                "with median trend. Solid = harmonic model; dashed = its linear trend drawn through the curve's mean.")
    return save(fig, out_dir("figures"), "ts_example_curves")


def ts_importance() -> Path | None:
    p = C.variant_dir("timeseries", "tables") / "classification_permutation_importance.csv"
    if not p.exists():
        return None
    imp = pd.read_csv(p, index_col=0)["RandomForest"].sort_values(ascending=False).head(15)[::-1]
    fig, ax = plt.subplots(figsize=(8, 5.6))
    cols = [S.SERIES[1] if n.startswith("ts_") else S.SENSOR_COLORS["S2"] for n in imp.index]
    ax.barh(imp.index, imp.values, color=cols)
    ax.axvline(0, color=S.AXIS, lw=0.8)
    ax.set_xlabel("Permutation importance (drop in macro-F1)")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=S.SERIES[1], label="Time-series feature"),
                       Patch(color=S.SENSOR_COLORS["S2"], label="Seasonal Sentinel-2 feature")], loc="lower right")
    fig.suptitle(f"Top features of the 'timeseries' Random Forest, {C.TALUK_NAME}", x=0.01, ha="left",
                 fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    S.note(fig, "Final model on all labelled points; importances on the training data, so optimistic.")
    return save(fig, out_dir("figures"), "ts_importance")


# ----------------------------------------------------------------------------- report
def _variant_table() -> pd.DataFrame | None:
    t = C.EXP_OUT / "tables"
    if not (t / "yld_variant_summary.csv").exists():
        return None
    s = pd.read_csv(t / "yld_variant_summary.csv")
    keep = ["baseline", *[v for v in C.FEATURE_SETS if v in set(s.variant)]]
    s = s[s.variant.isin(keep) & s.model.eq("RandomForest")]
    out = s[["variant", "Kappa_mean", "Kappa_std", "Recall_atrisk_mean", "F1_macro_mean"]].copy()
    bp = t / "yld_bootstrap_ci.csv"
    if bp.exists():
        b = pd.read_csv(bp)
        b = b[b.model.eq("RandomForest") & b.metric.eq("Kappa")]
        cols = [c for c in ("delta", "ci_low", "ci_high") if c in b]
        out = out.merge(b[["variant", *cols]].rename(columns={c: f"kappa_{c}" for c in cols}), on="variant",
                        how="left")
    return out.round(3)


def write_report(parts: dict) -> Path:
    lines = [f"# Feature extraction: drainage, spread and time series ({C.TALUK_NAME})", "",
             "Improvements round, Phases C to E. Proxy labels (from NDRE change between the 2023 and 2025 dry "
             "seasons) are used throughout, so every association below is descriptive.", ""]
    vt = _variant_table()
    if vt is not None:
        lines += ["## Classifier variants (Random Forest, identical spatial folds)", "",
                  "`hydro` adds TWI, flow accumulation, HAND, distances to DEM drainage lines and OSM waterways and "
                  "SoilGrids clay/sand; `spread` adds the at-risk share of *training* points within 1, 2 and 5 km, "
                  "an IDW share and the distance to the nearest at-risk training point, computed inside each fold "
                  "(a test point never sees its own or any other test label); `timeseries` adds harmonic, "
                  "Theil-Sen and break features of monthly NDRE/NDVI up to April 2024.", "",
                  vt.to_markdown(index=False), "",
                  "kappa_delta and its interval: paired bootstrap of the out-of-fold predictions against the "
                  "baseline (descriptive, not a significance test).", ""]
        if "hydro" in set(vt.variant):
            lines += ["`hydro_best` (drainage + the best sensor set) is not run separately: Sentinel-2 alone "
                      "has the highest Random Forest kappa among the sensor sets in this taluk, so it equals "
                      "`hydro`.", ""]
    if "hydro_by_class" in parts:
        lines += ["## C. Drainage and soil covariates by class", "",
                  parts["hydro_by_class"].round(3).to_markdown(index=False), "",
                  "Figures: `figures/hydro_by_class.png`, `figures/twi_partial_dependence.png`. Maps: "
                  "`maps/map_15_twi.png`, `maps/map_16_dist_stream.png`, `maps/map_17_soil_clay.png`.", "",
                  "Hydrology runs on the 30 m DEM; SoilGrids cells are 250 m, so a garden and its neighbours "
                  "usually share one soil value. OSM waterways are incomplete; the DEM drainage distance covers "
                  "every valley.", ""]
    hs = parts.get("hotspots", {}).get("summary")
    if hs is not None and len(hs):
        lines += ["## D. Spatial clustering of decline", "", hs.round(3).to_markdown(index=False), "",
                  f"Gi* uses binary distance bands ({BAND_GRID_M:.0f} m on the 100 m grid, "
                  f"{BAND_POINTS_M / 1000:.0f} km at the points) with Benjamini-Hochberg FDR at 5 %. The value "
                  "is relative dNDRE, so a 'decline cluster' is a group of cells that lost more NDRE than typical "
                  "arecanut. Bands are fixed defaults until Phase F estimates a variogram range. Map: "
                  "`maps/map_18_dndre_hotspots.png`; tables: `tables/hotspot_summary.csv`, "
                  "`tables/hotspots_grid_100m.csv`, `tables/hotspots_points.csv`.", ""]
    if "ts_by_class" in parts:
        lines += ["## E. Time-series features by class", "",
                  parts["ts_by_class"].round(4).to_markdown(index=False), "",
                  "Caveat: the labels come from NDRE change between 2023 and 2025, and these features describe "
                  "NDRE from 2023 to April 2024. A point that started high in 2023 is more likely to be labelled "
                  "'declining' (regression to the mean) and also tends to show a negative early trend, so part of "
                  "this association is built in. Temporal validation (Phase A) is the honest test.", "",
                  "Map: `maps/map_19_ndre_trend_arecanut.png`; figures: `figures/ts_example_curves.png`, "
                  "`figures/ts_importance.png`.", ""]
    p = out_dir() / "report.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines))
    return p


def run(L, extent, log=print) -> dict:
    """All Phase C-E outputs for the current AOI (whatever inputs exist)."""
    from .extract import load_points
    S.apply()
    out_dir("tables").mkdir(parents=True, exist_ok=True)
    parts, made = {}, []
    labels = pd.read_csv(C.TABLES / "labels.csv") if C.HAS_POINTS and (C.TABLES / "labels.csv").exists() else None
    made += hydro_maps(L, extent)
    if labels is not None:
        from . import drainage_features as DF
        pts = load_points()
        feats = DF.point_features(pts)
        p, tab = hydro_by_class(labels, feats)
        tab.to_csv(out_dir("tables") / "hydro_by_class.csv", index=False)
        parts["hydro_by_class"] = tab
        made += [p, twi_partial_dependence(labels)]
    parts["hotspots"] = hotspots(labels)
    made.append(hotspot_map(L, extent, parts["hotspots"]))
    made.append(trend_map(L, extent))
    if labels is not None:
        from scipy.stats import mannwhitneyu

        from .timeseries import point_features
        ts = point_features(load_points())
        df = ts.join(labels.set_index("point_id")["class"], how="inner")
        df = df[df["class"] != "Non-canopy"]
        r = df["class"].isin(AT_RISK)
        rows = []
        for c in ("ts_ndre_trend", "ts_ndre_theilsen", "ts_ndre_amp1", "ts_ndre_break_mag", "ts_ndvi_trend",
                  "ts_n_obs"):
            a, b = df.loc[~r, c].dropna(), df.loc[r, c].dropna()
            rows.append({"feature": c, "median_healthy": a.median(), "median_at_risk": b.median(),
                         "mannwhitney_p": float(mannwhitneyu(a, b).pvalue) if len(a) > 2 and len(b) > 2 else np.nan})
        parts["ts_by_class"] = pd.DataFrame(rows)
        parts["ts_by_class"].to_csv(out_dir("tables") / "timeseries_by_class.csv", index=False)
        made += [ts_example_curves(labels, ts), ts_importance()]
    rep = write_report(parts)
    made = [m for m in made if m is not None]
    log(f"  features: {len(made)} maps/figures, report -> {rep.relative_to(C.OUTPUTS.parent)}")
    return {"paths": made, "report": rep, **parts}
