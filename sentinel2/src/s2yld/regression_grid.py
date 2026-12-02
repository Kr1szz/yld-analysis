"""Next-month NDRE regression ablation grid (multi-sensor extension, R3).

Variants add month-t predictors to the published regression (``features.REGRESSION_FEATURES``):
gauge rainfall (the rainfall stage), Sentinel-1 radar and Sentinel-3 LST, alone and combined. Every variant
is trained and tested on exactly the same rows (2023-2024 origins for training, the 2025 chronological
hold-out for testing) with the same models and grids, so only the predictors differ. All extra predictors
are joined on the ORIGIN month t, never the target month; the target stays Sentinel-2 NDRE.

The published gauge ablation (``regression_metrics_gauge_ablation.csv``) is not touched; this grid is written
under outputs/experiments/<taluk>/.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from .features import GAUGE_FEATURES, REGRESSION_FEATURES, SENSOR_MONTH_FEATURES, regression_frame

GRID = {
    "base": (), "gauge": ("gauge",), "s1": ("s1",), "lst": ("lst",), "gauge_s1": ("gauge", "s1"),
    "gauge_lst": ("gauge", "lst"), "gauge_s1_lst": ("gauge", "s1", "lst"),
}


def variant_features(parts) -> list[str]:
    feats = list(REGRESSION_FEATURES)
    if "gauge" in parts:
        feats += GAUGE_FEATURES
    for s in ("s1", "lst"):
        if s in parts:
            feats += SENSOR_MONTH_FEATURES[s]
    return feats


def missing_shares(R: pd.DataFrame, feats, test_year: int = C.FINAL_YEAR) -> pd.DataFrame:
    """Share of rows missing each predictor, train vs test (imputation happens only inside the models)."""
    test = R["date"].dt.year.eq(test_year)
    return pd.DataFrame([{"feature": f, "missing_train": float(R.loc[~test, f].isna().mean()),
                          "missing_test": float(R.loc[test, f].isna().mean())} for f in feats])


def run_grid(df: pd.DataFrame, gauge: pd.DataFrame | None, s1_monthly: pd.DataFrame | None,
             lst_monthly: pd.DataFrame | None, variants=tuple(GRID), log=print) -> dict:
    """Metrics of every requested variant on identical rows; variants whose inputs are absent are skipped."""
    from .models import run_regression
    monthly = {k: v for k, v in (("s1", s1_monthly), ("lst", lst_monthly)) if v is not None}
    R = regression_frame(df, gauge=gauge, monthly=monthly)
    have = {"gauge": gauge is not None, "s1": s1_monthly is not None, "lst": lst_monthly is not None}
    rows, missing, skipped = [], [], []
    monsoon_rows = R["date"].dt.month.isin(C.MONSOON_MONTHS)
    for name in variants:
        parts = GRID[name]
        if not all(have[p] for p in parts):
            skipped.append(name)
            continue
        feats = variant_features(parts)
        res = run_regression(R, feats=feats)
        m = res["metrics"].assign(variant=name, n_features=len(feats))
        extra = [f for f in feats if f not in REGRESSION_FEATURES]
        m["rows_with_all_extra_inputs"] = int(R[extra].notna().all(axis=1).sum()) if extra else len(R)
        m["monsoon_origin_rows_with_extra_inputs"] = (int((R.loc[monsoon_rows, extra].notna().all(axis=1)).sum())
                                                      if extra else int(monsoon_rows.sum()))
        rows.append(m)
        missing.append(missing_shares(R, extra).assign(variant=name) if extra else
                       pd.DataFrame(columns=["feature", "missing_train", "missing_test", "variant"]))
        log(f"  regression grid {name}: {len(feats)} features")
    metrics = pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()
    return {"metrics": metrics, "missing": pd.concat(missing, ignore_index=True) if missing else pd.DataFrame(),
            "skipped": skipped, "n_rows": len(R), "n_monsoon_origin_rows": int(monsoon_rows.sum())}
