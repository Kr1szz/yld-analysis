"""Leakage, joining, spatial-support and end-to-end combined inference checks."""
from __future__ import annotations

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline

from rainfall_analysis.model import forecast as rain
from s2yld import fusion


@pytest.fixture
def history(monkeypatch):
    monkeypatch.setitem(rain.DEFAULT_PARAMS, "n_estimators", 8)
    dates = pd.date_range("2020-01-01", "2025-12-01", freq="MS")
    return pd.DataFrame({"date": dates, "location": "Sringeri",
                         "rainfall": 100 + 70*np.sin(dates.month*np.pi/6) + np.arange(len(dates))})


@pytest.fixture
def points():
    rows = []
    for i in range(12):
        for date in pd.date_range("2023-01-01", "2025-12-01", freq="MS"):
            b8 = 0.3 + (0.008 if i % 2 else -0.008)*date.month + i*0.002
            rows.append({"point_id": f"P{i:03d}", "date": date, "lon": 75.1+i*0.001,
                         "lat": 13.3+i*0.001, "B2": 0.02, "B3": 0.04, "B4": 0.03,
                         "B5": 0.08, "B8": b8, "B11": 0.15, "Dewpoint_Mean_C": 15.,
                         "Precip_Total_mm": date.month*20., "Relative_Humidity_Pct": 60.,
                         "Temp_Mean_C": 24.})
    return pd.DataFrame(rows)


def test_forecasts_cannot_see_target_or_future_observations(history):
    date = pd.Timestamp("2023-02-01")
    before, _ = rain.forecast_months(history, "Sringeri", [date])
    changed = history.copy()
    changed.loc[changed.date >= date, "rainfall"] = 99999.
    after, _ = rain.forecast_months(changed, "Sringeri", [date])
    pd.testing.assert_frame_equal(before, after)
    assert (before.model_training_end.map(pd.Timestamp) < before.date).all()


def test_locations_stay_separate_and_input_is_not_modified(history):
    original = history.copy(deep=True)
    a, _ = rain.forecast_months(history, "Sringeri", [pd.Timestamp("2023-01-01")])
    mixed = pd.concat([history, history.assign(location="Sulya", rainfall=90000.)])
    b, _ = rain.forecast_months(mixed, "Sringeri", [pd.Timestamp("2023-01-01")])
    pd.testing.assert_frame_equal(a, b)
    pd.testing.assert_frame_equal(history, original)


def test_calendar_gaps_are_visible_and_not_imputed_as_targets(history):
    h = history[~history.date.between("2022-10-01", "2022-12-01")]
    f, _ = rain.forecast_months(h, "Sringeri", [pd.Timestamp("2023-01-01")])
    assert f.n_train.item() == 33
    assert f.months_since_observation.item() == 4
    assert f.missing_input_features.item() >= 3


def test_rainfall_rejects_duplicate_keys_and_insufficient_history(history):
    with pytest.raises(ValueError, match="Duplicate"):
        rain.forecast_months(pd.concat([history, history.iloc[[0]]]), "Sringeri", fusion.forecast_dates())
    with pytest.raises(ValueError, match="prior observations"):
        rain.forecast_months(history, "Sringeri", [pd.Timestamp("2020-03-01")])


def test_frozen_forecast_models_round_trip_and_reject_future_training(history, tmp_path):
    f, models = rain.forecast_months(history, "Sringeri", fusion.forecast_dates())
    path = tmp_path / "rain.joblib"
    joblib.dump(models, path)
    restored, _ = rain.forecast_months(history, "Sringeri", fusion.forecast_dates(), fitted=joblib.load(path))
    pd.testing.assert_frame_equal(f, restored)
    models["2023-01-01"]["training_end"] = "2023-02-01"
    with pytest.raises(ValueError, match="time cutoff"):
        rain.forecast_months(history, "Sringeri", fusion.forecast_dates(), fitted=models)


def test_predictor_features_ignore_outcome_year_and_later(history, points):
    f, _ = rain.forecast_months(history, "Sringeri", fusion.forecast_dates())
    base, merged, _ = fusion.build_features(points, f)
    changed = points.copy()
    changed.loc[changed.date > fusion.CUTOFF, "B8"] = 0.
    new_base, new_merged, _ = fusion.build_features(changed, f)
    pd.testing.assert_frame_equal(base, new_base)
    pd.testing.assert_frame_equal(merged, new_merged)


def test_forecast_signal_changes_only_fusion_features(history, points):
    f, _ = rain.forecast_months(history, "Sringeri", fusion.forecast_dates())
    b, x, _ = fusion.build_features(points, f)
    different = f.copy()
    different.predicted_rainfall_mm = np.arange(len(f))**2 * 50.
    b2, x2, audit = fusion.build_features(points, different)
    pd.testing.assert_frame_equal(b, b2)
    assert not np.allclose(x.filter(like="rain_cov_"), x2.filter(like="rain_cov_"))
    assert x.filter(like="rain_cov_").nunique().gt(1).all()
    assert len(audit) == 12*8  # many points to one monthly forecast, no row multiplication
    assert (audit.model_training_end < audit.date).all()


@pytest.mark.parametrize("problem", ["duplicate", "wrong_location", "future", "missing_month"])
def test_invalid_forecast_join_fails_loudly(history, points, problem):
    f, _ = rain.forecast_months(history, "Sringeri", fusion.forecast_dates())
    if problem == "duplicate":
        f = pd.concat([f, f.iloc[[0]]])
    elif problem == "wrong_location":
        f.loc[0, "location"] = "Sulya"
    elif problem == "future":
        f.loc[0, "model_training_end"] = "2025-01-01"
    else:
        f = f.iloc[1:]
    with pytest.raises(ValueError):
        fusion.build_features(points, f)


def test_duplicate_satellite_rows_are_rejected(history, points):
    f, _ = rain.forecast_months(history, "Sringeri", fusion.forecast_dates())
    with pytest.raises(ValueError, match="Duplicate"):
        fusion.build_features(pd.concat([points, points.iloc[[0]]]), f)


def test_combined_bundle_runs_both_stages_and_excludes_outside_points(history, points, tmp_path):
    from shapely.geometry import box
    f, models = rain.forecast_months(history, "Sringeri", fusion.forecast_dates())
    _, x, _ = fusion.build_features(points, f)
    classifier = Pipeline([("impute", SimpleImputer()),
                           ("model", RandomForestClassifier(n_estimators=10, random_state=1))])
    classifier.fit(x, np.arange(len(x)) % 2)
    bundle = {"kind": "rainfall_yld_fusion", "schema_version": 1, "location": "Sringeri",
              "feature_as_of": fusion.AS_OF.strftime("%Y-%m-%d"), "label_year": 2025,
              "label_source": "synthetic test", "features": list(x.columns),
              "rainfall_models": models, "classifiers": {"RandomForest": classifier},
              "boundary_wkb": box(75., 13., 75.2, 13.5).wkb_hex}
    path = tmp_path / "combined.joblib"
    joblib.dump(bundle, path)
    outside = points.iloc[:36].assign(point_id="outside", lon=76.)
    p = fusion.predict_combined(path, pd.concat([points, outside]), history)
    assert len(p) == 12 and p.attrs["outside_taluk_excluded"] == 1
    np.testing.assert_allclose(p.RandomForest_prob_atrisk, classifier.predict_proba(x)[:, 1])
    altered = history.copy()
    altered.loc[altered.date > fusion.CUTOFF, "rainfall"] = 99999.
    p2 = fusion.predict_combined(path, points, altered)
    pd.testing.assert_frame_equal(p, p2)
    sparse = points[~(points.point_id.eq("P000") & points.date.isin(
        [pd.Timestamp("2023-01-01"), pd.Timestamp("2023-02-01")]))]
    p3 = fusion.predict_combined(path, sparse, history).set_index("point_id")
    assert p3.loc["P000", "prediction_status"] == "insufficient_history"
    assert pd.isna(p3.loc["P000", "RandomForest_prob_atrisk"])
    non_canopy = points.copy()
    non_canopy.loc[non_canopy.point_id.eq("P001") & non_canopy.date.dt.year.eq(2023), "B8"] = .04
    p4 = fusion.predict_combined(path, non_canopy, history).set_index("point_id")
    assert p4.loc["P001", "prediction_status"] == "non_canopy"
    assert pd.isna(p4.loc["P001", "RandomForest_prob_atrisk"])


# ----------------------------------------------------------------------------- robustness experiments
from s2yld import fusion_experiments as fx  # noqa: E402


def test_shuffled_forecasts_only_permute_values(history):
    f, _ = rain.forecast_months(history, "Sringeri", fusion.forecast_dates())
    s = fx.shuffled_forecasts(f, seed=3)
    pd.testing.assert_frame_equal(s.drop(columns="predicted_rainfall_mm"), f.drop(columns="predicted_rainfall_mm"))
    assert sorted(s.predicted_rainfall_mm) == sorted(f.predicted_rainfall_mm)
    assert not np.array_equal(s.predicted_rainfall_mm, f.predicted_rainfall_mm)
    pd.testing.assert_frame_equal(s, fx.shuffled_forecasts(f, seed=3))


def test_era5_fill_keeps_observations_and_only_feeds_later_targets(history):
    gap = history.date.between("2023-04-01", "2023-12-01")
    h = history.assign(rainfall=history.rainfall.where(~gap))
    era5 = pd.Series(7777., index=pd.date_range("2023-01-01", "2025-12-01", freq="MS"))
    filled = fx.fill_gauge_gaps(h, era5)
    pd.testing.assert_series_equal(filled.loc[~gap, "rainfall"], h.loc[~gap, "rainfall"])
    assert (filled.loc[gap, "rainfall"] == 7777.).all() and filled.filled_from_era5.sum() == gap.sum()
    base, _ = rain.forecast_months(h, "Sringeri", fusion.forecast_dates())
    alt = fx.era5_filled_forecasts(h, era5)
    early = alt.date < pd.Timestamp("2023-05-01")   # 2023 targets precede the gap: unchanged
    pd.testing.assert_series_equal(alt.loc[early, "predicted_rainfall_mm"], base.loc[early, "predicted_rainfall_mm"])
    assert (alt.loc[~early, "months_since_observation"] == 1).all()


def test_oracle_uses_same_month_observations_and_needs_oracle_mode(history, points):
    gap = history.date.eq(pd.Timestamp("2023-04-01"))
    h = history.assign(rainfall=history.rainfall.where(~gap))
    o = fx.observed_oracle(h)
    assert o.predicted_rainfall_mm.isna().sum() == 1
    assert (o.issued_at > o.date).all()          # not available before the month: an upper bound only
    with pytest.raises(ValueError):
        fusion.build_features(points, o)
    _, fused, _ = fusion.build_features(points, o, oracle=True)
    assert fused.filter(like="rain_cov_").notna().any().any()


def _oof(pred_by_repeat, y):
    rows = [{"model": "RandomForest", "repeat": r, "point_id": f"P{i:02d}", "y_true": y[i], "y_pred": p[i],
             "prob_atrisk": float(p[i])} for r, p in enumerate(pred_by_repeat) for i in range(len(y))]
    return pd.DataFrame(rows)


def test_bootstrap_is_seeded_and_mcnemar_matches_exact_binomial():
    from scipy.stats import binomtest
    y = np.array([0, 1] * 15)
    base = _oof([np.zeros(30, int)] * 3, y)
    better = _oof([y.copy()] * 3, y)
    a = fx.bootstrap_delta(base, better, "RandomForest", n_boot=200, seed=1)
    b = fx.bootstrap_delta(base, better, "RandomForest", n_boot=200, seed=1)
    assert a == b and a["delta_kappa"] == pytest.approx(1.0) and a["kappa_ci_low"] > 0
    m = fx.mcnemar(base, better, "RandomForest")
    assert (m["baseline_only_correct"], m["variant_only_correct"]) == (0, 15)
    assert m["p_value_exact"] == pytest.approx(binomtest(15, 15, 0.5).pvalue)
    assert fx._kappa(y, y) == pytest.approx(1.0)
