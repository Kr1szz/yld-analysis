"""Point and pixel features of the extra sensors, built by one recipe so point and pixel columns match.

Every feature is read from the same seasonal raster for points and for pixels: a point takes the value of the
raster cell that contains it (as the published pipeline samples the Sentinel-2 composites), a pixel of the
20 m risk grid takes the cell it falls in. Only the "relative" features differ in their reference population,
by design: a point is compared with the median of the canopy sample points, a pixel with the median of the
arecanut pixels of the taluk.

Classification features use 2023 and 2024 only; 2025 is the label year and is never read here.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

FEATURE_YEARS = (C.BASELINE_YEAR, C.MID_YEAR)  # 2023, 2024
S1_SEASONS = ("dry", "monsoon")
S1_BANDS = {"vh": "s1_vh_db", "vhvv": "s1_vh_vv_db", "rvi": "s1_rvi"}


def _yy(y: int) -> str:
    return str(y)[2:]


# ----------------------------------------------------------------------------- generic sampling
def _read(path: Path, band: str):
    import rasterio
    with rasterio.open(path) as src:
        names = list(src.descriptions)
        arr = src.read(names.index(band) + 1).astype("float64")
        nod = src.nodata
        meta = {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width)}
    if nod is not None and np.isfinite(nod):
        arr[arr == nod] = np.nan
    return arr, meta


def sample_points(arr: np.ndarray, meta: dict, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Value of the cell containing each (x, y) in the raster's CRS; NaN outside."""
    t = meta["transform"]  # north-up grids only (no rotation terms)
    c = np.floor((np.asarray(x, float) - t.c) / t.a).astype(int)
    r = np.floor((np.asarray(y, float) - t.f) / t.e).astype(int)
    h, w = meta["shape"]
    ok = (r >= 0) & (r < h) & (c >= 0) & (c < w)
    out = np.full(len(r), np.nan)
    out[ok] = arr[r[ok], c[ok]]
    return out


def to_grid(arr: np.ndarray, meta: dict, grid: dict) -> np.ndarray:
    """Nearest-cell transfer of a raster onto ``grid`` (coarse cells are repeated, never smoothed)."""
    from rasterio.warp import Resampling, reproject
    out = np.full(grid["shape"], np.nan, dtype="float64")
    reproject(arr, out, src_transform=meta["transform"], src_crs=meta["crs"], dst_transform=grid["transform"],
              dst_crs=grid["crs"], resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    return out


def _point_xy(points: pd.DataFrame):
    import geopandas as gpd
    pts = points.drop_duplicates("point_id")
    g = gpd.GeoDataFrame(pts[["point_id"]], geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84)
    g = g.to_crs(C.UTM)
    return pts.point_id.values, g.geometry.x.values, g.geometry.y.values


# ----------------------------------------------------------------------------- Sentinel-1
def s1_feature_names() -> list[str]:
    names = [f"s1_{k}_{s}_{y}" for s in S1_SEASONS for k in S1_BANDS for y in FEATURE_YEARS]
    names += [f"ds1_{k}_{s}_{_yy(FEATURE_YEARS[0])}_{_yy(FEATURE_YEARS[1])}" for s in S1_SEASONS for k in S1_BANDS]
    names += [f"s1_relvh_monsoon_{y}" for y in FEATURE_YEARS]
    return names


def _s1_layers():
    from .s1 import seasonal_file
    for s in S1_SEASONS:
        for y in FEATURE_YEARS:
            p = seasonal_file(y, s)
            if not p.exists():
                raise FileNotFoundError(f"{p.name} is missing: run the s1 step first")
            for k, band in S1_BANDS.items():
                yield f"s1_{k}_{s}_{y}", p, band


def _add_s1_derived(cols: dict, canopy: np.ndarray) -> dict:
    """Year differences and the monsoon VH relative to the canopy median of the same year."""
    a, b = FEATURE_YEARS
    for s in S1_SEASONS:
        for k in S1_BANDS:
            cols[f"ds1_{k}_{s}_{_yy(a)}_{_yy(b)}"] = cols[f"s1_{k}_{s}_{b}"] - cols[f"s1_{k}_{s}_{a}"]
    for y in FEATURE_YEARS:
        v = cols[f"s1_vh_monsoon_{y}"]
        ref = v[canopy & np.isfinite(v)]
        cols[f"s1_relvh_monsoon_{y}"] = v - (np.median(ref) if ref.size else np.nan)
    return cols


def s1_point_features(points: pd.DataFrame, canopy_ids) -> pd.DataFrame:
    """S1 classification features at the GEE points (index point_id), from the 20 m seasonal composites."""
    ids, x, y = _point_xy(points)
    cols = {}
    for name, path, band in _s1_layers():
        arr, meta = _read(path, band)
        cols[name] = sample_points(arr, meta, x, y)
    canopy = np.isin(ids, list(canopy_ids))
    cols = _add_s1_derived(cols, canopy)
    return pd.DataFrame(cols, index=pd.Index(ids, name="point_id"))[s1_feature_names()]


def s1_pixel_features(grid: dict, canopy_flat: np.ndarray) -> dict[str, np.ndarray]:
    """The same columns for every pixel of ``grid`` (flattened); relative VH against the arecanut pixels."""
    cols = {}
    for name, path, band in _s1_layers():
        arr, meta = _read(path, band)
        cols[name] = to_grid(arr, meta, grid).ravel()
    return _add_s1_derived(cols, np.asarray(canopy_flat, bool))


# ----------------------------------------------------------------------------- registry
POINT_BUILDERS = {"s1": s1_point_features}
PIXEL_BUILDERS = {"s1": s1_pixel_features}


def extra_sensors(sensors) -> list[str]:
    return [s for s in sensors if s != "s2"]


def point_features(sensors, points: pd.DataFrame, canopy_ids) -> pd.DataFrame | None:
    """Extra-sensor features at the points for a sensor set (None for Sentinel-2 alone)."""
    parts = [POINT_BUILDERS[s](points, canopy_ids) for s in extra_sensors(sensors)]
    return pd.concat(parts, axis=1) if parts else None


def pixel_features(sensors, grid: dict, canopy_flat: np.ndarray) -> dict[str, np.ndarray]:
    cols = {}
    for s in extra_sensors(sensors):
        cols.update(PIXEL_BUILDERS[s](grid, canopy_flat))
    return cols


def check_parity(model_features, available) -> None:
    """Fail loudly when a model needs a column the pixel frame does not provide."""
    missing = [f for f in model_features if f not in set(available)]
    if missing:
        raise ValueError(f"Pixel features do not match the model: missing {missing[:8]}"
                         f"{' ...' if len(missing) > 8 else ''}")
