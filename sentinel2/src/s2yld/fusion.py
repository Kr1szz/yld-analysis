"""Connect historical rainfall forecasts to the point-level YLD classifier.

The available label is one 2025 outcome per point. We therefore summarize
2023/2024 monthly rain/vegetation co-variation rather than pretend that the
taluk-wide forecast is a different local measurement at every point.
"""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd

from . import config as C
from .features import classification_features, clean, season_summary

YEARS = (C.BASELINE_YEAR, C.MID_YEAR)
INDICES = ("NDRE", "NDMI", "NDVI")
CUTOFF = pd.Timestamp(C.MID_YEAR, max(C.DRY_MONTHS), 1)
AS_OF = CUTOFF + pd.offsets.MonthEnd(0)


def forecast_dates() -> pd.DatetimeIndex:
    return pd.DatetimeIndex([pd.Timestamp(y, m, 1) for y in YEARS for m in C.DRY_MONTHS])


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
                   *, oracle: bool = False) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return paired baseline/fused feature tables and monthly audit rows.

    ``oracle=True`` is only for the robustness experiment that feeds same-month *observed* rainfall
    instead of forecasts: such values may be missing and are not issued before their month, so the
    missing-value and information-cutoff checks on the rainfall column are skipped by design. The
    result is an upper bound, never a deployable model.

    Both variants get the same satellite means and coverage counts. Only the
    fused variant gets rain/vegetation covariances, so any difference cannot be
    attributed merely to adding mean vegetation values to the median baseline.
    All predictor cleaning is restricted to the information available by AS_OF.
    """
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
    if set(f.date) != set(forecast_dates()):
        raise ValueError("Forecast months do not match the trained 2023/2024 dry-season window")
    if not oracle and not ((f.model_training_end < f.date) & (f.issued_at < f.date)
                           & (f.model_training_end <= f.issued_at)).all():
        raise ValueError("Forecasts contain a future training observation or invalid issue date")
    rain = f.predicted_rainfall_mm.to_numpy(dtype=float)
    if oracle:
        rain = rain[~np.isnan(rain)]
    if not np.isfinite(rain).all() or (rain < 0).any():
        raise ValueError("Forecast rainfall must be finite and nonnegative")
    monthly = d[d.year.isin(YEARS) & d.month.isin(C.DRY_MONTHS) & ~d.qa_contaminated]
    monthly = monthly.merge(f, on="date", how="left", validate="many_to_one")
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
    fused = baseline.join(pd.DataFrame(additions), how="left")
    if fused.filter(like="rain_cov_").notna().sum().sum() == 0:
        raise ValueError("No usable paired rainfall/satellite history (need >=3 months in a season)")
    return baseline, fused, monthly


def predict_combined(bundle_path, points: pd.DataFrame, rainfall: pd.DataFrame) -> pd.DataFrame:
    """Run both saved stages for new locations in the same trained time window.

    A later time window requires retraining and later outcome labels. This is
    not an unconstrained current-month diagnosis API.
    """
    from rainfall_analysis.model.forecast import forecast_months
    b = joblib.load(bundle_path)
    if b.get("kind") != "rainfall_yld_fusion" or b.get("schema_version") != 1:
        raise ValueError("Not a supported combined rainfall/YLD bundle")
    if b["feature_as_of"] != AS_OF.strftime("%Y-%m-%d"):
        raise ValueError("Bundle feature period differs from this implementation")
    import geopandas as gpd
    from shapely import wkb
    boundary = gpd.GeoDataFrame(geometry=[wkb.loads(bytes.fromhex(b["boundary_wkb"]))], crs=C.WGS84)
    points = validate_points(points)
    points, excluded = restrict_to_boundary(points, boundary)
    forecasts, _ = forecast_months(rainfall, b["location"], forecast_dates(), fitted=b["rainfall_models"])
    _, X, _ = build_features(points, forecasts, b["location"])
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
