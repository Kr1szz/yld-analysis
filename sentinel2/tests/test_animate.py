"""Offline tests for the month-by-month animations (synthetic arrays; no network, no imagery)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from s2yld import animate as A  # noqa: E402
from s2yld import config as C  # noqa: E402


def test_months_run_from_the_2018_reference_year():
    m = A.months()
    assert len(m) == 107 and m[0] == pd.Timestamp("2018-01-01") and m[-1] == pd.Timestamp("2026-11-01")
    assert A.BASELINE_YEAR == 2018 and A.PERSIST_WINDOW_MONTHS == 24


def test_decline_uses_the_reference_month_and_a_rolling_persistence_window(monkeypatch):
    shape = (40, 40)
    areca = np.ones(shape, bool)
    ref = np.full(shape, 0.5, "float32")
    low = ref.copy()
    low[:4, :4] = 0.1                                    # a garden that lost NDRE against 2018
    seen = []

    def read_month(d, kind):
        if kind == "NDVI":
            return np.full(shape, 0.8, "float32"), None             # clear canopy: not cloud-contaminated
        seen.append(d)
        return ((ref if d.year == 2018 else low) + np.random.default_rng(d.year * 12 + d.month).normal(0, 0.01, shape), None)
    monkeypatch.setattr(A, "read_month", read_month)
    monkeypatch.setattr(A, "MIN_ARECA_PIXELS", 10)
    monkeypatch.setattr(A, "PERSIST_WINDOW_MONTHS", 6)          # a short window, so 2023 drops out by 2024-03
    dates = [pd.Timestamp(2018, 1, 1), pd.Timestamp(2023, 1, 1), pd.Timestamp(2023, 2, 1), pd.Timestamp(2023, 3, 1),
             pd.Timestamp(2024, 1, 1), pd.Timestamp(2024, 2, 1), pd.Timestamp(2024, 3, 1)]
    out = {d: (cls, pers) for d, cls, pers, _ in A.decline_frames(dates, areca)}
    assert pd.Timestamp(2018, 1, 1) not in out                   # the reference year has no frame
    assert pd.Timestamp(2018, 2, 1) in seen                      # Feb 2023 is compared with Feb 2018
    assert (out[pd.Timestamp(2023, 3, 1)][0][:4, :4] >= 3).all()  # Suspected (4 = persistent) ...
    assert out[pd.Timestamp(2023, 3, 1)][1][:4, :4].all()         # ... three in a row: persistent
    assert not out[pd.Timestamp(2024, 1, 1)][1].any()             # 2023 left the 6-month window: one month
    assert not out[pd.Timestamp(2024, 2, 1)][1].any()             # two
    assert out[pd.Timestamp(2024, 3, 1)][1][:4, :4].all()         # three: persistent again


def test_robust_z_and_classes_use_the_label_thresholds():
    rng = np.random.default_rng(0)
    delta = rng.normal(0, 0.02, (60, 60)).astype("float32")
    delta[:5, :5] -= 0.2                      # a clearly declining patch
    delta[10, 10] = np.nan                    # cloud
    mask = np.ones_like(delta, bool)
    mask[:, -1] = False                       # not arecanut
    z = A.robust_z(delta, mask, min_pixels=100)
    assert np.isnan(z[10, 10]) and np.isnan(z[0, -1])
    assert abs(np.nanmedian(z)) < 1e-6                         # taluk-wide shift removed
    cls = A.classify_decline(z)
    assert (cls[:5, :5] == 3).all()                              # Suspected decline
    assert cls[10, 10] == 0 and cls[0, -1] == 0                  # no data
    assert set(np.unique(cls)) <= {0, 1, 2, 3}
    zz = np.array([[-0.49, -0.5, -1.49, -1.5]], "float32")
    assert A.classify_decline(zz).tolist() == [[1, 2, 2, 3]]   # thresholds are inclusive, as labels.py


def test_robust_z_refuses_too_few_or_constant_pixels():
    assert A.robust_z(np.zeros((5, 5)), np.ones((5, 5), bool), min_pixels=100) is None
    assert A.robust_z(np.zeros((20, 20)), np.ones((20, 20), bool), min_pixels=10) is None   # MAD = 0


def test_persistence_needs_repeated_suspected_months():
    p = A.Persistence((1, 3))
    seq = [np.array([[3, 3, 1]], "uint8"), None, np.array([[3, 1, 3]], "uint8"),
           np.array([[3, 0, 3]], "uint8"), np.array([[1, 3, 3]], "uint8")]
    out = [p.update(pd.Timestamp(2024, i + 1, 1), s) for i, s in enumerate(seq)]
    assert not out[2].any()                    # only two Suspected months so far
    assert out[3].tolist() == [[True, False, False]]
    # pixel 0: 3 of 4 clear months; pixel 1: 2 of 3; pixel 2: 3 of 4
    assert out[4].tolist() == [[True, False, True]]


def test_gauge_gaps_are_filled_from_era5_without_overwriting_gauge_months():
    idx = pd.date_range("2023-03-01", periods=4, freq="MS")
    gauge = pd.Series([10.0, np.nan, np.nan, 40.0], idx)
    era5 = pd.Series([99.0, 20.0, np.nan, 99.0], idx)
    f = A.fill_gauge_gaps(gauge, era5)
    assert f.rain_mm.tolist()[:2] == [10.0, 20.0] and np.isnan(f.rain_mm.iloc[2]) and f.rain_mm.iloc[3] == 40.0
    assert f.rain_source.tolist() == ["gauge", "ERA5", "missing", "gauge"]


def test_timeline_and_gif(tmp_path):
    import matplotlib.pyplot as plt
    dates = A.months()
    vals = np.arange(len(dates), dtype=float)
    vals[[5, 6]] = np.nan
    frames = []
    for d in dates[:3]:
        fig, ax, lax, tax = A.frame_figure("t", "s")
        A.placeholder(ax, "No clear-sky Sentinel-2 data")
        A.timeline(tax, dates, vals, d, color="#157f3b", ylabel="y")
        assert tax.get_xlim()[1] > len(dates) - 1           # every month on the strip
        assert any(line.get_xdata()[0] == dates.index(d) for line in tax.get_lines())   # current-month marker
        frames.append(A.to_image(fig))
    assert frames[0].size == (900, 720)
    gif = A.write_gif(frames, tmp_path / "x.gif", frame_ms=500, last_ms=2000)
    from PIL import Image
    im = Image.open(gif)
    assert im.n_frames == 3 and im.info.get("loop") == 0
    durations = []
    for i in range(im.n_frames):
        im.seek(i)
        durations.append(im.info["duration"])
    assert durations == [500, 500, 2000]
    plt.close("all")


def test_decline_raster_round_trip(tmp_path, monkeypatch):
    import rasterio
    from rasterio.transform import from_origin
    monkeypatch.setattr(C, "IMAGERY", tmp_path)
    grid = A.Grid(from_origin(500000, 1500000, 20, 20), rasterio.crs.CRS.from_epsg(32643), (4, 5))
    cls = np.array([[0, 1, 2, 3, 4]] * 4, "uint8")
    (tmp_path / "monthly").mkdir()
    p = A.write_decline(pd.Timestamp("2024-03-01"), cls, grid)
    assert p.name == "s2_2024_03_decline.tif"
    with rasterio.open(p) as src:
        assert (src.read(1) == cls).all() and src.nodata == 0 and src.tags()["class_4"] == "Persistent decline"
    assert grid.extent == [500000, 500100, 1499920, 1500000]


@pytest.mark.parametrize("month,empty", [(2, False), (7, True)])
def test_read_month_returns_none_for_months_without_files(tmp_path, monkeypatch, month, empty):
    import rasterio
    from rasterio.transform import from_origin
    monkeypatch.setattr(C, "IMAGERY", tmp_path)
    (tmp_path / "monthly").mkdir()
    if not empty:
        with rasterio.open(tmp_path / "monthly" / f"s2_2024_{month:02d}_NDVI.tif", "w", driver="GTiff", height=2,
                           width=2, count=1, dtype="float32", crs="EPSG:32643",
                           transform=from_origin(0, 40, 20, 20)) as dst:
            dst.write(np.full((1, 2, 2), 0.7, "float32"))
    r = A.read_month(pd.Timestamp(2024, month, 1), "NDVI")
    assert (r is None) == empty
    if r is not None:
        assert r[0].shape == (2, 2) and r[1].shape == (2, 2)


def test_preview_marks_months_not_on_disk_as_pending_not_cloud(monkeypatch, tmp_path):
    from s2yld import imagery as I
    monkeypatch.setattr(I, "monthly_paths", lambda y, m, out_dir=None: {
        k: tmp_path / f"s2_{y}_{m:02d}_{k}.{'json' if k == 'empty' else 'tif'}" for k in ("NDVI", "NDRE", "FCC", "empty")})
    (tmp_path / "s2_2018_08_empty.json").write_text("{}")          # downloaded: no scenes (cloud)
    (tmp_path / "s2_2018_09_NDVI.tif").write_text("partly written")   # unreadable: still pending
    dates = [pd.Timestamp(2018, 8, 1), pd.Timestamp(2018, 9, 1), pd.Timestamp(2018, 10, 1)]
    pend = A.pending_months(dates)
    assert pend == {pd.Timestamp(2018, 9, 1), pd.Timestamp(2018, 10, 1)}
    monkeypatch.setattr(A, "PENDING", pend)
    assert A.read_month(pd.Timestamp(2018, 9, 1), "NDVI") is None
    assert A._no_data(pd.Timestamp(2018, 10, 1), "cloud").startswith("Not downloaded")
    assert A._no_data(pd.Timestamp(2018, 8, 1), "cloud") == "cloud"


def test_full_run_refuses_to_draw_a_failed_month_as_cloud(monkeypatch):
    import pytest
    monkeypatch.setattr(A, "ensure_monthly", lambda *a, **k: pd.DataFrame())
    monkeypatch.setattr(A, "pending_months", lambda dates: frozenset({pd.Timestamp(2019, 7, 1)}))
    with pytest.raises(RuntimeError, match="2019-07"):
        A.run({"taluk": None}, log=lambda m: None, dates=[pd.Timestamp(2019, 7, 1)])



def test_persistence_forgets_months_older_than_the_window():
    p = A.Persistence((1, 1), window=24)
    sus = np.array([[3]], "uint8")
    for m in (1, 2, 3):                                            # Suspected Jan-Mar 2022
        out = p.update(pd.Timestamp(2022, m, 1), sus)
    assert out.all()
    healthy = np.array([[1]], "uint8")
    assert p.update(pd.Timestamp(2023, 12, 1), healthy).all()        # Jan 2022 still inside (24 months)
    assert not p.update(pd.Timestamp(2024, 1, 1), healthy).any()     # Jan 2022 left: 2 Suspected, not enough


def test_persistence_is_reported_only_once_the_window_is_full(monkeypatch):
    shape = (40, 40)                                   # >= MIN_ARECA_PIXELS (bound as robust_z's default)
    areca = np.ones(shape, bool)

    def read_month(d, kind):
        if kind == "NDVI":
            return np.full(shape, 0.8, "float32"), None
        a = np.full(shape, 0.5, "float32") + np.random.default_rng(d.year * 12 + d.month).normal(0, 0.01, shape)
        if d.year > 2018:
            a[:3, :3] = 0.1
        return a, None
    monkeypatch.setattr(A, "read_month", read_month)
    monkeypatch.setattr(A, "MIN_ARECA_PIXELS", 10)
    assert A.persist_full_from() == pd.Timestamp("2020-12-01")
    dates = list(pd.date_range("2018-01-01", "2021-02-01", freq="MS"))
    out = {d: pers for d, _, pers, _ in A.decline_frames(dates, areca)}
    assert not out[pd.Timestamp("2019-06-01")].any() and not out[pd.Timestamp("2020-11-01")].any()
    assert out[pd.Timestamp("2020-12-01")][:3, :3].all()



def test_a_cloud_contaminated_month_or_reference_gets_no_classes(monkeypatch):
    shape = (40, 40)
    areca = np.ones(shape, bool)

    def read_month(d, kind):
        if kind == "NDVI":                          # July 2018 (the July reference) is cloud the SCL missed
            return np.full(shape, 0.15 if (d.year, d.month) == (2018, 7) else 0.8, "float32"), None
        return np.random.default_rng(d.year * 12 + d.month).normal(0.5, 0.05, shape).astype("float32"), None
    monkeypatch.setattr(A, "read_month", read_month)
    dates = [pd.Timestamp(2018, 6, 1), pd.Timestamp(2018, 7, 1), pd.Timestamp(2019, 6, 1), pd.Timestamp(2019, 7, 1)]
    out = {d: (cls, st) for d, cls, _, st in A.decline_frames(dates, areca)}
    assert out[pd.Timestamp(2019, 6, 1)][0] is not None
    cls, st = out[pd.Timestamp(2019, 7, 1)]
    assert cls is None and st["decline_note"].startswith("cloud missed") and "2018-07" in st["decline_note"]
