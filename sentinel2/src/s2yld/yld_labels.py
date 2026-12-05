"""Field-verified YLD labels (replace the proxy labels).

Accepted formats
A) Point labels: columns lon, lat, label. Each row is matched to the nearest GEE sample point
   (<= 30 m). label: Healthy/0, Stressed, Suspected YLD/YLD/1/hotspot.
   Or the field schema of Improvements B (point_id, lon, lat, visit_date, yld_severity 0-4, ...; see
   fieldplan.py): binary class = severity >= C.FIELD_SEVERITY_THRESHOLD, the 0-4 severity is kept, and rows
   farther than 30 m from a GEE point are dropped (they cannot be paired with the point time series).
B) The Colab notebook's feature table (e.g. Sringeri_YLD_ML_Features.csv): YLD_Hotspot_Flag plus
   feature columns and an optional GEE '.geo' column. The models are trained on that table directly.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

from . import config as C

POSITIVE = {"1", "yld", "suspected yld", "suspected", "hotspot", "yld hotspot", "infected", "diseased", "true"}
STRESSED = {"stressed", "stress", "2"}
NEGATIVE = {"0", "healthy", "stable", "stable/healthy", "false"}


def normalise_yld(v) -> str:
    t = re.sub(r"\s+", " ", str(v).strip().lower())
    if t.endswith(".0"):
        t = t[:-2]
    if t in POSITIVE:
        return "Suspected YLD"
    if t in STRESSED:
        return "Stressed"
    if t in NEGATIVE:
        return "Healthy"
    raise ValueError(f"Unrecognised YLD label {v!r}; use Healthy/0, Stressed, or YLD/1")


def _geo_to_lonlat(s: pd.Series) -> pd.DataFrame:
    xy = s.map(lambda g: json.loads(g)["coordinates"][:2] if isinstance(g, str) and g.strip() else [np.nan, np.nan])
    return pd.DataFrame(xy.tolist(), columns=["lon", "lat"], index=s.index)


def load_yld_file(path: Path) -> tuple[str, pd.DataFrame]:
    df = pd.read_csv(path)
    if "YLD_Hotspot_Flag" in df.columns:
        if ".geo" in df.columns:
            df = df.join(_geo_to_lonlat(df[".geo"]))
        df = df.drop(columns=[c for c in ("system:index", ".geo") if c in df.columns])
        return "features", df
    if "yld_severity" in df.columns:
        from .fieldplan import severity_to_class, validate_field_labels
        df = validate_field_labels(df)
        df["class"] = severity_to_class(df["yld_severity"])
        return "field", df
    missing = {"lon", "lat", "label"} - set(df.columns)
    if missing:
        raise ValueError(f"{Path(path).name}: expected YLD_Hotspot_Flag (notebook table) or lon/lat/label columns; "
                         f"missing {sorted(missing)}")
    df["class"] = df["label"].map(normalise_yld)
    return "points", df


def match_to_points(lab: pd.DataFrame, points: pd.DataFrame, max_dist_m: float = 30.0,
                    drop_unmatched: bool = False) -> pd.DataFrame:
    pts = points.drop_duplicates("point_id")[["point_id", "lon", "lat"]].reset_index(drop=True)
    gp = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84).to_crs(C.UTM)
    gl = gpd.GeoDataFrame(lab, geometry=gpd.points_from_xy(lab.lon, lab.lat), crs=C.WGS84).to_crs(C.UTM)
    j = gpd.sjoin_nearest(gl, gp[["point_id", "geometry"]], how="left", max_distance=max_dist_m, distance_col="d_m")
    unmatched = j["point_id"].isna().sum()
    if unmatched and drop_unmatched:
        j = j.dropna(subset=["point_id"])
    elif unmatched:
        raise ValueError(f"{unmatched} labelled rows are > {max_dist_m:.0f} m from every GEE sample point. "
                         "Use the notebook feature-table format for labels at other locations.")
    keep = ["point_id", "class"] + (["yld_severity"] if "yld_severity" in j.columns else [])
    out = j.drop_duplicates("point_id")[keep].merge(pts, on="point_id")
    return out


def features_table_as_inputs(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(X, labels) in the shapes models.run_classification expects."""
    df = df.dropna(subset=["YLD_Hotspot_Flag"]).reset_index(drop=True)
    ids = [f"F{i:04d}" for i in range(len(df))]
    y = df["YLD_Hotspot_Flag"].astype(int)
    labels = pd.DataFrame({"point_id": ids, "class": np.where(y == 1, "Suspected YLD", "Healthy")})
    if {"lon", "lat"} <= set(df.columns):
        labels["lon"], labels["lat"] = df["lon"].values, df["lat"].values
    else:
        raise ValueError("Notebook table needs a '.geo' column (or lon/lat) for spatial cross-validation")
    feats = [c for c in df.columns if c not in ("YLD_Hotspot_Flag", "lon", "lat") and
             pd.api.types.is_numeric_dtype(df[c])]
    X = df[feats].copy()
    X.index = ids
    return X, labels
