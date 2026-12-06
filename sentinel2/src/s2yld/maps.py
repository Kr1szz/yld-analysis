"""Cartographic maps: FCC, true colour, index maps, class/prediction maps and the wall-to-wall risk map.

Every map frame carries: AOI taluk border (bold), its district border, neighbouring
taluk borders and names, lat/lon graticule, north arrow, metric scale bar, legend/colorbar,
a locator inset (Karnataka -> district -> study extent) and a source credit.
All drawing is in UTM 43N (EPSG:32643) so distances and areas are true.
"""
from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
from matplotlib.lines import Line2D
from matplotlib.patches import Patch, Rectangle
from matplotlib_scalebar.scalebar import ScaleBar
from pyproj import Transformer
from rasterio.features import geometry_mask
from shapely.geometry import box

from . import config as C
from . import style as S
from .imagery import COMPOSITES, percentile_stretch, read_stack, rgb_array
from .indices import point_indices

S.apply()

TALUK_EDGE = "#0b0b0b"
DISTRICT_EDGE = "#6250d6"
OTHER_EDGE = "#52514e"
CREDIT = ("Imagery: Copernicus Sentinel-2 L2A via Microsoft Planetary Computer. Boundaries: geoBoundaries "
          "gbOpen IND (lgdirectory.gov.in). CRS: WGS 84 / UTM 43N.")


# ------------------------------------------------------------------ frame furniture
def project_layers(layers: dict) -> dict:
    return {k: v.to_crs(C.UTM) for k, v in layers.items()}


def draw_borders(ax, L: dict, extent, label_taluks: bool = True, halo: bool = False):
    ext = box(*extent)
    taluks = L["taluks"][L["taluks"].intersects(ext)]
    lw_halo = dict(linewidth=3.2, edgecolor="white", facecolor="none", alpha=0.8) if halo else None
    if halo:
        taluks.boundary.plot(ax=ax, color="white", linewidth=1.6, alpha=0.6)
    taluks.boundary.plot(ax=ax, color=OTHER_EDGE, linewidth=0.7, linestyle=(0, (4, 2)))
    if halo:
        L["district"].boundary.plot(ax=ax, color="white", linewidth=3.4, alpha=0.7)
        L["taluk"].plot(ax=ax, **lw_halo)
    L["district"].boundary.plot(ax=ax, color=DISTRICT_EDGE, linewidth=1.6)
    L["taluk"].boundary.plot(ax=ax, color=TALUK_EDGE, linewidth=2.0)
    if label_taluks:
        for _, r in taluks.iterrows():
            clip = r.geometry.intersection(ext)
            if clip.is_empty or clip.area < 4e6:
                continue
            p = clip.representative_point()
            fx = (p.x - extent[0]) / (extent[2] - extent[0])
            fy = (p.y - extent[1]) / (extent[3] - extent[1])
            if fx > 0.82 and fy > 0.72:  # keep the north-arrow corner clear
                continue
            bold = r["name"] == L["taluk"]["name"].iloc[0]
            ax.text(p.x, p.y, r["name"].title(), fontsize=10 if bold else 8.5, style="italic",
                    weight="bold" if bold else "normal", color=S.INK if bold else S.INK_2, ha="center",
                    va="center", zorder=6,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.65))
    ax.set_xlim(extent[0], extent[2])
    ax.set_ylim(extent[1], extent[3])


def add_graticule(ax, extent, step: float = 0.05):
    to_ll = Transformer.from_crs(C.UTM, C.WGS84, always_xy=True)
    to_utm = Transformer.from_crs(C.WGS84, C.UTM, always_xy=True)
    lons, lats = to_ll.transform([extent[0], extent[2], extent[0], extent[2]],
                                 [extent[1], extent[1], extent[3], extent[3]])
    lon_vals = np.arange(np.ceil(min(lons) / step) * step, max(lons), step)
    lat_vals = np.arange(np.ceil(min(lats) / step) * step, max(lats), step)
    xt, yt = [], []
    for lon in lon_vals:
        la = np.linspace(min(lats) - 0.05, max(lats) + 0.05, 50)
        x, y = to_utm.transform(np.full_like(la, lon), la)
        ax.plot(x, y, color="white", linewidth=0.5, alpha=0.55, zorder=4)
        xt.append(np.interp(extent[1], y, x))
    for lat in lat_vals:
        lo = np.linspace(min(lons) - 0.05, max(lons) + 0.05, 50)
        x, y = to_utm.transform(lo, np.full_like(lo, lat))
        ax.plot(x, y, color="white", linewidth=0.5, alpha=0.55, zorder=4)
        yt.append(np.interp(extent[0], x, y))
    ax.set_xticks(xt, [f"{v:.2f}°E" for v in lon_vals])
    ax.set_yticks(yt, [f"{v:.2f}°N" for v in lat_vals], rotation=90, va="center")
    ax.tick_params(length=3, labelsize=8)
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(True)
        s.set_color(S.INK_2)
        s.set_linewidth(0.8)
    ax.set_xlim(extent[0], extent[2])
    ax.set_ylim(extent[1], extent[3])


def add_north_arrow(ax, xy=(0.93, 0.84)):
    ax.annotate("", xy=(xy[0], xy[1] + 0.06), xytext=xy, xycoords="axes fraction",
                arrowprops=dict(facecolor=S.INK, edgecolor="white", width=4, headwidth=12, headlength=10), zorder=10)
    ax.text(xy[0], xy[1] + 0.075, "N", transform=ax.transAxes, ha="center", va="bottom", fontsize=11,
            weight="bold", color=S.INK, zorder=10,
            bbox=dict(boxstyle="circle,pad=0.1", fc="white", ec="none", alpha=0.7))


def add_scalebar(ax):
    ax.add_artist(ScaleBar(1, "m", location="lower right", box_alpha=0.75, color=S.INK, font_properties={"size": 8},
                           length_fraction=0.25, scale_loc="top"))


def add_locator(ax, L: dict, extent):
    L["districts"].plot(ax=ax, facecolor="#f0efec", edgecolor=S.AXIS, linewidth=0.3)
    L["district"].plot(ax=ax, facecolor="#d6d1f5", edgecolor=DISTRICT_EDGE, linewidth=0.8)
    L["taluk"].plot(ax=ax, facecolor=TALUK_EDGE, edgecolor=TALUK_EDGE, linewidth=0.5)
    ax.add_patch(Rectangle((extent[0], extent[1]), extent[2] - extent[0], extent[3] - extent[1],
                           fill=False, edgecolor="#d03b3b", linewidth=1.2))
    ax.set_axis_off()
    ax.set_title("Karnataka", fontsize=9, loc="center", color=S.INK_2, weight="normal")
    sb = L["state"].total_bounds
    ax.set_xlim(sb[0], sb[2])
    ax.set_ylim(sb[1], sb[3])
    ax.set_aspect("equal")


def boundary_legend_handles(points: bool = False):
    h = [Line2D([], [], color=TALUK_EDGE, linewidth=2, label=f"{C.TALUK_NAME} taluk"),
         Line2D([], [], color=DISTRICT_EDGE, linewidth=1.6, label=f"{C.DISTRICT_NAME} district"),
         Line2D([], [], color=OTHER_EDGE, linewidth=0.8, linestyle=(0, (4, 2)), label="Other taluks")]
    if points:
        h.append(Line2D([], [], marker="o", color="none", markerfacecolor="white", markeredgecolor=S.INK,
                        markersize=6, label="Sample point"))
    return h


DEFAULT_ASPECT = 1.01  # height / width of the map extent; set per AOI by set_extent_aspect()


def set_extent_aspect(extent) -> None:
    global DEFAULT_ASPECT
    DEFAULT_ASPECT = (extent[3] - extent[1]) / (extent[2] - extent[0])


def map_figure(n: int = 1, title: str = "", subtitle: str = "", aspect: float | None = None):
    """Main map panel(s) on the left; locator inset and legend column on the right.

    Figure height is derived from the map aspect (height/width of the extent) so the
    equal-aspect panels fill their boxes without blank bands.
    """
    panel_w, gap_in, side_in, left_in, right_in = 6.4, 0.55, 2.9, 0.55, 0.15
    top_in, bottom_in = 0.9, 0.45
    aspect = aspect or DEFAULT_ASPECT
    W = left_in + n * panel_w + (n - 1) * gap_in + 0.25 + side_in + right_in
    map_h = max(panel_w * aspect, 4.6)  # keep room for the locator + legend column
    H = top_in + map_h + bottom_in
    fig = plt.figure(figsize=(W, H))
    axes = [fig.add_axes([(left_in + i * (panel_w + gap_in)) / W, bottom_in / H, panel_w / W, map_h / H])
            for i in range(n)]
    for ax in axes:
        ax.set_aspect("equal")
    sx = (W - right_in - side_in) / W
    inset = fig.add_axes([sx, (bottom_in + map_h * 0.58) / H, side_in / W, map_h * 0.38 / H])
    legend_ax = fig.add_axes([sx, bottom_in / H, side_in / W, map_h * 0.54 / H])
    legend_ax.set_axis_off()
    fig.text(left_in / W, 1 - 0.15 / H, title, fontsize=14, weight="bold", color=S.INK, va="top")
    if subtitle:
        fig.text(left_in / W, 1 - 0.52 / H, subtitle, fontsize=9.5, color=S.INK_2, va="top")
    fig.text(left_in / W, 0.06 / H, CREDIT, fontsize=7, color=S.MUTED)
    return fig, axes, inset, legend_ax


def finish_frame(ax, L, extent, panel_title: str = "", halo=False, label_taluks=True):
    draw_borders(ax, L, extent, label_taluks=label_taluks, halo=halo)
    add_graticule(ax, extent)
    add_north_arrow(ax)
    add_scalebar(ax)
    if panel_title:
        ax.set_title(panel_title, fontsize=11, loc="left")


def _save(fig, name: str) -> Path:
    C.MAPS.mkdir(parents=True, exist_ok=True)
    p = C.MAPS / f"{name}.png"
    fig.savefig(p, dpi=300, bbox_inches="tight")
    fig.savefig(C.MAPS / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)
    return p


def _points_gdf(points: pd.DataFrame) -> gpd.GeoDataFrame:
    pts = points.drop_duplicates("point_id")
    return gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84).to_crs(C.UTM)


def _raster_extent(meta):
    if "bounds" in meta:
        b = meta["bounds"]
        return [b.left, b.right, b.bottom, b.top]
    h, w = meta["shape"]
    left, bottom, right, top = rasterio.transform.array_bounds(h, w, meta["transform"])
    return [left, right, bottom, top]


def _outside_mask(L, meta) -> np.ndarray:
    """True for pixels outside the AOI taluk."""
    return geometry_mask(L["taluk"].geometry, out_shape=meta["shape"], transform=meta["transform"], invert=False)


# ------------------------------------------------------------------ maps
def study_area_map(L, points: pd.DataFrame | None, extent, inside: pd.DataFrame | None = None) -> Path:
    sub = ("100 Sentinel-2 sample points (GEE export, 2023-2025)" if points is not None
           else "Sentinel-2 study extent (no GEE sample points for this taluk)")
    fig, (ax,), inset, lax = map_figure(1, f"Study area: {C.TALUK_NAME} taluk, {C.DISTRICT_NAME} district", sub)
    ext_poly = gpd.GeoSeries([box(*extent)], crs=C.UTM)
    L["taluks"].clip(ext_poly).plot(ax=ax, facecolor="#f0efec", edgecolor="none")
    L["taluk"].plot(ax=ax, facecolor="#e6eefb", edgecolor="none")
    h = boundary_legend_handles()
    if points is not None:
        g = _points_gdf(points)
        if inside is not None:
            g = g.merge(inside[["point_id", "inside"]], on="point_id")
            g[g.inside].plot(ax=ax, color=S.SERIES[0], markersize=22, edgecolor="white", linewidth=0.6, zorder=7)
            g[~g.inside].plot(ax=ax, color=S.SERIES[1], markersize=22, marker="D", edgecolor="white", linewidth=0.6,
                              zorder=7)
            h += [Line2D([], [], marker="o", color="none", markerfacecolor=S.SERIES[0], markeredgecolor="white",
                         markersize=7, label=f"Point inside {C.TALUK_NAME} ({int(g.inside.sum())})"),
                  Line2D([], [], marker="D", color="none", markerfacecolor=S.SERIES[1], markeredgecolor="white",
                         markersize=6, label=f"Point outside ({int((~g.inside).sum())})")]
        else:
            g.plot(ax=ax, color=S.SERIES[0], markersize=22, edgecolor="white", zorder=7)
    finish_frame(ax, L, extent)
    add_locator(inset, L, extent)
    h.append(Patch(facecolor="none", edgecolor="#d03b3b", label="Map extent (inset)"))
    lax.legend(handles=h, loc="upper left", fontsize=9, title="Legend", title_fontsize=10, alignment="left")
    return _save(fig, "map_01_study_area")


def composite_maps(L, stacks: dict, extent, points: pd.DataFrame | None = None) -> list[Path]:
    """FCC / true colour / SWIR FCC: one 3-year panel per kind plus single-year standard FCC maps."""
    out = []
    loaded = {y: read_stack(p) for y, p in stacks.items()}
    titles = {"FCC": ("False Colour Composite (NIR-Red-Green: B8-B4-B3)",
                      "Vegetation appears red; brighter red = denser, healthier canopy"),
              "TrueColour": ("True Colour Composite (B4-B3-B2)", "Natural-colour view"),
              "SWIR_FCC": ("SWIR False Colour (B11-B8-B4)", "Moist vegetation green; dry soil/settlements magenta-brown")}
    for kind in COMPOSITES:
        fig, axes, inset, lax = map_figure(len(loaded), titles[kind][0] + ", dry-season median (Jan-Apr)",
                                           titles[kind][1] + f". Area outside {C.TALUK_NAME} taluk faded.")
        for ax, (y, (ds, meta)) in zip(axes, loaded.items()):
            _draw_rgb(ax, ds, meta, kind, L)
            finish_frame(ax, L, extent, f"{y}  ({meta['tags'].get('n_dates', '?')} dates)", halo=True,
                         label_taluks=(ax is axes[0]))
        add_locator(inset, L, extent)
        lax.legend(handles=boundary_legend_handles(), loc="upper left", title="Legend", alignment="left")
        out.append(_save(fig, f"map_02_{kind.lower()}_3yr"))
        if kind == "FCC":
            for y, (ds, meta) in loaded.items():
                fig, (ax,), inset, lax = map_figure(1, f"Standard FCC (B8-B4-B3), {C.TALUK_NAME}, {y}",
                                                    "Dry-season (Jan-Apr) cloud-masked median composite, 10 m")
                _draw_rgb(ax, ds, meta, kind, L)
                if points is not None:
                    _points_gdf(points).plot(ax=ax, facecolor="none", edgecolor="white", markersize=14,
                                             linewidth=0.8, zorder=7)
                finish_frame(ax, L, extent, halo=True)
                add_locator(inset, L, extent)
                lax.legend(handles=boundary_legend_handles(points is not None), loc="upper left",
                           title="Legend", alignment="left")
                out.append(_save(fig, f"map_02_fcc_{y}"))
    return out


def _draw_rgb(ax, ds, meta, kind, L):
    outside = _outside_mask(L, meta)
    rgba = percentile_stretch(rgb_array(ds, kind), mask=~outside, gamma=0.85)
    rgba[outside, :3] = rgba[outside, :3] * 0.45 + 0.55  # fade outside the taluk
    ax.imshow(rgba, extent=_raster_extent(meta), interpolation="nearest", zorder=1)


def index_maps(L, index_paths: dict, extent) -> list[Path]:
    """index_paths: {year: {"NDVI": path, ...}}. One 3-year panel per index + dNDRE 2023->2025."""
    out = []
    cmaps = {"NDVI": ("Greens", (0.2, 0.9)), "NDRE": ("Greens", (0.15, 0.65)), "NDMI": ("Blues", (-0.1, 0.45))}
    desc = {"NDVI": "greenness / canopy density", "NDRE": "red-edge chlorophyll (early YLD signal)",
            "NDMI": "canopy moisture (drought vs disease)"}
    for ix, (cmap, (vmin, vmax)) in cmaps.items():
        fig, axes, inset, lax = map_figure(len(index_paths), f"{ix}: {desc[ix]}, {C.TALUK_NAME} taluk",
                                           "Dry-season (Jan-Apr) median, 10 m, clipped to taluk")
        im = None
        for ax, (y, paths) in zip(axes, index_paths.items()):
            arr, meta = _read_single(paths[ix])
            arr[_outside_mask(L, meta)] = np.nan
            im = ax.imshow(arr, extent=_raster_extent(meta), cmap=cmap, vmin=vmin, vmax=vmax,
                           interpolation="nearest", zorder=1)
            finish_frame(ax, L, extent, str(y), label_taluks=(ax is axes[0]))
        add_locator(inset, L, extent)
        cax = lax.inset_axes([0.05, 0.86, 0.8, 0.05])
        fig.colorbar(im, cax=cax, orientation="horizontal", label=ix)
        lax.legend(handles=boundary_legend_handles(), loc="upper left", bbox_to_anchor=(0, 0.70), alignment="left")
        out.append(_save(fig, f"map_03_{ix.lower()}_3yr"))
    years = sorted(index_paths)
    if len(years) < 2:                 # a change map needs two years (a new taluk before its backfill)
        return out
    a0, meta = _read_single(index_paths[years[0]]["NDRE"])
    a1, _ = _read_single(index_paths[years[-1]]["NDRE"], like=meta)   # same grid even if one year is 20 m
    d = a1 - a0
    d[_outside_mask(L, meta)] = np.nan
    lim = float(np.nanpercentile(np.abs(d), 98))
    fig, (ax,), inset, lax = map_figure(1, f"Change in NDRE, {years[0]} to {years[-1]}",
                                        "Raw Jan-Apr change, not weather-adjusted (a drier or wetter year shifts NDRE taluk-wide; map 04b removes that). Red = decline; blue = gain")
    im = ax.imshow(d, extent=_raster_extent(meta), cmap=S.DIVERGING, vmin=-lim, vmax=lim, interpolation="nearest")
    finish_frame(ax, L, extent)
    add_locator(inset, L, extent)
    cax = lax.inset_axes([0.05, 0.86, 0.8, 0.05])
    fig.colorbar(im, cax=cax, orientation="horizontal", label=f"dNDRE ({years[-1]} - {years[0]})")
    lax.legend(handles=boundary_legend_handles(), loc="upper left", bbox_to_anchor=(0, 0.70), alignment="left")
    out.append(_save(fig, "map_04_dndre_change"))
    return out


def _read_single(path, like: dict | None = None):
    """Band 1 as float32; with ``like`` (another raster's meta), averaged / resampled onto that grid."""
    from rasterio.enums import Resampling
    with rasterio.open(path) as src:
        if like is not None and (src.height, src.width) != like["shape"]:
            from rasterio.warp import reproject
            arr = np.full(like["shape"], np.nan, "float32")
            reproject(src.read(1).astype("float32"), arr, src_transform=src.transform, src_crs=src.crs,
                      dst_transform=like["transform"], dst_crs=like["crs"], src_nodata=np.nan, dst_nodata=np.nan,
                      resampling=Resampling.average)
            return arr, like
        arr = src.read(1).astype("float32")
        meta = {"transform": src.transform, "bounds": src.bounds, "shape": (src.height, src.width), "crs": src.crs}
    return arr, meta


def _class_legend(classes):
    return [Line2D([], [], marker=C.CLASS_MARKERS[c], color="none", markerfacecolor=C.CLASS_COLORS[c],
                   markeredgecolor="white", markersize=8, label=c) for c in classes]


def class_point_map(L, labels: pd.DataFrame, extent, backdrop: tuple | None = None) -> Path:
    fig, (ax,), inset, lax = map_figure(1, "Derived YLD-risk classes at sample points",
                                        "Weather-adjusted NDRE change 2023 to 2025 (proxy labels, not field-verified)")
    if backdrop is not None:
        _draw_rgb(ax, backdrop[0], backdrop[1], "FCC", L)
    g = _points_gdf(labels)
    classes = C.CLASS_ORDER + ["Non-canopy"]
    for cls in classes:
        sub = g[g["class"] == cls]
        if len(sub):
            sub.plot(ax=ax, color=C.CLASS_COLORS[cls], marker=C.CLASS_MARKERS[cls], markersize=55,
                     edgecolor="white", linewidth=0.8, zorder=8)
    finish_frame(ax, L, extent, halo=backdrop is not None)
    add_locator(inset, L, extent)
    counts = labels["class"].value_counts()
    h = [Line2D([], [], marker=C.CLASS_MARKERS[c], color="none", markerfacecolor=C.CLASS_COLORS[c],
                markeredgecolor="white", markersize=9, label=f"{c} ({counts.get(c, 0)})") for c in classes]
    lax.legend(handles=h + boundary_legend_handles(), loc="upper left", title="Class (points)", alignment="left")
    return _save(fig, "map_05_derived_classes")


def prediction_point_maps(L, oof: pd.DataFrame, labels: pd.DataFrame, extent) -> Path:
    mean_prob = oof.groupby(["model", "point_id"]).prob_atrisk.mean().unstack("model")
    models = [m for m in S.MODEL_ORDER if m in mean_prob.columns]
    fig, axes, inset, lax = map_figure(len(models), "Out-of-fold At-risk probability by model (spatial CV)",
                                       "Colour = predicted probability; marker shape = proxy class")
    g = _points_gdf(labels).set_index("point_id").join(mean_prob, how="inner")
    sc = None
    for ax, m in zip(axes, models):
        for cls in C.CLASS_ORDER:
            sub = g[g["class"] == cls]
            sc = ax.scatter(sub.geometry.x, sub.geometry.y, c=sub[m], cmap=S.RISK, vmin=0, vmax=1, s=60,
                            marker=C.CLASS_MARKERS[cls], edgecolors=S.INK, linewidths=0.5, zorder=8)
        finish_frame(ax, L, extent, m, label_taluks=(ax is axes[0]))
    add_locator(inset, L, extent)
    cax = lax.inset_axes([0.05, 0.86, 0.8, 0.05])
    fig.colorbar(sc, cax=cax, orientation="horizontal", label="P(At-risk)")
    h = [Line2D([], [], marker=C.CLASS_MARKERS[c], color="none", markerfacecolor="white", markeredgecolor=S.INK,
                markersize=8, label=f"Proxy: {c}") for c in C.CLASS_ORDER]
    lax.legend(handles=h + boundary_legend_handles(), loc="upper left", bbox_to_anchor=(0, 0.72), alignment="left")
    return _save(fig, "map_06_model_predictions_points")


# ------------------------------------------------------------------ wall-to-wall inference
RASTER_BAND_MAP = {"B02": "B2", "B03": "B3", "B04": "B4", "B05": "B5", "B08": "B8", "B11": "B11"}


def coarsen_mask(mask10: np.ndarray, factor: int, shape) -> np.ndarray:
    """Majority-coarsen a 10 m boolean mask to the factor-coarsened grid (trimmed like xarray.coarsen)."""
    h, w = shape
    m = mask10[: h * factor, : w * factor].astype("float32")
    return m.reshape(h, factor, w, factor).mean(axis=(1, 3)) >= 0.5


def raster_feature_frame(stacks: dict, weather_by_year: dict, points_utm: np.ndarray, L, factor: int = 2,
                         mask10: np.ndarray | None = None, sensors=("s2",)):
    """Build per-pixel features matching classification_features() column names.

    Composites are block-averaged by ``factor`` (default 2 => 20 m). Pixels outside the taluk or with
    2023 NDVI below the canopy threshold are dropped. Weather comes from the nearest sample point.
    ``sensors`` other than "s2" add the extra-sensor columns of :mod:`s2yld.sensor_features` (same names as at
    the points); the default reproduces the published frame exactly.
    """
    from scipy.spatial import cKDTree

    frames, meta_out = {}, None
    for y, p in stacks.items():
        ds, meta = read_stack(p)
        ds = ds[list(RASTER_BAND_MAP)].coarsen(x=factor, y=factor, boundary="trim").mean()
        df = pd.DataFrame({RASTER_BAND_MAP[k]: ds[k].values.ravel() for k in RASTER_BAND_MAP})
        frames[y] = point_indices(df)
        if meta_out is None:
            t = meta["transform"]
            meta_out = {"transform": rasterio.Affine(t.a * factor, t.b, t.c, t.d, t.e * factor, t.f),
                        "shape": ds[list(RASTER_BAND_MAP)[0]].shape, "crs": meta["crs"]}
            xs, ys = np.meshgrid(ds.x.values, ds.y.values)
            xy = np.c_[xs.ravel(), ys.ravel()]
    taluk = L["taluk"]
    if taluk.crs is not None and meta_out.get("crs") is not None and taluk.crs != meta_out["crs"]:
        taluk = taluk.to_crs(meta_out["crs"])      # boundaries passed in lon/lat: rasterise on the UTM grid
    inside = ~geometry_mask(taluk.geometry, out_shape=meta_out["shape"], transform=meta_out["transform"])
    first = min(frames)
    if mask10 is not None:  # arecanut map (paper Step 5: YLD diagnosis on arecanut gardens only)
        canopy = coarsen_mask(mask10, factor, meta_out["shape"]).ravel()
    else:
        canopy = frames[first]["NDVI"].values >= C.CANOPY_NDVI_MIN
    valid = inside.ravel() & canopy & np.all([f.notna().all(axis=1).values for f in frames.values()], axis=0)
    extra = {}
    if any(s != "s2" for s in sensors):
        from .sensor_features import pixel_features
        extra = pixel_features(sensors, {**meta_out}, (inside.ravel() & canopy))
    _, nn = cKDTree(points_utm).query(xy[valid])
    cols = {}
    for y, f in frames.items():
        fv = f[valid].reset_index(drop=True)
        for c in fv.columns:
            cols[f"{c}_{y}"] = fv[c].values
        w = weather_by_year[y].iloc[nn].reset_index(drop=True)
        for c in w.columns:
            cols[f"{c}_{y}"] = w[c].values
    X = pd.DataFrame(cols)
    yrs = sorted(frames)
    for ix in frames[first].columns:
        if ix not in RASTER_BAND_MAP.values():
            X[f"d{ix}_{str(yrs[0])[2:]}_{str(yrs[-1])[2:]}"] = X[f"{ix}_{yrs[-1]}"] - X[f"{ix}_{yrs[0]}"]
    for c, v in extra.items():  # extra-sensor columns may be missing (NaN): the model's imputer handles them
        X[c] = v[valid]
    if extra:
        from .sensor_features import add_derived
        X = add_derived(X)
    return X, valid, meta_out, inside


def raster_features_at_points(stacks: dict, weather_by_year: dict, points: pd.DataFrame, feature_names):
    """Raster-derived classification features at the sample points (same recipe as the map)."""
    g = _points_gdf(points).set_index("point_id")
    rows = {}
    base = None
    for y, p in stacks.items():
        with rasterio.open(p) as src:
            v = np.array(list(src.sample(zip(g.geometry.x, g.geometry.y)))).astype(float)
            names = list(src.descriptions)
        v[v == -32768] = np.nan
        df = pd.DataFrame(v / C.QUANTIFICATION, columns=names).rename(columns=RASTER_BAND_MAP)
        f = point_indices(df[list(RASTER_BAND_MAP.values())])
        f.index = g.index
        base = f
        for c in f.columns:
            rows[f"{c}_{y}"] = f[c]
        w = weather_by_year[y].reindex(g.index)
        for c in w.columns:
            rows[f"{c}_{y}"] = w[c]
    R = pd.DataFrame(rows)
    yrs = sorted(stacks)
    for ix in base.columns:
        if ix not in RASTER_BAND_MAP.values():
            R[f"d{ix}_{str(yrs[0])[2:]}_{str(yrs[-1])[2:]}"] = R[f"{ix}_{yrs[-1]}"] - R[f"{ix}_{yrs[0]}"]
    return R[feature_names]


def feature_consistency(X_train: pd.DataFrame, R: pd.DataFrame, models: dict) -> pd.DataFrame:
    """Compare point-table training features with raster features at the same points."""
    Xa = X_train.reindex(R.index)[R.columns]
    t = pd.DataFrame({"train_mean": Xa.mean(), "raster_mean": R.mean(), "train_sd": Xa.std(),
                      "pearson_r": [Xa[c].corr(R[c]) for c in R.columns]})
    t["shift_in_train_sd"] = (t.raster_mean - t.train_mean) / t.train_sd
    t = t.reset_index().rename(columns={"index": "feature"})
    probs = []
    ok = Xa.dropna().index
    for name, m in models.items():
        probs.append({"feature": f"[mean P(At-risk)] {name}",
                      "train_mean": m.predict_proba(Xa.loc[ok])[:, 1].mean(),
                      "raster_mean": m.predict_proba(R.loc[ok])[:, 1].mean()})
    out = pd.concat([t, pd.DataFrame(probs)], ignore_index=True)
    out.to_csv(C.TABLES / "raster_feature_consistency.csv", index=False)
    return out


def priority_bands(prob: np.ndarray) -> np.ndarray:
    """Within-taluk percentile rank of P(At-risk) -> band index into C.PRIORITY_BANDS (0 = top)."""
    rank = pd.Series(prob).rank(pct=True, method="average").values
    band = np.full(len(prob), len(C.PRIORITY_BANDS) - 1, dtype=int)
    for i, (lo, hi, _) in enumerate(C.PRIORITY_BANDS):
        band[(rank >= lo) & (rank < hi)] = i
    return band


def predict_risk_rasters(models: dict, feature_names, stacks: dict, weather_by_year: dict, points: pd.DataFrame,
                         L, factor: int = 2, chunk: int = 200_000, mask10: np.ndarray | None = None,
                         sensors=("s2",), out_dir: Path | None = None, suffix: str = "") -> dict:
    g = _points_gdf(points)
    pts_order = g.set_index("point_id")
    pts_utm = np.c_[pts_order.geometry.x, pts_order.geometry.y]
    wx = {y: w.reindex(pts_order.index) for y, w in weather_by_year.items()}
    X, valid, meta, inside = raster_feature_frame(stacks, wx, pts_utm, L, factor, mask10=mask10, sensors=sensors)
    from .sensor_features import check_parity
    check_parity(feature_names, X.columns)
    X = X[feature_names]
    out = {}
    rows = []
    pix_ha = abs(meta["transform"].a * meta["transform"].e) / 1e4
    for name, model in models.items():
        prob = np.concatenate([model.predict_proba(X.iloc[i:i + chunk])[:, 1] for i in range(0, len(X), chunk)])
        grid = np.full(meta["shape"][0] * meta["shape"][1], np.nan, dtype="float32")
        grid[valid] = prob
        grid = grid.reshape(meta["shape"])
        path = C.IMAGERY / f"risk_probability_{name}{suffix}.tif"
        with rasterio.open(path, "w", driver="GTiff", height=grid.shape[0], width=grid.shape[1], count=1,
                           dtype="float32", crs=meta["crs"], transform=meta["transform"], nodata=np.nan,
                           compress="deflate") as dst:
            dst.write(grid, 1)
            dst.set_band_description(1, f"P(At-risk) {name}; {C.PROXY_NOTE}")
        out[name] = {"grid": grid, "path": path}
        band = priority_bands(prob)
        pgrid = np.full(meta["shape"][0] * meta["shape"][1], -1, dtype="int8")
        pgrid[valid] = band
        out[name]["priority"] = pgrid.reshape(meta["shape"])
        for i, (_, _, lab) in enumerate(C.PRIORITY_BANDS):
            sel = band == i
            rows.append({"model": name, "priority_band": lab, "area_ha": round(float(sel.sum() * pix_ha), 1),
                         "mean_p_atrisk": round(float(prob[sel].mean()), 3) if sel.any() else np.nan})
        rows.append({"model": name, "priority_band": "Masked (not arecanut / outside taluk)",
                     "area_ha": round(float((inside.sum() - len(prob)) * pix_ha), 1), "mean_p_atrisk": np.nan})
    area = pd.DataFrame(rows)
    tables = out_dir or C.TABLES
    tables.mkdir(parents=True, exist_ok=True)
    area.to_csv(tables / "risk_priority_area_ha.csv", index=False)
    return {"rasters": out, "meta": meta, "area": area, "resolution_m": abs(meta["transform"].a),
            "masked_to": "arecanut map" if mask10 is not None else "NDVI >= 0.45 canopy"}


def risk_maps(L, risk: dict, extent, labels: pd.DataFrame | None = None) -> list[Path]:
    meta = risk["meta"]
    b = rasterio.transform.array_bounds(meta["shape"][0], meta["shape"][1], meta["transform"])
    ext = [b[0], b[2], b[1], b[3]]
    out = []
    models = [m for m in S.MODEL_ORDER if m in risk["rasters"]]
    fig, axes, inset, lax = map_figure(len(models), f"Wall-to-wall At-risk probability, {C.TALUK_NAME} arecanut",
                                       f"Models trained on proxy labels, applied to {risk['resolution_m']:.0f} m "
                                       f"composites; mask = {risk['masked_to']}")
    im = None
    for ax, m in zip(axes, models):
        ax.set_facecolor("#f0efec")
        im = ax.imshow(risk["rasters"][m]["grid"], extent=ext, cmap=S.RISK, vmin=0, vmax=1, interpolation="nearest")
        finish_frame(ax, L, extent, m, label_taluks=(ax is axes[0]))
    add_locator(inset, L, extent)
    cax = lax.inset_axes([0.05, 0.86, 0.8, 0.05])
    fig.colorbar(im, cax=cax, orientation="horizontal", label="P(At-risk)")
    lax.legend(handles=[Patch(facecolor="#f0efec", edgecolor=S.AXIS, label="Not arecanut / outside taluk")]
               + boundary_legend_handles(), loc="upper left", bbox_to_anchor=(0, 0.72), alignment="left")
    S.note(fig, C.PROXY_NOTE + ".")
    out.append(_save(fig, "map_07_risk_probability_models"))

    # Field-check priority (within-taluk percentile ranks) for the Random Forest model.
    from matplotlib.colors import ListedColormap
    cols = ["#b5302f", "#eb6834", "#fbe3d9"]
    pr = risk["rasters"]["RandomForest"]["priority"].astype("float32")
    pr[pr < 0] = np.nan
    fig, (ax,), inset, lax = map_figure(1, f"YLD field-check priority (Random Forest), {C.TALUK_NAME} arecanut",
                                        "Percentile rank of P(At-risk) among arecanut pixels in the taluk "
                                        "(relative ranking, not a disease probability)")
    ax.set_facecolor("#f0efec")
    ax.imshow(pr, extent=ext, cmap=ListedColormap(cols), vmin=-0.5, vmax=2.5, interpolation="nearest")
    if labels is not None:
        g = _points_gdf(labels)
        for cls in C.CLASS_ORDER:
            sub = g[g["class"] == cls]
            if len(sub):
                sub.plot(ax=ax, color=C.CLASS_COLORS[cls], marker=C.CLASS_MARKERS[cls], markersize=40,
                         edgecolor=S.INK, linewidth=0.6, zorder=8)
    finish_frame(ax, L, extent)
    add_locator(inset, L, extent)
    area = risk["area"].query("model == 'RandomForest'").set_index("priority_band")["area_ha"]
    h = [Patch(facecolor=c, edgecolor="none", label=f"{lab}: {area.get(lab, 0):,.0f} ha")
         for c, (_, _, lab) in zip(cols, C.PRIORITY_BANDS)]
    h.append(Patch(facecolor="#f0efec", edgecolor=S.AXIS, label="Not arecanut / outside"))
    if labels is not None:
        h += _class_legend(C.CLASS_ORDER)
    lax.legend(handles=h + boundary_legend_handles(), loc="upper left", title="Priority band and proxy points",
               alignment="left", fontsize=8.5)
    S.note(fig, C.PROXY_NOTE + ".")
    out.append(_save(fig, "map_08_risk_priority_rf"))
    return out


# ------------------------------------------------------------------ atlas-style elements (NRSC Coffee Atlas)
def add_compass_rose(ax, xy=(0.9, 0.88), size=0.055):
    """Four-point compass rose with N/E/S/W, after the NRSC Coffee Plantation Atlas sheets."""
    from matplotlib.patches import Polygon
    cx, cy = xy
    s, w = size, size * 0.22
    tr = ax.transAxes
    for (dx, dy), fill in (((0, 1), S.INK), ((1, 0), "white"), ((0, -1), "white"), ((-1, 0), S.INK)):
        tip = (cx + dx * s, cy + dy * s)
        left = (cx - dy * w, cy + dx * w)
        right = (cx + dy * w, cy - dx * w)
        ax.add_patch(Polygon([tip, left, (cx, cy)], closed=True, transform=tr, fc=fill, ec=S.INK, lw=0.8, zorder=11))
        ax.add_patch(Polygon([tip, right, (cx, cy)], closed=True, transform=tr,
                             fc="white" if fill == S.INK else S.INK, ec=S.INK, lw=0.8, zorder=11))
    for lab, (dx, dy) in (("N", (0, 1)), ("E", (1, 0)), ("S", (0, -1)), ("W", (-1, 0))):
        ax.text(cx + dx * (s + 0.022), cy + dy * (s + 0.022), lab, transform=tr, ha="center", va="center",
                fontsize=8, weight="bold", color=S.INK, zorder=11)


def add_atlas_scalebar(ax, extent, ticks_km=(0, 2.5, 5, 10), xy_frac=(0.05, 0.05)):
    """Alternating black/white scale bar with 0-2.5-5-10 km ticks, drawn in map units (UTM metres)."""
    x0 = extent[0] + xy_frac[0] * (extent[2] - extent[0])
    y0 = extent[1] + xy_frac[1] * (extent[3] - extent[1])
    h = 0.012 * (extent[3] - extent[1])
    ax.add_patch(Rectangle((x0 - 600, y0 - 3.2 * h), ticks_km[-1] * 1000 + 2000, 6.2 * h, fc="white", ec="none",
                           alpha=0.8, zorder=10))
    for i, (a, b) in enumerate(zip(ticks_km[:-1], ticks_km[1:])):
        ax.add_patch(Rectangle((x0 + a * 1000, y0), (b - a) * 1000, h, fc=S.INK if i % 2 == 0 else "white",
                               ec=S.INK, lw=0.8, zorder=11))
    for t in ticks_km:
        ax.text(x0 + t * 1000, y0 + 1.6 * h, f"{t:g}", ha="center", va="bottom", fontsize=7.5, zorder=11)
    ax.text(x0 + ticks_km[-1] * 1000 + 350, y0 + 0.5 * h, "km", ha="left", va="center", fontsize=7.5, zorder=11)


def _class_cmap():
    from matplotlib.colors import ListedColormap
    return ListedColormap([C.LC_COLORS[c] for c in C.LC_CLASSES])


def _masked(arr, nodata=0):
    a = arr.astype("float32")
    a[arr == nodata] = np.nan
    return a


def landcover_map(L, cls: np.ndarray, meta: dict, extent, area: pd.DataFrame, name: str, title: str,
                  subtitle: str) -> Path:
    fig, (ax,), inset, lax = map_figure(1, title, subtitle)
    ax.set_facecolor("#f0efec")
    ax.imshow(_masked(cls), extent=_raster_extent(meta), cmap=_class_cmap(), vmin=0.5, vmax=len(C.LC_CLASSES) + 0.5,
              interpolation="nearest")
    finish_frame(ax, L, extent)
    add_locator(inset, L, extent)
    a = area.set_index("class")["area_ha"]
    h = [Patch(facecolor=C.LC_COLORS[c], edgecolor="none", label=f"{c}: {a.get(c, 0):,.0f} ha") for c in C.LC_CLASSES]
    lax.legend(handles=h + boundary_legend_handles(), loc="upper left", title="Class (area in taluk)",
               alignment="left", fontsize=8.5)
    return _save(fig, name)


def arecanut_confidence_map(L, conf: np.ndarray, meta: dict, extent, conf_table: pd.DataFrame) -> Path:
    from matplotlib.colors import ListedColormap
    cols = ["#f3c9a8", "#c8662b", "#8c2d04"]  # possible -> moderate -> high (one-hue ordinal ramp)
    arr = conf.astype("float32")
    arr[(conf == 0) | (conf == 255)] = np.nan
    fig, (ax,), inset, lax = map_figure(1, f"Arecanut mapping confidence, {C.TALUK_NAME} taluk",
                                        "Random Forest P(Arecanut) graded with DEM terrain refinement "
                                        f"(slope <= {C.ARECA_MAX_SLOPE:g} deg, <= {C.ARECA_MAX_RELELEV:g} m above valley floor)")
    ax.set_facecolor("#f0efec")
    ax.imshow(arr, extent=_raster_extent(meta), cmap=ListedColormap(cols), vmin=0.5, vmax=3.5, interpolation="nearest")
    finish_frame(ax, L, extent)
    add_locator(inset, L, extent)
    t = conf_table.set_index("level")["area_ha"]
    h = [Patch(facecolor=cols[k - 1], edgecolor="none", label=f"{C.ARECA_CONF[k]}: {t.get(C.ARECA_CONF[k], 0):,.0f} ha")
         for k in (3, 2, 1)]
    h.append(Patch(facecolor="#f0efec", edgecolor=S.AXIS, label="Not arecanut / outside"))
    lax.legend(handles=h + boundary_legend_handles(), loc="upper left", title="Arecanut confidence",
               alignment="left", fontsize=8.5)
    S.note(fig, "Published plantation map = High + Moderate. Areas become estimates with CIs once reference "
                "labels are supplied (labelling kit).")
    return _save(fig, "map_10_arecanut_confidence")


def relative_dndre_map(L, d0_path: Path, d1_path: Path, mask10: np.ndarray, extent, years,
                       mask_meta: dict | None = None) -> tuple[Path, dict]:
    """dNDRE relative to the arecanut median, scaled by MAD: removes the taluk-wide weather/season shift. When the
    two years are on a coarser grid than the 10 m arecanut mask (20 m backfill years), a pixel counts as
    arecanut where at least half of its 10 m area is (``mask_meta``: the mask's transform and crs)."""
    a0, meta = _read_single(d0_path)
    a1, _ = _read_single(d1_path, like=meta)
    d = a1 - a0
    if mask10.shape != d.shape:
        if mask_meta is None:
            raise ValueError("relative_dndre_map: mask and NDRE grids differ; pass mask_meta")
        from rasterio.enums import Resampling
        from rasterio.warp import reproject
        share = np.zeros(d.shape, "float32")
        reproject(mask10.astype("float32"), share, src_transform=mask_meta["transform"], src_crs=mask_meta["crs"],
                  dst_transform=meta["transform"], dst_crs=meta["crs"], resampling=Resampling.average)
        mask10 = share >= 0.5
    sel = mask10 & np.isfinite(d)
    med = float(np.nanmedian(d[sel]))
    mad = float(np.nanmedian(np.abs(d[sel] - med)) * 1.4826)
    z = (d - med) / (mad + 1e-9)
    z[~mask10] = np.nan
    fig, (ax,), inset, lax = map_figure(1, f"Relative NDRE change on arecanut, {years[0]} to {years[-1]}",
                                        f"(dNDRE - arecanut median {med:+.3f}) / robust SD {mad:.3f}; "
                                        "red = declining more than typical gardens")
    ax.set_facecolor("#f0efec")
    im = ax.imshow(z, extent=_raster_extent(meta), cmap=S.DIVERGING, vmin=-3, vmax=3, interpolation="nearest")
    finish_frame(ax, L, extent)
    add_locator(inset, L, extent)
    cax = lax.inset_axes([0.05, 0.86, 0.8, 0.05])
    fig.colorbar(im, cax=cax, orientation="horizontal", label="Robust z-score")
    lax.legend(handles=[Patch(facecolor="#f0efec", edgecolor=S.AXIS, label="Not arecanut / outside")]
               + boundary_legend_handles(), loc="upper left", bbox_to_anchor=(0, 0.70), alignment="left")
    pix_ha = abs(meta["transform"].a * meta["transform"].e) / 1e4
    stats = {"median_dNDRE_arecanut": med, "robust_sd": mad,
             "ha_z_le_-2": float((z <= -2).sum() * pix_ha), "ha_z_le_-1.5": float((z <= -1.5).sum() * pix_ha)}
    return _save(fig, "map_04b_relative_dndre_arecanut"), stats


def taluk_sheet(L, stack_path: Path, final_cls: np.ndarray, meta: dict, extent, info: dict, roads=None,
                places=None) -> Path:
    """Atlas-style sheet: info panel + 'Sentinel-2 FCC Image' (places, roads, taluk boundary) beside
    a single-class 'Arecanut Plantation Map'."""
    import textwrap
    ds, smeta = read_stack(stack_path)
    taluk = L["taluk"]
    fig, axes, inset, lax = map_figure(2, f"{C.TALUK_NAME} Taluk: Arecanut Plantations",
                                       f"Location: {C.DISTRICT_NAME} district, Karnataka   |   Area under arecanut: "
                                       f"{info['areca_ha']:,.0f} ha ({info['areca_pct']:.1f}% of taluk)   |   "
                                       f"Taluk area: {info['taluk_ha']:,.0f} ha")
    # Left: FCC
    ax = axes[0]
    rgba = percentile_stretch(rgb_array(ds, "FCC"), mask=~_outside_mask(L, smeta), gamma=0.85)
    rgba[_outside_mask(L, smeta), 3] = 0
    ax.imshow(rgba, extent=_raster_extent(smeta), interpolation="nearest", zorder=1)
    if roads is not None and len(roads):
        r = roads.to_crs(C.UTM).clip(taluk.union_all().buffer(200))
        r.plot(ax=ax, color="white", linewidth=2.6, zorder=5)
        r.plot(ax=ax, color="#1baf7a", linewidth=1.4, zorder=6)
    lab = None
    if places is not None and len(places):
        from .osm import pick_labels
        lab = pick_labels(places.to_crs(C.UTM), taluk.union_all(), n_max=8)
        lab.plot(ax=ax, color="#eda100", markersize=40, edgecolor=S.INK, linewidth=0.6, zorder=8)
        for _, pr in lab.iterrows():
            ax.annotate(pr["name"], (pr.geometry.x, pr.geometry.y), xytext=(4, 4), textcoords="offset points",
                        fontsize=8.5, weight="bold", color="#fde68a", zorder=9,
                        path_effects=[__import__("matplotlib.patheffects", fromlist=["withStroke"]).withStroke(
                            linewidth=2.2, foreground=S.INK)])
    taluk.boundary.plot(ax=ax, color=S.INK, linewidth=1.8, zorder=7)
    _sheet_frame(ax, extent, f"Sentinel-2 FCC Image (B8-B4-B3), Jan-Apr {C.PLANTATION_YEAR}")
    add_atlas_scalebar(ax, extent)
    # Right: plantation map
    ax = axes[1]
    areca = (final_cls == 1).astype("float32")
    areca[areca == 0] = np.nan
    from matplotlib.colors import ListedColormap
    ax.imshow(areca, extent=_raster_extent(meta), cmap=ListedColormap([C.LC_COLORS["Arecanut"]]), vmin=0, vmax=1,
              interpolation="nearest", zorder=2)
    taluk.boundary.plot(ax=ax, color=S.INK, linewidth=1.8, zorder=7)
    _sheet_frame(ax, extent, "Arecanut Plantation Map")
    add_compass_rose(ax)
    add_atlas_scalebar(ax, extent)
    # Locator + information panel
    add_locator(inset, L, extent)
    h = [Line2D([], [], marker="o", color="none", markerfacecolor="#eda100", markeredgecolor=S.INK, markersize=7,
                label="Places (OSM)"),
         Line2D([], [], color="#1baf7a", linewidth=2, label="Major roads (OSM)"),
         Patch(facecolor=C.LC_COLORS["Arecanut"], edgecolor="none", label="Arecanut plantations"),
         Patch(facecolor="white", edgecolor=S.INK, label="Taluk boundary")]
    lax.legend(handles=h, loc="upper left", title="Legend", alignment="left", fontsize=8.5)
    txt = "Highlights: " + info["highlights"]
    lax.text(0.0, 0.45, "\n".join(textwrap.wrap(txt, 46)), transform=lax.transAxes, fontsize=8.3, va="top",
             color=S.INK_2)
    S.note(fig, "Arecanut = Random Forest High + Moderate confidence (weak labels; not yet validated). Roads/places "
                "(c) OpenStreetMap contributors. For planning use only (cf. NRSC Coffee Atlas disclaimer).")
    return _save(fig, f"map_09_{C.AOI}_taluk_sheet")


def _sheet_frame(ax, extent, title: str):
    ax.set_xlim(extent[0], extent[2])
    ax.set_ylim(extent[1], extent[3])
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_xlabel("")
    ax.set_ylabel("")
    ax.grid(False)
    for s in ax.spines.values():
        s.set_visible(True)
        s.set_color(S.INK)
        s.set_linewidth(1.0)
    ax.set_title(title, fontsize=12, loc="center", weight="bold")
