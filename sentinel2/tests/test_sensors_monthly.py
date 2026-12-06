"""Monthly S1/S3 preview: which months count as 'not downloaded yet' (offline)."""
import pandas as pd

from s2yld import sensors_monthly as SM


def test_missing_months_before_the_last_built_one_are_no_scenes_not_pending(monkeypatch, tmp_path):
    monkeypatch.setattr(SM, "S3_MONTHLY", True)
    dates = list(pd.date_range("2023-01-01", periods=6, freq="MS"))
    built_s1 = {(2023, 1), (2023, 2), (2023, 4)}          # March: no scenes; May-June: not reached yet
    monkeypatch.setattr(SM, "s1_path", lambda y, m: tmp_path / ("s1_ok" if (y, m) in built_s1 else "missing"))
    monkeypatch.setattr(SM, "s3_path", lambda y, m: tmp_path / "missing")      # S3 has not started
    (tmp_path / "s1_ok").touch()
    pend = SM.not_downloaded(dates)
    s1 = sorted(d.month for s, d in pend if s == "Sentinel-1")
    s3 = sorted(d.month for s, d in pend if s == "Sentinel-3")
    assert s1 == [5, 6] and s3 == [1, 2, 3, 4, 5, 6]


def test_monthly_sentinel3_is_opt_in(monkeypatch, tmp_path):
    assert SM.S3_MONTHLY is False and SM.monthly_sensors() == ("Sentinel-2", "Sentinel-1")
    dates = list(pd.date_range("2023-01-01", periods=3, freq="MS"))
    monkeypatch.setattr(SM, "s1_path", lambda y, m: tmp_path / "missing")
    monkeypatch.setattr(SM, "s3_path", lambda y, m: tmp_path / "missing")
    assert {s for s, _ in SM.not_downloaded(dates)} == {"Sentinel-1"}      # S3 is never "pending" by default
    monkeypatch.setattr(SM, "read_s2", lambda d: None)
    cov = SM.coverage_table(dates, lambda g: None)
    assert set(cov.sensor) == {"Sentinel-2", "Sentinel-1"}
