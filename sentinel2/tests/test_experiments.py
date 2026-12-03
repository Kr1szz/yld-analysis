"""Offline tests for the sensor ablation machinery (synthetic data only)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from s2yld import config as C  # noqa: E402
from s2yld import experiments as E  # noqa: E402


def _oof(model, preds_by_rep, y):
    rows = []
    for r, preds in enumerate(preds_by_rep):
        rows += [{"model": model, "repeat": r, "point_id": f"P{i:03d}", "y_true": int(t), "y_pred": int(p),
                  "prob_atrisk": float(p)} for i, (t, p) in enumerate(zip(y, preds))]
    return pd.DataFrame(rows)


def test_paired_bootstrap_is_zero_for_identical_and_positive_for_better():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 80)
    noisy = np.where(rng.random(80) < 0.4, 1 - y, y)
    base = _oof("RandomForest", [noisy, noisy], y)
    same = E.paired_bootstrap(base, base, "RandomForest", "Kappa", n_boot=200)
    assert same["delta"] == 0 and same["ci_low"] == 0 and same["ci_high"] == 0
    better = E.paired_bootstrap(base, _oof("RandomForest", [y, y], y), "RandomForest", "Recall_atrisk", n_boot=200)
    assert better["delta"] > 0 and better["ci_low"] > 0
    with pytest.raises(ValueError, match="same points"):
        E.paired_bootstrap(base, _oof("RandomForest", [y[:70], y[:70]], y[:70]), "RandomForest", "Kappa")


def test_paired_fold_deltas_require_identical_folds():
    f = pd.DataFrame({"model": ["RF"] * 2, "repeat": [0, 0], "fold": [0, 1], "n_test": [10, 12],
                      "Kappa": [0.1, 0.2], "Recall_atrisk": [0.5, 0.5], "F1_macro": [0.4, 0.5]})
    g = f.assign(Kappa=[0.3, 0.1])
    d = E.paired_fold_deltas(f, g)
    assert d["delta_Kappa"].round(6).tolist() == [0.2, -0.1]
    with pytest.raises(ValueError, match="differ"):
        E.paired_fold_deltas(f, g.assign(n_test=[11, 12]))


def test_missingness_is_reported_for_train_and_test():
    rng = np.random.default_rng(1)
    ids = [f"P{i:03d}" for i in range(40)]
    X = pd.DataFrame({"a": rng.random(40), "s1_x": np.where(np.arange(40) < 10, np.nan, 1.0)}, index=ids)
    X.index.name = "point_id"
    labels = pd.DataFrame({"point_id": ids, "lon": 75.1 + rng.random(40) * 0.2, "lat": 13.3 + rng.random(40) * 0.2,
                           "class": ["Healthy"] * 30 + ["Stressed"] * 10})
    m = E.missingness_train_test(X, labels, ["s1_x"], repeats=2)
    assert m.missing_overall.iloc[0] == pytest.approx(0.25)
    assert 0 <= m.missing_train.iloc[0] <= 1 and 0 <= m.missing_test.iloc[0] <= 1


def test_plantation_feature_groups_per_sensor_set():
    cols = ["dry_B04", "post_NDVI", "diff_NDVI", "tex_ndvi_sd5", "s1_vh_db", "s1m_vh_db", "s3_ndvi", "lst_mean"]
    assert E.plantation_columns(cols, ("s2",)) == ["dry_B04", "post_NDVI", "diff_NDVI", "tex_ndvi_sd5"]
    assert E.plantation_columns(cols, ("s1",)) == ["s1_vh_db", "s1m_vh_db"]
    assert E.plantation_columns(cols, ("s2", "s1", "s3opt", "lst")) == cols
    assert "s3_ndvi" not in E.plantation_columns(cols, ("s2", "lst"))


def test_map_agreement_kappa_and_areas():
    a = np.array([[1, 1, 2], [3, 4, 0]], dtype="uint8")
    inside = np.ones_like(a, bool)
    same = E.map_agreement(a, a, inside, 10)
    assert same["agreement_kappa"] == pytest.approx(1.0) and same["arecanut_area_difference_ha"] == 0
    b = a.copy()
    b[0, 2] = 1
    diff = E.map_agreement(a, b, inside, 100)            # 1 ha pixels
    assert diff["agreement_kappa"] < 1 and diff["arecanut_area_difference_ha"] == pytest.approx(1.0)


def test_variant_tables_keep_the_baseline_point_order(monkeypatch):
    from s2yld import sensor_features as SF
    X0 = pd.DataFrame({"NDVI_2023": [0.7, 0.8, 0.6], "Temp_Mean_C_2023": [24.0, 24.0, 24.0]},
                      index=pd.Index(["P003", "P001", "P002"], name="point_id"))
    fake = pd.DataFrame({"s1_vh_dry_2023": [1.0, 2.0, 3.0]}, index=pd.Index(["P001", "P002", "P003"], name="point_id"))
    monkeypatch.setitem(SF.POINT_BUILDERS, "s1", lambda points, canopy: fake)
    v = E.yld_variant_X("s1", X0, pd.DataFrame(), [])
    assert list(v.index) == list(X0.index) and v.loc["P003", "s1_vh_dry_2023"] == 3.0
    only = E.yld_variant_X("s1_only", X0, pd.DataFrame(), [])
    assert list(only.index) == list(X0.index) and list(only.columns) == ["s1_vh_dry_2023"]


def test_primary_comparisons_table():
    summ = pd.DataFrame({"variant": ["baseline", "s1"], "model": ["RandomForest"] * 2, "Kappa_mean": [0.2, 0.25],
                         "Kappa_std": [0.05, 0.04], "Recall_atrisk_mean": [0.6, 0.62], "Recall_atrisk_std": [0.1, 0.1]})
    boot = pd.DataFrame({"variant": ["s1", "s1"], "model": ["RandomForest"] * 2, "metric": ["Kappa", "Recall_atrisk"],
                         "delta": [0.05, 0.02], "ci_low": [-0.05, -0.1], "ci_high": [0.15, 0.12]})
    fus = pd.DataFrame({"run": ["dry_forecast (published)", "dry_monsoon_forecast"], "window": ["dry", "dry+monsoon"],
                        "rain_source": ["forecast"] * 2, "model": ["RandomForest"] * 2, "metric": ["Kappa"] * 2,
                        "baseline_mean": [0.16, 0.16], "baseline_sd": [0.03, 0.03], "fused_mean": [0.17, 0.2],
                        "fused_sd": [0.06, 0.05], "delta": [0.01, 0.04], "ci_low": [-0.1, -0.05], "ci_high": [0.1, 0.12]})
    p = E.primary_comparisons(boot, summ, fus)
    assert p.comparison.tolist() == ["P1", "P1", "P2", "P2"]
    assert (p.interpretation == E.DESCRIPTIVE).all()


def test_variant_tables_merge_with_earlier_runs(tmp_path):
    import pandas as pd

    from s2yld.experiments import write_merged
    path = tmp_path / "t.csv"
    write_merged(pd.DataFrame({"variant": ["baseline", "s1"], "k": [1, 2]}), path, ("baseline", "s1", "s3opt"))
    out = write_merged(pd.DataFrame({"variant": ["s3opt", "s1"], "k": [3, 9]}), path, ("baseline", "s1", "s3opt"))
    assert out.variant.tolist() == ["baseline", "s1", "s3opt"] and out.k.tolist() == [1, 9, 3]
    assert pd.read_csv(path).equals(out)
