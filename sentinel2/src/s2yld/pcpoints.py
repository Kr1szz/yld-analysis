"""Sentinel-2 point-month table from Planetary Computer at the GEE point coordinates (Improvements, Phase A).

The GEE export ends in 2025; a second outcome year (2026) needs the same table for 2026. To avoid mixing two
sources inside one experiment, this module rebuilds the whole 2023-2026 table from Planetary Computer with the
pipeline's own recipe:

- scenes: L2A items below the monthly scene cloud limit (pixels are masked with SCL, as in the composites),
  one item per tile and date (newest processing baseline);
- reflectance: ``dn_to_reflectance`` (BOA offset for baseline >= 04.00);
- cloud mask: ``C.SCL_MASK_CLASSES``;
- value per point and month: median over the month's clear observations of the nearest 10 m pixel;
- indices: ``indices.ndvi``, ``indices.ndre``, ``indices.ndmi`` on the monthly band medians (as GEE did).

``qa_contaminated`` is applied downstream by ``features.clean`` exactly as for the GEE table. The table is cached
at ``data/raw/<aoi>_points_pc.csv`` and is resumable month by month (network only here).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

GEE_TO_PC = {"B2": "B02", "B3": "B03", "B4": "B04", "B5": "B05", "B8": "B08", "B11": "B11"}
SOURCE = "Sentinel-2 L2A, Microsoft Planetary Computer"


def table_path(aoi: str | None = None) -> Path:
    return C.RAW / f"{aoi or C.AOI}_points_pc.csv"


def nearest_pixel(xs: np.ndarray, ys: np.ndarray, px: np.ndarray, py: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Row/column of the pixel centre nearest to each point (regular grid, any axis direction); -1 outside."""
    dx, dy = xs[1] - xs[0], ys[1] - ys[0]
    col = np.round((px - xs[0]) / dx).astype(int)
    row = np.round((py - ys[0]) / dy).astype(int)
    inside = (col >= 0) & (col < len(xs)) & (row >= 0) & (row < len(ys))
    return np.where(inside, row, -1), np.where(inside, col, -1)


def scene_values(stack: dict[str, np.ndarray], scl: np.ndarray, rows: np.ndarray, cols: np.ndarray,
                 baseline: float, buffer_px: int = 0) -> pd.DataFrame:
    """Reflectance at each point for one scene; NaN where SCL masks the pixel or the point is outside.

    ``buffer_px`` > 0 also masks points with a masked SCL pixel within that many pixels (cloud and shadow edges
    are hazy); used for the very cloudy monsoon scenes only."""
    from .imagery import dn_to_reflectance
    ok = rows >= 0
    r, c = np.where(ok, rows, 0), np.where(ok, cols, 0)
    bad = np.isin(scl, list(C.SCL_MASK_CLASSES))
    if buffer_px > 0:
        from scipy.ndimage import binary_dilation
        bad = binary_dilation(bad, iterations=buffer_px)
    clear = ok & ~bad[r, c]
    out = {}
    for gee, pc in GEE_TO_PC.items():
        v = dn_to_reflectance(stack[pc][r, c], baseline)
        out[gee] = np.where(clear, v, np.nan)
    return pd.DataFrame(out)


def month_rows(per_scene: list[pd.DataFrame], point_ids, month: pd.Timestamp, lonlat: pd.DataFrame) -> pd.DataFrame:
    """Median of the clear observations per point plus the derived indices and the observation count."""
    from .indices import ndmi, ndre, ndvi
    bands = list(GEE_TO_PC)
    if per_scene:
        stack = np.stack([s[bands].to_numpy(dtype="float64") for s in per_scene])  # scene x point x band
        with np.errstate(all="ignore"):
            med = np.nanmedian(stack, axis=0) if np.isfinite(stack).any() else np.full(stack.shape[1:], np.nan)
        n_obs = np.isfinite(stack[:, :, bands.index("B8")]).sum(axis=0)
    else:
        med, n_obs = np.full((len(point_ids), len(bands)), np.nan), np.zeros(len(point_ids), int)
    df = pd.DataFrame(med, columns=bands)
    df.insert(0, "point_id", list(point_ids))
    df.insert(1, "date", month)
    df.insert(2, "year", month.year)
    df.insert(3, "month", month.month)
    df.insert(4, "lon", lonlat.lon.to_numpy())
    df.insert(5, "lat", lonlat.lat.to_numpy())
    with np.errstate(all="ignore"):
        df["NDMI"] = ndmi(df.B8, df.B11)
        df["NDRE"] = ndre(df.B8, df.B5)
        df["NDVI"] = ndvi(df.B8, df.B4)
    df["n_obs"] = n_obs
    df["n_scenes"] = len(per_scene)
    df["source"] = SOURCE
    return df


MAX_DATES = 4  # clearest acquisition dates per month (tile cloud cover); each date reads ~80 MB of COG tiles
# Monsoon recovery: in Jun-Sep almost every scene is above the 80 % scene limit, so the standard rule keeps 0-2
# dates and the month is empty. There, every acquisition (any scene cloud cover) is read and the SCL mask decides
# pixel by pixel; points within MONSOON_BUFFER_PX pixels (30 m) of a cloud or shadow pixel are dropped too.
MONSOON_MAX_DATES = 12
MONSOON_MAX_CLOUD = 100.01
MONSOON_BUFFER_PX = 3


def read_or_skip(fn, day, ids: list[str], unreadable: list, log=print):
    """``fn()`` with the network retries; a day still unreadable after them (a damaged file on the server) is
    recorded in ``unreadable`` and skipped (None), never treated as cloud."""
    from .s1 import _with_retries
    try:
        return _with_retries(fn, log)
    except Exception as exc:  # noqa: BLE001
        unreadable.extend(ids)
        log(f"  S2 points: {day} unreadable after retries, skipped ({', '.join(ids)}: {exc!s:.60})")
        return None


def build(points: pd.DataFrame, start: str = "2023-01", end: str = "2026-12", max_dates: int = MAX_DATES,
          log=print) -> pd.DataFrame:
    """Point-month table for every month from ``start`` to ``end`` (cached, resumable)."""
    import geopandas as gpd
    from odc.stac import load as odc_load

    from .imagery import MONTHLY_MAX_CLOUD, _sign_items, buffer_day, _utm_to_lonlat_bbox, search_items
    from .s1 import _with_retries
    path = table_path()
    done = pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame()
    have = set(done["date"].dt.strftime("%Y-%m")) if len(done) else set()
    if len(done) and "scene_rule" not in done:
        done["scene_rule"] = "standard"
    pts = points.drop_duplicates("point_id").sort_values("point_id")[["point_id", "lon", "lat"]]
    pts = pts.reset_index(drop=True)
    g = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84).to_crs(C.UTM)
    px, py = g.geometry.x.to_numpy(), g.geometry.y.to_numpy()
    pad = 50.0
    bounds = (px.min() - pad, py.min() - pad, px.max() + pad, py.max() + pad)
    bbox = _utm_to_lonlat_bbox(bounds)
    rows_out = []
    for month in pd.date_range(f"{start}-01", f"{end}-01", freq="MS"):
        key = month.strftime("%Y-%m")
        if key in have:
            continue
        last = (month + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
        monsoon = month.month in C.MONSOON_MONTHS
        cap, n_dates = (MONSOON_MAX_CLOUD, MONSOON_MAX_DATES) if monsoon else (MONTHLY_MAX_CLOUD, max_dates)
        items = _with_retries(lambda: search_items(bbox, month.strftime("%Y-%m-%d"), last,
                                                   max_cloud=cap, max_items=n_dates), log)
        per_scene, unreadable = [], []
        for day in sorted({it.datetime.date() for it in items}):
            day_items = [it for it in items if it.datetime.date() == day]
            baseline = min(float(it.properties.get("s2:processing_baseline", "0")) for it in day_items)

            def load(its):
                return odc_load(_sign_items(its), bands=list(GEE_TO_PC.values()) + ["SCL"], crs=C.UTM,
                                resolution=10, x=(bounds[0], bounds[2]), y=(bounds[1], bounds[3]),
                                groupby="solar_day", resampling={"SCL": "nearest", "*": "nearest"}
                                ).isel(time=0).compute()

            def load_day(groups):
                """One dataset per item group; an all-empty day is a read failure (retried), never missing data.
                A single tile may be empty here (swath edge): its points get SCL no-data, i.e. masked."""
                dss = [load(g) for g in groups]
                if not any(np.any(ds[b].values > 0) for ds in dss for b in GEE_TO_PC.values()):
                    raise RuntimeError(f"Sentinel-2 read for {day} came back empty")
                return dss

            def values(ds, buf):
                r, c = nearest_pixel(ds.x.values, ds.y.values, px, py)
                stack = {b: ds[b].values for b in GEE_TO_PC.values()}
                return scene_values(stack, ds["SCL"].values, r, c, baseline, buffer_px=buf)

            ids = [it.id for it in day_items]
            if not monsoon:   # standard rule: the day's tiles fused, as in the monthly composites
                dss = read_or_skip(lambda: load_day([day_items]), day, ids, unreadable, log)
                if dss is not None:
                    per_scene.append(values(dss[0], 0))
                continue
            # monsoon: tile by tile, clearest first; each point takes the first tile that is clear there, so a
            # cloudy tile never overrides a clear one where they overlap. Buffer only tiles above the standard limit.
            tiles = sorted(day_items, key=lambda it: it.properties.get("eo:cloud_cover", 0))
            dss = read_or_skip(lambda: load_day([[it] for it in tiles]), day, ids, unreadable, log)
            if dss is None:
                continue
            day_vals = None
            for it, ds in zip(tiles, dss):
                buf = MONSOON_BUFFER_PX if buffer_day([it.properties.get("eo:cloud_cover", 0)]) else 0
                v = values(ds, buf)
                day_vals = v if day_vals is None else day_vals.where(day_vals["B8"].notna(), v)
            per_scene.append(day_vals)
        if unreadable and not per_scene:
            raise RuntimeError(f"every scene of {key} unreadable: an outage, not data; the month is not written")
        m = month_rows(per_scene, pts.point_id, month, pts)
        m["unreadable_scenes"] = ";".join(unreadable)
        m["scene_rule"] = "monsoon: all scenes, SCL + 30 m buffer above 80 % cloud" if monsoon else "standard"
        rows_out.append(m)
        log(f"  S2 points {key}: {len(per_scene)} dates, median clear obs/point {int(np.median(m.n_obs))}")
        out = pd.concat([done] + rows_out, ignore_index=True) if len(done) else pd.concat(rows_out, ignore_index=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        out.sort_values(["date", "point_id"]).to_csv(path, index=False, float_format="%.6f")
    return pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame()
