"""Cleaning and feature engineering for the point-month table."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from .indices import POINT_INDICES, point_indices

SPECTRAL = C.POINT_BANDS + POINT_INDICES
CONTAMINATION_DROP = 0.30  # NDVI this far below the point's own median => cloud/haze residue


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Add all point indices and a cloud-residue flag; rows are never deleted here."""
    out = point_indices(df.drop(columns=[c for c in C.PDF_INDEX_COLS if c in df.columns]))
    med = out.groupby("point_id")["NDVI"].transform("median")
    out["qa_contaminated"] = (out["NDVI"] < med - CONTAMINATION_DROP) | (out["NDVI"] < 0)
    out["in_label_season"] = out["month"].isin(C.LABEL_SEASON_MONTHS)
    return out


def season_summary(df: pd.DataFrame, year: int, months=C.LABEL_SEASON_MONTHS) -> pd.DataFrame:
    """Per-point medians of spectral features and mean weather over a year's dry months."""
    sel = df[(df.year == year) & df.month.isin(months) & ~df.qa_contaminated]
    spec = sel.groupby("point_id")[SPECTRAL].median()
    wx = sel.groupby("point_id")[C.WEATHER_COLS].mean()
    n = sel.groupby("point_id").size().rename("n_obs")
    return spec.join(wx).join(n)


def classification_features(df: pd.DataFrame) -> pd.DataFrame:
    """Early-warning features per point using ONLY 2023 and 2024 observations.

    Columns: <feature>_2023, <feature>_2024 and d<feature> (2024 - 2023) for indices,
    plus mean weather for both years. 2025 is reserved for the label.
    The season is Jan-Apr (C.DRY_MONTHS), identical to the Sentinel-2 composites, so the
    same feature definitions can be computed per pixel for the wall-to-wall map.
    """
    s23 = season_summary(df, C.BASELINE_YEAR, months=C.DRY_MONTHS)
    s24 = season_summary(df, C.MID_YEAR, months=C.DRY_MONTHS)
    feats = []
    for s, yr in ((s23, C.BASELINE_YEAR), (s24, C.MID_YEAR)):
        f = s[SPECTRAL + C.WEATHER_COLS].add_suffix(f"_{yr}")
        feats.append(f)
    out = pd.concat(feats, axis=1)
    for ix in POINT_INDICES:
        out[f"d{ix}_{C.BASELINE_YEAR % 100:02d}_{C.MID_YEAR % 100:02d}"] = s24[ix] - s23[ix]
    out.attrs["years_used"] = [C.BASELINE_YEAR, C.MID_YEAR]
    return out


def regression_frame(df: pd.DataFrame, max_gap: int = C.NEXT_MONTH_MAX_GAP,
                     gauge: pd.DataFrame | None = None, monthly: dict[str, pd.DataFrame] | None = None) -> pd.DataFrame:
    """One row per point-month: features at month t, target NDRE at the next observation (<= max_gap months).

    gauge: optional monthly WRD-SMS rain-gauge features from the rainfall pipeline
    (``weather.load_gauge_features``), joined on the ORIGIN month t only, never the target month.
    monthly: optional extra-sensor point-month tables (multi-sensor extension), e.g. {"s1": table with
    point_id, date and the columns in ``SENSOR_MONTH_FEATURES["s1"]``}, also joined on the origin month only.
    The target stays Sentinel-2 NDRE.
    """
    d = df[~df.qa_contaminated].sort_values(["point_id", "date"]).copy()
    d["mnum"] = d["date"].dt.year * 12 + d["date"].dt.month
    g = d.groupby("point_id")
    d["target_NDRE"] = g["NDRE"].shift(-1)
    d["target_date"] = g["date"].shift(-1)
    d["gap_ahead"] = g["mnum"].shift(-1) - d["mnum"]
    d["NDRE_lag1"] = g["NDRE"].shift(1)
    d["NDVI_lag1"] = g["NDVI"].shift(1)
    d["gap_behind"] = d["mnum"] - g["mnum"].shift(1)
    d.loc[d["gap_behind"] > max_gap, ["NDRE_lag1", "NDVI_lag1"]] = np.nan
    d["month_sin"] = np.sin(2 * np.pi * d["month"] / 12)
    d["month_cos"] = np.cos(2 * np.pi * d["month"] / 12)
    # Weather of the target month (known at forecast time from forecasts/reanalysis) is NOT used;
    # only month-t weather is a predictor.
    d = d[d["gap_ahead"].between(1, max_gap)].reset_index(drop=True)
    if gauge is not None:
        month = d["date"].dt.to_period("M").dt.to_timestamp()
        g = gauge.copy()
        g.index = pd.DatetimeIndex(g.index).to_period("M").to_timestamp()
        for col in GAUGE_FEATURES:
            d[col] = month.map(g[col]) if col in g else np.nan
    for sensor, tab in (monthly or {}).items():
        cols = SENSOR_MONTH_FEATURES[sensor]
        m = tab.assign(date=pd.to_datetime(tab["date"]).dt.to_period("M").dt.to_timestamp())
        if m.duplicated(["point_id", "date"]).any():
            raise ValueError(f"{sensor} monthly table has duplicate point-month keys")
        origin = d[["point_id"]].assign(date=d["date"].dt.to_period("M").dt.to_timestamp())
        joined = origin.merge(m[["point_id", "date", *cols]], on=["point_id", "date"], how="left")
        for c in cols:
            d[c] = joined[c].values
    return d


REGRESSION_FEATURES = SPECTRAL + C.WEATHER_COLS + ["NDRE_lag1", "NDVI_lag1", "month_sin", "month_cos", "gap_ahead"]
GAUGE_FEATURES = ["gauge_rain_mm", "gauge_rain_lag1_mm", "gauge_rain_prior3_mm", "gauge_rain_prior6_mm"]
# month-t extra-sensor predictors of the next-month NDRE regression (multi-sensor extension)
SENSOR_MONTH_FEATURES = {"s1": ["s1_vh_db", "s1_vh_vv_db", "s1_rvi"],
                         "lst": ["lst_day_mean_c", "lst_day_max_c"]}


def regression_features(use_gauge: bool = False) -> list[str]:
    """Regression predictors; with use_gauge the rainfall-pipeline gauge features are appended."""
    return REGRESSION_FEATURES + (GAUGE_FEATURES if use_gauge else [])
