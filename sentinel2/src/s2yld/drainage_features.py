"""Drainage and soil features at points and pixels (Improvements, Phase C).

Static terrain and soil covariates for waterlogging, a suspected stress factor for arecanut YLD:

- twi, flow_acc_log, hand, dist_drainage_m: from ``anc_hydro.tif`` (30 m hydrology, see hydro.py);
- dist_stream_m: distance to OpenStreetMap waterways (sparse in places; dist_drainage_m covers every valley);
- soil_clay_0_30, soil_sand_0_30: SoilGrids 250 m (see soil.py).

Points and pixels read the same rasters with the same cell rule (``sensor_features.sample_points`` /
``to_grid``), so the classifier sees identical values at a point and at the pixel that contains it. Layers that
were not built (OSM or SoilGrids unreachable) are left out of the feature list instead of being filled.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C
from .sensor_features import _point_xy, _read, sample_points, to_grid

HYDRO = ("twi", "flow_acc_log", "hand", "dist_drainage_m", "dist_stream_m")
SOIL = ("soil_clay_0_30", "soil_sand_0_30")


def layers() -> list[tuple[str, Path, str]]:
    """(feature, raster, band) for every drainage/soil layer that exists for the current AOI."""
    import rasterio
    out = []
    for path, names in ((C.IMAGERY / "anc_hydro.tif", HYDRO), (C.IMAGERY / "anc_soil.tif", SOIL)):
        if not path.exists():
            continue
        with rasterio.open(path) as src:
            have = set(src.descriptions)
        out += [(n, path, n) for n in names if n in have]
    return out


def feature_names() -> list[str]:
    return [n for n, _, _ in layers()]


def require() -> None:
    if not (C.IMAGERY / "anc_hydro.tif").exists():
        raise FileNotFoundError("anc_hydro.tif is missing (run the hydro step)")


def point_features(points: pd.DataFrame, canopy_ids=None) -> pd.DataFrame:
    require()
    ids, x, y = _point_xy(points)
    cols = {}
    for name, path, band in layers():
        arr, meta = _read(path, band)
        cols[name] = sample_points(arr, meta, x, y)
    return pd.DataFrame(cols, index=pd.Index(ids, name="point_id"))


def pixel_features(grid: dict, canopy_flat=None) -> dict[str, np.ndarray]:
    require()
    cols = {}
    for name, path, band in layers():
        arr, meta = _read(path, band)
        cols[name] = to_grid(arr, meta, grid).ravel()
    return cols
