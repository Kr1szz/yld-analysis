"""Shared workbook cleaning, calendar features and rainfall estimators.

Both the original analysis and the combined YLD pipeline use these definitions.
This module has no plotting or report-generation side effects.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import ParameterGrid
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVR

ROOT = Path(__file__).resolve().parents[3]  # the rainfall/ project folder (src/rainfall_analysis/model/core.py)
DATA_DIR = ROOT / "data" / "raw"
SEED = 42
MONTHS = {m.lower(): i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
FEATURES = ["month_sin", "month_cos", "rainfall_lag_1", "rainfall_lag_2",
            "rainfall_lag_3", "rainfall_lag_6", "rainfall_lag_12",
            "rainfall_roll_mean_3", "rainfall_roll_mean_6"]
ACCUMULATION_FEATURES = ["rainfall_roll_sum_3", "rainfall_roll_sum_6"]
TARGET = "rainfall"
UNIT = "mm"
UNIT_SOURCE = "https://kwris.aciwrm.org/RainfallAnalytics.aspx"


def normalize_name(value: Any) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(value).strip().lower()).strip("_")


def load_workbook(path: Path, location: str) -> pd.DataFrame:
    """Read the observed Year x month report without converting blanks to zero."""
    raw = pd.read_excel(path, sheet_name=0, header=None, dtype=object)
    header_row = next((i for i, row in raw.iterrows()
                       if str(row.iloc[0]).strip().lower() == "year"), None)
    if header_row is None:
        raise ValueError(f"Could not find a Year header in {path.name}")
    headers = [normalize_name(v) for v in raw.iloc[header_row].tolist()]
    table = raw.iloc[header_row + 1:].copy()
    table.columns = headers
    if "year" not in table:
        raise ValueError(f"No year column in {path.name}")
    records: list[dict[str, Any]] = []
    for _, row in table.iterrows():
        try:
            year = int(float(row["year"]))
        except (TypeError, ValueError):
            continue
        for month_name, month in MONTHS.items():
            col = next((c for c in headers if c == month_name), None)
            if col is None:
                continue
            cell = row[col]
            if pd.isna(cell) or not str(cell).strip():
                value = np.nan
            else:
                try:
                    value = float(cell)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Non-numeric rainfall cell {path.name}, row={row.name + 1}, column={col}: {cell!r}") from exc
            records.append({"location": location, "date": pd.Timestamp(year, month, 1),
                            TARGET: value, "source_file": path.name})
    return pd.DataFrame(records)


def load_all() -> tuple[pd.DataFrame, dict[str, str]]:
    files = {"Sringeri": next(DATA_DIR.glob("*03_04_16*.xlsx")),
             "Sulya": next(DATA_DIR.glob("*03_05_01*.xlsx"))}
    frames = [load_workbook(path, location) for location, path in files.items()]
    return pd.concat(frames, ignore_index=True), {k: v.name for k, v in files.items()}


def prepare(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Resolve only identical duplicate-month values, then reindex full calendars."""
    df = raw.copy()
    df["date"] = pd.to_datetime(df["date"]).dt.to_period("M").dt.to_timestamp()
    duplicate_groups = df[df.duplicated(["location", "date"], keep=False)]
    conflicts = []
    for (loc, date), group in duplicate_groups.groupby(["location", "date"]):
        vals = group[TARGET].dropna().unique()
        if len(vals) > 1:
            conflicts.append({"location": loc, "date": date.strftime("%Y-%m-%d"),
                              "values": vals.tolist()})
    if conflicts:
        raise ValueError(f"Conflicting duplicate months require source review: {conflicts}")
    duplicates_count = int(df.duplicated(["location", "date"]).sum())
    duplicate_counts = {loc: int(group.duplicated("date").sum())
                        for loc, group in df.groupby("location")}
    # A duplicate group with one distinct nonmissing value is unambiguous; carry it
    # forward even when the first copy was blank. Conflicting values fail above.
    for (_, _), group in duplicate_groups.groupby(["location", "date"]):
        nonmissing = group[TARGET].dropna().unique()
        if len(nonmissing) == 1:
            df.loc[group.index[0], TARGET] = nonmissing[0]
    df = df.drop_duplicates(["location", "date"], keep="first")
    if (df[TARGET].dropna() < 0).any():
        bad = df.loc[df[TARGET] < 0, ["location", "date", TARGET]]
        raise ValueError(f"Negative rainfall values require review: {bad.to_dict('records')}")
    parts = []
    for location, group in df.groupby("location"):
        group = group.sort_values("date").set_index("date")
        full = pd.date_range(group.index.min(), group.index.max(), freq="MS")
        group = group.reindex(full)
        group.index.name = "date"
        group["location"] = location
        parts.append(group.reset_index())
    clean = pd.concat(parts, ignore_index=True).sort_values(["location", "date"]).reset_index(drop=True)
    clean["rainfall_observed"] = clean[TARGET].notna()
    clean["rainfall_unit"] = UNIT
    report: dict[str, Any] = {
        "units": "Millimetres (mm), confirmed from the Karnataka WRIS Rainfall Analytics page: its data-source selector includes WRD-SMS and the rainfall measures are labelled mm. The Excel exports do not repeat the unit in their headers; the values are already in mm and are not converted.",
        "unit_source": UNIT_SOURCE,
        "unit_source_accessed": "2026-10-20",
        "source_data_status": "The WRIS page marks data provisional and subject to revision.",
        "duplicate_rows_removed": duplicates_count,
        "conflicting_duplicate_months": conflicts,
        "negative_values": [],
        "locations": {},
        "assumptions": ["Workbook month values are interpreted as monthly totals.",
                        "Blank Excel cells remain missing; recorded 0 values remain zero.",
                        "No interpolation or target imputation is performed.",
                        "The latest-month values may be incomplete; the workbook does not document reporting cut-off."]}
    for loc, group in clean.groupby("location"):
        missing = group.loc[group[TARGET].isna(), "date"]
        vals = group[TARGET].dropna()
        report["locations"][loc] = {
            "coverage_start": group.date.min().strftime("%Y-%m-%d"),
            "coverage_end": group.date.max().strftime("%Y-%m-%d"),
            "first_observed_month": group.loc[group[TARGET].notna(), "date"].min().strftime("%Y-%m-%d"),
            "last_observed_month": group.loc[group[TARGET].notna(), "date"].max().strftime("%Y-%m-%d"),
            "calendar_months": int(len(group)), "valid_observations": int(vals.size),
            "missing_months": [x.strftime("%Y-%m-%d") for x in missing],
            "duplicate_records_in_source": int(duplicate_counts.get(loc, 0)),
            "minimum": float(vals.min()), "maximum": float(vals.max()),
            "largest_observations_for_manual_review": group.nlargest(5, TARGET)[["date", TARGET]].assign(
                date=lambda x: x.date.dt.strftime("%Y-%m-%d")).to_dict("records")}
    return clean, report


def engineer_features(clean: pd.DataFrame) -> pd.DataFrame:
    """Create calendar-aligned lags and prior-only rolling means per location."""
    chunks = []
    for loc, group in clean.groupby("location", sort=False):
        g = group.sort_values("date").copy().set_index("date")
        m = g.index.month
        g["month"] = m
        g["year"] = g.index.year
        g["month_sin"] = np.sin(2 * np.pi * m / 12)
        g["month_cos"] = np.cos(2 * np.pi * m / 12)
        prior = g[TARGET].shift(1)
        for lag in (1, 2, 3, 6, 12):
            g[f"rainfall_lag_{lag}"] = g[TARGET].shift(lag)
        for window in (3, 6):
            g[f"rainfall_roll_mean_{window}"] = prior.rolling(window, min_periods=window).mean()
            g[f"rainfall_roll_sum_{window}"] = prior.rolling(window, min_periods=window).sum()
            g[f"prior_{window}_observed_count"] = prior.rolling(window, min_periods=1).count().astype(int)
        chunks.append(g.reset_index())
    return pd.concat(chunks, ignore_index=True).sort_values(["location", "date"]).reset_index(drop=True)


def score(y: pd.Series, pred: np.ndarray) -> dict[str, float]:
    return {"mae": float(mean_absolute_error(y, pred)),
            "rmse": float(np.sqrt(mean_squared_error(y, pred))),
            "r2": float(r2_score(y, pred)) if len(y) >= 2 and y.nunique() > 1 else float("nan")}


def chronological_split(frame: pd.DataFrame, holdout_months: int = 12) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split observed targets at a fixed calendar boundary, without shuffling."""
    observed = frame[frame[TARGET].notna()].sort_values("date").copy()
    cutoff = observed.date.max() - pd.DateOffset(months=holdout_months - 1)
    return observed[observed.date < cutoff].copy(), observed[observed.date >= cutoff].copy()


def build_models() -> dict[str, list[tuple[str, dict[str, Any]]]]:
    rf_grid = list(ParameterGrid({"n_estimators": [100, 300], "max_depth": [3, None],
                                  "min_samples_leaf": [1, 3], "min_samples_split": [2, 5]}))
    svr_grid = list(ParameterGrid({"C": [1.0, 10.0], "epsilon": [0.1, 1.0],
                                  "gamma": ["scale", 0.1]}))
    return {"RandomForest": [("RandomForest", p) for p in rf_grid],
            "SVR": [("SVR", p) for p in svr_grid]}


def estimator(name: str, params: dict[str, Any]) -> Any:
    if name == "RandomForest":
        # Single-threaded tree fitting avoids platform-dependent tie-breaking noise
        # during the small CV grid search and keeps reruns reproducible.
        return Pipeline([("imputer", SimpleImputer(strategy="median")),
                         ("model", RandomForestRegressor(random_state=SEED, n_jobs=1, **params))])
    return Pipeline([("imputer", SimpleImputer(strategy="median")),
                     ("scale", StandardScaler()), ("model", SVR(kernel="rbf", **params))])
