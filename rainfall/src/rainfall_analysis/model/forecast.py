"""One-month rainfall forecasts with an explicit, auditable information cutoff."""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from .core import FEATURES, TARGET, engineer_features, estimator

# Fixed before the combined experiment, not tuned on its future label year or
# copied from the rainfall pipeline's later 2026 holdout-selected parameters.
DEFAULT_PARAMS = {"n_estimators": 100, "max_depth": 3, "min_samples_leaf": 3,
                  "min_samples_split": 2}


def validate_history(history: pd.DataFrame, location: str) -> pd.DataFrame:
    required = {"location", "date", TARGET}
    if not required <= set(history):
        raise ValueError(f"Rainfall history requires {sorted(required)}")
    h = history.loc[history.location.eq(location), ["location", "date", TARGET]].copy()
    if h.empty:
        raise ValueError(f"No rainfall history for {location}")
    h["date"] = pd.to_datetime(h.date)
    if h.date.isna().any() or not h.date.eq(h.date.dt.to_period("M").dt.to_timestamp()).all():
        raise ValueError("Rainfall dates must be unique first-of-month timestamps")
    if h.date.duplicated().any():
        raise ValueError("Duplicate rainfall location-month keys")
    h[TARGET] = pd.to_numeric(h[TARGET], errors="raise")
    values = h[TARGET].dropna()
    if (values < 0).any() or not np.isfinite(values).all():
        raise ValueError("Observed rainfall must be finite and nonnegative, or missing")
    return h.sort_values("date").reset_index(drop=True)


def forecast_months(history: pd.DataFrame, location: str, dates,
                    *, min_history: int = 18, fitted: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """Fit before each target month, or reuse those frozen models at inference.

    No target-month or later observation enters fitting, imputation, or features.
    Missing targets stay missing. Forecasts never replace recorded observations.
    A dated observation is assumed available at the end of its month; the source
    workbooks do not provide actual publication/vintage timestamps.
    """
    if min_history < 2:
        raise ValueError("min_history must be at least 2")
    h = validate_history(history, location)
    targets = pd.DatetimeIndex(pd.to_datetime(list(dates))).sort_values()
    if targets.empty or targets.has_duplicates or targets.hasnans or not targets.is_month_start.all():
        raise ValueError("Forecast months must be nonempty, unique first-of-month dates")
    records, models = [], {}
    for date in targets:
        # Truncate BEFORE calendar construction or feature engineering.
        past = h[h.date < date].copy()
        observed = past.dropna(subset=[TARGET])
        if len(observed) < min_history:
            raise ValueError(f"{location} {date:%Y-%m}: only {len(observed)} prior observations; "
                             f"at least {min_history} required")
        calendar = pd.date_range(past.date.min(), date, freq="MS")
        frame = past.set_index("date").reindex(calendar).rename_axis("date").reset_index()
        frame["location"] = location
        features = engineer_features(frame)
        train = features[(features.date < date) & features[TARGET].notna()]
        row = features.loc[features.date.eq(date), FEATURES]
        key = date.strftime("%Y-%m-%d")
        if fitted is None:
            model = estimator("RandomForest", dict(DEFAULT_PARAMS))
            model.fit(train[FEATURES], train[TARGET])
            fingerprint = hashlib.sha256(pd.util.hash_pandas_object(
                train[["date", TARGET] + FEATURES], index=False).values.tobytes()).hexdigest()
            bundle = {"model": model, "location": location, "target_date": key,
                      "training_end": observed.date.max().strftime("%Y-%m-%d"),
                      "n_train": len(train), "training_sha256": fingerprint,
                      "features": list(FEATURES), "params": dict(DEFAULT_PARAMS)}
        else:
            if key not in fitted:
                raise ValueError(f"Bundle has no rainfall model for {key}; retrain for a new period")
            bundle = fitted[key]
            if (bundle["location"] != location or bundle["target_date"] != key
                    or pd.Timestamp(bundle["training_end"]) >= date
                    or bundle["features"] != FEATURES):
                raise ValueError("Rainfall bundle has an invalid location, feature schema or time cutoff")
            model = bundle["model"]
        prediction = float(model.predict(row)[0])
        if not np.isfinite(prediction) or prediction < 0:
            raise ValueError("Rainfall model produced an invalid prediction")
        last = observed.date.max()
        records.append({"location": location, "date": date,
                        "issued_at": date - pd.Timedelta(days=1),
                        "predicted_rainfall_mm": prediction,
                        "model_training_end": bundle["training_end"],
                        "n_train": bundle["n_train"], "latest_observation": last,
                        "months_since_observation": (date.year-last.year)*12 + date.month-last.month,
                        "missing_input_features": int(row.isna().sum(axis=1).iloc[0]),
                        "training_sha256": bundle["training_sha256"]})
        models[key] = bundle
    return pd.DataFrame(records), models
