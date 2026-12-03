"""Connect historical rainfall forecasts to the point-level YLD classifier.

The available label is one 2025 outcome per point. We therefore summarize
2023/2024 monthly rain/vegetation co-variation rather than pretend that the
taluk-wide forecast is a different local measurement at every point.
"""
from __future__ import annotations

from dataclasses import dataclass

import joblib
import numpy as np
import pandas as pd

from . import config as C
from .features import classification_features, clean, season_summary

YEARS = (C.BASELINE_YEAR, C.MID_YEAR)
INDICES = ("NDRE", "NDMI", "NDVI")
CUTOFF = pd.Timestamp(C.MID_YEAR, max(C.DRY_MONTHS), 1)
AS_OF = CUTOFF + pd.offsets.MonthEnd(0)
S1_COVARIATES = {"S1VH": "s1_vh_db", "S1VHVV": "s1_vh_vv_db"}


@dataclass(frozen=True)
class Window:
    """Months whose rainfall forecasts enter the fused features, and the matching information cutoff.

    ``dry`` is the published setting (Jan-Apr 2023/2024, cutoff 2024-04-30). ``dry+monsoon`` adds Jun-Sep
    2023/2024, when ~86% of Sringeri's rain falls but optical data are mostly cloud; there, only the
    all-weather Sentinel-1 radar is linked with rain. Sentinel-2 features always keep the dry cutoff, so the
    Sentinel-2 part of the baseline is identical in both windows."""
    name: str
    months: tuple
    cutoff: pd.Timestamp

    @property
    def as_of(self) -> pd.Timestamp:
        return self.cutoff + pd.offsets.MonthEnd(0)

    @property
    def monsoon(self) -> bool:
        return any(m in C.MONSOON_MONTHS for m in self.months)


WINDOWS = {"dry": Window("dry", tuple(C.DRY_MONTHS), CUTOFF),
           "dry+monsoon": Window("dry+monsoon", tuple(C.DRY_MONTHS) + tuple(C.MONSOON_MONTHS),
                                 pd.Timestamp(C.MID_YEAR, max(C.MONSOON_MONTHS), 1))}
for _w in WINDOWS.values():  # every predictor must exist before the first label month
    assert _w.as_of < pd.Timestamp(C.FINAL_YEAR, 1, 1), _w


def forecast_dates(window: Window | str = "dry") -> pd.DatetimeIndex:
    w = WINDOWS[window] if isinstance(window, str) else window
    return pd.DatetimeIndex([pd.Timestamp(y, m, 1) for y in YEARS for m in w.months])


def _cov(values: pd.DataFrame, col: str, rain: str = "predicted_rainfall_mm") -> tuple[float, float] | None:
    """(mean, covariance with rain/100) over months with both values; None with fewer than three."""
    valid = values[[col, rain]].dropna()
    if len(valid) < 3:
        return None
    x = valid[col].to_numpy(dtype=float)
    r = valid[rain].to_numpy(dtype=float) / 100.0
    return float(x.mean()), float(np.mean((x - x.mean()) * (r - r.mean())))


def _sensor_rain_features(table: pd.DataFrame, forecasts: pd.DataFrame, columns: dict, months, cutoff,
                          prefix: str, ids) -> tuple[dict, dict]:
    """Baseline (monthly means, coverage) and fused-only (rain_cov) columns of a point-month sensor table."""
    t = table.copy()
    t["date"] = pd.to_datetime(t["date"]).dt.to_period("M").dt.to_timestamp()
    t = t[(t.date <= cutoff) & t.date.dt.year.isin(YEARS) & t.date.dt.month.isin(months)]
    t = t.merge(forecasts[["date", "predicted_rainfall_mm"]], on="date", how="left", validate="many_to_one")
    base, fused = {}, {}
    for year in YEARS:
        part = t[t.date.dt.year.eq(year)]
        first = next(iter(columns.values()))
        base[f"{prefix}_months_{year}"] = part.dropna(subset=[first]).groupby("point_id").size() \
            .reindex(ids, fill_value=0)
        for tag, col in columns.items():
            mean, cov = {}, {}
            for pid, g in part.groupby("point_id"):
                res = _cov(g, col)
                if res is not None:
                    mean[pid], cov[pid] = res
            base[f"monthly_mean_{tag}_{year}"] = pd.Series(mean, dtype=float).reindex(ids)
            fused[f"rain_cov_{tag}_{year}"] = pd.Series(cov, dtype=float).reindex(ids)
    return base, fused


def validate_points(points: pd.DataFrame) -> pd.DataFrame:
    required = {"point_id", "date", "lon", "lat", *C.POINT_BANDS, *C.WEATHER_COLS}
    if not required <= set(points):
        raise ValueError(f"Missing satellite columns: {sorted(required - set(points))}")
    p = points.copy()
    p["date"] = pd.to_datetime(p.date)
    if p.date.isna().any() or not p.date.eq(p.date.dt.to_period("M").dt.to_timestamp()).all():
        raise ValueError("Satellite dates must be first-of-month timestamps")
    if p.point_id.isna().any() or p.duplicated(["point_id", "date"]).any():
        raise ValueError("Duplicate or missing satellite point-month keys")
    if not np.isfinite(p[["lon", "lat"]].to_numpy(dtype=float)).all():
        raise ValueError("Satellite coordinates must be finite")
    if (p.groupby("point_id")[["lon", "lat"]].nunique() > 1).any().any():
        raise ValueError("A point_id cannot refer to changing coordinates")
    p["year"], p["month"] = p.date.dt.year, p.date.dt.month
    return p


def restrict_to_boundary(points: pd.DataFrame, boundary) -> tuple[pd.DataFrame, int]:
    """Keep only points actually inside the source taluk, without a buffer."""
    import geopandas as gpd
    pts = points.drop_duplicates("point_id")[["point_id", "lon", "lat"]]
    g = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84)
    poly = boundary.to_crs(C.WGS84).union_all()
    ids = set(g.loc[g.within(poly), "point_id"])
    if not ids:
        raise ValueError("No satellite points fall inside the rainfall source taluk")
    return points[points.point_id.isin(ids)].copy(), len(pts) - len(ids)


def build_features(points: pd.DataFrame, forecasts: pd.DataFrame, location: str = "Sringeri",
                   *, oracle: bool = False, window: Window | str = "dry", s1_monthly: pd.DataFrame | None = None,
                   lst_monthly: pd.DataFrame | None = None) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return paired baseline/fused feature tables and monthly audit rows.

    ``oracle=True`` is only for the robustness experiment that feeds same-month *observed* rainfall
    instead of forecasts: such values may be missing and are not issued before their month, so the
    missing-value and information-cutoff checks on the rainfall column are skipped by design. The
    result is an upper bound, never a deployable model.

    Both variants get the same satellite means and coverage counts. Only the
    fused variant gets rain/vegetation covariances, so any difference cannot be
    attributed merely to adding mean vegetation values to the median baseline.
    All predictor cleaning is restricted to the information available by AS_OF.

    Multi-sensor extension (defaults reproduce the published tables exactly):
    ``window="dry+monsoon"`` also needs forecasts for Jun-Sep 2023/2024 and ``s1_monthly`` (the Sentinel-1
    point-month table): the baseline gains monsoon S1 monthly means and coverage counts, the fused variant
    rain_cov_S1VH/S1VHVV. ``lst_monthly`` (Sentinel-3 LST point-month table) adds dry-season LST means to
    both variants and rain_cov_LST to the fused one. Baseline and fused share every non-rain column.
    """
    w = WINDOWS[window] if isinstance(window, str) else window
    p = validate_points(points)
    p = p[p.date <= CUTOFF].copy()
    if p.empty:
        raise ValueError(f"No satellite history available by {AS_OF:%Y-%m-%d}")
    d = clean(p)
    f = forecasts.copy()
    required = {"date", "location", "issued_at", "model_training_end", "predicted_rainfall_mm"}
    if not required <= set(f):
        raise ValueError(f"Forecast audit table requires {sorted(required)}")
    for name in ("date", "issued_at", "model_training_end"):
        f[name] = pd.to_datetime(f[name])
    checked = [c for c in required if not (oracle and c == "predicted_rainfall_mm")]
    if f[checked].isna().any().any():
        raise ValueError("Forecast audit contains missing values")
    if not f.location.eq(location).all() or f.date.duplicated().any():
        raise ValueError("Forecasts must contain one location and unique monthly keys")
    if set(f.date) != set(forecast_dates(w)):
        raise ValueError(f"Forecast months do not match the 2023/2024 {w.name} window")
    if not oracle and not ((f.model_training_end < f.date) & (f.issued_at < f.date)
                           & (f.model_training_end <= f.issued_at)).all():
        raise ValueError("Forecasts contain a future training observation or invalid issue date")
    rain = f.predicted_rainfall_mm.to_numpy(dtype=float)
    if w.monsoon and s1_monthly is None:
        raise ValueError("The dry+monsoon window needs the Sentinel-1 point-month table (run the s1 step)")
    if oracle:
        rain = rain[~np.isnan(rain)]
    if not np.isfinite(rain).all() or (rain < 0).any():
        raise ValueError("Forecast rainfall must be finite and nonnegative")
    monthly = d[d.year.isin(YEARS) & d.month.isin(C.DRY_MONTHS) & ~d.qa_contaminated]
    monthly = monthly.merge(f[f.date.dt.month.isin(C.DRY_MONTHS)], on="date", how="left", validate="many_to_one")
    baseline = classification_features(d)
    additions, coverage = {}, {}
    for year in YEARS:
        part = monthly[monthly.year.eq(year)]
        coverage[f"satellite_months_{year}"] = part.groupby("point_id").size()
        for ix in INDICES:
            mean, cov = {}, {}
            for pid, g in part.groupby("point_id"):
                valid = g[[ix, "predicted_rainfall_mm"]].dropna()
                # At least three of the four months, never a fabricated slope
                # from one observation. Missing summaries are fold-imputed.
                if len(valid) >= 3:
                    x = valid[ix].to_numpy(dtype=float)
                    r = valid.predicted_rainfall_mm.to_numpy(dtype=float) / 100.0
                    mean[pid] = float(x.mean())
                    cov[pid] = float(np.mean((x - x.mean()) * (r - r.mean())))
            baseline[f"monthly_mean_{ix}_{year}"] = pd.Series(mean, dtype=float)
            additions[f"rain_cov_{ix}_{year}"] = pd.Series(cov, dtype=float)
    for name, values in coverage.items():
        baseline[name] = values.reindex(baseline.index, fill_value=0)
    ids = baseline.index
    if lst_monthly is not None:  # R2: dry-season LST in both variants, its rain covariance in the fused one
        b, a = _sensor_rain_features(lst_monthly, f, {"LST": "lst_day_mean_c"}, C.DRY_MONTHS, CUTOFF, "lst", ids)
        for k, v in b.items():
            baseline[k] = v
        additions.update(a)
    if w.monsoon:  # R1: monsoon radar x rain (Sentinel-1 sees through monsoon cloud)
        b, a = _sensor_rain_features(s1_monthly, f, S1_COVARIATES, C.MONSOON_MONTHS, w.cutoff, "s1", ids)
        for k, v in b.items():
            baseline[k] = v
        additions.update(a)
    fused = baseline.join(pd.DataFrame(additions).reindex(ids), how="left")
    if fused.filter(like="rain_cov_").notna().sum().sum() == 0:
        raise ValueError("No usable paired rainfall/satellite history (need >=3 months in a season)")
    return baseline, fused, monthly


def check_bundle(b: dict, *, rain_source: str = "forecast", s1_monthly=None, lst_monthly=None) -> Window:
    """Validate a combined bundle against this implementation and the inputs supplied; return its window.

    schema_version 1 (published): dry window, gauge forecasts, Sentinel-2 only. schema_version 2 (multi-sensor
    extension) records window, rain source, as-of date and sensor set, and any mismatch is rejected."""
    ver = b.get("schema_version")
    if b.get("kind") != "rainfall_yld_fusion" or ver not in (1, 2):
        raise ValueError("Not a supported combined rainfall/YLD bundle")
    if ver == 1:
        if b["feature_as_of"] != AS_OF.strftime("%Y-%m-%d"):
            raise ValueError("Bundle feature period differs from this implementation")
        if rain_source != "forecast":
            raise ValueError("A schema 1 bundle was trained on gauge forecasts; rain_source must be 'forecast'")
        return WINDOWS["dry"]
    w = WINDOWS.get(b.get("window"))
    if w is None or b.get("feature_as_of") != w.as_of.strftime("%Y-%m-%d"):
        raise ValueError(f"Bundle window/as-of ({b.get('window')}, {b.get('feature_as_of')}) is not supported")
    if b.get("rain_source") != rain_source:
        raise ValueError(f"Bundle was trained with rain source {b.get('rain_source')!r}, not {rain_source!r}")
    sensors = tuple(b.get("sensors", ("s2",)))
    if w.monsoon and s1_monthly is None:
        raise ValueError("This bundle needs the Sentinel-1 point-month table (s1_monthly)")
    if "lst" in sensors and lst_monthly is None:
        raise ValueError("This bundle needs the Sentinel-3 LST point-month table (lst_monthly)")
    return w


def predict_combined(bundle_path, points: pd.DataFrame, rainfall: pd.DataFrame, *, rain_source: str = "forecast",
                     s1_monthly: pd.DataFrame | None = None, lst_monthly: pd.DataFrame | None = None) -> pd.DataFrame:
    """Run both saved stages for new locations in the same trained time window.

    A later time window requires retraining and later outcome labels. This is
    not an unconstrained current-month diagnosis API. ``rainfall`` is the monthly history the bundle's
    rainfall models were trained on (gauge, or taluk-mean ERA5 for rain_source="era5").
    """
    from rainfall_analysis.model.forecast import forecast_months
    b = joblib.load(bundle_path)
    w = check_bundle(b, rain_source=rain_source, s1_monthly=s1_monthly, lst_monthly=lst_monthly)
    import geopandas as gpd
    from shapely import wkb
    boundary = gpd.GeoDataFrame(geometry=[wkb.loads(bytes.fromhex(b["boundary_wkb"]))], crs=C.WGS84)
    points = validate_points(points)
    points, excluded = restrict_to_boundary(points, boundary)
    forecasts, _ = forecast_months(rainfall, b["location"], forecast_dates(w), fitted=b["rainfall_models"])
    _, X, _ = build_features(points, forecasts, b["location"], window=w, s1_monthly=s1_monthly,
                             lst_monthly=lst_monthly if "lst" in b.get("sensors", ()) else None)
    if not set(b["features"]) <= set(X):
        raise ValueError("Combined feature schema mismatch")
    coords = points.drop_duplicates("point_id").set_index("point_id")[["lon", "lat"]]
    result = coords.reindex(X.index).copy()
    enough = X[[f"satellite_months_{y}" for y in YEARS]].ge(3).all(axis=1)
    # Use the same baseline season as label construction, not the narrower
    # Jan-Apr predictor composite. Its entire 2023 season is available by AS_OF.
    past = clean(points[points.date <= CUTOFF])
    canopy = season_summary(past, C.BASELINE_YEAR)["NDVI"].reindex(X.index).ge(C.CANOPY_NDVI_MIN)
    eligible = enough & canopy
    result["prediction_status"] = np.where(~enough, "insufficient_history",
                                           np.where(~canopy, "non_canopy", "scored"))
    for name, model in b["classifiers"].items():
        result[f"{name}_prob_atrisk"] = np.nan
        result[f"{name}_class"] = "Not scored"
        if eligible.any():
            usable = X.loc[eligible, b["features"]]
            prob = model.predict_proba(usable)[:, list(model.classes_).index(1)]
            result.loc[eligible, f"{name}_prob_atrisk"] = prob
            result.loc[eligible, f"{name}_class"] = np.where(model.predict(usable) == 1, "At-risk", "Healthy")
    result["feature_as_of"] = b["feature_as_of"]
    result["label_year"] = b["label_year"]
    result["label_source"] = b["label_source"]
    result.attrs["outside_taluk_excluded"] = excluded
    return result.rename_axis("point_id").reset_index()


# ----------------------------------------------------------------------------- rain sources
def era5_history(location: str, taluk_wgs84, start: str = "2021-01-01", end: str = "2025-12-31") -> pd.DataFrame:
    """Taluk-mean ERA5 monthly precipitation as a rainfall history (location, date, rainfall).

    ERA5 is a reanalysis released within days of each month, so every value used by a forecast for month m
    was available before m: the information cutoff of forecast_months still holds. Cached in its own file
    (``era5_monthly_<aoi>_2021.csv``) so the published 2023+ point cache is never touched. Network only on
    the first call."""
    from .weather import fetch_era5_monthly, taluk_grid_points
    pts = taluk_grid_points(taluk_wgs84)
    era = fetch_era5_monthly(pts, start, end, out=C.RAW / f"era5_monthly_{C.AOI}_{start[:4]}.csv")
    m = era.groupby("date")["era5_precip_mm"].mean()
    return pd.DataFrame({"location": location, "date": pd.to_datetime(m.index), "rainfall": m.values})


def forecast_coverage(forecasts: pd.DataFrame, history: pd.DataFrame, location: str) -> pd.DataFrame:
    """Per forecast month: usable or not, lag inputs missing, months since the last observation, and whether
    the target month itself falls in a gap of the observed record (the 2023 gauge gap)."""
    loc = history[history.location.eq(location)]
    h = loc.set_index(pd.to_datetime(loc.date))["rainfall"]
    f = forecasts.copy()
    f["date"] = pd.to_datetime(f["date"])
    f["target_observed"] = f["date"].map(h).notna()
    f["usable"] = f["predicted_rainfall_mm"].notna() & np.isfinite(f["predicted_rainfall_mm"].astype(float))
    f["all_lag_inputs_present"] = f["missing_input_features"].eq(0)
    cols = ["date", "usable", "all_lag_inputs_present", "missing_input_features", "months_since_observation",
            "n_train", "model_training_end", "target_observed", "predicted_rainfall_mm"]
    return f[[c for c in cols if c in f]]
