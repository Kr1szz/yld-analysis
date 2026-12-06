"""Derived YLD-risk proxy labels (Step E 'Diagnose' of the project paper).

1. Canopy mask: median 2023 dry-season NDVI < 0.45 => Non-canopy (excluded).
2. Weather/season adjustment: pooled OLS of NDRE on month-of-year dummies + rainfall, temperature,
   relative humidity and dewpoint; residuals = NDRE not explained by weather or season.
3. dNDRE_adj = median residual (2025 dry season) - median residual (2023 dry season), per point.
4. z-score of dNDRE_adj over canopy points:
       Healthy        z > -0.5
       Stressed       -1.5 < z <= -0.5  (or z <= -1.5 with a drought-like NDMI drop)
       Suspected YLD  z <= -1.5 and NDMI did not drop by more than 0.05
These are proxy labels, NOT field-verified diagnoses.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

from . import config as C


def weather_adjust(df: pd.DataFrame, target: str = "NDRE") -> tuple[pd.Series, dict]:
    d = df[~df.qa_contaminated]
    X = pd.get_dummies(d["month"].astype("category"), prefix="m", drop_first=True, dtype=float)
    X = X.join(d[C.WEATHER_COLS])
    model = LinearRegression().fit(X, d[target])
    resid = d[target] - model.predict(X)
    info = {"r2": float(model.score(X, d[target])), "n": int(len(d)),
            "coef": {k: float(v) for k, v in zip(X.columns, model.coef_) if not k.startswith("m_")}}
    return resid.rename(f"{target}_resid"), info


def derive_labels(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    resid, info = weather_adjust(df, "NDRE")
    d = df.join(resid, how="inner")
    season = d[d.month.isin(C.LABEL_SEASON_MONTHS)]
    per = season.groupby(["point_id", "year"]).agg(
        resid=("NDRE_resid", "median"), NDRE=("NDRE", "median"), NDVI=("NDVI", "median"),
        NDMI=("NDMI", "median")).unstack("year")
    b, f = C.LABEL_BASE_YEAR, C.FINAL_YEAR
    lab = pd.DataFrame(index=per.index)
    lab[f"NDVI_{b}"] = per[("NDVI", b)]
    lab[f"NDRE_{b}"] = per[("NDRE", b)]
    lab[f"NDRE_{f}"] = per[("NDRE", f)]
    lab["dNDRE_raw"] = per[("NDRE", f)] - per[("NDRE", b)]
    lab["dNDRE_adj"] = per[("resid", f)] - per[("resid", b)]
    lab["dNDMI"] = per[("NDMI", f)] - per[("NDMI", b)]
    lab["canopy"] = lab[f"NDVI_{b}"] >= C.CANOPY_NDVI_MIN

    can = lab["canopy"] & lab["dNDRE_adj"].notna()
    mu, sd = lab.loc[can, "dNDRE_adj"].mean(), lab.loc[can, "dNDRE_adj"].std(ddof=1)
    lab["z"] = (lab["dNDRE_adj"] - mu) / sd
    drought = lab["dNDMI"] < C.NDMI_DROUGHT_DROP
    cls = np.select(
        [~can, lab["z"] <= C.Z_SUSPECTED, lab["z"] <= C.Z_STRESSED],
        ["Non-canopy", "Suspected YLD", "Stressed"], default="Healthy")
    cls = np.where((cls == "Suspected YLD") & drought, "Stressed", cls)
    lab["class"] = cls
    lab["drought_like"] = drought & can
    pts = df.drop_duplicates("point_id").set_index("point_id")[["lon", "lat"]]
    lab = pts.join(lab, how="right")
    info.update(mu=float(mu), sd=float(sd), thresholds={"z_stressed": C.Z_STRESSED, "z_suspected": C.Z_SUSPECTED,
                "ndmi_drought_drop": C.NDMI_DROUGHT_DROP, "canopy_ndvi_min": C.CANOPY_NDVI_MIN},
                class_counts=lab["class"].value_counts().to_dict(), note=C.PROXY_NOTE)
    return lab.reset_index(), info
