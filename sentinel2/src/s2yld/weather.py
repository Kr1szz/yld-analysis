"""Complete monthly rainfall for the sample points.

The GEE table only carries ERA5 weather on rows that have a cloud-free Sentinel-2 observation,
so the wettest monsoon months (2024-07, 2025-06..09) have no rainfall at all. This module fills
the calendar from two independent sources:

* ERA5 reanalysis (the same product GEE used), daily precipitation from the Open-Meteo
  archive API at every sample point, summed per month and averaged over points.
* The WRD-SMS rain-gauge series for Sringeri from the sibling ``rainfall`` project
  (``cleaned_rainfall.csv``), shown as observed context where it exists.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from . import config as C

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
HEADERS = {"User-Agent": "s2yld-sentinel2-mapping/1.0 (research)"}
RAINFALL_OUT = C.ROOT.parent / "outputs" / "rainfall"
GAUGE_CSV = RAINFALL_OUT / "data" / "cleaned_rainfall.csv"
GAUGE_FEATURES_CSV = RAINFALL_OUT / "analysis" / "rainfall_monthly_integration.csv"
# Columns of the rainfall pipeline's integration export used as Sentinel-2 regression features.
# All describe month t or earlier (rolling sums are shifted by one month in the rainfall pipeline).
GAUGE_SOURCE_COLS = {"rainfall": "gauge_rain_mm", "rainfall_lag_1": "gauge_rain_lag1_mm",
                     "rainfall_roll_sum_3": "gauge_rain_prior3_mm", "rainfall_roll_sum_6": "gauge_rain_prior6_mm"}


def fetch_era5_monthly(points: pd.DataFrame, start: str, end: str, out: Path | None = None,
                       batch: int = 50) -> pd.DataFrame:
    """Monthly ERA5 precipitation (mm) per sample point; cached as CSV."""
    out = out or (C.RAW / f"era5_monthly_{C.AOI}.csv")
    if out.exists():
        return pd.read_csv(out, parse_dates=["date"])
    pts = points.drop_duplicates("point_id")[["point_id", "lon", "lat"]].reset_index(drop=True)
    frames = []
    for i in range(0, len(pts), batch):
        sub = pts.iloc[i:i + batch]
        params = {"latitude": ",".join(f"{v:.5f}" for v in sub.lat),
                  "longitude": ",".join(f"{v:.5f}" for v in sub.lon),
                  "start_date": start, "end_date": end, "daily": "precipitation_sum", "models": "era5",
                  "timezone": "Asia/Kolkata"}
        for attempt in range(4):
            r = requests.get(ARCHIVE_URL, params=params, headers=HEADERS, timeout=180)
            if r.status_code == 200:
                break
            time.sleep(20 * (attempt + 1))
        r.raise_for_status()
        js = r.json()
        js = js if isinstance(js, list) else [js]
        for pid, loc in zip(sub.point_id, js):
            d = pd.DataFrame({"date": pd.to_datetime(loc["daily"]["time"]),
                              "precip_mm": loc["daily"]["precipitation_sum"]})
            m = d.set_index("date")["precip_mm"].resample("MS").sum(min_count=25).rename("era5_precip_mm")
            frames.append(m.reset_index().assign(point_id=pid, era5_lat=loc["latitude"], era5_lon=loc["longitude"]))
    df = pd.concat(frames, ignore_index=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    return df


ERA5_DAILY = {"temperature_2m_mean": "Temp_Mean_C", "dew_point_2m_mean": "Dewpoint_Mean_C",
              "relative_humidity_2m_mean": "Relative_Humidity_Pct", "precipitation_sum": "Precip_Total_mm"}


def fetch_era5_weather(points: pd.DataFrame, start: str, end: str, out: Path | None = None,
                       batch: int = 50) -> pd.DataFrame:
    """Monthly ERA5 weather per point in the GEE table's columns (``C.WEATHER_COLS``); cached as CSV.

    Temperature, dewpoint and humidity are means of daily means; precipitation is the monthly sum (months with
    fewer than 25 days of precipitation data stay missing). Used with the Planetary Computer point table (Phase A), which has no
    weather of its own."""
    out = out or (C.RAW / f"era5_weather_monthly_{C.AOI}.csv")
    have = pd.read_csv(out, parse_dates=["date"]) if out.exists() else None
    if have is not None and have.date.min() <= pd.Timestamp(start):
        return have
    if have is not None:          # the cache starts later than asked (e.g. a 2018 label baseline): add the months before
        end = (have.date.min() - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    df = _fetch_era5_points(points, start, end, batch)
    if have is not None:
        df = pd.concat([df[df.date < have.date.min()], have], ignore_index=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + ".part")
    df.to_csv(tmp, index=False, float_format="%.4f")
    tmp.replace(out)
    return pd.read_csv(out, parse_dates=["date"]) if have is not None else df


def _fetch_era5_points(points: pd.DataFrame, start: str, end: str, batch: int) -> pd.DataFrame:
    pts = points.drop_duplicates("point_id")[["point_id", "lon", "lat"]].reset_index(drop=True)
    frames = []
    for i in range(0, len(pts), batch):
        sub = pts.iloc[i:i + batch]
        params = {"latitude": ",".join(f"{v:.5f}" for v in sub.lat),
                  "longitude": ",".join(f"{v:.5f}" for v in sub.lon),
                  "start_date": start, "end_date": end, "daily": ",".join(ERA5_DAILY), "models": "era5",
                  "timezone": "Asia/Kolkata"}
        for attempt in range(4):
            r = requests.get(ARCHIVE_URL, params=params, headers=HEADERS, timeout=180)
            if r.status_code == 200:
                break
            time.sleep(20 * (attempt + 1))
        r.raise_for_status()
        js = r.json()
        js = js if isinstance(js, list) else [js]
        for pid, loc in zip(sub.point_id, js):
            d = pd.DataFrame({k: loc["daily"][k] for k in ERA5_DAILY}, index=pd.to_datetime(loc["daily"]["time"]))
            m = d.drop(columns="precipitation_sum").resample("MS").mean()
            m["precipitation_sum"] = d["precipitation_sum"].resample("MS").sum(min_count=25)
            frames.append(m.rename(columns=ERA5_DAILY).rename_axis("date").reset_index().assign(point_id=pid))
    return pd.concat(frames, ignore_index=True)[["point_id", "date", *C.WEATHER_COLS]]


def require_rainfall_outputs(*paths: Path) -> None:
    """Fail with a clear message when the rainfall stage has not been run (it is the single rainfall source)."""
    missing = [p for p in (paths or (GAUGE_CSV, GAUGE_FEATURES_CSV)) if not Path(p).exists()]
    if missing:
        root = RAINFALL_OUT.parent.parent
        names = ", ".join(str(Path(p).relative_to(root)) if Path(p).is_relative_to(root) else str(p)
                          for p in missing)
        raise FileNotFoundError(f"{names} missing: run the rainfall stage first "
                                "(python pipeline/run_pipeline.py --stage rainfall)")


def load_gauge(location: str = "Sringeri", path: Path = GAUGE_CSV) -> pd.Series | None:
    if not Path(path).exists():
        return None
    g = pd.read_csv(path, parse_dates=["date"])
    g = g[g["location"].str.lower() == location.lower()]
    return g.set_index("date")["rainfall"].rename("gauge_mm")


def load_gauge_features(location: str | None = None, path: Path = GAUGE_FEATURES_CSV) -> pd.DataFrame | None:
    """Monthly WRD-SMS gauge features for one taluk from the rainfall pipeline (merged-pipeline link).

    Returns a frame indexed by first-of-month ``date`` with the ``gauge_*`` columns, or None when the
    rainfall pipeline has not been run or has no rows for this taluk. Missing months stay NaN (never 0).
    """
    location = location or C.TALUK_NAME
    if not Path(path).exists():
        return None
    g = pd.read_csv(path, parse_dates=["date"])
    g = g[g["location"].str.lower() == location.lower()]
    if g.empty:
        return None
    out = g.set_index("date")[list(GAUGE_SOURCE_COLS)].rename(columns=GAUGE_SOURCE_COLS)
    if "rainfall_missing" in g:
        out.loc[g.set_index("date")["rainfall_missing"].astype(bool), "gauge_rain_mm"] = np.nan
    return out.sort_index()


def monthly_rainfall(points_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Calendar-complete monthly rainfall table + agreement statistics vs the GEE values."""
    months = pd.date_range(points_df.date.min(), points_df.date.max(), freq="MS")
    era = fetch_era5_monthly(points_df, months[0].strftime("%Y-%m-%d"),
                             (months[-1] + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d"))
    era_m = era.groupby("date")["era5_precip_mm"].mean().reindex(months)
    gee = points_df.groupby("date")["Precip_Total_mm"].mean().reindex(months)
    n_obs = points_df.groupby("date").size().reindex(months).fillna(0).astype(int)
    gauge = load_gauge(C.TALUK_NAME)
    tab = pd.DataFrame({"era5_mm": era_m.round(1), "gee_era5_mm": gee.round(1), "n_s2_points": n_obs}, index=months)
    if gauge is not None:
        tab["gauge_wrd_sms_mm"] = gauge.reindex(months)
    tab.index.name = "date"
    both = tab.dropna(subset=["era5_mm", "gee_era5_mm"])
    stats = {"n_months_compared": int(len(both)),
             "pearson_r": float(both["era5_mm"].corr(both["gee_era5_mm"])) if len(both) > 2 else np.nan,
             "mean_abs_diff_mm": float((both["era5_mm"] - both["gee_era5_mm"]).abs().mean()) if len(both) else np.nan,
             "months_filled": [d.strftime("%Y-%m") for d in tab.index[tab["gee_era5_mm"].isna()]]}
    tab.reset_index().to_csv(C.TABLES / "monthly_rainfall_complete.csv", index=False)
    return tab, stats


def taluk_grid_points(taluk_wgs84, spacing_m: float = 5000.0) -> pd.DataFrame:
    """Regular grid of points inside the taluk (for AOIs without GEE sample points)."""
    import geopandas as gpd
    t = taluk_wgs84.to_crs(C.UTM)
    poly = t.union_all()
    x0, y0, x1, y1 = poly.bounds
    xs = np.arange(x0 + spacing_m / 2, x1, spacing_m)
    ys = np.arange(y0 + spacing_m / 2, y1, spacing_m)
    g = gpd.GeoDataFrame(geometry=gpd.points_from_xy(*[a.ravel() for a in np.meshgrid(xs, ys)]), crs=C.UTM)
    g = g[g.within(poly)].to_crs(C.WGS84).reset_index(drop=True)
    return pd.DataFrame({"point_id": [f"G{i:03d}" for i in range(len(g))], "lon": g.geometry.x, "lat": g.geometry.y})


def taluk_rainfall(taluk_wgs84, start: str = "2023-01-01", end: str = "2025-12-31") -> pd.DataFrame:
    """Calendar-complete monthly rainfall for a taluk: ERA5 mean over a 5 km grid + WRD-SMS gauge."""
    pts = taluk_grid_points(taluk_wgs84)
    era = fetch_era5_monthly(pts, start, end)
    months = pd.date_range(start, end, freq="MS")
    tab = pd.DataFrame({"era5_mm": era.groupby("date")["era5_precip_mm"].mean().reindex(months).round(1),
                        "n_grid_points": len(pts)}, index=months)
    gauge = load_gauge(C.TALUK_NAME)
    if gauge is not None:
        tab["gauge_wrd_sms_mm"] = gauge.reindex(months)
    tab.index.name = "date"
    tab.reset_index().to_csv(C.TABLES / "monthly_rainfall_complete.csv", index=False)
    return tab
