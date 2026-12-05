"""Monthly S1/S3 preview: which months count as 'not downloaded yet' (offline)."""
import pandas as pd

from s2yld import sensors_monthly as SM


def test_missing_months_before_the_last_built_one_are_no_scenes_not_pending(monkeypatch, tmp_path):
    dates = list(pd.date_range("2023-01-01", periods=6, freq="MS"))
    built_s1 = {(2023, 1), (2023, 2), (2023, 4)}          # March: no scenes; May-June: not reached yet
    monkeypatch.setattr(SM, "s1_path", lambda y, m: tmp_path / ("s1_ok" if (y, m) in built_s1 else "missing"))
    monkeypatch.setattr(SM, "s3_path", lambda y, m: tmp_path / "missing")      # S3 has not started
    (tmp_path / "s1_ok").touch()
    pend = SM.not_downloaded(dates)
    s1 = sorted(d.month for s, d in pend if s == "Sentinel-1")
    s3 = sorted(d.month for s, d in pend if s == "Sentinel-3")
    assert s1 == [5, 6] and s3 == [1, 2, 3, 4, 5, 6]
