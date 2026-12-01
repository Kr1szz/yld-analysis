from pathlib import Path
import numpy as np
import pandas as pd
import pytest

from rainfall_analysis.pipeline import (FEATURES, TARGET, engineer_features, prepare, score,
                               load_workbook, estimator, chronological_split, inference)
import joblib


def sample():
    dates = pd.date_range("2020-01-01", periods=16, freq="MS")
    return pd.DataFrame({"location": ["Sringeri"] * 16, "date": dates,
                         TARGET: np.arange(16, dtype=float), "source_file": "memory.xlsx"})


def test_excel_loading_and_month_dates():
    path = next((Path(__file__).resolve().parents[1] / "data" / "raw").glob("*03_04_16*.xlsx"))
    loaded = load_workbook(path, "Sringeri")
    assert loaded.date.dt.day.eq(1).all()
    assert loaded.date.dt.year.min() == 2021
    assert loaded.location.eq("Sringeri").all()


def test_missing_month_reindex_preserves_nan():
    raw = sample().drop(index=4).reset_index(drop=True)
    cleaned, _ = prepare(raw)
    missing = cleaned.loc[cleaned.date == pd.Timestamp("2020-05-01"), TARGET]
    assert len(cleaned) == 16 and missing.isna().all()


def test_duplicate_identical_collapses_but_conflicts_raise():
    raw = sample()
    collapsed, report = prepare(pd.concat([raw, raw.iloc[[0]]], ignore_index=True))
    assert len(collapsed) == len(raw) and report["duplicate_rows_removed"] == 1
    bad = pd.concat([raw, raw.iloc[[0]].assign(rainfall=999)], ignore_index=True)
    with pytest.raises(ValueError, match="Conflicting duplicate"):
        prepare(bad)


def test_zero_and_location_separation_are_preserved():
    raw = sample(); raw.loc[0, TARGET] = 0
    sulya = raw.assign(location="Sulya")
    clean, _ = prepare(pd.concat([raw, sulya], ignore_index=True))
    assert set(clean.location) == {"Sringeri", "Sulya"}
    assert (clean.loc[clean.date == pd.Timestamp("2020-01-01"), TARGET] == 0).all()
    assert set(clean.rainfall_unit) == {"mm"}


def test_lag_and_rolling_features_are_prior_only():
    feat = engineer_features(sample())
    assert feat.loc[3, "rainfall_lag_1"] == 2
    assert feat.loc[3, "rainfall_roll_mean_3"] == 1
    # Changing a future observation must not alter any earlier feature row.
    changed = sample(); changed.loc[10, TARGET] = 5000
    other = engineer_features(changed)
    cols = [c for c in FEATURES if c != "month_sin" and c != "month_cos"]
    pd.testing.assert_series_equal(feat.loc[:9, cols].stack(), other.loc[:9, cols].stack())


def test_target_month_value_never_enters_its_own_predictors():
    original = engineer_features(sample())
    changed_raw = sample()
    changed_raw.loc[7, TARGET] = 9999
    changed = engineer_features(changed_raw)
    assert original.loc[7, FEATURES].equals(changed.loc[7, FEATURES])
    # Once month 7 is in the past, it is correctly available as month 8's lag.
    assert changed.loc[8, "rainfall_lag_1"] == 9999


def test_metrics_and_model_prediction_shape():
    assert score(pd.Series([1., 2.]), np.array([1., 3.]))["mae"] == 0.5
    model = estimator("RandomForest", {"n_estimators": 5, "max_depth": 2,
                                        "min_samples_leaf": 1, "min_samples_split": 2})
    x = pd.DataFrame(np.random.default_rng(1).normal(size=(10, len(FEATURES))), columns=FEATURES)
    model.fit(x.iloc[:8], np.arange(8, dtype=float))
    assert model.predict(x.iloc[8:]).shape == (2,)


def test_chronological_holdout_is_contiguous_and_later():
    feat = engineer_features(sample())
    train, test = chronological_split(feat, holdout_months=4)
    assert train.date.max() < test.date.min()
    assert test.date.min() == pd.Timestamp("2021-01-01")


def test_saved_model_can_be_reloaded(tmp_path):
    x = pd.DataFrame(np.random.default_rng(2).normal(size=(12, len(FEATURES))), columns=FEATURES)
    model = estimator("RandomForest", {"n_estimators": 5, "max_depth": 2,
                                        "min_samples_leaf": 1, "min_samples_split": 2})
    model.fit(x.iloc[:10], np.arange(10, dtype=float))
    path = tmp_path / "bundle.joblib"
    joblib.dump({"model": model, "metadata": {"feature_names": FEATURES}}, path)
    assert inference(path, x.iloc[10:]).shape == (2,)
