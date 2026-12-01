import numpy as np
import pandas as pd

from rainfall_analysis.pipeline import TARGET, engineer_features, prepare
from rainfall_analysis.eda import annual_summary
from rainfall_analysis.temporal_analysis import pairwise_lag_correlations, build_accumulations


def test_incomplete_year_is_flagged_and_not_called_annual_total():
    dates = pd.date_range("2020-01-01", periods=16, freq="MS")
    raw = pd.DataFrame({"location": "Sringeri", "date": dates,
                        TARGET: np.arange(16, dtype=float), "source_file": "test.xlsx"})
    clean, _ = prepare(raw)
    annual = annual_summary(clean).set_index("year")
    assert annual.loc[2020, "is_complete_year"]
    assert annual.loc[2020, "annual_total_mm"] == sum(range(12))
    assert not annual.loc[2021, "is_complete_year"]
    assert pd.isna(annual.loc[2021, "annual_total_mm"])
    assert annual.loc[2021, "observed_sum_mm"] == sum(range(12, 16))


def test_calendar_lag_does_not_compress_missing_month():
    dates = pd.date_range("2020-01-01", periods=4, freq="MS")
    raw = pd.DataFrame({"location": "Sringeri", "date": dates,
                        TARGET: [1.0, 2.0, np.nan, 4.0], "source_file": "test.xlsx"})
    clean, _ = prepare(raw)
    acf = pairwise_lag_correlations(clean, max_lag=1, min_pairs=1)
    assert acf.loc[0, "valid_pairs"] == 1


def test_accumulation_features_use_full_prior_calendar_window():
    dates = pd.date_range("2020-01-01", periods=16, freq="MS")
    raw = pd.DataFrame({"location": "Sringeri", "date": dates,
                        TARGET: np.arange(16, dtype=float), "source_file": "test.xlsx"})
    raw.loc[raw.date == pd.Timestamp("2020-05-01"), TARGET] = np.nan
    clean, _ = prepare(raw)
    features = engineer_features(clean)
    accum = build_accumulations(features).set_index("date")
    assert pd.isna(accum.loc[pd.Timestamp("2020-06-01"), "rainfall_roll_sum_3"])
    assert accum.loc[pd.Timestamp("2020-09-01"), "rainfall_roll_sum_3"] == 18.0
    assert accum.loc[pd.Timestamp("2020-09-01"), "prior_3_observed_count"] == 3
    assert accum.loc[pd.Timestamp("2020-05-01"), "rainfall_missing"]
