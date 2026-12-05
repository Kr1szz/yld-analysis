"""CHIRPS v3.0 rainfall (UCSB Climate Hazards Center, 0.05 deg ~ 5 km), cached per taluk.

Only the taluk window of each global GeoTIFF is read (HTTP range requests through GDAL's /vsicurl/), so a month
costs a few kB. Network access happens only in the two ``fetch_*`` functions; everything else reads the caches:

- ``data/raw/chirps_monthly_<aoi>.csv``: date, lon, lat, mm for every cell of the window, monthly totals from
  1991 (``NORMAL_YEARS`` 1991-2017 is the rainfall normal; the analysis years are 2018-2025).
- ``data/raw/chirps_daily_monsoon_<aoi>.csv.gz``: the same for every June-September day (for heavy-rain days and
  wet spells).

Source: Funk et al., CHIRPS v3.0, https://data.chc.ucsb.edu/products/CHIRPS/v3.0/ (monthly ``global/tifs``,
daily ``daily/final/rnl``).
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0"
MONTHLY_URL = BASE + "/monthly/global/tifs/chirps-v3.0.{y}.{m:02d}.tif"
DAILY_URL = BASE + "/daily/final/rnl/{y}/chirps-v3.0.rnl.{y}.{m:02d}.{d:02d}.tif"
RES_DEG = 0.05
MARGIN_DEG = 0.05          # one extra cell around the taluk window
WET_DAY_MM = 2.5           # IMD's rainy-day threshold
HEAVY_DAY_MM = 50.0        # "days over 50 mm" (spec)
NORMAL_YEARS = range(1991, 2018)   # rainfall normal: the 27 years before the 2018-2025 analysis period
NORMAL_LABEL = f"{min(NORMAL_YEARS)}-{max(NORMAL_YEARS)}"
NORMAL_MIN_YEARS = 20              # fewer cached normal years than this: refuse instead of a short "normal"


def normal_years(available, years=NORMAL_YEARS, min_years: int = NORMAL_MIN_YEARS) -> list[int]:
    """The normal's years present in ``available``; raises if too few are cached (run fetch_monthly)."""
    have = [y for y in years if y in set(available)]
    if len(have) < min_years:
        raise RuntimeError(f"CHIRPS normal {NORMAL_LABEL}: only {len(have)} of {len(years)} years cached for {C.AOI}; "
                           "run chirps.fetch_monthly() (from 1991)")
    return have


def monthly_path() -> Path:
    return C.RAW / f"chirps_monthly_{C.AOI}.csv"


def daily_path() -> Path:
    return C.RAW / f"chirps_daily_monsoon_{C.AOI}.csv.gz"


def bbox() -> tuple[float, float, float, float]:
    """(west, south, east, north) of the taluk's map extent plus one CHIRPS cell."""
    from .animate import study_bounds
    from .imagery import _utm_to_lonlat_bbox
    w, s, e, n = _utm_to_lonlat_bbox(study_bounds())
    return (w - MARGIN_DEG, s - MARGIN_DEG, e + MARGIN_DEG, n + MARGIN_DEG)


def read_window(url: str, box, attempts: int = 5) -> pd.DataFrame | None:
    """Cells of one CHIRPS GeoTIFF inside ``box`` (lon, lat of cell centres, mm); None if the file is missing."""
    import rasterio
    from rasterio.errors import RasterioIOError
    from rasterio.windows import from_bounds
    for k in range(attempts):
        try:
            with rasterio.open("/vsicurl/" + url) as src:
                win = from_bounds(*box, src.transform).round_offsets().round_lengths()
                a = src.read(1, window=win).astype("float32")
                t = src.window_transform(win)
                nod = src.nodata
            break
        except RasterioIOError as exc:
            if "404" in str(exc) or "does not exist" in str(exc):
                return None
            if k == attempts - 1:
                raise
            time.sleep(10 * (k + 1))
    if nod is not None:
        a[a == nod] = np.nan
    a[a < 0] = np.nan                      # CHIRPS fills ocean/no-data with -9999
    rows, cols = np.indices(a.shape)
    lon = t.c + (cols + 0.5) * t.a
    lat = t.f + (rows + 0.5) * t.e
    return pd.DataFrame({"lon": lon.ravel().round(3), "lat": lat.ravel().round(3), "mm": a.ravel()})


def _append(path: Path, new: list[pd.DataFrame], done: pd.DataFrame) -> pd.DataFrame:
    out = pd.concat([done, *new], ignore_index=True) if len(done) else pd.concat(new, ignore_index=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    out.sort_values(["date", "lat", "lon"]).to_csv(path, index=False, float_format="%.3f")
    return out


def fetch_monthly(start: str = "1991-01", end: str = C.LAST_MONTH, log=print) -> pd.DataFrame:
    """Monthly totals for every cell of the taluk window (cached, resumable; months not yet published stop it)."""
    p = monthly_path()
    done = pd.read_csv(p, parse_dates=["date"]) if p.exists() else pd.DataFrame()
    have = set(done.date.dt.strftime("%Y-%m")) if len(done) else set()
    box, new = bbox(), []
    for d in pd.date_range(f"{start}-01", f"{end}-01", freq="MS"):
        if d.strftime("%Y-%m") in have:
            continue
        w = read_window(MONTHLY_URL.format(y=d.year, m=d.month), box)
        if w is None:
            log(f"  CHIRPS {d:%Y-%m}: not published yet; stopping")
            break
        new.append(w.assign(date=d))
        if len(new) % 12 == 0:
            done, new = _append(p, new, done), []
            log(f"  CHIRPS monthly up to {d:%Y-%m}")
    if new:
        done = _append(p, new, done)
    return done


def fetch_daily_monsoon(years=range(2017, 2027), log=print) -> pd.DataFrame:
    """Daily totals for June-September of ``years`` (cached, resumable by month)."""
    p = daily_path()
    done = pd.read_csv(p, parse_dates=["date"]) if p.exists() else pd.DataFrame()
    have = set(done.date.dt.strftime("%Y-%m")) if len(done) else set()
    box = bbox()
    for y in years:
        for m in C.MONSOON_MONTHS:
            if f"{y}-{m:02d}" in have:
                continue
            days, missing = [], False
            for d in pd.date_range(f"{y}-{m:02d}-01", periods=pd.Timestamp(y, m, 1).days_in_month, freq="D"):
                w = read_window(DAILY_URL.format(y=y, m=m, d=d.day), box)
                if w is None:
                    missing = True
                    break
                days.append(w.assign(date=d))
            if missing:
                log(f"  CHIRPS daily {y}-{m:02d}: not complete on the server; skipped")
                continue
            done = _append(p, days, done)
            log(f"  CHIRPS daily {y}-{m:02d}: {len(days)} days")
    return done


# ----------------------------------------------------------------------------- offline helpers
def snap_centres(df: pd.DataFrame) -> pd.DataFrame:
    """Put lon/lat back on the CHIRPS cell-centre grid (x.025, x.075, ...): caches written with two decimals
    stored 13.375 as 13.38 or 13.37, which leaves 4-6 km spacing instead of 5 km."""
    h = RES_DEG / 2
    for c in ("lon", "lat"):
        df[c] = (np.round((df[c] - h) / RES_DEG) * RES_DEG + h).round(3)
    return df


def load_monthly() -> pd.DataFrame:
    if not monthly_path().exists():
        raise FileNotFoundError(f"{monthly_path().name} missing (run chirps.fetch_monthly)")
    return snap_centres(pd.read_csv(monthly_path(), parse_dates=["date"]))


def load_daily() -> pd.DataFrame | None:
    return snap_centres(pd.read_csv(daily_path(), parse_dates=["date"])) if daily_path().exists() else None


def nearest_cell(cells: pd.DataFrame, lon, lat) -> np.ndarray:
    """Index into ``cells`` (unique lon/lat rows) of the cell containing each point."""
    from scipy.spatial import cKDTree
    tree = cKDTree(cells[["lon", "lat"]].to_numpy())
    return tree.query(np.column_stack([lon, lat]))[1]


def wet_spell_max(mm: np.ndarray, threshold: float = WET_DAY_MM) -> int:
    """Longest run of consecutive days with at least ``threshold`` mm (NaN days break a run)."""
    best = run = 0
    for v in mm:
        run = run + 1 if np.isfinite(v) and v >= threshold else 0
        best = max(best, run)
    return int(best)


def monsoon_daily_stats(daily: pd.DataFrame) -> pd.DataFrame:
    """Per cell and year: days over HEAVY_DAY_MM and the longest wet spell, June-September."""
    d = daily.assign(year=daily.date.dt.year).sort_values("date")
    g = d.groupby(["lon", "lat", "year"])
    out = g.mm.agg(heavy_days=lambda s: int((s >= HEAVY_DAY_MM).sum()),
                   wet_spell_max=lambda s: wet_spell_max(s.to_numpy()),
                   n_days="count").reset_index()
    return out
