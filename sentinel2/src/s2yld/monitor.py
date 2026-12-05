"""Monthly monitoring (Improvements J): one month's YLD status per garden, change since the previous month, the
gardens to visit first and the data coverage -> outputs/monitoring/<taluk>/<YYYY-MM>/.

What is scored
- The decline proxy of the animations, per 40 m arecanut pixel: robust z of NDRE(month) - NDRE(same month 2018);
  Stressed z <= -0.5, Suspected z <= -1.5; Persistent = Suspected in >= half of the clear months of the last 24
  (at least 3). This needs only the month's Sentinel-2 composite, so it works for any month with clear data.
- The saved classifier bundle is checked before anything is scored with it: its features must be computable for
  the month and its as-of date must match the month's window. The published bundles describe the Jan-Apr 2024 dry
  season (as of 2024-04-30), so for any other window the monitor refuses to score them and says that a model
  retrained on monthly features is needed. The refusal is in the report; the proxy is reported regardless.

Units: the gardens of the ``gardens`` step (outputs/gardens/<taluk>/gardens.gpkg, rasterised on the 40 m grid);
without them, 200 m grid cells of arecanut.

Idempotent and cached: monthly composites are built once (data/imagery/<taluk>/monthly/); a month whose inputs are
unchanged (inputs.json) is not recomputed unless ``force``.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

WINDOW = 24   # months; = animate.PERSIST_WINDOW_MONTHS
TOP_N = 20
MIN_UNIT_PIXELS = 4          # 40 m arecanut pixels (0.64 ha) a unit needs to be ranked
CELL_M = 200.0
CHANGE = {1: ("New persistent decline", "#6b1414"), 2: ("Still persistent", "#c98b8b"),
          3: ("Recovered (was persistent)", "#2a78d6"), 4: ("Newly suspected this month", "#e0533d"),
          5: ("No change flagged", "#e7e6e1")}


def out_dir(month: pd.Timestamp, kind: str | None = None) -> Path:
    base = C.OUTPUTS / "monitoring" / C.AOI / f"{month:%Y-%m}"
    return base / kind if kind else base


# ============================================================================= bundle check
def bundle_as_of(bundle: dict) -> pd.Timestamp | None:
    """The bundle's predictor as-of date: recorded ('feature_as_of'), else the end of the dry season of the last
    year in its feature names (the published seasonal classifiers)."""
    if bundle.get("feature_as_of"):
        return pd.Timestamp(bundle["feature_as_of"])
    import re
    years = [int(y) for f in bundle.get("features", []) for y in re.findall(r"_(20\d\d)\b", f)]
    if not years:
        return None
    return pd.Timestamp(max(years), max(C.DRY_MONTHS), 1) + pd.offsets.MonthEnd(0)


def check_bundle(bundle: dict, month: pd.Timestamp, monthly_features: list[str]) -> tuple[bool, str]:
    """(usable, reason). Usable only if every bundle feature can be computed from the month and the as-of matches."""
    as_of = bundle_as_of(bundle)
    want = month + pd.offsets.MonthEnd(0)
    missing = [f for f in bundle.get("features", []) if f not in monthly_features]
    if missing:
        return False, (f"feature schema mismatch: the bundle needs {len(missing)} features the monthly composites do "
                       f"not provide (e.g. {missing[0]}); "
                       + (f"it was trained on predictors as of {as_of:%Y-%m-%d}. " if as_of is not None else "")
                       + f"Scoring {month:%Y-%m} needs a model retrained on monthly features.")
    if as_of is None or as_of != want:
        return False, (f"as-of mismatch: bundle {as_of:%Y-%m-%d} vs month {want:%Y-%m-%d}; retraining needed"
                       if as_of is not None else "the bundle records no as-of date; retraining needed")
    return True, f"bundle as of {as_of:%Y-%m-%d} matches"


MONTHLY_FEATURES = ["NDVI", "NDRE"]       # what one monthly composite provides per pixel


# ============================================================================= units
def units(grid, areca: np.ndarray, log=print) -> tuple[np.ndarray, pd.DataFrame, str]:
    """Unit id per 40 m pixel (0 = none), a table (unit_id, lon, lat, area_ha) and what the units are."""
    import geopandas as gpd
    from rasterio.features import rasterize
    gp = C.OUTPUTS / "gardens" / C.AOI / "gardens.gpkg"
    t = grid.transform
    if gp.exists():
        g = gpd.read_file(gp).to_crs(grid.crs)
        uid = rasterize(((geom, int(i)) for geom, i in zip(g.geometry, g.garden_id) if geom is not None),
                        out_shape=grid.shape, transform=t, fill=0, dtype="int32")
        uid[~areca] = 0
        c = g.geometry.representative_point().to_crs(C.WGS84)
        tab = pd.DataFrame({"unit_id": g.garden_id.astype(int), "lon": c.x.round(6), "lat": c.y.round(6),
                            "area_ha": g.geometry.area / 1e4})
        return uid, tab, "gardens (segmented arecanut patches of the gardens step)"
    log("  monitor: no gardens.gpkg (run --step gardens); using 200 m cells")
    f = max(1, int(round(CELL_M / abs(t.a))))
    H, W = grid.shape
    rr, cc = np.mgrid[0:H, 0:W]
    uid = ((rr // f) * ((W + f - 1) // f) + cc // f + 1).astype("int32")
    uid[~areca] = 0
    ids = np.unique(uid[uid > 0])
    r0, c0 = ((ids - 1) // ((W + f - 1) // f)) * f + f / 2, ((ids - 1) % ((W + f - 1) // f)) * f + f / 2
    x, y = t.c + c0 * t.a, t.f + r0 * t.e
    ll = gpd.GeoSeries(gpd.points_from_xy(x, y), crs=grid.crs).to_crs(C.WGS84)
    tab = pd.DataFrame({"unit_id": ids, "lon": ll.x.round(6), "lat": ll.y.round(6),
                        "area_ha": (f * abs(t.a)) ** 2 / 1e4})
    return uid, tab, f"{CELL_M:.0f} m grid cells of arecanut (no garden objects yet)"


def unit_status(uid: np.ndarray, cls: np.ndarray | None, pers: np.ndarray, pers_prev: np.ndarray | None,
                areca: np.ndarray) -> pd.DataFrame:
    n = int(uid.max()) + 1

    def count(mask):
        return np.bincount(uid[mask & (uid > 0)], minlength=n)
    n_areca = count(areca)
    clear = (cls > 0) if cls is not None else np.zeros_like(areca)
    n_clear = count(clear)
    flagged = count(clear & np.isin(cls, (3, 4))) if cls is not None else np.zeros(n)
    n_pers = count(pers)
    df = pd.DataFrame({"unit_id": np.arange(n), "arecanut_pixels": n_areca, "clear_pixels": n_clear,
                       "pct_flagged_clear": 100 * flagged / np.maximum(n_clear, 1),
                       "pct_persistent": 100 * n_pers / np.maximum(n_areca, 1)})
    df.loc[df.clear_pixels == 0, "pct_flagged_clear"] = np.nan
    if pers_prev is not None:
        df["pct_persistent_prev"] = 100 * count(pers_prev) / np.maximum(n_areca, 1)
        df["change_pct_persistent"] = df.pct_persistent - df.pct_persistent_prev
    return df[df.unit_id > 0].reset_index(drop=True)


def rank(status: pd.DataFrame, top_n: int = TOP_N) -> pd.DataFrame:
    """Gardens to visit first: highest persistent share, then this month's flagged share, then the rise since the
    previous month; units with fewer than MIN_UNIT_PIXELS arecanut pixels are not ranked."""
    s = status[status.arecanut_pixels >= MIN_UNIT_PIXELS].copy()
    keys = ["pct_persistent", "pct_flagged_clear"] + (["change_pct_persistent"] if "change_pct_persistent" in s
                                                       else [])
    s = s.sort_values(keys + ["unit_id"], ascending=[False] * len(keys) + [True], na_position="last",
                      kind="mergesort")                                   # unit id breaks exact ties
    s = s[(s.pct_persistent > 0) | (s.pct_flagged_clear.fillna(0) > 0)]
    return s.head(top_n).reset_index(drop=True).rename_axis("rank").reset_index().assign(rank=lambda d: d["rank"] + 1)


def change_map(pers: np.ndarray, pers_prev: np.ndarray | None, cls: np.ndarray | None, cls_prev,
               areca: np.ndarray) -> np.ndarray:
    ch = np.zeros(pers.shape, "uint8")
    ch[areca] = 5
    if cls is not None:
        prev_flag = np.isin(cls_prev, (3, 4)) if cls_prev is not None else np.zeros_like(areca)
        ch[areca & (cls == 3) & ~prev_flag] = 4
    if pers_prev is not None:
        ch[pers_prev & ~pers & areca] = 3
        ch[pers_prev & pers & areca] = 2
        ch[pers & ~pers_prev & areca] = 1
    else:
        ch[pers & areca] = 2
    return ch


# ============================================================================= maps, report
def _maps(month, L, extent, grid, cls, ch, top, units_tab) -> list[Path]:
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from . import animate as A
    from . import maps as M
    from .msmaps import frame, masked, save, set_note
    meta = {"transform": grid.transform, "crs": grid.crs, "shape": grid.shape}
    ext = M._raster_extent(meta)
    out = []
    pos = units_tab.set_index("unit_id").loc[top.unit_id] if len(top) else units_tab.iloc[:0]
    xy = None
    if len(pos):
        import geopandas as gpd
        g = gpd.GeoSeries(gpd.points_from_xy(pos.lon, pos.lat), crs=C.WGS84).to_crs(grid.crs)
        xy = np.c_[g.x, g.y]

    def mark(ax):
        if xy is None:
            return
        ax.scatter(xy[:, 0], xy[:, 1], s=60, facecolor="none", edgecolor="black", linewidth=1.1, zorder=7)
        for k, (x, y) in enumerate(xy[:10], start=1):
            ax.annotate(str(k), (x, y), xytext=(4, 4), textcoords="offset points", fontsize=7, weight="bold",
                        zorder=8)

    areca = ch > 0
    status = masked(np.where(areca, cls if cls is not None else 0, np.nan).astype(float), meta, L)
    fig, axes, inset, lax = M.map_figure(1, f"YLD monitoring, {month:%B %Y}, {C.TALUK_NAME} taluk",
                                         f"Decline proxy on arecanut (40 m); circles: the {len(top)} gardens to visit "
                                         "first (top 10 numbered)")
    cols = [A.CLOUD] + [A.DECLINE_COLORS[k] for k in (1, 2, 3, 4)]
    axes[0].imshow(status, extent=ext, cmap=ListedColormap(cols), vmin=-0.5, vmax=4.5, interpolation="nearest",
                   zorder=1)
    mark(axes[0])
    handles = [Patch(facecolor=c, label=A.DECLINE[k] if k else "No clear data (cloud) / not assessed")
               for k, c in enumerate(cols)]
    frame(fig, axes, inset, lax, L, extent, [""], handles=handles)
    set_note(fig, f"Robust z of NDRE(month) - NDRE(same month {A.BASELINE_YEAR}) on arecanut pixels; persistent = "
                  "Suspected in >= "
                  f"half of the clear months in the last {WINDOW} months. Proxy, not field-verified. Sentinel-2 L2A. UTM 43N.")
    out.append(save(fig, out_dir(month, "maps"), "map_25_monitor_status"))

    fig, axes, inset, lax = M.map_figure(1, f"Change since {(month - pd.DateOffset(months=1)):%B %Y}, "
                                            f"{C.TALUK_NAME} taluk", "Persistent-decline status, month on month")
    chm = masked(np.where(ch > 0, ch, np.nan).astype(float), meta, L)
    axes[0].imshow(chm, extent=ext, cmap=ListedColormap([CHANGE[k][1] for k in sorted(CHANGE)]), vmin=0.5,
                   vmax=len(CHANGE) + 0.5, interpolation="nearest", zorder=1)
    mark(axes[0])
    pix = abs(grid.transform.a) ** 2 / 1e4
    handles = [Patch(facecolor=c, label=f"{n}: {(ch == k).sum() * pix:,.0f} ha") for k, (n, c) in CHANGE.items()]
    frame(fig, axes, inset, lax, L, extent, [""], handles=handles)
    set_note(fig, "Same proxy as the status map, compared with the previous month. UTM 43N.")
    out.append(save(fig, out_dir(month, "maps"), "map_26_monitor_change"))
    return out


def write_report(month, info: dict) -> Path:
    cov, top = info["coverage"], info["top"]
    s2_text = (f"{cov['s2_pct_clear_arecanut']:.0f}% of arecanut pixels clear" if cov["s2_clear"]
               else "no clear data this month")
    L = [f"# YLD monitoring: {C.TALUK_NAME}, {month:%B %Y}", "",
         "Decline proxy from Sentinel-2 NDRE, not field-verified. Use it to choose gardens to visit.", "",
         "## Data coverage", "",
         f"- Sentinel-2: {s2_text} (composite: {cov['s2_note']}).",
         f"- Sentinel-1: {cov['s1_note']}.",
         f"- Units: {info['units_desc']}; {info['n_units']:,} units with arecanut.", "",
         "## Model scoring", "", f"- {info['bundle_reason']}", ""]
    s = info["summary"]
    L += ["## Status", "",
          f"- Arecanut flagged this month (Suspected or persistent, of clear pixels): {s['pct_flagged']:.1f}%.",
          f"- Persistent decline: {s['pct_persistent']:.1f}% of arecanut"
          + (f" (previous month {s['pct_persistent_prev']:.1f}%)." if s.get('pct_persistent_prev') is not None
             else "."), ""]
    if len(top):
        L += [f"## Gardens to visit first (top {len(top)})", "",
              "| Rank | Unit | Lon | Lat | Area (ha) | Persistent % | Flagged this month % | Change (pp) |",
              "|---:|---:|---:|---:|---:|---:|---:|---:|"]
        for _, r in top.iterrows():
            chg = r.get("change_pct_persistent", np.nan)
            L.append(f"| {int(r['rank'])} | {int(r.unit_id)} | {r.lon:.5f} | {r.lat:.5f} | {r.area_ha:.2f} | "
                     f"{r.pct_persistent:.0f} | {r.pct_flagged_clear:.0f} | {chg:+.0f} |")
        L.append("")
    else:
        L += ["No unit is flagged this month.", ""]
    L += ["## Files", "", "- `tables/unit_status.csv`, `tables/top_gardens.csv`, `tables/coverage.csv`",
          "- `maps/map_25_monitor_status.png`, `maps/map_26_monitor_change.png`", "- `inputs.json` (what was used)"]
    p = out_dir(month) / "report.md"
    p.write_text("\n".join(L) + "\n")
    return p


# ============================================================================= run
def _signature(paths: list[Path]) -> dict:
    return {str(p.relative_to(C.ROOT.parent)) if p.is_relative_to(C.ROOT.parent) else str(p):
            ([p.stat().st_size, int(p.stat().st_mtime)] if p.exists() else None) for p in paths}


def run(month: str, L_utm: dict, extent, top_n: int = TOP_N, download: bool = True, force: bool = False,
        log=print) -> dict:
    import joblib

    from . import animate as A
    m = pd.Timestamp(f"{month}-01")
    # the 24-month window of this month and of the previous one (for the change map)
    dates = list(pd.date_range(m - pd.DateOffset(months=WINDOW), m, freq="MS"))
    needed = sorted(set(dates) | {pd.Timestamp(A.BASELINE_YEAR, d.month, 1) for d in dates})
    from .imagery import monthly_paths
    missing = [d for d in needed if not (monthly_paths(d.year, d.month)["NDRE"].exists()
                                         or monthly_paths(d.year, d.month)["empty"].exists())]
    if missing and download:
        log(f"  monitor: building {len(missing)} monthly composites ({missing[0]:%Y-%m} .. {missing[-1]:%Y-%m})")
        A.ensure_monthly(L_utm, log, dates=missing)
    elif missing:
        log(f"  monitor: {len(missing)} monthly composites missing and download off")
    used = [monthly_paths(d.year, d.month)[k] for d in needed for k in ("NDRE", "empty")]
    bundle_p = C.MODELS / "clf_RandomForest.joblib"
    gardens_p = C.OUTPUTS / "gardens" / C.AOI / "gardens.gpkg"
    sig = {"month": f"{m:%Y-%m}", "top_n": top_n, "reference_year": A.BASELINE_YEAR,
           "inputs": _signature(used + [bundle_p, gardens_p])}
    sig_p = out_dir(m) / "inputs.json"
    if not force and sig_p.exists() and json.loads(sig_p.read_text()) == sig:
        log(f"  monitor {m:%Y-%m}: up to date")
        return {"report": out_dir(m) / "report.md", "skipped": True}

    first = next((r for d in dates if (r := A.read_month(d, "NDRE")) is not None), None)
    if first is None:
        raise FileNotFoundError(f"no monthly composites between {dates[0]:%Y-%m} and {m:%Y-%m}")
    grid = first[1]
    areca = A.arecanut_mask(grid) & A._inside_fn(L_utm["taluk"])({"shape": grid.shape, "transform": grid.transform})
    frames = list(A.decline_frames(dates, areca))
    d_m, cls, pers, st = frames[-1]
    prev = frames[-2] if len(frames) > 1 else None
    cls_prev, pers_prev = (prev[1], prev[2]) if prev else (None, None)

    if bundle_p.exists():
        ok, reason = check_bundle(joblib.load(bundle_p), m, MONTHLY_FEATURES)
        reason = ("Model scored: " if ok else "Model scoring refused (") + reason + ("" if ok else ").")
    else:
        reason = f"No saved classifier bundle for {C.TALUK_NAME} (no labelled points): proxy only."
    log(f"  monitor: {reason}")

    uid, utab, udesc = units(grid, areca, log)
    status = unit_status(uid, cls, pers, pers_prev, areca).merge(utab, on="unit_id", how="left")
    top = rank(status, top_n)
    ch = change_map(pers, pers_prev, cls, cls_prev, areca)
    s1p = C.IMAGERY / "monthly_s1" / f"s1_{m.year}_{m.month:02d}.tif"
    empty_p = monthly_paths(m.year, m.month)["empty"]
    n_clear = int(((cls > 0) & areca).sum()) if cls is not None else 0
    cov = {"month": f"{m:%Y-%m}", "s2_clear": cls is not None,
           "s2_pct_clear_arecanut": 100 * n_clear / max(int(areca.sum()), 1),
           "s2_note": "missing" if not monthly_paths(m.year, m.month)["NDRE"].exists() and not empty_p.exists()
           else ("no clear-sky dates" if empty_p.exists() else st.get("decline_note") or "clear data"),
           "s1_available": s1p.exists(),
           "s1_note": f"monthly composite {s1p.name}" if s1p.exists() else "no monthly composite (sensors_monthly "
                                                                            "step) for this month"}
    n_a = max(int(areca.sum()), 1)
    summary = {"pct_flagged": float(st.get("pct_suspected", np.nan)) if cls is not None else float("nan"),
               "pct_persistent": 100 * float(pers.sum()) / n_a,
               "pct_persistent_prev": (100 * float(pers_prev.sum()) / n_a) if pers_prev is not None else None}
    if cls is not None:
        summary["pct_flagged"] = 100 * float((np.isin(cls, (3, 4)) & areca).sum()) / max(n_clear, 1)
    for k in ("tables", "maps"):
        out_dir(m, k).mkdir(parents=True, exist_ok=True)
    status.to_csv(out_dir(m, "tables") / "unit_status.csv", index=False, float_format="%.2f")
    top.to_csv(out_dir(m, "tables") / "top_gardens.csv", index=False, float_format="%.5f")
    pd.DataFrame([{**cov, **{k: v for k, v in summary.items() if v is not None}}]).to_csv(
        out_dir(m, "tables") / "coverage.csv", index=False, float_format="%.2f")
    info = {"coverage": cov, "top": top, "summary": summary, "bundle_reason": reason, "units_desc": udesc,
            "n_units": int((status.arecanut_pixels > 0).sum())}
    info["maps"] = _maps(m, L_utm, extent, grid, cls, ch, top, utab)
    info["report"] = write_report(m, info)
    sig_p.write_text(json.dumps(sig, indent=1))
    return info
