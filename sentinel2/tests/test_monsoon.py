"""Monsoon gap handling (recovery rule, radar/harmonic point fill): offline, synthetic data."""
import numpy as np
import pandas as pd

from s2yld import config as C
from s2yld import monsoon as Mo


def _synthetic(n=25, seed=0, monsoon_obs=0.3):
    """Point-months 2023-01..2025-12. NDRE follows a seasonal cycle plus a per-point level plus a monthly shock
    that the radar VH sees too; most monsoon months are cloud-masked (missing)."""
    rng = np.random.default_rng(seed)
    months = pd.date_range("2023-01-01", "2025-12-01", freq="MS")
    opt, s1 = [], []
    for i in range(n):
        pid, level = f"P{i:03d}", rng.uniform(0.3, 0.55)
        for d in months:
            shock = rng.normal(0, 0.04)
            ndre = level + 0.03 * np.sin(2 * np.pi * d.month / 12) + shock + rng.normal(0, 0.005)
            vh = -14 + 25 * shock + rng.normal(0, 0.1)
            in_monsoon = d.month in C.MONSOON_MONTHS
            seen = (not in_monsoon) or rng.uniform() < monsoon_obs
            opt.append({"point_id": pid, "date": d, "NDRE": ndre if seen else np.nan,
                        "NDVI": 1.4 * ndre if seen else np.nan})
            s1.append({"point_id": pid, "date": d, "s1_vv_db": -8 + rng.normal(0, 0.3), "s1_vh_db": vh,
                       "s1_vh_vv_db": vh + 8, "s1_rvi": 0.5 + rng.normal(0, 0.02)})
    return pd.DataFrame(opt), pd.DataFrame(s1)


def test_fill_keeps_observations_and_labels_every_estimate():
    opt, s1 = _synthetic()
    out, val = Mo.fill_points(opt, s1, "NDRE")
    merged = out.merge(opt, on=["point_id", "date"])
    obs = merged.NDRE.notna()
    np.testing.assert_allclose(merged.loc[obs, "NDRE_filled"], merged.loc[obs, "NDRE"])
    assert (merged.loc[obs, "source"] == "observed").all() and (merged.loc[obs, "est_rmse"] == 0).all()
    est = merged[~obs]
    assert est.NDRE_filled.notna().all()                         # every gap gets a value
    assert set(est.source) <= set(Mo.METHODS) and (est.est_rmse > 0).all()
    assert set(val.method) == set(Mo.METHODS) and (val.n_validation > 0).all()


def test_radar_wins_when_radar_carries_the_monsoon_signal():
    opt, s1 = _synthetic()
    out, val = Mo.fill_points(opt, s1, "NDRE")
    rmse = val.set_index("method").rmse
    assert rmse["radar"] < rmse["point mean"] and rmse["radar"] < rmse["harmonic"]
    gaps = out[out.source != "observed"]
    assert gaps.source.eq("radar").mean() > 0.9


def test_months_without_radar_fall_back_to_the_next_method():
    opt, s1 = _synthetic(seed=2)
    gap_month = pd.Timestamp("2024-07-01")
    s1.loc[s1.date.eq(gap_month), Mo.S1_COLS] = np.nan              # no radar acquisition that month
    out, val = Mo.fill_points(opt, s1, "NDRE")
    g = out[out.date.eq(gap_month) & out.source.ne("observed")]
    assert len(g) and not g.source.eq("radar").any() and g.NDRE_filled.notna().all()
    rmse = val.set_index("method").rmse
    assert set(g.source) <= {"harmonic", "point mean"}
    assert all(np.isclose(r.est_rmse, rmse[r.source]) for r in g.itertuples())
