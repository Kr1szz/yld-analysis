"""Maps of the multi-sensor extension, at the standard of maps.py: same extent as the taluk's Sentinel-2 maps,
taluk border, outside-taluk mask, scale bar, north arrow, locator, colour bar with units and a source / date /
resolution note. PNG at 300 dpi + PDF.

Coarse products (Sentinel-3 ~300 m optical, ~1 km LST) are drawn as their own cells with nearest-neighbour
display, never smoothed, and are covariates rather than garden-level maps. Multi-year panels share one colour
scale. Experiment maps reuse the published map functions with the output folder redirected, so they compare
one-to-one with outputs/sentinel2/<taluk>/maps/.
"""
from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import config as C
from . import maps as M
from . import style as S

S1_NOTE = ("Radar: Copernicus Sentinel-1 RTC, IW VV/VH, Sentinel-1A descending (Microsoft Planetary Computer); "
           "median of linear backscatter per season, then dB; 20 m. Boundaries: geoBoundaries. UTM 43N.")
S3_NOTE = ("Copernicus Sentinel-3 SYN/OLCI ~300 m and SLSTR LST ~1 km (Microsoft Planetary Computer), median of valid "
           "observations per cell, drawn as cells. Covariates only: a cell spans many gardens. UTM 43N.")
CMP_NOTE = "Sentinel-2 10 m, Sentinel-1 10-20 m, Sentinel-3 300 m and 1 km cells on one extent. UTM 43N."


# ----------------------------------------------------------------------------- frame helpers
@contextmanager
def maps_dir(path: Path):
    """Redirect the published map functions (which save to C.MAPS) to another folder."""
    old = C.MAPS
    path.mkdir(parents=True, exist_ok=True)
    C.MAPS = path
    try:
        yield path
    finally:
        C.MAPS = old


def save(fig, out_dir: Path, name: str) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{name}.png"
    fig.savefig(p, dpi=300, bbox_inches="tight")
    fig.savefig(out_dir / f"{name}.pdf", bbox_inches="tight")
    plt.close(fig)
    return p


def set_note(fig, text: str):
    """Replace map_figure's Sentinel-2 credit line with this map's source/date/resolution note."""
    for t in fig.texts:
        if t.get_text() == M.CREDIT:
            t.set_text(text)
            return
    fig.text(0.01, 0.005, text, fontsize=7, color=S.MUTED)


def grid_figure(nrows: int, ncols: int, title: str, subtitle: str = ""):
    """map_figure for several rows: panels left, locator + legend column right."""
    panel_w, gap, side, left, right, top, bottom = 4.6, 0.45, 2.7, 0.5, 0.15, 0.9, 0.45
    aspect = M.DEFAULT_ASPECT
    ph = panel_w * aspect
    rgap = 0.35
    W = left + ncols * panel_w + (ncols - 1) * gap + 0.25 + side + right
    H = top + nrows * ph + (nrows - 1) * rgap + bottom
    fig = plt.figure(figsize=(W, H))
    axes = []
    for r in range(nrows):
        row = []
        for c in range(ncols):
            y0 = bottom + (nrows - 1 - r) * (ph + rgap)
            ax = fig.add_axes([(left + c * (panel_w + gap)) / W, y0 / H, panel_w / W, ph / H])
            ax.set_aspect("equal")
            row.append(ax)
        axes.append(row)
    sx = (W - right - side) / W
    map_h = nrows * ph + (nrows - 1) * rgap
    inset = fig.add_axes([sx, (bottom + map_h * 0.62) / H, side / W, map_h * 0.34 / H])
    lax = fig.add_axes([sx, bottom / H, side / W, map_h * 0.58 / H])
    lax.set_axis_off()
    fig.text(left / W, 1 - 0.15 / H, title, fontsize=14, weight="bold", color=S.INK, va="top")
    if subtitle:
        fig.text(left / W, 1 - 0.52 / H, subtitle, fontsize=9.5, color=S.INK_2, va="top")
    fig.text(left / W, 0.06 / H, M.CREDIT, fontsize=7, color=S.MUTED)
    return fig, axes, inset, lax


def has_band(path: Path, band: str) -> bool:
    """True when the composite has a band of that name (GIFAPAR only exists in the OLCI LFR product from 2022)."""
    import rasterio
    with rasterio.open(path) as src:
        return band in src.descriptions


def read(path: Path, band: str | None = None):
    import rasterio
    with rasterio.open(path) as src:
        names = list(src.descriptions)
        i = names.index(band) + 1 if band else 1
        a = src.read(i).astype("float64")
        if src.nodata is not None and np.isfinite(src.nodata):
            a[a == src.nodata] = np.nan
        meta = {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width), "bounds": src.bounds}
    return a, meta


def masked(a: np.ndarray, meta: dict, L) -> np.ndarray:
    out = a.copy()
    out[M._outside_mask(L, meta)] = np.nan
    return out


def limits(arrays, lo=2, hi=98):
    """Shared colour limits (percentiles of every finite value); (0, 1) when there is no finite value at all."""
    parts = [a[np.isfinite(a)].ravel() for a in arrays if a is not None and np.isfinite(a).any()]
    if not parts:
        return (0.0, 1.0)
    v = np.concatenate(parts)
    return (float(np.percentile(v, lo)), float(np.percentile(v, hi)))


def rgb(layers, lims, gamma=0.9):
    """Stack three layers into RGBA with fixed per-channel limits (shared across panels); NaN -> transparent."""
    chans = [np.clip((a - lo) / (hi - lo), 0, 1) ** gamma for a, (lo, hi) in zip(layers, lims)]
    arr = np.dstack(chans)
    alpha = np.isfinite(arr).all(axis=-1).astype(float)
    arr = np.nan_to_num(arr)
    return np.dstack([arr, alpha])


def show(ax, img, meta, **kw):
    return ax.imshow(img, extent=M._raster_extent(meta), interpolation="nearest", zorder=1, **kw)


def frame(fig, axes_flat, inset, lax, L, extent, titles, cbar=None, cbar_label="", handles=(), legend_y=0.70,
          cbar_ticks=None):
    for i, (ax, t) in enumerate(zip(axes_flat, titles)):
        M.finish_frame(ax, L, extent, t, label_taluks=(i == 0))
    M.add_locator(inset, L, extent)
    y = legend_y
    if cbar is not None:
        cax = lax.inset_axes([0.05, 0.86, 0.8, 0.05])
        cb = fig.colorbar(cbar, cax=cax, orientation="horizontal", label=cbar_label)
        if cbar_ticks is not None:
            cb.set_ticks(cbar_ticks)
    lax.legend(handles=list(M.boundary_legend_handles()) + list(handles), loc="upper left",
               bbox_to_anchor=(0, y), alignment="left")


def _years_available(paths: dict) -> dict:
    return {k: p for k, p in paths.items() if p is not None and Path(p).exists()}


# ----------------------------------------------------------------------------- Sentinel-1 maps
def s1_maps(L, extent, out_dir: Path) -> list[Path]:
    from .s1 import seasonal_file
    from matplotlib.patches import Patch
    out = []
    years = C.shown_years(C.YEARS)   # first, middle, last when more than three

    def layers(y, season):
        p = seasonal_file(y, season)
        if not p.exists():
            return None
        vv, meta = read(p, "s1_vv_db")
        vh, _ = read(p, "s1_vh_db")
        return {"vv": masked(vv, meta, L), "vh": masked(vh, meta, L), "meta": meta, "path": p}

    for season, name, label in (("dry", "s1_map_01_fcc_dry_3yr", "Jan-Apr"),
                                ("monsoon", "s1_map_02_fcc_monsoon_3yr", "Jun-Sep")):
        d = {y: layers(y, season) for y in years}
        d = {y: v for y, v in d.items() if v}
        if not d:
            continue
        lims = [limits([v["vv"] for v in d.values()]), limits([v["vh"] for v in d.values()]),
                limits([v["vv"] - v["vh"] for v in d.values()])]
        fig, axes, inset, lax = M.map_figure(len(d), f"Sentinel-1 radar false colour ({label}), {C.TALUK_NAME} taluk",
                                             "R = VV, G = VH, B = VV - VH (dB); one stretch for all years. Yellow-"
                                             "green: strong volume scattering (canopy); blue-violet: high VV - VH "
                                             "(smooth surfaces, water, slopes facing away)")
        for ax, (y, v) in zip(axes, d.items()):
            show(ax, rgb([v["vv"], v["vh"], v["vv"] - v["vh"]], lims), v["meta"])
        frame(fig, axes, inset, lax, L, extent, [str(y) for y in d])
        set_note(fig, S1_NOTE)
        out.append(save(fig, out_dir, name))

    y = C.PLANTATION_YEAR
    v = layers(y, "dry")
    if v:
        fig, axes, inset, lax = M.map_figure(2, f"Sentinel-1 backscatter, Jan-Apr {y}, {C.TALUK_NAME} taluk",
                                             "VV (left) and VH (right), dB; 20 m seasonal median")
        lo, hi = limits([v["vv"]])
        im = show(axes[0], v["vv"], v["meta"], cmap="gray", vmin=lo, vmax=hi)
        lo2, hi2 = limits([v["vh"]])
        show(axes[1], v["vh"], v["meta"], cmap="gray", vmin=lo2, vmax=hi2)
        frame(fig, axes, inset, lax, L, extent, ["VV", "VH"], im, f"VV dB ({lo:.0f}..{hi:.0f}); VH {lo2:.0f}..{hi2:.0f}")
        set_note(fig, S1_NOTE)
        out.append(save(fig, out_dir, "s1_map_03_vv_vh_dry_2025"))

    rows = {s: {y: layers(y, s) for y in years} for s in ("dry", "monsoon")}
    if all(rows[s].get(y) for s in rows for y in years):
        fig, axes, inset, lax = grid_figure(2, len(years), f"Sentinel-1 VH, dry vs monsoon, {C.TALUK_NAME} taluk",
                                            "Top: Jan-Apr; bottom: Jun-Sep (radar sees through monsoon cloud); "
                                            "one colour scale")
        lo, hi = limits([rows[s][y]["vh"] for s in rows for y in years])
        im = None
        for r, s in enumerate(rows):
            for c, y in enumerate(years):
                im = show(axes[r][c], rows[s][y]["vh"], rows[s][y]["meta"], cmap=S.SEQ_BLUE, vmin=lo, vmax=hi)
        flat = [a for row in axes for a in row]
        frame(fig, flat, inset, lax, L, extent, [f"{s} {y}" for s in rows for y in years], im, "VH (dB)")
        set_note(fig, S1_NOTE)
        out.append(save(fig, out_dir, "s1_map_04_vh_dry_vs_monsoon_3yr"))

    rv = {y: seasonal_file(y, "dry") for y in years}
    rv = {y: p for y, p in rv.items() if p.exists()}
    if rv:
        arrs = {}
        for y, p in rv.items():
            a, meta = read(p, "s1_rvi")
            arrs[y] = (masked(a, meta, L), meta)
        lo, hi = limits([a for a, _ in arrs.values()])
        fig, axes, inset, lax = M.map_figure(len(arrs), f"Radar vegetation index (RVI), Jan-Apr, {C.TALUK_NAME} taluk",
                                             "RVI = 4 VH / (VV + VH) in linear power; higher = more volume scattering")
        im = None
        for ax, (y, (a, meta)) in zip(axes, arrs.items()):
            im = show(ax, a, meta, cmap="Greens", vmin=lo, vmax=hi)
        frame(fig, axes, inset, lax, L, extent, [str(y) for y in arrs], im, "RVI")
        set_note(fig, S1_NOTE)
        out.append(save(fig, out_dir, "s1_map_05_rvi_3yr"))

    parts = [layers(C.FINAL_YEAR, "dry"), layers(C.MID_YEAR, "monsoon"), layers(C.MID_YEAR, "dry")]
    if all(parts):
        lims = [limits([p["vh"]]) for p in parts]
        fig, axes, inset, lax = M.map_figure(1, f"Sentinel-1 multitemporal VH composite, {C.TALUK_NAME} taluk",
                                             f"R = VH dry {C.FINAL_YEAR}, G = VH monsoon {C.MID_YEAR}, B = VH dry "
                                             f"{C.MID_YEAR}; grey = stable, colour = change between dates")
        from .sensor_features import to_grid
        g = parts[0]["meta"]
        layers3 = [parts[0]["vh"]] + [to_grid(p["vh"], p["meta"], {**g}) for p in parts[1:]]
        show(axes[0], rgb(layers3, lims), g)
        frame(fig, axes, inset, lax, L, extent, [""])
        set_note(fig, S1_NOTE)
        out.append(save(fig, out_dir, "s1_map_06_multitemporal_rgb"))

    v = layers(C.MID_YEAR, "monsoon")
    lc = C.IMAGERY / "landcover_final.tif"
    if v and lc.exists():
        from .sensor_features import to_grid
        cls, lm = read(lc)
        areca = to_grid((cls == 1).astype(float), lm, v["meta"]) > 0.5
        rel = np.where(areca, v["vh"] - np.nanmedian(v["vh"][areca]), np.nan)
        lim = float(np.nanpercentile(np.abs(rel), 98)) if np.isfinite(rel).any() else 1
        fig, axes, inset, lax = M.map_figure(1, f"Monsoon VH relative to the arecanut median, {C.MID_YEAR}",
                                             "Arecanut pixels only; Jun-Sep VH minus the taluk's arecanut median (dB). "
                                             "Lower = less canopy volume than typical gardens.\nStripes along "
                                             "hillsides are residual slope-aspect effects of the radar geometry, "
                                             "not garden condition")
        im = show(axes[0], rel, v["meta"], cmap=S.DIVERGING, vmin=-lim, vmax=lim)
        frame(fig, axes, inset, lax, L, extent, [""], im, "relative VH (dB)",
              [Patch(facecolor="none", edgecolor="none", label="not arecanut: blank")])
        set_note(fig, S1_NOTE)
        out.append(save(fig, out_dir, "s1_map_07_relative_monsoon_vh_arecanut"))
    return out


# ----------------------------------------------------------------------------- Sentinel-3 maps
def s3_maps(L, extent, out_dir: Path) -> list[Path]:
    from .s3 import composite_path
    from .s3indices import index_path
    out = []
    years = C.shown_years(C.YEARS)   # first, middle, last when more than three
    syn = _years_available({y: composite_path("syn", y, "dry") for y in years})

    def syn_rgb(name, bands, title, sub):
        if not syn:
            return
        d = {}
        for y, p in syn.items():
            ls = []
            for b in bands:
                a, meta = read(p, b)
                ls.append(masked(a, meta, L))
            d[y] = (ls, meta)
        lims = [limits([d[y][0][i] for y in d]) for i in range(3)]
        fig, axes, inset, lax = M.map_figure(len(d), title, sub)
        for ax, (y, (ls, meta)) in zip(axes, d.items()):
            show(ax, rgb(ls, lims), meta)
        frame(fig, axes, inset, lax, L, extent, [f"{y} (300 m)" for y in d])
        set_note(fig, S3_NOTE)
        out.append(save(fig, out_dir, name))

    syn_rgb("s3_map_01_truecolour_3yr", ("Oa08", "Oa06", "Oa04"), f"Sentinel-3 true colour, Jan-Apr, {C.TALUK_NAME}",
            "SYN Oa08 / Oa06 / Oa04 (665 / 560 / 490 nm); one stretch for all years; 300 m cells")
    syn_rgb("s3_map_02_fcc_3yr", ("Oa17", "Oa08", "Oa06"), f"Sentinel-3 false colour, Jan-Apr, {C.TALUK_NAME}",
            "SYN Oa17 / Oa08 / Oa06 (865 / 665 / 560 nm), the analogue of Sentinel-2 B8/B4/B3; 300 m cells")
    syn_rgb("s3_map_03_swir_fcc_3yr", ("S6", "Oa17", "Oa08"), f"Sentinel-3 SWIR false colour, Jan-Apr, {C.TALUK_NAME}",
            "SLSTR S6 (2.25 um) / OLCI Oa17 / Oa08 as resampled by SYN; moisture and soil contrast; 300 m cells")

    styles = {"NDVI": ("Greens", (0.2, 0.9)), "NDRE": ("Greens", (0.15, 0.65)), "NDMI": ("Blues", (-0.1, 0.45))}
    have = {(ix, y): index_path(y, "dry", ix) for ix in styles for y in years}
    if all(p.exists() for p in have.values()):
        fig, axes, inset, lax = grid_figure(3, len(years), f"Sentinel-3 indices, Jan-Apr, {C.TALUK_NAME} taluk",
                                            "Rows: NDVI, NDRE-equivalent (Oa17, Oa11), NDMI-equivalent (Oa17, SLSTR "
                                            "S5); same ranges as the Sentinel-2 index maps; 300 m cells")
        for r, (ix, (cmap, (vmin, vmax))) in enumerate(styles.items()):
            for c, y in enumerate(years):
                a, meta = read(have[(ix, y)], ix)
                im = show(axes[r][c], masked(a, meta, L), meta, cmap=cmap, vmin=vmin, vmax=vmax)
                M.finish_frame(axes[r][c], L, extent, f"{ix} {y}", label_taluks=False)
            cax = lax.inset_axes([0.05, 0.9 - 0.16 * r, 0.8, 0.04])
            fig.colorbar(im, cax=cax, orientation="horizontal", label=ix)
        M.add_locator(inset, L, extent)
        lax.legend(handles=M.boundary_legend_handles(), loc="upper left", bbox_to_anchor=(0, 0.35))
        set_note(fig, S3_NOTE)
        out.append(save(fig, out_dir, "s3_map_04_indices_3yr"))

    lfr = _years_available({y: composite_path("lfr", y, "dry") for y in years})
    if lfr:
        fig, axes, inset, lax = grid_figure(2, len(lfr), f"OLCI land products, Jan-Apr, {C.TALUK_NAME} taluk",
                                            "Top: OTCI (terrestrial chlorophyll index); bottom: GIFAPAR (green "
                                            "fraction of absorbed PAR); one scale per row; 300 m cells")
        for r, (b, cmap) in enumerate((("OTCI", "Greens"), ("GIFAPAR", "YlGn"))):
            arrs = {y: read(p, b) for y, p in lfr.items() if has_band(p, b)}
            lo, hi = limits([masked(a, m, L) for a, m in arrs.values()]) if arrs else (None, None)
            im = None
            for c, y in enumerate(lfr):
                if y in arrs:
                    a, meta = arrs[y]
                    im = show(axes[r][c], masked(a, meta, L), meta, cmap=cmap, vmin=lo, vmax=hi)
                else:  # band not in that year's product: an empty, labelled panel instead of a gap in the grid
                    axes[r][c].text(0.5, 0.5, f"{b} not in the\n{y} product", transform=axes[r][c].transAxes,
                                    ha="center", va="center", fontsize=9, color=S.MUTED)
                M.finish_frame(axes[r][c], L, extent, f"{b} {y}", label_taluks=False)
            if im is not None:
                cax = lax.inset_axes([0.05, 0.9 - 0.2 * r, 0.8, 0.05])
                fig.colorbar(im, cax=cax, orientation="horizontal", label=b)
        M.add_locator(inset, L, extent)
        lax.legend(handles=M.boundary_legend_handles(), loc="upper left", bbox_to_anchor=(0, 0.45))
        set_note(fig, S3_NOTE)
        out.append(save(fig, out_dir, "s3_map_05_otci_gifapar_3yr"))

    lst = _years_available({y: composite_path("lst", y, "dry") for y in years})
    if lst:
        arrs = {y: read(p, "LST") for y, p in lst.items()}
        lo, hi = limits([masked(a, m, L) for a, m in arrs.values()])
        fig, axes, inset, lax = M.map_figure(len(arrs), f"Daytime land surface temperature, Jan-Apr, {C.TALUK_NAME}",
                                             "SLSTR LST, ~10:00 overpasses, median of valid observations; 1 km cells; "
                                             "black line: cells that are mostly arecanut")
        purity = None
        try:
            from .sensor_features import purity_raster
            purity = purity_raster(C.S3_GRID_RES["lst"])
        except FileNotFoundError:
            pass
        im = None
        for ax, (y, (a, meta)) in zip(axes, arrs.items()):
            im = show(ax, masked(a, meta, L), meta, cmap="Oranges", vmin=lo, vmax=hi)
            if purity is not None:
                share, pm = purity
                e = M._raster_extent(pm)
                ax.contour(np.flipud(share) if False else share, levels=[0.5], colors=S.INK, linewidths=0.8,
                           extent=(e[0], e[1], e[3], e[2]), origin="upper", zorder=3)
        frame(fig, axes, inset, lax, L, extent, [str(y) for y in arrs], im, "LST (deg C)")
        set_note(fig, S3_NOTE)
        out.append(save(fig, out_dir, "s3_map_06_lst_day_dry_3yr"))
        d = {}
        if C.HAS_POINTS:
            from .extract import load_points
            p = load_points()
            air = p[p.month.isin(C.DRY_MONTHS)].groupby("year")["Temp_Mean_C"].mean().dropna()
            # years with both an LST composite and ERA5 air temperature at the points (the points cover fewer years
            # than the composites), first / middle / last of them as in the other maps
            both = [y for y in sorted(air.index) if composite_path("lst", int(y), "dry").exists()]
            pick = sorted({both[0], both[len(both) // 2], both[-1]}) if both else []
            for y in pick:
                a, m = read(composite_path("lst", int(y), "dry"), "LST")
                d[int(y)] = (masked(a, m, L) - air[y], m)
        if d:
            lim = max(abs(v) for v in limits([a for a, _ in d.values()]))
            fig, axes, inset, lax = M.map_figure(len(d), f"LST minus ERA5 air temperature, Jan-Apr, {C.TALUK_NAME}",
                                                 "Daytime skin temperature (~10:00) minus the dry-season mean ERA5 2 m "
                                                 "air temperature at the sample points; 1 km cells")
            for ax, (y, (a, meta)) in zip(axes, d.items()):
                im = show(ax, a, meta, cmap=S.DIVERGING.reversed(), vmin=-lim, vmax=lim)
            frame(fig, axes, inset, lax, L, extent, [str(y) for y in d], im, "LST - air (deg C)")
            set_note(fig, S3_NOTE)
            out.append(save(fig, out_dir, "s3_map_07_lst_minus_era5"))

    cnt = _years_available({y: composite_path("syn", y, "monsoon", "_count") for y in years})
    if cnt:
        arrs = {y: read(p, "n_valid_obs") for y, p in cnt.items()}
        hi = max(1.0, max(np.nanmax(masked(a, m, L)) for a, m in arrs.values()))
        fig, axes, inset, lax = M.map_figure(len(arrs), f"Sentinel-3 monsoon coverage (Jun-Sep), {C.TALUK_NAME}",
                                             "Valid (cloud-free land) SYN observations per 300 m cell in the clearest "
                                             f"{C.S3_MAX_SCENES_PER_SEASON} scenes; no monsoon composite is made")
        im = None
        for ax, (y, (a, meta)) in zip(axes, arrs.items()):
            im = show(ax, masked(a, meta, L), meta, cmap=S.SEQ_BLUE, vmin=0, vmax=hi)
        frame(fig, axes, inset, lax, L, extent, [str(y) for y in arrs], im, "valid observations")
        set_note(fig, S3_NOTE)
        out.append(save(fig, out_dir, "s3_map_08_monsoon_coverage"))
    return out


# ----------------------------------------------------------------------------- comparison maps
def _fcc_panels(L, year: int):
    """S2 FCC 10 m, S1 SAR FCC 10 m, S3 FCC 300 m and LST 1 km for one dry season (each its own stretch)."""
    from .s3 import composite_path
    panels = []
    s2 = C.IMAGERY / f"s2_{year}_dry.tif"
    if s2.exists():
        ls = []
        for b in ("B08", "B04", "B03"):
            a, meta = read(s2, b)
            ls.append(masked(a, meta, L))
        panels.append(("Sentinel-2 FCC, 10 m", rgb(ls, [limits([x]) for x in ls]), meta))
    s1 = C.IMAGERY / f"anc_s1_{year}_dry.tif"
    if s1.exists():
        vv, meta = read(s1, "s1_vv_db")
        vh, _ = read(s1, "s1_vh_db")
        ls = [masked(vv, meta, L), masked(vh, meta, L), masked(vv - vh, meta, L)]
        panels.append(("Sentinel-1 SAR FCC, 10 m", rgb(ls, [limits([x]) for x in ls]), meta))
    syn = composite_path("syn", year, "dry")
    if syn.exists():
        ls = []
        for b in ("Oa17", "Oa08", "Oa06"):
            a, meta = read(syn, b)
            ls.append(masked(a, meta, L))
        panels.append(("Sentinel-3 FCC, 300 m", rgb(ls, [limits([x]) for x in ls]), meta))
    lst = composite_path("lst", year, "dry")
    if lst.exists():
        a, meta = read(lst, "LST")
        panels.append(("Sentinel-3 LST, 1 km", masked(a, meta, L), meta))
    return panels


def comparison_maps(L, extent, out_dir: Path) -> list[Path]:
    out = []
    year = C.FINAL_YEAR
    panels = _fcc_panels(L, year)
    if len(panels) >= 2:
        fig, axes, inset, lax = M.map_figure(len(panels), f"Four sensors, one extent: Jan-Apr {year}, {C.TALUK_NAME}",
                                             "Same area at each sensor's own resolution; coarse cells drawn as cells")
        im = None
        for ax, (title, img, meta) in zip(axes, panels):
            if img.ndim == 3:
                show(ax, img, meta)
            else:
                lo, hi = limits([img])
                im = show(ax, img, meta, cmap="Oranges", vmin=lo, vmax=hi)
        frame(fig, axes, inset, lax, L, extent, [p[0] for p in panels], im, "LST (deg C)" if im else "")
        set_note(fig, CMP_NOTE)
        out.append(save(fig, out_dir, "cmp_map_01_fcc_side_by_side"))
        zoom = _zoom_window(L)
        if zoom is not None:
            fig, axes, inset, lax = M.map_figure(len(panels), f"Pixel size over one arecanut valley, {C.TALUK_NAME}",
                                                 "About 3 x 3 km; 300 m and 1 km cell outlines drawn. A 10 m pixel is "
                                                 "about one garden plot; a 1 km cell is a whole valley")
            for ax, (title, img, meta) in zip(axes, panels):
                if img.ndim == 3:
                    show(ax, img, meta)
                else:
                    lo, hi = limits([img])
                    show(ax, img, meta, cmap="Oranges", vmin=lo, vmax=hi)
                res = abs(meta["transform"].a)
                if res >= 300:
                    t = meta["transform"]
                    for k in range(meta["shape"][1] + 1):
                        ax.axvline(t.c + k * t.a, color="white", lw=0.6, zorder=4)
                    for k in range(meta["shape"][0] + 1):
                        ax.axhline(t.f + k * t.e, color="white", lw=0.6, zorder=4)
                L["taluk"].boundary.plot(ax=ax, color=S.INK, linewidth=1.5, zorder=5)
                ax.set_xlim(zoom[0], zoom[2])
                ax.set_ylim(zoom[1], zoom[3])
                ax.set_title(title, fontsize=11, loc="left")
                M.add_scalebar(ax)
                ax.set_xticks([])
                ax.set_yticks([])
            M.add_locator(inset, L, zoom)
            set_note(fig, CMP_NOTE)
            out.append(save(fig, out_dir, "cmp_map_02_zoom_pixel_size"))
    out += _ndvi_cross_sensor(L, extent, out_dir, year)
    if C.HAS_POINTS:
        out += _priority_agreement(L, extent, out_dir)
    return out


def _zoom_window(L, size: float = 3000.0):
    """The 3 x 3 km window inside the taluk with the highest arecanut share."""
    lc = C.IMAGERY / "landcover_final.tif"
    if not lc.exists():
        return None
    cls, meta = read(lc)
    f = int(size // abs(meta["transform"].a))
    h, w = (cls.shape[0] // f) * f, (cls.shape[1] // f) * f
    share = (cls[:h, :w] == 1).reshape(h // f, f, w // f, f).mean(axis=(1, 3))
    r, c = np.unravel_index(np.nanargmax(share), share.shape)
    t = meta["transform"]
    x0, y1 = t.c + c * f * t.a, t.f + r * f * t.e
    return (x0, y1 - size, x0 + size, y1)


def _ndvi_cross_sensor(L, extent, out_dir, year):
    from .comparison import _aggregate
    from .s3indices import index_path
    s2p, s3p = C.IMAGERY / f"s2_{year}_dry_NDVI.tif", index_path(year, "dry", "NDVI")
    if not (s2p.exists() and s3p.exists()):
        return []
    fine, fm = read(s2p)
    s3, sm = read(s3p, "NDVI")
    agg = _aggregate(fine, fm, sm)
    diff = s3 - agg
    fig, axes, inset, lax = M.map_figure(4, f"NDVI across sensors, Jan-Apr {year}, {C.TALUK_NAME}",
                                         "Sentinel-2 10 m; Sentinel-2 averaged to the 300 m Sentinel-3 cells (cells with "
                                         ">= 80% clear pixels); Sentinel-3 SYN NDVI; difference S3 - S2(300 m)")
    im = None
    for ax, (a, meta) in zip(axes[:3], ((fine, fm), (agg, sm), (s3, sm))):
        im = show(ax, masked(a, meta, L), meta, cmap="Greens", vmin=0.2, vmax=0.9)
    lim = float(np.nanpercentile(np.abs(masked(diff, sm, L)), 98)) if np.isfinite(diff).any() else 0.1
    im2 = show(axes[3], masked(diff, sm, L), sm, cmap=S.DIVERGING.reversed(), vmin=-lim, vmax=lim)
    frame(fig, axes, inset, lax, L, extent, ["S2 10 m", "S2 at 300 m", "S3 300 m", "S3 - S2 (300 m)"], im, "NDVI")
    cax = lax.inset_axes([0.05, 0.74, 0.8, 0.05])
    fig.colorbar(im2, cax=cax, orientation="horizontal", label="difference")
    set_note(fig, CMP_NOTE)
    return [save(fig, out_dir, "cmp_map_03_ndvi_cross_sensor")]


def _priority_agreement(L, extent, out_dir):
    from .maps import priority_bands
    base = C.IMAGERY / "risk_probability_RandomForest.tif"
    if not base.exists():
        return []
    sets = {"baseline": base}
    sets.update({v: C.IMAGERY / f"risk_probability_RandomForest_{v}.tif" for v in C.VARIANT_SETS
                 if (C.IMAGERY / f"risk_probability_RandomForest_{v}.tif").exists()})
    if len(sets) < 2:
        return []
    count, meta = None, None
    for v, p in sets.items():
        a, meta = read(p)
        top = np.zeros(a.shape, float)
        ok = np.isfinite(a)
        top[ok] = (priority_bands(a[ok]) == 0).astype(float)
        top[~ok] = np.nan
        count = top if count is None else count + top
    from matplotlib.colors import ListedColormap
    n = len(sets)
    fig, axes, inset, lax = M.map_figure(1, f"Top-10% field-check priority across sensor sets, {C.TALUK_NAME}",
                                         f"Number of the {n} sensor sets ({', '.join(sets)}) that put each 20 m arecanut "
                                         "pixel in its top 10%; proxy labels, Random Forest")
    cmap = ListedColormap(["#f0efec"] + list(S.RISK(np.linspace(0.2, 1, n))))
    im = show(axes[0], np.where(count > 0, count, np.where(np.isfinite(count), 0, np.nan)), meta, cmap=cmap,
              vmin=-0.5, vmax=n + 0.5)
    frame(fig, axes, inset, lax, L, extent, [""], im, "sensor sets agreeing (0 = none)")
    set_note(fig, "Random Forest P(At-risk) per sensor set; within-taluk top 10%; 20 m. " + CMP_NOTE)
    return [save(fig, out_dir, "cmp_map_04_priority_agreement")]


# ----------------------------------------------------------------------------- experiment maps
def experiment_maps(L, extent, variant: str) -> list[Path]:
    """Published-standard maps of one variant into outputs/experiments/<taluk>/<variant>/maps/."""
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from .plantation import ID_CLASS
    out = []
    mdir = C.variant_dir(variant, "maps")
    final_p = C.IMAGERY / f"landcover_final_{variant}.tif"
    conf_p = C.IMAGERY / f"arecanut_confidence_RF_{variant}.tif"
    tdir = C.variant_dir(variant, "tables")
    if final_p.exists():
        cls, meta = read(final_p)
        cls = np.nan_to_num(cls).astype("uint8")
        area = pd.read_csv(tdir / "plantation_acreage.csv") if (tdir / "plantation_acreage.csv").exists() else None
        sensors = "+".join(C.VARIANT_SETS[variant][0])
        with maps_dir(mdir):
            if area is not None:
                out.append(M.landcover_map(L, cls, meta, extent, area, "map_11_landcover_final",
                                           f"Land cover, sensor set '{variant}' ({sensors}), {C.TALUK_NAME}",
                                           "Random Forest retrained on the same weak-label samples with this sensor "
                                           "set; refined and confidence-graded like the published map"))
            if conf_p.exists():
                conf, cm = read(conf_p)
                conf = np.nan_to_num(conf, nan=0).astype("uint8")
                pix = abs(cm["transform"].a) ** 2 / 1e4
                ct = pd.DataFrame([{"level": v, "area_ha": round(float((conf == k).sum() * pix), 1)}
                                   for k, v in sorted(C.ARECA_CONF.items(), reverse=True)])
                ct["cumulative_ha"] = ct["area_ha"].cumsum()
                out.append(M.arecanut_confidence_map(L, conf, cm, extent, ct))
        ch = C.IMAGERY / f"landcover_change_{variant}.tif"
        if ch.exists():
            code, chm = read(ch)
            code = np.nan_to_num(code).astype(int)
            b, v = code // 10, code % 10
            cat = np.full(code.shape, np.nan)
            cat[(code > 0) & (b == v)] = 0
            cat[(b != 1) & (v == 1)] = 1
            cat[(b == 1) & (v != 1) & (v > 0)] = 2
            cat[(code > 0) & (b != v) & (b != 1) & (v != 1)] = 3
            pix = abs(chm["transform"].a) ** 2 / 1e4
            lab = ["unchanged", "arecanut gained", "arecanut lost", "other class change"]
            cols = ["#e7e6e1", S.SENSOR_COLORS["S3 SYN"], "#d03b3b", S.SENSOR_COLORS["S3 LST"]]
            fig, axes, inset, lax = M.map_figure(1, f"Land-cover change vs the published map: '{variant}', {C.TALUK_NAME}",
                                                 "Published Sentinel-2 + S1 final map vs this sensor set's final map")
            show(axes[0], cat, chm, cmap=ListedColormap(cols), vmin=-0.5, vmax=3.5)
            handles = [Patch(facecolor=c, label=f"{l}: {np.nansum(cat == i) * pix:,.0f} ha") for i, (l, c) in
                       enumerate(zip(lab, cols))]
            frame(fig, axes, inset, lax, L, extent, [""], handles=handles)
            out.append(save(fig, mdir, "map_12_landcover_change_vs_baseline"))
    if C.HAS_POINTS:
        out += _variant_risk_maps(L, extent, variant, mdir)
    return out


def _variant_risk_maps(L, extent, variant, mdir):
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from .maps import priority_bands
    paths = {m: C.IMAGERY / f"risk_probability_{m}_{variant}.tif" for m in ("RandomForest", "SVM", "AdaBoost")}
    paths = {m: p for m, p in paths.items() if p.exists()}
    if "RandomForest" not in paths:
        return []
    rasters, meta = {}, None
    for m, p in paths.items():
        g, meta = read(p)
        pr = np.full(g.shape, -1, "int8")
        ok = np.isfinite(g)
        pr[ok] = priority_bands(g[ok])
        rasters[m] = {"grid": g.astype("float32"), "path": p, "priority": pr}
    area_p = C.variant_dir(variant, "tables") / "risk_priority_area_ha.csv"
    risk = {"rasters": rasters, "meta": {k: meta[k] for k in ("transform", "crs", "shape")},
            "area": pd.read_csv(area_p) if area_p.exists() else pd.DataFrame(),
            "resolution_m": abs(meta["transform"].a), "masked_to": "arecanut map"}
    labels = pd.read_csv(C.TABLES / "labels.csv")
    out = []
    with maps_dir(mdir):
        out += M.risk_maps(L, risk, extent, labels)
    base = C.IMAGERY / "risk_probability_RandomForest.tif"
    if base.exists():
        pb, _ = read(base)
        pv = rasters["RandomForest"]["grid"]
        ok = np.isfinite(pb) & np.isfinite(pv)
        bb = np.full(pb.shape, np.nan)
        bv = np.full(pb.shape, np.nan)
        bb[ok], bv[ok] = priority_bands(pb[ok]), priority_bands(pv[ok])
        shift = np.where(ok, np.sign(bb - bv), np.nan)   # +1: moved to a higher priority band
        cols = ["#2a78d6", "#e7e6e1", "#d03b3b"]
        fig, axes, inset, lax = M.map_figure(1, f"Priority-band shift vs the Sentinel-2 baseline: '{variant}'",
                                             "Random Forest, within-taluk bands (top 10% / next 15% / rest); 20 m")
        show(axes[0], shift, meta, cmap=ListedColormap(cols), vmin=-1.5, vmax=1.5)
        pix = abs(meta["transform"].a) ** 2 / 1e4
        handles = [Patch(facecolor=c, label=f"{l}: {np.nansum(shift == k) * pix:,.0f} ha")
                   for k, l, c in ((1, "higher priority", cols[2]), (0, "same band", cols[1]),
                                   (-1, "lower priority", cols[0]))]
        frame(fig, axes, inset, lax, L, extent, [""], handles=handles)
        out.append(save(fig, mdir, "map_13_priority_shift_vs_baseline"))
    return out
