"""Sentinel-1 (C-band SAR, IW, VV+VH) for the multi-sensor extension.

Planetary Computer ``sentinel-1-rtc`` over both taluks holds only Sentinel-1A, descending, relative orbit 63
for 2023-2025 (Sentinel-1B ended in 2021; 1C/1D are not listed here). Radar backscatter is averaged in
linear power and only then converted to dB; the radar vegetation index RVI = 4 VH / (VV + VH) is formed in
linear power.

Products (all cached, so reruns are offline):

* seasonal composites ``anc_s1_{year}_{dry|monsoon|post}.tif`` (20 m, bands s1_vv_db, s1_vh_db, s1_vh_vv_db,
  s1_rvi) built with :func:`s2yld.ancillary.build_s1`. The 10 m ``anc_s1_2025_dry.tif`` used by the
  plantation map is left exactly as it is;
* a point-month table ``s1_points_monthly.csv`` (GEE points only): for every scene, the mean linear power in a
  3 x 3 window of 10 m pixels around each point; per month, the median over scenes and ``n_scenes``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

SEASONS = {"dry": C.DRY_MONTHS, "monsoon": C.MONSOON_MONTHS, "post": C.POST_MONSOON_MONTHS}
POINT_COLS = ["s1_vv_db", "s1_vh_db", "s1_vh_vv_db", "s1_rvi"]


# ----------------------------------------------------------------------------- radiometry (pure functions)
def to_db(linear):
    """10 log10 of linear power; values <= 0 or missing become NaN."""
    a = np.asarray(linear, dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(a > 0, 10 * np.log10(np.where(a > 0, a, 1)), np.nan)


def to_linear(db):
    return 10 ** (np.asarray(db, dtype="float64") / 10)


def rvi(vv_lin, vh_lin):
    """Radar vegetation index for dual-pol data, 4 VH / (VV + VH), in linear power (0 bare .. ~1 dense)."""
    vv, vh = np.asarray(vv_lin, dtype="float64"), np.asarray(vh_lin, dtype="float64")
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where((vv > 0) & (vh > 0), 4 * vh / (vv + vh), np.nan)


def linear_median_db(stack, axis: int = 0):
    """Temporal median of linear backscatter (non-positive = no data), returned in dB."""
    a = np.asarray(stack, dtype="float64")
    a = np.where(a > 0, a, np.nan)
    with np.errstate(all="ignore"):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            med = np.nanmedian(a, axis=axis)
    return to_db(med)


def window_mean_linear(img, rows, cols, size: int = C.S1_POINT_WINDOW):
    """Mean linear power in a size x size window centred on each (row, col); NaN where the window is empty."""
    h, w = img.shape
    r = size // 2
    out = np.full(len(rows), np.nan)
    for i, (y, x) in enumerate(zip(rows, cols)):
        if not (0 <= y < h and 0 <= x < w):
            continue
        win = img[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1]
        win = win[np.isfinite(win) & (win > 0)]
        if win.size:
            out[i] = win.mean()
    return out


# ----------------------------------------------------------------------------- STAC
def normalise_platform(p) -> str:
    """Planetary Computer mixes 'SENTINEL-1A' and 'sentinel-1a'."""
    return str(p or "unknown").upper()


def filter_items(items, orbit_state: str | None = C.S1_ORBIT_STATE, mode: str = "IW"):
    """Keep IW scenes of one orbit direction (mixing passes mixes look geometries)."""
    keep = []
    for it in items:
        props = it.properties
        if props.get("sar:instrument_mode", mode) != mode:
            continue
        if orbit_state and str(props.get("sat:orbit_state", "")).lower() != orbit_state:
            continue
        if not {"vv", "vh"} <= set(getattr(it, "assets", {"vv": 0, "vh": 0})):
            continue                   # VV-only acquisition: no VH, no ratio or RVI
        keep.append(it)
    return keep


def search(bbox_lonlat, start: str, end: str, orbit_state: str | None = C.S1_ORBIT_STATE):
    from .ancillary import _search
    items = _search(C.S1_COLLECTION, bbox_lonlat, datetime=f"{start}/{end}",
                    query={"sar:instrument_mode": {"eq": "IW"}}, max_items=500)
    return filter_items(items, orbit_state)


def season_range(year: int, season: str) -> tuple[str, str]:
    """Date range of a season ("dry", "monsoon", "post") or of one calendar month ("m01".."m12")."""
    if season not in SEASONS and len(season) == 3 and season[0] == "m" and season[1:].isdigit():
        months = (int(season[1:]),)
    else:
        months = SEASONS[season]
    start = f"{year}-{min(months):02d}-01"
    end = (pd.Timestamp(f"{year}-{max(months):02d}-01") + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
    return start, end


# ----------------------------------------------------------------------------- seasonal composites
def coarse_grid(grid: dict, resolution: float = C.S1_SEASON_RES) -> dict:
    """The S2 reference grid resampled to ``resolution`` (same origin and extent, rounded up)."""
    from rasterio.transform import Affine
    t = grid["transform"]
    f = resolution / abs(t.a)
    h, w = grid["shape"]
    shape = (int(np.ceil(h / f)), int(np.ceil(w / f)))
    tr = Affine(t.a * f, t.b, t.c, t.d, t.e * f, t.f)
    left, top = tr.c, tr.f
    bounds = (left, top + tr.e * shape[0], left + tr.a * shape[1], top)
    return {"transform": tr, "crs": grid["crs"], "shape": shape, "bounds": bounds}


def seasonal_path(year: int, season: str) -> Path:
    return C.IMAGERY / f"anc_s1_{year}_{season}.tif"


def build_seasonal(grid10: dict, years=C.YEARS, seasons=tuple(SEASONS), log=print) -> pd.DataFrame:
    """Every seasonal composite (20 m, with RVI); returns one inventory row per composite."""
    from .ancillary import build_s1, read_layers
    import rasterio
    grid = coarse_grid(grid10)
    rows = []
    for y in years:
        for s in seasons:
            if not C.season_complete(y, SEASONS[s]):
                log(f"  S1 {y} {s}: ends after {C.LAST_MONTH}; skipped")
                continue
            out = seasonal_path(y, s)
            if C.PLANTATION_YEAR == y and s == "dry" and out.exists():
                # the 10 m plantation layer keeps its name; the 20 m seasonal copy gets its own file
                out = C.IMAGERY / f"anc_s1_{y}_{s}_20m.tif"
            p = _with_retries(lambda: build_s1(grid, out, year=y, months=SEASONS[s],
                                               orbit_state=C.S1_ORBIT_STATE, with_rvi=True, tag=s), log)
            row = {"year": y, "season": s, "path": str(out.name) if p else "", "n_scenes": 0}
            if p:
                with rasterio.open(p) as src:
                    tags = src.tags()
                row.update(n_scenes=int(tags.get("n_scenes", 0)), platforms=tags.get("platforms", ""),
                           orbit_state=tags.get("orbit_state", ""), dates=tags.get("date_range", ""))
                assert set(read_layers(p)) >= {"s1_vh_db", "s1_rvi"}
            log(f"  S1 {y} {s}: {row['n_scenes']} scenes")
            rows.append(row)
    return pd.DataFrame(rows)


def _with_retries(fn, log=print, attempts: int = 6, wait: float = 30.0):
    """Network outages come in bursts of several minutes: retry with 30, 60, 120, 240, 480 s backoff (about
    15 minutes in all), fetching a fresh SAS token each time, then raise."""
    import time

    from .imagery import forget_token
    for k in range(attempts):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            if k == attempts - 1:
                raise
            log(f"  retry {k + 1}/{attempts - 1} after: {exc!s:.100}")
            forget_token()             # every collection: the same helper retries Sentinel-2 reads too
            time.sleep(wait * 2 ** k)


def seasonal_file(year: int, season: str) -> Path:
    """The 20 m seasonal composite (the plantation year's dry season has a separate 20 m copy)."""
    alt = C.IMAGERY / f"anc_s1_{year}_{season}_20m.tif"
    return alt if alt.exists() else seasonal_path(year, season)


# ----------------------------------------------------------------------------- point-month table
def point_table_path() -> Path:
    return C.IMAGERY / "s1_points_monthly.csv"


def _scene_point_values(item, points_utm: pd.DataFrame, bounds, resolution: int = 10) -> pd.DataFrame:
    """VV/VH window means (linear) at every point for one scene."""
    from odc.stac import load as odc_load

    from .imagery import _sign_items
    from .ancillary import s1_data_roles
    ds = odc_load(s1_data_roles(_sign_items([item], C.S1_COLLECTION)), bands=["vv", "vh"], crs=C.UTM, resolution=resolution,
                  x=(bounds[0], bounds[2]), y=(bounds[1], bounds[3])).isel(time=0)
    xs, ys = ds.x.values, ds.y.values
    cols = np.round((points_utm.x.values - xs[0]) / (xs[1] - xs[0])).astype(int)
    rows = np.round((points_utm.y.values - ys[0]) / (ys[1] - ys[0])).astype(int)
    out = {"point_id": points_utm.point_id.values}
    for b in ("vv", "vh"):
        out[b] = window_mean_linear(ds[b].values.astype("float64"), rows, cols)
    if not np.isfinite(out["vh"]).any():  # a failed read must be retried, never stored as missing data
        raise RuntimeError(f"no valid Sentinel-1 values at the points for {item.id}")
    return pd.DataFrame(out)


def covering_items(items, lon, lat) -> list:
    """Scenes whose footprint contains at least one point. A frame can overlap the points' bounding box without
    containing any point (frame boundaries along the track shift between acquisitions); its empty read is not a
    failure and must neither be retried nor counted as a scene."""
    from shapely.geometry import MultiPoint, shape
    pts = MultiPoint(list(zip(lon, lat)))
    return [it for it in items if shape(it.geometry).intersects(pts)]


def point_monthly(points: pd.DataFrame, years=C.YEARS, log=print) -> pd.DataFrame:
    """Monthly S1 at the GEE points (cached and resumable month by month)."""
    import geopandas as gpd

    from .imagery import _utm_to_lonlat_bbox
    path = point_table_path()
    done = pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame()
    have = set(done["date"].dt.strftime("%Y-%m")) if len(done) else set()
    pts = points.drop_duplicates("point_id")[["point_id", "lon", "lat"]]
    g = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84).to_crs(C.UTM)
    putm = pd.DataFrame({"point_id": g.point_id.values, "x": g.geometry.x.values, "y": g.geometry.y.values})
    pad = 100.0
    bounds = (putm.x.min() - pad, putm.y.min() - pad, putm.x.max() + pad, putm.y.max() + pad)
    bbox = _utm_to_lonlat_bbox(bounds)
    from .ancillary import parallel_map   # months and scenes are independent reads; results kept in order

    def one_month(month):
        end = (month + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
        items = _with_retries(lambda: search(bbox, month.strftime("%Y-%m-%d"), end), log)  # DNS blips
        items = covering_items(items, pts.lon.values, pts.lat.values)
        per_scene = parallel_map(lambda it: _with_retries(lambda: _scene_point_values(it, putm, bounds), log)
                                 .assign(scene=it.id), items)
        if per_scene:
            s = pd.concat(per_scene)
            agg = s.groupby("point_id").agg(vv=("vv", "median"), vh=("vh", "median"),
                                            n_scenes=("vv", lambda v: int(np.isfinite(v).sum())))
        else:
            agg = pd.DataFrame({"vv": np.nan, "vh": np.nan, "n_scenes": 0}, index=putm.point_id.values)
            agg.index.name = "point_id"
        month_rows = pd.DataFrame({
            "point_id": agg.index, "date": month, "s1_vv_db": to_db(agg.vv), "s1_vh_db": to_db(agg.vh),
            "s1_rvi": rvi(agg.vv, agg.vh), "n_scenes": agg.n_scenes.values,
            "platforms": ",".join(sorted({normalise_platform(it.properties.get("platform")) for it in items}))})
        month_rows["s1_vh_vv_db"] = month_rows.s1_vh_db - month_rows.s1_vv_db
        return month_rows, len(items)

    todo = [m for m in pd.date_range(f"{min(years)}-01-01", min(f"{max(years)}-12-01", f"{C.LAST_MONTH}-01"),
                                     freq="MS") if m.strftime("%Y-%m") not in have]
    rows = []
    step = max(1, C.READ_WORKERS)
    for k in range(0, len(todo), step):      # a batch of months at once; the table is saved after each batch
        chunk = todo[k:k + step]
        for month, (month_rows, n) in zip(chunk, parallel_map(one_month, chunk)):
            rows.append(month_rows)
            log(f"  S1 points {month:%Y-%m}: {n} scenes")
        out = pd.concat([done] + rows, ignore_index=True) if len(done) else pd.concat(rows, ignore_index=True)
        out.sort_values(["date", "point_id"]).to_csv(path, index=False, float_format="%.4f")
    return pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame()
