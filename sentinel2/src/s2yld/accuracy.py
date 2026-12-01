"""Design-based accuracy assessment and area estimation for a stratified reference sample.

Implements the stratified estimators of Olofsson et al. (2014, Remote Sens. Environ. 148:42-57)
in the general form of Stehman (2014, Int. J. Remote Sens. 35:4923-4939), so the sampling
strata may differ from the map classes (here: three arecanut confidence levels + other classes).

Inputs: one row per reference point with its stratum, its map class and its reference class,
plus the mapped area (or pixel count) of every stratum.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def stratified_estimates(sample: pd.DataFrame, stratum_area: dict, classes: list[str], z: float = 1.96) -> dict:
    """sample columns: stratum, map_class, ref_class. stratum_area: {stratum: area (any unit)}."""
    s = sample.dropna(subset=["ref_class"]).copy()
    A = float(sum(stratum_area.values()))
    strata = [h for h in stratum_area if h in set(s["stratum"])]
    W = {h: stratum_area[h] / A for h in strata}
    n = s.groupby("stratum").size()

    def mean_var(indicator: pd.Series):
        """Stratified mean of a 0/1 (or real) indicator and its variance."""
        est, var = 0.0, 0.0
        for h in strata:
            yh = indicator[s["stratum"] == h].astype(float)
            nh = len(yh)
            est += W[h] * yh.mean()
            if nh > 1:
                var += W[h] ** 2 * yh.var(ddof=1) / nh
        return est, var

    # Area proportion of each reference class
    rows = []
    for k in classes:
        p, v = mean_var(s["ref_class"] == k)
        rows.append({"class": k, "area_prop": p, "area_prop_se": np.sqrt(v), "area": p * A,
                     "area_ci95": z * np.sqrt(v) * A})
    area = pd.DataFrame(rows)

    # Overall accuracy
    oa, oa_v = mean_var(s["map_class"] == s["ref_class"])

    # User's and producer's accuracy per map class (ratio estimators)
    acc = []
    for k in classes:
        y = (s["map_class"] == k) & (s["ref_class"] == k)
        xu = s["map_class"] == k
        xp = s["ref_class"] == k
        Y, _ = mean_var(y)
        Xu, _ = mean_var(xu)
        Xp, _ = mean_var(xp)
        ua = Y / Xu if Xu > 0 else np.nan
        pa = Y / Xp if Xp > 0 else np.nan
        acc.append({"class": k, "users_accuracy": ua, "producers_accuracy": pa,
                    "n_map": int(xu.sum()), "n_ref": int(xp.sum())})
    acc = pd.DataFrame(acc)
    cm = pd.crosstab(s["map_class"], s["ref_class"]).reindex(index=classes, columns=classes, fill_value=0)
    return {"overall_accuracy": oa, "overall_accuracy_se": np.sqrt(oa_v), "area": area, "accuracy": acc,
            "confusion_counts": cm, "n": int(len(s)), "kappa": _kappa(cm)}


def _kappa(cm: pd.DataFrame) -> float:
    m = cm.values.astype(float)
    n = m.sum()
    if n == 0:
        return float("nan")
    po = np.trace(m) / n
    pe = (m.sum(axis=0) * m.sum(axis=1)).sum() / n ** 2
    return float((po - pe) / (1 - pe)) if pe < 1 else float("nan")
