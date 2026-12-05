"""Time-series features on synthetic series (Improvements, Phase E)."""
import numpy as np
import pandas as pd

from s2yld import timeseries as T


def _t():
    return T.decimal_years(pd.date_range("2023-01-01", "2024-04-01", freq="MS"))


def test_harmonic_fit_recovers_known_amplitude_peak_and_trend():
    t = _t()
    peak_month = 3.0                                                 # maximum in early April (month-of-year 3.0)
    y = 0.4 + 0.05 * (t - t.mean()) + 0.1 * np.cos(2 * np.pi * (t - peak_month / 12))
    Y = np.column_stack([y, y])
    Y[5:9, 1] = np.nan                                               # monsoon gap in the second column
    h = T.harmonic_fit(t, Y)
    assert np.allclose(h["amp1"], 0.1, atol=1e-6) and np.allclose(h["amp2"], 0, atol=1e-6)
    assert np.allclose(h["peak1"], peak_month, atol=1e-4)
    assert np.allclose(h["trend"], 0.05, atol=1e-6) and np.allclose(h["mean"], 0.4, atol=1e-6)
    assert h["n_obs"].tolist() == [16, 12]


def test_too_few_observations_stay_missing():
    t = _t()
    Y = np.full((len(t), 1), np.nan)
    Y[:5, 0] = 0.3
    h = T.harmonic_fit(t, Y)
    assert np.isnan(h["amp1"][0]) and np.isnan(h["resid_sd"][0])
    f = T.features(t, {"NDRE": Y, "NDVI": Y})
    assert set(T.FEATURE_ORDER) == set(f) and np.isnan(f["ts_ndre_mean"][0])


def test_theil_sen_ignores_an_outlier():
    t = _t()
    y = 0.5 - 0.1 * t
    y[3] = 5.0
    assert np.isclose(T.theil_sen(t, y[:, None])[0], -0.1)


def test_negative_break_found_at_the_right_month():
    t = _t()
    y = np.where(np.arange(len(t)) < 9, 0.5, 0.3)                   # drop of 0.2 from the 10th month
    mag, when = T.largest_negative_break(t, y[:, None].astype(float))
    assert np.isclose(mag[0], -0.2) and np.isclose(when[0], t[9])
