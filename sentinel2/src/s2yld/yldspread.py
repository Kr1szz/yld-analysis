"""How YLD-like decline spreads, on its own and next to rainfall (opt-in; ``outputs/yld_spread/<aoi>/``).

Uses the monthly decline proxy of :mod:`s2yld.animate` unchanged (NDRE drop against the same month of 2018,
robust z within the taluk, *persistent* = Suspected in at least half of a pixel's clear months within a
rolling 24-month window, minimum three). Two extra layers make the spread readable:

- *previously persistent*: pixels that were persistent at some earlier month but no longer are, so a garden
  that recovers stays visible as part of the history instead of vanishing;
- *onset*: the first month a pixel became persistent.

Rainfall is CHIRPS v3.0 (0.05 deg, ~5 km): the taluk mean for the timelines and each cell's anomaly against
its own 1991-2017 mean for that calendar month on the maps. Everything here is descriptive: the rainfall
cells are 5 km, so they cannot separate gardens inside one cell, and an association between cells is not a
cause. The statistical tests are in :mod:`s2yld.rain_yld`.

Products:

- ``animation/yld_only.gif`` (+ mp4, contact sheet): the spread on its own;
- ``animation/yld_vs_rain.gif`` (+ mp4, contact sheet): the same map beside that month's rainfall anomaly;
- ``figures/yld_onset_map.png``, ``yld_spread_quarterly.png``, ``yld_spread_timeseries.png``;
- ``figures/yld_vs_rain_timeseries.png``, ``yld_vs_rain_cells.png``;
- ``tables/yld_spread_monthly.csv``, ``tables/yld_by_rain_cell.csv``, ``report.md``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

CLASS_NAMES = {1: "Arecanut, no decline flag", 2: "Was persistent, recovered",
               3: "Suspected decline this month", 4: "Persistent decline"}
CLASS_COLORS = {1: "#dfe3d6", 2: "#f0b7ad", 3: "#e0533d", 4: "#6b1414"}
RAIN_ANOM_LIM = 100.0            # +-% for the diverging rainfall-anomaly colours
MIN_CELL_PIXELS = 200            # arecanut pixels (40 m) a CHIRPS cell needs to enter the cell comparison
from .chirps import NORMAL_LABEL, NORMAL_YEARS as CLIM_YEARS   # 1991-2017 rainfall normal


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "yld_spread" / C.AOI
    return base / kind if kind else base


# ============================================================================= decline states
def spread_states(dates, L_utm: dict) -> dict:
    """Class map per month (0 outside arecanut, 1-4 as CLASS_NAMES), onset month index and a monthly table."""
    from . import animate as A
    first = next((r for d in dates if (r := A.read_month(d, "NDVI")) is not None), None)
    if first is None:
        raise FileNotFoundError(f"no monthly composites for {C.AOI} (run the animate step first)")
    grid = first[1]
    inside = A._inside_fn(L_utm["taluk"])({"shape": grid.shape, "transform": grid.transform})
    areca = A.arecanut_mask(grid) & inside
    n_areca = int(areca.sum())
    ever = np.zeros(grid.shape, bool)
    onset = np.full(grid.shape, -1, "int16")
    frames, rows = [], []
    for i, (d, cls, pers, st) in enumerate(A.decline_frames(dates, areca)):
        pers = pers & areca
        onset[pers & (onset < 0)] = i
        ever |= pers
        show = np.where(areca, 1, 0).astype("uint8")
        show[ever & ~pers] = 2
        if cls is not None:
            show[(cls == 3) & areca] = 3
        show[pers] = 4
        frames.append((d, show, cls is not None, st))
        rows.append({"date": d, "clear": cls is not None,
                     "pct_suspected_clear": st["pct_suspected"],
                     "pct_persistent": 100 * pers.sum() / n_areca if n_areca else np.nan,
                     "pct_ever_persistent": 100 * ever.sum() / n_areca if n_areca else np.nan,
                     "pct_recovered": 100 * (ever & ~pers).sum() / n_areca if n_areca else np.nan,
                     "arecanut_pixels": n_areca})
    return {"grid": grid, "inside": inside, "areca": areca, "frames": frames, "onset": onset,
            "table": pd.DataFrame(rows), "decline_dates": [f[0] for f in frames]}


# ============================================================================= rainfall
def rain_inputs(L_utm: dict) -> dict | None:
    """CHIRPS monthly: taluk mean, its 1991-2017 calendar-month climatology, per-cell anomalies (%)."""
    from .chirps import RES_DEG, load_monthly
    from .rain_yld import chirps_taluk_monthly
    try:
        m = load_monthly()
    except FileNotFoundError:
        return None
    taluk = chirps_taluk_monthly(m, L_utm["taluk"].to_crs(C.WGS84))
    from .chirps import normal_years
    base = taluk[taluk.index.year.isin(normal_years(taluk.index.year.unique()))]
    clim_t = base.groupby(base.index.month).mean()
    m = m.assign(month=m.date.dt.month)
    clim = m[m.date.dt.year.isin(CLIM_YEARS)].groupby(["lon", "lat", "month"]).mm.mean().rename("clim_mm")
    m = m.join(clim, on=["lon", "lat", "month"])
    m["anom_pct"] = np.where(m.clim_mm > 5, 100 * (m.mm - m.clim_mm) / m.clim_mm, np.nan)  # dry months: none
    return {"monthly": m, "taluk": taluk, "taluk_clim": clim_t, "res": RES_DEG}


def cell_polygons(cells: pd.DataFrame, res: float):
    import geopandas as gpd
    from shapely.geometry import box
    h = res / 2
    g = gpd.GeoDataFrame(cells.copy(), geometry=[box(x - h, y - h, x + h, y + h) for x, y in zip(cells.lon, cells.lat)],
                         crs=C.WGS84)
    return g.to_crs(C.UTM)


def pixel_cells(grid, mask: np.ndarray, cells: pd.DataFrame) -> np.ndarray:
    """Index into ``cells`` of the CHIRPS cell containing each ``mask`` pixel (nearest centre)."""
    from pyproj import Transformer

    from .chirps import nearest_cell
    rows, cols = np.nonzero(mask)
    t = grid.transform
    x, y = t.c + (cols + 0.5) * t.a, t.f + (rows + 0.5) * t.e
    lon, lat = Transformer.from_crs(grid.crs, C.WGS84, always_xy=True).transform(x, y)
    return nearest_cell(cells, lon, lat)


def cell_table(st: dict, rain: dict) -> pd.DataFrame:
    """Per CHIRPS cell: arecanut pixels, % persistent at the end, % ever persistent, monsoon anomalies."""
    m = rain["monthly"]
    cells = m[["lon", "lat"]].drop_duplicates().reset_index(drop=True)
    idx = pixel_cells(st["grid"], st["areca"], cells)
    last = st["frames"][-1][1][st["areca"]]
    ever = (st["onset"] >= 0)[st["areca"]]
    df = pd.DataFrame({"cell": idx, "persistent_end": last == 4, "ever": ever})
    g = df.groupby("cell").agg(arecanut_pixels=("ever", "size"), pct_persistent_end=("persistent_end", "mean"),
                               pct_ever_persistent=("ever", "mean"))
    g[["pct_persistent_end", "pct_ever_persistent"]] *= 100
    out = cells.join(g, how="inner")
    mon = m[m.month.isin(C.MONSOON_MONTHS)]
    tot = mon.groupby(["lon", "lat", mon.date.dt.year]).mm.sum(min_count=4).unstack()
    from .chirps import normal_years
    clim = tot[normal_years(tot.columns)].mean(axis=1)
    for y in C.YEARS:
        if y in tot.columns:
            out = out.join((100 * (tot[y] - clim) / clim).rename(f"monsoon_{y}_anom_pct"), on=["lon", "lat"])
    out = out.join(clim.rename("monsoon_clim_mm"), on=["lon", "lat"])
    return out.reset_index(drop=True)


# ============================================================================= drawing helpers
def _class_cmap():
    from matplotlib.colors import ListedColormap
    return ListedColormap(["#00000000"] + [CLASS_COLORS[k] for k in (1, 2, 3, 4)])


def draw_classes(ax, L, grid, show: np.ndarray):
    from . import animate as A
    A.base_map(ax, L, grid, no_data_fill=False)
    ax.imshow(np.ma.masked_equal(show, 0), extent=grid.extent, cmap=_class_cmap(), vmin=-0.5, vmax=4.5,
              interpolation="nearest", zorder=1)
    A.finish_map(ax, L, grid)


def class_handles(with_suspected: bool = True):
    from matplotlib.patches import Patch
    keys = (4, 3, 2, 1) if with_suspected else (4, 2, 1)
    return [Patch(facecolor=CLASS_COLORS[k], label=CLASS_NAMES[k]) for k in keys]


def _strip(ax, dates, values, cur, *, color, ylabel, fmt, colors=None, line=None, line_label=None):
    """Bars per month (current month solid), optional line in the same unit, monsoon months shaded."""
    from . import style as S
    x = np.arange(len(dates))
    v = np.asarray(values, float)
    cols = colors or [color] * len(x)
    for i in x:
        if np.isfinite(v[i]):
            ax.bar(i, v[i], color=cols[i], alpha=1.0 if i == cur else 0.4, width=0.8, edgecolor="none")
    if line is not None:
        ax.plot(x, line, color=S.INK, lw=1.2, label=line_label)
        ax.legend(loc="upper left", frameon=False, fontsize=7.5, borderaxespad=0.1)
    for i, d in enumerate(dates):
        if d.month in C.MONSOON_MONTHS:
            ax.axvspan(i - 0.5, i + 0.5, color="#efeeea", zorder=0, lw=0)
    if cur is not None:
        ax.axvline(cur, color=S.INK, lw=1, alpha=0.6)
        if np.isfinite(v[cur]):
            ax.annotate(fmt.format(v[cur]), (cur, v[cur]), xytext=(0, 4), textcoords="offset points", ha="center",
                        fontsize=8, weight="bold", color=S.INK)
    ax.set_xticks([i for i, d in enumerate(dates) if d.month == 1],
                  [str(d.year) for d in dates if d.month == 1])
    ax.set_xticks(x, minor=True)
    ax.set_xlim(-0.7, len(x) - 0.3)
    ax.set_ylabel(ylabel, fontsize=8)
    ax.tick_params(labelsize=7.5)
    ax.margins(y=0.25)


# ============================================================================= animations
def render_yld_only(st: dict, L) -> list:
    from . import animate as A
    from . import style as S
    t = st["table"]
    dates = st["decline_dates"]
    frames = []
    for i, (d, show, clear, _) in enumerate(st["frames"]):
        fig, ax, lax, tax = A.frame_figure(f"YLD-like decline spreading, {C.TALUK_NAME}: {A._month(d)}",
                                           "Arecanut only. Proxy from Sentinel-2 red-edge (NDRE) loss against the "
                                           f"same month of {A.BASELINE_YEAR}; not a field diagnosis")
        draw_classes(ax, L, st["grid"], show)
        if not clear:
            A.placeholder(ax, "Monsoon cloud: no new observation\n(persistent decline carried forward)")
        A._legend(lax, class_handles(), y=0.98, title="Arecanut pixels")
        lax.text(0, 0.55, f"Persistent: Suspected in >= half of the\nclear months of the last {A.PERSIST_WINDOW_MONTHS} (min. 3).\n"
                          "Recovered: was persistent earlier,\nno longer.", transform=lax.transAxes, fontsize=7.8,
                 color=S.INK_2, va="top")
        _strip(tax, dates, t.pct_persistent, i, color=CLASS_COLORS[4], ylabel="% of arecanut", fmt="{:.1f}%",
               line=t.pct_ever_persistent.to_numpy(), line_label="ever persistent (cumulative)")
        frames.append(A.to_image(fig))
    return frames


def render_yld_vs_rain(st: dict, L, rain: dict) -> list:
    import matplotlib as mpl
    import matplotlib.pyplot as plt

    from . import animate as A
    from . import style as S
    m, taluk, clim_t = rain["monthly"], rain["taluk"], rain["taluk_clim"]
    polys = cell_polygons(m[["lon", "lat"]].drop_duplicates().reset_index(drop=True), rain["res"])
    dates = st["decline_dates"]
    span = list(pd.date_range(f"{dates[0].year - 1}-01-01", dates[-1], freq="MS"))   # first year = reference year
    rain_v = taluk.reindex(span).to_numpy()
    clim_v = np.array([clim_t.get(d.month, np.nan) for d in span])
    t = st["table"].set_index("date").reindex(span)
    norm = mpl.colors.TwoSlopeNorm(vcenter=0, vmin=-RAIN_ANOM_LIM, vmax=RAIN_ANOM_LIM)
    cmap = mpl.colormaps["BrBG"]
    grid = st["grid"]
    frames = []
    for d, show, clear, _ in st["frames"]:
        S.apply()
        fig = plt.figure(figsize=(14, 8.2), dpi=90)
        fig.text(0.015, 0.975, f"YLD-like decline and rainfall, {C.TALUK_NAME}: {A._month(d)}", fontsize=15,
                 weight="bold", color=S.INK, va="top")
        fig.text(0.015, 0.935, "Left: decline proxy on arecanut. Right: CHIRPS rainfall this month against the "
                               f"{NORMAL_LABEL} mean for the same month (5 km cells). Associations, not causes.",
                 fontsize=9.5, color=S.INK_2, va="top")
        ax1 = fig.add_axes([0.005, 0.36, 0.36, 0.53])
        lax1 = fig.add_axes([0.355, 0.36, 0.14, 0.53])
        ax2 = fig.add_axes([0.50, 0.36, 0.36, 0.53])
        lax2 = fig.add_axes([0.855, 0.36, 0.14, 0.53])
        for a in (ax1, lax1, ax2, lax2):
            a.set_axis_off()
        draw_classes(ax1, L, grid, show)
        if not clear:
            A.placeholder(ax1, "Monsoon cloud:\npersistent decline\ncarried forward")
        A._legend(lax1, class_handles(), y=0.98, title="Arecanut pixels")
        A.base_map(ax2, L, grid, no_data_fill=False)
        cur = m[m.date.eq(d)][["lon", "lat", "anom_pct", "mm"]]
        pg = polys.merge(cur, on=["lon", "lat"], how="left")
        ok = pg.anom_pct.notna()
        if ok.any():
            pg[ok].plot(ax=ax2, color=cmap(norm(pg.anom_pct[ok].clip(-RAIN_ANOM_LIM, RAIN_ANOM_LIM))),
                        edgecolor="white", linewidth=0.4, zorder=1, alpha=0.95)
        else:
            A.placeholder(ax2, "Dry-season month:\nno meaningful anomaly")
        ax2.imshow(np.where(st["areca"], 1.0, np.nan), extent=grid.extent, cmap=mpl.colors.ListedColormap(["#3a3a3a"]),
                   alpha=0.25, interpolation="nearest", zorder=2)
        A.finish_map(ax2, L, grid)
        mm = taluk.get(d, np.nan)
        cl = clim_t.get(d.month, np.nan)
        ax2.text(0.03, 0.96, f"{mm:,.0f} mm" if np.isfinite(mm) else "no data", transform=ax2.transAxes,
                 fontsize=17, weight="bold", color=S.INK, va="top", zorder=12,
                 bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="none", alpha=0.9))
        if np.isfinite(cl):
            ax2.text(0.03, 0.85, f"taluk mean; normal {cl:,.0f} mm", transform=ax2.transAxes, fontsize=9,
                     color=S.INK_2, va="top", zorder=12,
                     bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.9))
        A._colorbar(fig, lax2, mpl.cm.ScalarMappable(norm=norm, cmap=cmap), "rain vs normal (%)", y=0.86)
        from matplotlib.patches import Patch
        lax2.legend(handles=[Patch(facecolor="#3a3a3a", alpha=0.25, label="arecanut")], loc="upper left",
                    bbox_to_anchor=(0, 0.72), frameon=False, fontsize=8.5)
        k = span.index(d)
        rax = fig.add_axes([0.07, 0.19, 0.9, 0.11])
        yax = fig.add_axes([0.07, 0.05, 0.9, 0.11], sharex=rax)
        _strip(rax, span, rain_v, k, color="#2f78c4", ylabel="rain\n(mm/month)", fmt="{:,.0f}",
               line=clim_v, line_label=f"{NORMAL_LABEL} normal")
        rax.tick_params(labelbottom=False)
        _strip(yax, span, t.pct_persistent.to_numpy(), k, color=CLASS_COLORS[4], ylabel="persistent\n(% arecanut)",
               fmt="{:.1f}%")
        yax.text(5.5, 0.5, f"{A.BASELINE_YEAR}: reference year\n(no decline map)", ha="center", va="center", fontsize=8,
                 color=S.MUTED, transform=yax.get_xaxis_transform())
        frames.append(A.to_image(fig))
    return frames


# ============================================================================= static figures
def _save(fig, name: str) -> Path:
    import matplotlib.pyplot as plt
    p = out_dir("figures") / f"{name}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=250, bbox_inches="tight")
    fig.savefig(p.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)
    return p


def onset_figure(st: dict, L) -> Path:
    import matplotlib as mpl
    import matplotlib.pyplot as plt

    from . import animate as A
    from . import style as S
    S.apply()
    dates = st["decline_dates"]
    n = len(dates)
    on = np.where(st["onset"] >= 0, st["onset"], np.nan).astype("float32")
    fig, ax = plt.subplots(figsize=(9.5, 8.2))
    A.base_map(ax, L, st["grid"], no_data_fill=False)
    ax.imshow(np.where(st["areca"], 1.0, np.nan), extent=st["grid"].extent,
              cmap=mpl.colors.ListedColormap([CLASS_COLORS[1]]), interpolation="nearest", zorder=0.8)
    cmap = mpl.colormaps["plasma_r"].resampled(n)
    im = ax.imshow(np.ma.masked_invalid(on), extent=st["grid"].extent, cmap=cmap, vmin=-0.5, vmax=n - 0.5,
                   interpolation="nearest", zorder=1)
    A.finish_map(ax, L, st["grid"])
    cb = fig.colorbar(im, ax=ax, shrink=0.7, pad=0.02)
    ticks = [i for i, d in enumerate(dates) if d.month in (1, 4, 7, 10)]
    cb.set_ticks(ticks, labels=[f"{dates[i]:%b %Y}" for i in ticks])
    cb.set_label("first month persistent")
    share = 100 * np.isfinite(on).sum() / max(1, st["areca"].sum())
    ax.set_title(f"When decline first became persistent, {C.TALUK_NAME} arecanut ({share:.1f}% ever persistent)",
                 loc="left", fontsize=12, weight="bold")
    fig.text(0.01, 0.01, "Grey-green: arecanut never persistent. Persistence needs three Suspected months, so the "
                         f"earliest possible onset is March {A.BASELINE_YEAR + 1}; monsoon months add no observations.",
             fontsize=8, color=S.MUTED)
    return _save(fig, "yld_onset_map")


def quarterly_figure(st: dict, L) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    S.apply()
    pick = [(i, f) for i, f in enumerate(st["frames"]) if f[0].month in (1, 4, 7, 10)]
    cols = 4
    rows = -(-len(pick) // cols)
    fig, axes = plt.subplots(rows, cols, figsize=(4.2 * cols, 4.9 * rows + 0.8), gridspec_kw={"hspace": 0.18})
    axes = np.atleast_1d(axes).ravel()
    t = st["table"]
    for ax, (i, (d, show, clear, _)) in zip(axes, pick):
        draw_classes(ax, L, st["grid"], show)
        note = "" if clear else " (cloud: carried forward)"
        ax.set_title(f"{d:%b %Y}: {t.pct_persistent.iloc[i]:.1f}% persistent{note}", loc="left", fontsize=9.5)
    for ax in axes[len(pick):]:
        ax.set_axis_off()
    fig.legend(handles=class_handles(), loc="lower center", ncol=4, frameon=False, fontsize=9)
    fig.suptitle(f"YLD-like decline on arecanut, quarter by quarter, {C.TALUK_NAME}", x=0.01, ha="left",
                 fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.05, 1, 0.97), h_pad=2.2)
    return _save(fig, "yld_spread_quarterly")


def spread_timeseries_figure(st: dict) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    S.apply()
    t = st["table"]
    x = t.date
    fig, axes = plt.subplots(3, 1, figsize=(10, 6.6), sharex=True)
    panels = (("pct_suspected_clear", "Suspected this month\n(% of clear arecanut)", CLASS_COLORS[3]),
              ("pct_persistent", "Persistent\n(% of arecanut)", CLASS_COLORS[4]),
              ("pct_ever_persistent", "Ever persistent\n(% of arecanut)", "#8a3b8f"))
    for ax, (col, lab, colr) in zip(axes, panels):
        ax.plot(x, t[col], marker="o", ms=3.5, color=colr, lw=1.6)
        for d in x[x.dt.month.isin(C.MONSOON_MONTHS)]:
            ax.axvspan(d - pd.Timedelta(days=15), d + pd.Timedelta(days=15), color="#efeeea", zorder=0, lw=0)
        ax.set_ylabel(lab, fontsize=9)
        ax.set_ylim(bottom=0)
    axes[0].set_title(f"YLD-like decline over time, {C.TALUK_NAME} arecanut", loc="left", fontsize=12,
                      weight="bold")
    fig.text(0.01, -0.01, "Shaded: June-September. Gaps in the top panel are monsoon months without clear "
                          "observations; persistence is carried through them.", fontsize=8, color=S.MUTED)
    fig.tight_layout()
    return _save(fig, "yld_spread_timeseries")


def rain_timeseries_figure(st: dict, rain: dict) -> Path:
    import matplotlib.pyplot as plt

    from . import animate as A
    from . import style as S
    S.apply()
    t = st["table"].set_index("date")
    span = pd.date_range(f"{t.index[0].year - 1}-01-01", t.index[-1], freq="MS")
    r = rain["taluk"].reindex(span)
    cl = pd.Series([rain["taluk_clim"].get(d.month, np.nan) for d in span], index=span)
    anom = 100 * (r - cl) / cl.where(cl > 5)
    fig, axes = plt.subplots(4, 1, figsize=(10.5, 8.4), sharex=True,
                             gridspec_kw={"height_ratios": [1.3, 1, 1, 1]})
    axes[0].bar(span, r, width=25, color="#2f78c4", label="this month")
    axes[0].plot(span, cl, color=S.INK, lw=1.2, label=f"{NORMAL_LABEL} normal")
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")
    axes[0].set_ylabel("rain (mm)", fontsize=9)
    axes[1].bar(span, anom, width=25, color=np.where(anom >= 0, "#2a8a7e", "#a8672b"))
    axes[1].axhline(0, color=S.AXIS, lw=0.8)
    axes[1].set_ylabel("vs normal (%)\n(wet months)", fontsize=9)
    s = t.reindex(span)
    axes[2].plot(span, s.pct_suspected_clear, marker="o", ms=3.5, color=CLASS_COLORS[3])
    axes[2].set_ylabel("Suspected\n(% clear arecanut)", fontsize=9)
    axes[3].plot(span, s.pct_persistent, marker="o", ms=3.5, color=CLASS_COLORS[4], label="persistent")
    axes[3].plot(span, s.pct_ever_persistent, ls="--", color="#8a3b8f", label="ever persistent")
    axes[3].legend(frameon=False, fontsize=8, loc="upper left")
    axes[3].set_ylabel("% of arecanut", fontsize=9)
    for ax in axes:
        for d in span[span.month.isin(C.MONSOON_MONTHS)]:
            ax.axvspan(d - pd.Timedelta(days=15), d + pd.Timedelta(days=15), color="#efeeea", zorder=0, lw=0)
    axes[0].set_title(f"Rainfall and YLD-like decline, {C.TALUK_NAME} (aligned panels, monthly)", loc="left",
                      fontsize=12, weight="bold")
    fig.text(0.01, -0.01, f"Rain: CHIRPS v3.0 taluk mean. {A.BASELINE_YEAR} is the decline reference year (no decline values). "
                          "Read rain first, decline after: the stage's tests use the previous monsoon only.",
             fontsize=8, color=S.MUTED)
    fig.tight_layout()
    return _save(fig, "yld_vs_rain_timeseries")


def _p(p: float) -> str:
    return "p < 0.01" if p < 0.01 else f"p = {p:.2f}"


def rain_cells_figure(cells: pd.DataFrame, L, rain: dict) -> Path | None:
    import matplotlib as mpl
    import matplotlib.pyplot as plt
    from scipy import stats

    from . import maps as M
    from . import style as S
    use = cells[cells.arecanut_pixels >= MIN_CELL_PIXELS]
    years = [y for y in (2023, 2024) if f"monsoon_{y}_anom_pct" in use]
    if len(use) < 4 or not years:
        return None
    S.apply()
    polys = cell_polygons(use, rain["res"])
    fig = plt.figure(figsize=(14, 9.4))
    gs = fig.add_gridspec(2, 3, height_ratios=[1.15, 1])
    norm = mpl.colors.TwoSlopeNorm(vcenter=0, vmin=-40, vmax=40)
    bounds = L["taluk"].total_bounds
    pad = 1500
    for j, y in enumerate(years):
        ax = fig.add_subplot(gs[0, j])
        polys.plot(ax=ax, column=f"monsoon_{y}_anom_pct", cmap="BrBG", norm=norm, edgecolor="white", lw=0.5)
        L["taluk"].boundary.plot(ax=ax, color=S.INK, lw=1.4)
        ax.set_xlim(bounds[0] - pad, bounds[2] + pad)
        ax.set_ylim(bounds[1] - pad, bounds[3] + pad)
        ax.set_axis_off()
        ax.set_title(f"Jun-Sep {y} rain vs {NORMAL_LABEL} (%)", loc="left", fontsize=10)
        fig.colorbar(mpl.cm.ScalarMappable(norm=norm, cmap="BrBG"), ax=ax, shrink=0.7, orientation="horizontal",
                     pad=0.02)
    ax = fig.add_subplot(gs[0, 2])
    vmax = max(5.0, float(use.pct_ever_persistent.max()))
    polys.plot(ax=ax, column="pct_ever_persistent", cmap="Reds", vmin=0, vmax=vmax, edgecolor="white", lw=0.5)
    L["taluk"].boundary.plot(ax=ax, color=S.INK, lw=1.4)
    ax.set_xlim(bounds[0] - pad, bounds[2] + pad)
    ax.set_ylim(bounds[1] - pad, bounds[3] + pad)
    ax.set_axis_off()
    ax.set_title("Arecanut ever persistent (%)", loc="left", fontsize=10)
    fig.colorbar(mpl.cm.ScalarMappable(norm=mpl.colors.Normalize(0, vmax), cmap="Reds"), ax=ax, shrink=0.7,
                 orientation="horizontal", pad=0.02)
    for j, y in enumerate(years):
        ax = fig.add_subplot(gs[1, j])
        xcol = f"monsoon_{y}_anom_pct"
        ax.scatter(use[xcol], use.pct_ever_persistent, s=12 + use.arecanut_pixels / use.arecanut_pixels.max() * 220,
                   color=CLASS_COLORS[4], alpha=0.6, edgecolor="white")
        rho, p = stats.spearmanr(use[xcol], use.pct_ever_persistent, nan_policy="omit")
        ax.set_xlabel(f"Jun-Sep {y} rain vs normal (%)")
        ax.set_ylabel("arecanut ever persistent (%)")
        ax.set_title(f"Spearman rho = {rho:.2f} ({_p(p)}, {use[xcol].notna().sum()} cells)", loc="left",
                     fontsize=10)
    ax = fig.add_subplot(gs[1, 2])
    ax.scatter(use.monsoon_clim_mm, use.pct_ever_persistent,
               s=12 + use.arecanut_pixels / use.arecanut_pixels.max() * 220, color="#2f78c4", alpha=0.6,
               edgecolor="white")
    rho, p = stats.spearmanr(use.monsoon_clim_mm, use.pct_ever_persistent, nan_policy="omit")
    ax.set_xlabel(f"normal Jun-Sep rain, {NORMAL_LABEL} (mm)")
    ax.set_ylabel("arecanut ever persistent (%)")
    ax.set_title(f"Spearman rho = {rho:.2f} ({_p(p)})", loc="left", fontsize=10)
    fig.suptitle(f"Decline by rainfall cell, {C.TALUK_NAME} (CHIRPS 5 km cells with >= {MIN_CELL_PIXELS} "
                 f"arecanut pixels)", x=0.01, ha="left", fontsize=13, weight="bold")
    fig.text(0.01, 0.0, "Dot size = arecanut area in the cell. Neighbouring cells share weather, so the cells are "
                        "not independent; descriptive only.", fontsize=8, color=S.MUTED)
    fig.tight_layout(rect=(0, 0.02, 1, 0.96))
    return _save(fig, "yld_vs_rain_cells")


# ============================================================================= entry point
def write_report(st: dict, cells: pd.DataFrame | None, paths: dict) -> Path:
    from . import animate as A
    t = st["table"]
    last = t.iloc[-1]
    peak = t.loc[t.pct_persistent.idxmax()]
    lines = [f"# YLD-like decline: spread and rainfall, {C.TALUK_NAME}", "",
             "Proxy, not a field diagnosis: monthly Sentinel-2 red-edge (NDRE) loss against the same month of "
             f"{A.BASELINE_YEAR} "
             "on arecanut, relative to the taluk (see `s2yld/animate.py`).", "",
             f"- Arecanut pixels (40 m): {int(last.arecanut_pixels):,}.",
             f"- Persistence is reported from {A.persist_full_from():%B %Y}, the first month with a full "
             f"{A.PERSIST_WINDOW_MONTHS}-month window.",
             f"- Persistent decline peaked at {peak.pct_persistent:.1f}% of arecanut in {peak.date:%B %Y}; "
             f"{last.pct_persistent:.1f}% in {last.date:%B %Y}.",
             f"- Ever persistent by {last.date:%B %Y}: {last.pct_ever_persistent:.1f}% of arecanut "
             f"({last.pct_recovered:.1f}% have since recovered).", ""]
    if cells is not None and len(cells):
        use = cells[cells.arecanut_pixels >= MIN_CELL_PIXELS]
        lines += [f"Rainfall cells (CHIRPS 5 km) with at least {MIN_CELL_PIXELS} arecanut pixels: {len(use)}. "
                  "The cell comparison is descriptive (cells share weather; few cells). The tests with "
                  "confidence intervals are in `outputs/rain_yld/`.", ""]
    lines += ["## Files", ""] + [f"- `{p.relative_to(C.OUTPUTS)}`" for p in paths.values() if p is not None]
    p = out_dir() / "report.md"
    p.write_text("\n".join(lines) + "\n")
    return p


def run(L_utm: dict, log=print, dates=None) -> dict:
    from . import animate as A
    dates = dates or A.months()
    st = spread_states(dates, L_utm)
    for k in ("animation", "figures", "tables"):
        out_dir(k).mkdir(parents=True, exist_ok=True)
    st["table"].assign(date=st["table"].date.dt.strftime("%Y-%m")).to_csv(
        out_dir("tables") / "yld_spread_monthly.csv", index=False, float_format="%.3f")
    paths = {}
    frames = render_yld_only(st, L_utm)
    paths["yld_only_gif"] = A.write_gif(frames, out_dir("animation") / "yld_only.gif", colors=255)
    A.write_mp4(paths["yld_only_gif"])
    paths["yld_only_sheet"] = A.contact_sheet(frames, st["decline_dates"], out_dir("animation") / "yld_only_sheet.png")
    log(f"  yld_only: {len(frames)} frames")
    paths["onset"] = onset_figure(st, L_utm)
    paths["quarterly"] = quarterly_figure(st, L_utm)
    paths["timeseries"] = spread_timeseries_figure(st)
    rain = rain_inputs(L_utm)
    cells = None
    if rain is None:
        log("  yld_vs_rain skipped: CHIRPS monthly cache missing (run chirps.fetch_monthly)")
    else:
        frames = render_yld_vs_rain(st, L_utm, rain)
        paths["yld_vs_rain_gif"] = A.write_gif(frames, out_dir("animation") / "yld_vs_rain.gif", colors=255)
        A.write_mp4(paths["yld_vs_rain_gif"])
        paths["yld_vs_rain_sheet"] = A.contact_sheet(frames, st["decline_dates"],
                                                     out_dir("animation") / "yld_vs_rain_sheet.png", width=600)
        log(f"  yld_vs_rain: {len(frames)} frames")
        paths["rain_timeseries"] = rain_timeseries_figure(st, rain)
        cells = cell_table(st, rain)
        cells.to_csv(out_dir("tables") / "yld_by_rain_cell.csv", index=False, float_format="%.3f")
        paths["rain_cells"] = rain_cells_figure(cells, L_utm, rain)
    paths["report"] = write_report(st, cells, paths)
    return {"state": st, "cells": cells, "paths": paths}
