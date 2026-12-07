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


def test_coverage_figure_marks_radar_months_without_a_scene_as_gaps(monkeypatch, tmp_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    dates = list(pd.date_range("2023-01-01", periods=4, freq="MS"))
    rows = []
    for i, d in enumerate(dates):
        rows.append({"date": d, "sensor": "Sentinel-2", "clear_share": 0.5, "n_acquisitions": 3})
        rows.append({"date": d, "sensor": "Sentinel-1", "clear_share": 0.0 if i == 2 else 1.0,
                     "n_acquisitions": 0 if i == 2 else 2})
    monkeypatch.setattr(SM, "out_dir", lambda kind=None: tmp_path)
    seen = {}
    orig = plt.Figure.savefig

    def grab(fig, *a, **k):
        ax = fig.axes[0]
        seen.update({ln.get_label(): ln.get_ydata() for ln in ax.get_lines()})
        return orig(fig, *a, **k)
    monkeypatch.setattr(plt.Figure, "savefig", grab)
    rain = pd.DataFrame({"rain_mm": [10.0, 20.0, 300.0, 40.0]}, index=pd.DatetimeIndex(dates))
    p = SM.coverage_figure(pd.DataFrame(rows), rain, "rainfall, CHIRPS (mm)")
    assert p.exists()
    s1 = pd.Series(seen["Sentinel-1"], dtype=float)
    assert s1.isna().tolist() == [False, False, True, False]          # a gap, not 0 % coverage
    assert list(seen["no Sentinel-1 scene"]) == [0.0]


def test_chirps_rain_reads_the_rain_yld_table(monkeypatch, tmp_path):
    from s2yld import config as C
    t = tmp_path / "rain_yld" / C.AOI / "tables"
    t.mkdir(parents=True)
    pd.DataFrame({"date": ["2018-01-01", "2018-02-01"], "chirps_mm": [1.5, 2.5]}).to_csv(
        t / "rain_source_agreement.csv", index=False)
    monkeypatch.setattr(C, "OUTPUTS", tmp_path)
    r = SM.chirps_rain(pd.date_range("2018-01-01", periods=3, freq="MS"))
    assert r["rain_mm"].tolist()[:2] == [1.5, 2.5] and pd.isna(r["rain_mm"].iloc[2])
    monkeypatch.setattr(C, "OUTPUTS", tmp_path / "nowhere")
    assert SM.chirps_rain(pd.date_range("2018-01-01", periods=3, freq="MS")) is None
