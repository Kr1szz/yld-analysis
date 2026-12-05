"""Rainfall features at points and pixels from CHIRPS (0.05 deg ~ 5 km), for the "rain" classifier variant.

Every feature describes rainfall BEFORE the predictor cutoff (April 2024), so the classifier never sees weather
from inside the outcome window that the S2 predictors do not see either:

- rain_monsoon_2023_mm: June-September 2023 total;
- rain_monsoon_2023_anom_pct: that total against the cell's 1991-2017 monsoon mean (per cent);
- rain_heavy_days_2023: June-September 2023 days with at least 50 mm;
- rain_wet_spell_2023: longest run of days with at least 2.5 mm (IMD rainy day), June-September 2023;
- rain_annual_2023_mm: calendar-2023 total;
- rain_monsoon_clim_mm: the cell's 1991-2017 mean monsoon total (how wet the location is in general).

The layers are written once to ``anc_rain.tif`` (UTM, 250 m, CHIRPS cells repeated by nearest neighbour, never
smoothed: the information is 5 km). Points and pixels then read that raster with the same nearest-cell rule as
the drainage features, so a point and the pixel containing it get identical values.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C
from .sensor_features import _point_xy, _read, sample_points, to_grid

FEATURES = ("rain_monsoon_2023_mm", "rain_monsoon_2023_anom_pct", "rain_heavy_days_2023", "rain_wet_spell_2023",
            "rain_annual_2023_mm", "rain_monsoon_clim_mm")
from .chirps import NORMAL_YEARS as CLIM_YEARS   # 1991-2017 rainfall normal
FEATURE_YEAR = 2023
GRID_RES = 250.0


def raster_path() -> Path:
    return C.IMAGERY / "anc_rain.tif"


def cell_table(monthly: pd.DataFrame, daily: pd.DataFrame | None, year: int = FEATURE_YEAR,
               clim_years=CLIM_YEARS) -> pd.DataFrame:
    """One row per CHIRPS cell with the FEATURES (pure function of the cached tables)."""
    from .chirps import monsoon_daily_stats
    m = monthly.assign(year=monthly.date.dt.year, month=monthly.date.dt.month)
    mon = m[m.month.isin(C.MONSOON_MONTHS)].groupby(["lon", "lat", "year"]).mm.sum(min_count=4).unstack("year")
    ann = m.groupby(["lon", "lat", "year"]).mm.sum(min_count=12).unstack("year")
    out = pd.DataFrame(index=mon.index)
    out["rain_monsoon_2023_mm"] = mon.get(year)
    from .chirps import normal_years
    clim = mon[normal_years(mon.columns, clim_years)].mean(axis=1)
    out["rain_monsoon_2023_anom_pct"] = 100 * (out["rain_monsoon_2023_mm"] - clim) / clim
    out["rain_annual_2023_mm"] = ann.get(year)
    out["rain_monsoon_clim_mm"] = clim
    if daily is not None and len(daily):
        st = monsoon_daily_stats(daily[daily.date.dt.year.eq(year)]).set_index(["lon", "lat"])
        st = st[st.n_days >= 100]           # a full June-September is 122 days
        out["rain_heavy_days_2023"] = st["heavy_days"].reindex(out.index)
        out["rain_wet_spell_2023"] = st["wet_spell_max"].reindex(out.index)
    else:
        out["rain_heavy_days_2023"] = np.nan
        out["rain_wet_spell_2023"] = np.nan
    return out[list(FEATURES)].reset_index()


def build_raster(log=print) -> Path | None:
    """anc_rain.tif on a 250 m UTM grid over the taluk extent (cached)."""
    import rasterio
    from rasterio.transform import from_origin
    from rasterio.warp import Resampling, reproject

    from .animate import study_bounds
    from .chirps import RES_DEG, load_daily, load_monthly
    out = raster_path()
    if out.exists():
        return out
    try:
        cells = cell_table(load_monthly(), load_daily())
    except FileNotFoundError as exc:
        log(f"  rain features skipped: {exc}")
        return None
    lons, lats = np.sort(cells.lon.unique()), np.sort(cells.lat.unique())[::-1]
    src_t = from_origin(lons[0] - RES_DEG / 2, lats[0] + RES_DEG / 2, RES_DEG, RES_DEG)
    col = np.rint((cells.lon.to_numpy() - lons[0]) / RES_DEG).astype(int)
    row = np.rint((lats[0] - cells.lat.to_numpy()) / RES_DEG).astype(int)
    w, s, e, n = study_bounds()
    t = from_origin(w, n, GRID_RES, GRID_RES)
    shape = (int(np.ceil((n - s) / GRID_RES)), int(np.ceil((e - w) / GRID_RES)))
    out.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(out, "w", driver="GTiff", height=shape[0], width=shape[1], count=len(FEATURES),
                       dtype="float32", crs=C.UTM, transform=t, nodata=np.nan, compress="deflate") as dst:
        for i, f in enumerate(FEATURES, start=1):
            a = np.full((len(lats), len(lons)), np.nan, "float32")
            a[row, col] = cells[f].to_numpy("float32")
            o = np.full(shape, np.nan, "float32")
            reproject(a, o, src_transform=src_t, src_crs=C.WGS84, dst_transform=t, dst_crs=C.UTM,
                      resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
            dst.write(o, i)
            dst.set_band_description(i, f)
        dst.update_tags(source="CHIRPS v3.0 (UCSB CHC), 0.05 deg cells repeated at 250 m (nearest)",
                        feature_year=str(FEATURE_YEAR), climatology=f"{min(CLIM_YEARS)}-{max(CLIM_YEARS)}")
    log(f"  rain features: {out.name} ({len(cells)} CHIRPS cells)")
    return out


def feature_names() -> list[str]:
    if not raster_path().exists():
        return []
    import rasterio
    with rasterio.open(raster_path()) as src:
        have = set(src.descriptions)
    return [f for f in FEATURES if f in have]


def require() -> None:
    if not raster_path().exists():
        raise FileNotFoundError("anc_rain.tif is missing (run the rain_yld step)")


def point_features(points: pd.DataFrame, canopy_ids=None) -> pd.DataFrame:
    require()
    ids, x, y = _point_xy(points)
    cols = {}
    for f in feature_names():
        arr, meta = _read(raster_path(), f)
        cols[f] = sample_points(arr, meta, x, y)
    return pd.DataFrame(cols, index=pd.Index(ids, name="point_id"))


def pixel_features(grid: dict, canopy_flat=None) -> dict[str, np.ndarray]:
    require()
    cols = {}
    for f in feature_names():
        arr, meta = _read(raster_path(), f)
        cols[f] = to_grid(arr, meta, grid).ravel()
    return cols
