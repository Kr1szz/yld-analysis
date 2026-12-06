"""Offline tests for the Sentinel-1 layer of the multi-sensor extension (no network, synthetic data)."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # shared synthetic builders in test_pipeline.py

from s2yld import config as C  # noqa: E402
from s2yld import s1  # noqa: E402


def test_db_and_linear_round_trip_and_no_data():
    lin = np.array([1.0, 0.1, 0.01, 0.0, -1.0, np.nan])
    db = s1.to_db(lin)
    assert db[:3] == pytest.approx([0.0, -10.0, -20.0])
    assert np.isnan(db[3:]).all()                       # zero, negative and missing are no data
    assert s1.to_linear(db[:3]) == pytest.approx(lin[:3])


def test_median_is_taken_in_linear_power_not_in_db():
    stack = np.array([0.01, 0.02, 1.0])                  # -20, -17, 0 dB
    assert s1.linear_median_db(stack) == pytest.approx(10 * np.log10(0.02))
    # averaging dB values would give a different (wrong) answer for the mean; the median of a monotone
    # transform is the same either way, so check that no-data never enters the median instead
    with_nodata = np.array([0.01, 0.02, 1.0, 0.0, -5.0])
    assert s1.linear_median_db(with_nodata) == pytest.approx(10 * np.log10(0.02))


def test_window_mean_is_linear_and_ignores_no_data():
    img = np.full((7, 7), 0.01)
    img[3, 3] = 1.0                                      # one bright pixel in a dark 3x3 window
    img[0, 0] = np.nan
    m = s1.window_mean_linear(img, rows=[3, 0, 10], cols=[3, 0, 10], size=3)
    assert m[0] == pytest.approx((8 * 0.01 + 1.0) / 9)   # linear mean, not dB mean
    assert m[1] == pytest.approx(0.01)                   # NaN corner skipped, edge window clipped
    assert np.isnan(m[2])                                # outside the image


def test_rvi_formula_and_range():
    vv, vh = np.array([0.1, 0.2, 0.0]), np.array([0.025, 0.05, 0.1])
    r = s1.rvi(vv, vh)
    assert r[0] == pytest.approx(4 * 0.025 / 0.125)
    assert r[1] == pytest.approx(4 * 0.05 / 0.25)
    assert np.isnan(r[2])                                # no VV, no index


def _item(orbit, mode="IW", platform="SENTINEL-1A"):
    return SimpleNamespace(properties={"sat:orbit_state": orbit, "sar:instrument_mode": mode, "platform": platform})


def test_orbit_state_and_mode_filter():
    items = [_item("descending"), _item("ascending"), _item("DESCENDING"), _item("descending", mode="EW")]
    kept = s1.filter_items(items, "descending")
    assert len(kept) == 2 and all(k.properties["sar:instrument_mode"] == "IW" for k in kept)
    assert len(s1.filter_items(items, None)) == 3        # no orbit filter, still IW only
    assert {s1.normalise_platform(p) for p in ("sentinel-1a", "SENTINEL-1A", None)} == {"SENTINEL-1A", "UNKNOWN"}


def test_season_ranges_and_coarse_grid():
    assert s1.season_range(2024, "monsoon") == ("2024-06-01", "2024-09-30")
    assert s1.season_range(2024, "post") == ("2024-10-01", "2024-12-31")
    from rasterio.transform import from_origin
    grid = {"transform": from_origin(500000, 1500000, 10, 10), "crs": C.UTM, "shape": (101, 50)}
    g = s1.coarse_grid(grid, 20)
    assert g["shape"] == (51, 25) and g["transform"].a == 20 and g["transform"].c == 500000
    assert g["bounds"] == (500000, 1500000 - 51 * 20, 500000 + 25 * 20, 1500000)


# ----------------------------------------------------------------------------- features: parity and leakage
def _write_seasonal(path, vh_db, vv_db, transform):
    import rasterio
    vh_lin, vv_lin = 10 ** (vh_db / 10), 10 ** (vv_db / 10)
    layers = {"s1_vv_db": vv_db, "s1_vh_db": vh_db, "s1_vh_vv_db": vh_db - vv_db,
              "s1_rvi": 4 * vh_lin / (vv_lin + vh_lin)}
    with rasterio.open(path, "w", driver="GTiff", height=vh_db.shape[0], width=vh_db.shape[1], count=4,
                       dtype="float32", crs=C.UTM, transform=transform, nodata=np.nan) as dst:
        for i, (k, v) in enumerate(layers.items(), start=1):
            dst.write(v.astype("float32"), i)
            dst.set_band_description(i, k)


@pytest.fixture
def s1_rasters(tmp_path, monkeypatch):
    from rasterio.transform import from_origin
    monkeypatch.setattr(C, "IMAGERY", tmp_path)
    tr = from_origin(500000, 1500000, 20, 20)
    rng = np.random.default_rng(0)
    for y in (2023, 2024):
        for s in ("dry", "monsoon"):
            vh = -14 + rng.normal(0, 1, (30, 30)) - (2 if s == "dry" else 0) - (0.5 if y == 2024 else 0)
            _write_seasonal(tmp_path / f"anc_s1_{y}_{s}.tif", vh, vh + 6, tr)
    # a 2025 file exists too; it must never be read (label year)
    _write_seasonal(tmp_path / "anc_s1_2025_monsoon.tif", np.full((30, 30), 99.0), np.full((30, 30), 99.0), tr)
    return tr


def test_point_and_pixel_s1_features_are_identical_at_the_points(s1_rasters):
    from pyproj import Transformer

    from s2yld import sensor_features as SF
    to_ll = Transformer.from_crs(C.UTM, C.WGS84, always_xy=True)
    xs, ys = 500000 + 20 * np.array([3, 10, 22]) + 10, 1500000 - 20 * np.array([4, 15, 27]) - 10   # cell centres
    lon, lat = to_ll.transform(xs, ys)
    pts = pd.DataFrame({"point_id": ["P1", "P2", "P3"], "lon": lon, "lat": lat})
    P = SF.s1_point_features(pts, canopy_ids=["P1", "P2", "P3"])
    assert list(P.columns) == SF.s1_feature_names()
    assert not any("2025" in c or "_25" in c for c in P.columns)          # never the label year
    assert np.isfinite(P.drop(columns=[c for c in P if c.startswith("s1_relvh")]).values).all()
    grid = {"transform": s1_rasters, "crs": C.UTM, "shape": (30, 30)}
    canopy = np.zeros(900, bool)
    canopy[[4 * 30 + 3, 15 * 30 + 10, 27 * 30 + 22]] = True               # the three point cells
    pix = SF.s1_pixel_features(grid, canopy)
    for i, (r, c) in enumerate([(4, 3), (15, 10), (27, 22)]):
        for name in SF.s1_feature_names():
            assert pix[name][r * 30 + c] == pytest.approx(P[name].iloc[i]), name   # identical recipe
    SF.check_parity(SF.s1_feature_names(), pix)
    with pytest.raises(ValueError, match="do not match"):
        SF.check_parity(["s1_vh_dry_2023", "lst_day_mean_2023"], pix)


def test_missing_seasonal_composite_fails_loudly(tmp_path, monkeypatch):
    from s2yld import sensor_features as SF
    monkeypatch.setattr(C, "IMAGERY", tmp_path)
    with pytest.raises(FileNotFoundError, match="s1 step"):
        SF.s1_point_features(pd.DataFrame({"point_id": ["P1"], "lon": [75.2], "lat": [13.4]}), ["P1"])


def test_regression_joins_s1_on_the_origin_month_only():
    from s2yld.features import clean, regression_frame
    from test_pipeline import synthetic_points
    df = clean(synthetic_points(n_pts=6))
    months = pd.date_range("2023-01-01", "2025-12-01", freq="MS")
    s1m = pd.DataFrame([(p, m, float(m.month), float(m.year), 0.5) for p in df.point_id.unique() for m in months],
                       columns=["point_id", "date", "s1_vh_db", "s1_vh_vv_db", "s1_rvi"])
    R = regression_frame(df, monthly={"s1": s1m})
    assert (R["s1_vh_db"] == R["date"].dt.month).all()          # month t, not the target month
    assert (R["s1_vh_vv_db"] == R["date"].dt.year).all()
    assert (R["target_date"] > R["date"]).all()
    base = regression_frame(df)
    assert list(base.columns) == [c for c in R.columns if not c.startswith("s1_")]   # default unchanged
    with pytest.raises(ValueError, match="duplicate"):
        regression_frame(df, monthly={"s1": pd.concat([s1m, s1m.head(1)])})


def test_regression_grid_uses_identical_rows_and_origin_month_inputs():
    from s2yld.features import clean
    from s2yld.regression_grid import GRID, run_grid, variant_features
    from test_pipeline import synthetic_points
    df = clean(synthetic_points(n_pts=12))
    months = pd.date_range("2023-01-01", "2025-12-01", freq="MS")
    s1m = pd.DataFrame([(p, m, -14.0 + 0.1 * m.month, -6.0, 0.8) for p in df.point_id.unique() for m in months],
                       columns=["point_id", "date", "s1_vh_db", "s1_vh_vv_db", "s1_rvi"])
    res = run_grid(df, gauge=None, s1_monthly=s1m, lst_monthly=None, variants=("base", "s1", "gauge", "lst"),
                   log=lambda *_: None)
    assert set(res["skipped"]) == {"gauge", "lst"}                  # inputs absent -> skipped, not faked
    m = res["metrics"]
    n = m.groupby("variant")[["n_train", "n_test"]].first()
    assert n.loc["base"].tolist() == n.loc["s1"].tolist()          # identical rows for every variant
    assert set(variant_features(GRID["gauge_s1_lst"])) >= {"gauge_rain_mm", "s1_vh_db", "lst_day_mean_c"}
    assert set(res["missing"]["feature"]) == {"s1_vh_db", "s1_vh_vv_db", "s1_rvi"}


def test_missing_rainfall_outputs_fail_clearly(tmp_path):
    from s2yld.weather import require_rainfall_outputs
    with pytest.raises(FileNotFoundError, match="rainfall stage"):
        require_rainfall_outputs(tmp_path / "outputs" / "rainfall" / "data" / "cleaned_rainfall.csv")


def test_retries_refresh_the_token_and_finally_raise(monkeypatch):
    from s2yld import imagery, s1
    forgotten, calls = [], []
    monkeypatch.setattr(imagery, "forget_token", lambda c=None: forgotten.append(c))

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise OSError("read failed")
        return "ok"
    assert s1._with_retries(flaky, log=lambda m: None, wait=0) == "ok"
    assert len(calls) == 3 and forgotten == [None] * 2      # every collection (S1 and S2 reads share it)
    import pytest
    with pytest.raises(OSError):
        s1._with_retries(lambda: (_ for _ in ()).throw(OSError("down")), log=lambda m: None, attempts=2, wait=0)


def test_frames_without_points_are_not_scenes():
    from types import SimpleNamespace

    from shapely.geometry import box, mapping

    from s2yld.s1 import covering_items
    near = SimpleNamespace(id="covers", geometry=mapping(box(75.0, 13.0, 75.5, 13.5)))
    edge = SimpleNamespace(id="edge", geometry=mapping(box(75.22, 13.32, 75.28, 13.38)))  # in the bbox, no point
    got = covering_items([near, edge], lon=[75.2, 75.3], lat=[13.3, 13.4])
    assert [it.id for it in got] == ["covers"]


def test_single_polarisation_scenes_are_skipped():
    from types import SimpleNamespace
    from s2yld import s1
    mk = lambda i, assets: SimpleNamespace(id=i, assets=dict.fromkeys(assets),
                                           properties={"sar:instrument_mode": "IW", "sat:orbit_state": "descending"})
    items = [mk("dual", ["vv", "vh"]), mk("vv_only", ["vv"])]
    assert [it.id for it in s1.filter_items(items)] == ["dual"]


def test_overview_role_on_vh_is_normalised_for_odc():
    import pystac
    from odc.stac import parse_item
    from s2yld.ancillary import s1_data_roles
    it = pystac.Item("x", {"type": "Point", "coordinates": [75.2, 13.4]}, [75.2, 13.4, 75.2, 13.4],
                     __import__("datetime").datetime(2026, 1, 16), {"proj:code": "EPSG:32643",
                     "proj:shape": [10, 10], "proj:transform": [10, 0, 500000, 0, -10, 1500000, 0, 0, 1]})
    for b, roles in (("vv", ["data"]), ("vh", ["data", "overview"])):
        it.add_asset(b, pystac.Asset(f"https://example/{b}.tif", media_type=pystac.MediaType.COG, roles=roles,
                                     extra_fields={"raster:bands": [{"data_type": "float32", "nodata": -32768}]}))
    fixed = s1_data_roles([it])[0]
    assert fixed.assets["vh"].roles == ["data"] and it.assets["vh"].roles == ["data", "overview"]   # a copy
    assert {k for k, _ in parse_item(fixed).bands} >= {"vv", "vh"}


def test_s1_layer_is_built_day_by_day_and_drops_a_day_that_never_reads(monkeypatch, tmp_path):
    from datetime import datetime
    from types import SimpleNamespace

    import numpy as np
    import odc.stac
    import rasterio
    import xarray as xr
    from rasterio.transform import from_origin

    from s2yld import ancillary as A
    from s2yld import config as C
    from s2yld import s1 as S1
    grid = {"transform": from_origin(500000, 1500040, 10, 10), "crs": "EPSG:32643", "shape": (4, 4),
            "bounds": (500000, 1500000, 500040, 1500040)}
    mk = lambda d: SimpleNamespace(id=f"S1_{d}", datetime=datetime(2025, 1, d), assets={"vv": 0, "vh": 0},
                                   properties={"platform": "sentinel-1a", "sat:orbit_state": "descending"})
    monkeypatch.setattr(A, "_search", lambda *a, **k: [mk(5), mk(17), mk(29)])
    monkeypatch.setattr(A, "_sign_items", lambda its, c: its)
    monkeypatch.setattr(A, "s1_data_roles", lambda its: its)
    monkeypatch.setattr(S1, "_with_retries", lambda fn, log=print, **k: fn())
    level = {5: 0.01, 17: 0.03, 29: None}                # day 29 never reads

    def load(items, **kw):
        d = items[0].datetime.day
        if level[d] is None:
            raise RuntimeError("TIFFReadEncodedTile() failed")
        v = np.full((1, 4, 4), level[d], "float32")
        xs, ys = 500005 + 10 * np.arange(4), 1500035 - 10 * np.arange(4)
        return xr.Dataset({"vv": (("time", "y", "x"), v * 4), "vh": (("time", "y", "x"), v)},
                          coords={"time": [np.datetime64(f"2025-01-{d:02d}")], "x": xs, "y": ys})
    monkeypatch.setattr(odc.stac, "load", load)
    out = A.build_s1(grid, tmp_path / "anc_s1_2025_dry.tif", year=2025, months=(1,), with_rvi=True, tag="t")
    with rasterio.open(out) as src:
        vh = src.read(list(src.descriptions).index("s1_vh_db") + 1)
        tags = src.tags()
    assert np.allclose(vh, 10 * np.log10(0.02), atol=1e-4)          # median of the two readable days
    assert tags["dropped_unreadable_dates"] == "2025-01-29" and tags["n_scenes"] == "2"
    assert not list((tmp_path / "_daycache").rglob("*.tif"))


def test_parallel_map_keeps_input_order_and_raises(monkeypatch):
    import time

    from s2yld import ancillary as A

    def slow(x):                                          # later items finish first
        time.sleep(0.02 * (5 - x))
        return x * 10
    assert A.parallel_map(slow, range(5), workers=4) == [0, 10, 20, 30, 40]
    assert A.parallel_map(slow, range(5), workers=1) == [0, 10, 20, 30, 40]
    assert A.parallel_map(slow, []) == []

    def bad(x):
        if x == 2:
            raise ValueError("boom")
        return x
    with pytest.raises(ValueError, match="boom"):
        A.parallel_map(bad, range(4), workers=3)


def test_parallel_s1_reads_give_the_same_file_and_writes_are_atomic(monkeypatch, tmp_path):
    """Reading the acquisition days in parallel must write the same composite as reading them one by one."""
    import hashlib

    from s2yld import ancillary as A
    from s2yld import config as C
    digests = []
    for workers in (1, 4):
        monkeypatch.setattr(C, "READ_WORKERS", workers)
        d = tmp_path / f"w{workers}"
        d.mkdir()
        test_s1_layer_is_built_day_by_day_and_drops_a_day_that_never_reads(monkeypatch, d)
        out = d / "anc_s1_2025_dry.tif"
        digests.append(hashlib.sha256(out.read_bytes()).hexdigest())
        assert not list(d.glob("*.part*"))                # the temporary file was renamed into place
    assert digests[0] == digests[1]


def test_point_table_months_in_parallel_match_one_by_one_and_resume(monkeypatch, tmp_path):
    from s2yld import config as C
    from s2yld import s1 as S1
    pts = pd.DataFrame({"point_id": ["p1", "p2"], "lon": [75.25, 75.30], "lat": [13.40, 13.45]})

    def search(bbox, start, end, orbit_state=None):
        m = int(start[5:7])
        return [SimpleNamespace(id=f"S1_{start}_{k}", properties={"platform": "sentinel-1a"}) for k in range(m % 3)]
    calls = []

    def scene(item, putm, bounds):
        calls.append(item.id)
        k = int(item.id[-1]) + int(item.id[8:10])
        return pd.DataFrame({"point_id": putm.point_id.values, "vv": 0.04 + 0.001 * k, "vh": 0.01 + 0.0005 * k})
    monkeypatch.setattr(S1, "search", search)
    monkeypatch.setattr(S1, "covering_items", lambda items, lon, lat: items)
    monkeypatch.setattr(S1, "_scene_point_values", scene)
    monkeypatch.setattr(S1, "_with_retries", lambda fn, log=print, **k: fn())
    tables = []
    for workers in (1, 4):
        monkeypatch.setattr(C, "READ_WORKERS", workers)
        monkeypatch.setattr(C, "IMAGERY", tmp_path / f"w{workers}")
        (tmp_path / f"w{workers}").mkdir()
        tables.append(S1.point_monthly(pts, years=(2020,), log=lambda m: None))
    pd.testing.assert_frame_equal(tables[0], tables[1])
    assert len(tables[0]) == 2 * 12 and (tables[0].groupby("date").n_scenes.max().values == [i % 3 for i in range(1, 13)]).all()
    n = len(calls)
    again = S1.point_monthly(pts, years=(2020,), log=lambda m: None)    # everything cached: no new reads
    assert len(calls) == n and len(again) == 24
