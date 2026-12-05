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


# ----------------------------------------------------------------------------- Sentinel-3 (covariates only)
S3_INDICES = ("ndvi", "ndre", "ndmi", "mtci")     # from SYN (S2 band equivalents)
LFR_LAYERS = ("otci", "gifapar")                 # native OLCI land products


def s3opt_feature_names() -> list[str]:
    a, b = FEATURE_YEARS
    names = [f"s3_{ix}_dry_{y}" for ix in S3_INDICES + LFR_LAYERS for y in FEATURE_YEARS]
    names += [f"ds3_{ix}_dry_{_yy(a)}_{_yy(b)}" for ix in S3_INDICES + LFR_LAYERS]
    return names + ["s3_areca_purity"]


def lst_feature_names() -> list[str]:
    a, b = FEATURE_YEARS
    names = [f"lst_day_{st}_dry_{y}" for st in ("mean", "max") for y in FEATURE_YEARS]
    names += [f"dlst_day_{st}_dry_{_yy(a)}_{_yy(b)}" for st in ("mean", "max")]
    return names + [f"lst_minus_era5_{y}" for y in FEATURE_YEARS]


def _s3opt_layers():
    from .s3 import composite_path
    from .s3indices import index_path
    for y in FEATURE_YEARS:
        for ix in S3_INDICES:
            p = index_path(y, "dry", ix.upper() if ix != "mtci" else "MTCI")
            yield f"s3_{ix}_dry_{y}", p, ix.upper() if ix != "mtci" else "MTCI"
        p = composite_path("lfr", y, "dry")
        for ix in LFR_LAYERS:
            yield f"s3_{ix}_dry_{y}", p, ix.upper()


def _lst_layers():
    from .s3 import composite_path
    for y in FEATURE_YEARS:
        p = composite_path("lst", y, "dry")
        yield f"lst_day_mean_dry_{y}", p, "LST"
        yield f"lst_day_max_dry_{y}", p, "LST_max"


def purity_raster(res: float = C.S3_GRID_RES["syn"]):
    """Share of each S3 cell that the Sentinel-2 final map classes as arecanut (10 m pixels counted)."""
    import rasterio

    from .s3 import make_grid, study_bounds
    grid = make_grid(study_bounds(), res)
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        lc = src.read(1)
        t = src.transform
    rows, cols = np.indices(lc.shape)
    x = t.c + (cols + 0.5) * t.a
    y = t.f + (rows + 0.5) * t.e
    g = grid["transform"]
    c = np.floor((x - g.c) / g.a).astype(int)
    r = np.floor((y - g.f) / g.e).astype(int)
    h, w = grid["shape"]
    ok = (lc > 0) & (r >= 0) & (r < h) & (c >= 0) & (c < w)
    idx = r[ok] * w + c[ok]
    total = np.bincount(idx, minlength=h * w).astype(float)
    areca = np.bincount(idx, weights=(lc[ok] == 1).astype(float), minlength=h * w)
    with np.errstate(invalid="ignore", divide="ignore"):
        share = np.where(total > 0, areca / total, np.nan)
    return share.reshape(h, w), {"transform": grid["transform"], "crs": grid["crs"], "shape": grid["shape"]}


def _check_exists(layers, step: str):
    for name, path, band in layers:
        if not path.exists():
            raise FileNotFoundError(f"{path.name} is missing: run the {step} step first")
        yield name, path, band


def _diffs(cols: dict, names, prefix: str, dprefix: str):
    a, b = FEATURE_YEARS
    for ix in names:
        cols[f"{dprefix}{ix}_dry_{_yy(a)}_{_yy(b)}"] = cols[f"{prefix}{ix}_dry_{b}"] - cols[f"{prefix}{ix}_dry_{a}"]
    return cols


def s3opt_point_features(points: pd.DataFrame, canopy_ids=None) -> pd.DataFrame:
    ids, x, y = _point_xy(points)
    cols = {}
    for name, path, band in _check_exists(_s3opt_layers(), "s3"):
        arr, meta = _read(path, band)
        cols[name] = sample_points(arr, meta, x, y)
    share, meta = purity_raster()
    cols["s3_areca_purity"] = sample_points(share, meta, x, y)
    cols = _diffs(cols, S3_INDICES + LFR_LAYERS, "s3_", "ds3_")
    return pd.DataFrame(cols, index=pd.Index(ids, name="point_id"))[s3opt_feature_names()]


def s3opt_pixel_features(grid: dict, canopy_flat=None) -> dict[str, np.ndarray]:
    cols = {}
    for name, path, band in _check_exists(_s3opt_layers(), "s3"):
        arr, meta = _read(path, band)
        cols[name] = to_grid(arr, meta, grid).ravel()
    share, meta = purity_raster()
    cols["s3_areca_purity"] = to_grid(share, meta, grid).ravel()
    return _diffs(cols, S3_INDICES + LFR_LAYERS, "s3_", "ds3_")


def lst_point_features(points: pd.DataFrame, canopy_ids=None) -> pd.DataFrame:
    """LST features at the points; lst_minus_era5 is added by :func:`add_derived` once weather is joined."""
    ids, x, y = _point_xy(points)
    cols = {}
    for name, path, band in _check_exists(_lst_layers(), "s3"):
        arr, meta = _read(path, band)
        cols[name] = sample_points(arr, meta, x, y)
    cols = _diffs(cols, ("mean", "max"), "lst_day_", "dlst_day_")
    return pd.DataFrame(cols, index=pd.Index(ids, name="point_id"))


def lst_pixel_features(grid: dict, canopy_flat=None) -> dict[str, np.ndarray]:
    cols = {}
    for name, path, band in _check_exists(_lst_layers(), "s3"):
        arr, meta = _read(path, band)
        cols[name] = to_grid(arr, meta, grid).ravel()
    return _diffs(cols, ("mean", "max"), "lst_day_", "dlst_day_")


def add_derived(X: pd.DataFrame) -> pd.DataFrame:
    """Columns that combine a sensor with the per-point ERA5 weather already in the feature table
    (``Temp_Mean_C_<year>``): LST minus air temperature. Applied identically to points and pixels."""
    for y in FEATURE_YEARS:
        lst, air = f"lst_day_mean_dry_{y}", f"Temp_Mean_C_{y}"
        if lst in X and air in X:
            X[f"lst_minus_era5_{y}"] = X[lst] - X[air]
    return X


# ----------------------------------------------------------------------------- registry
# Improvements round: static feature groups (imported lazily; those modules use the helpers above)
def _hydro_points(points, canopy_ids=None):
    from .drainage_features import point_features as f
    return f(points)


def _hydro_pixels(grid, canopy_flat=None):
    from .drainage_features import pixel_features as f
    return f(grid)


def _ts_points(points, canopy_ids=None):
    from .timeseries import point_features as f
    return f(points)


def _ts_pixels(grid, canopy_flat=None):
    from .timeseries import pixel_features as f
    return f(grid)


def _rain_points(points, canopy_ids=None):
    from .rain_features import point_features as f
    return f(points)


def _rain_pixels(grid, canopy_flat=None):
    from .rain_features import pixel_features as f
    return f(grid)


def _rain_names():
    from .rain_features import feature_names as f
    return f()


def _hydro_names():
    from .drainage_features import feature_names as f
    return f()


def _ts_names():
    from .timeseries import FEATURE_ORDER
    return list(FEATURE_ORDER)


def _spread_names():
    from .spread import NEIGHBOUR_FEATURES
    return list(NEIGHBOUR_FEATURES)


POINT_BUILDERS = {"s1": s1_point_features, "s3opt": s3opt_point_features, "lst": lst_point_features,
                  "hydro": _hydro_points, "timeseries": _ts_points, "rain": _rain_points}
PIXEL_BUILDERS = {"s1": s1_pixel_features, "s3opt": s3opt_pixel_features, "lst": lst_pixel_features,
                  "hydro": _hydro_pixels, "timeseries": _ts_pixels, "rain": _rain_pixels}
FOLD_GROUPS = C.FOLD_FEATURE_GROUPS   # built inside each CV fold, never here


def feature_names(sensors) -> list[str]:
    names = {"s1": s1_feature_names, "s3opt": s3opt_feature_names, "lst": lst_feature_names,
             "hydro": _hydro_names, "timeseries": _ts_names, "spread": _spread_names, "rain": _rain_names}
    return [n for s in extra_sensors(sensors) for n in names[s]()]


def extra_sensors(sensors) -> list[str]:
    return [s for s in sensors if s != "s2"]


def static_groups(sensors) -> list[str]:
    return [s for s in extra_sensors(sensors) if s not in FOLD_GROUPS]


def point_features(sensors, points: pd.DataFrame, canopy_ids) -> pd.DataFrame | None:
    """Extra-sensor features at the points for a sensor set (None for Sentinel-2 alone)."""
    parts = [POINT_BUILDERS[s](points, canopy_ids) for s in static_groups(sensors)]
    return pd.concat(parts, axis=1) if parts else None


def pixel_features(sensors, grid: dict, canopy_flat: np.ndarray) -> dict[str, np.ndarray]:
    cols = {}
    for s in static_groups(sensors):
        cols.update(PIXEL_BUILDERS[s](grid, canopy_flat))
    return cols


def check_parity(model_features, available) -> None:
    """Fail loudly when a model needs a column the pixel frame does not provide."""
    missing = [f for f in model_features if f not in set(available)]
    if missing:
        raise ValueError(f"Pixel features do not match the model: missing {missing[:8]}"
                         f"{' ...' if len(missing) > 8 else ''}")
