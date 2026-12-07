"""Offline tests for the Sentinel-3 readers, binning and indices (fake NetCDF files, no network)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from s2yld import config as C  # noqa: E402
from s2yld import s3, s3indices  # noqa: E402

h5netcdf = pytest.importorskip("h5netcdf")


def _nc(path, variables: dict, dims=("rows", "columns")):
    """variables: name -> (int array, attrs)."""
    with h5netcdf.File(path, "w") as f:
        shape = next(iter(variables.values()))[0].shape
        for d, n in zip(dims, shape):
            f.dimensions[d] = n
        for name, (arr, attrs) in variables.items():
            v = f.create_variable(name, dims[:arr.ndim], data=arr,
                                  fillvalue=attrs.pop("_FillValue", None))
            for k, val in attrs.items():
                v.attrs[k] = val
    return str(path)


def test_decode_applies_fill_scale_and_offset(tmp_path):
    raw = np.array([[-32768, 0, 5000]], dtype="int16")
    url = _nc(tmp_path / "lst.nc", {"LST": (raw, {"_FillValue": np.int16(-32768), "scale_factor": np.float32(0.002),
                                                   "add_offset": np.float32(290.0)})})
    v = s3.read_vars(url, ["LST"])["LST"]
    assert np.isnan(v[0, 0]) and v[0, 1] == pytest.approx(290.0) and v[0, 2] == pytest.approx(300.0)
    raw_flags = s3.read_vars(url, ["LST"], decode_values=False)["LST"]
    assert raw_flags.dtype == np.int16                      # flag words are read undecoded
    w = s3.read_vars(url, ["LST"], (slice(0, 1), slice(1, 3)))["LST"]
    assert w.shape == (1, 2)                                 # window read


def test_quality_masks_follow_the_flag_bits():
    syn = s3.valid_mask("syn", {"CLOUD_flags": np.array([0, 1, 0, 0, 8]),
                                "SYN_flags": np.array([16, 16, 0, 16 | 32768, 16])})
    assert syn.tolist() == [True, False, False, False, False]   # land & clear | cloud | not land | error | snow
    q = np.array([4, 4 | 8, 4 | 8192, 4 | 4096, 2], dtype=np.int64)
    assert s3.valid_mask("lfr", {"LQSF": q}, "OTCI").tolist() == [True, False, False, True, False]
    assert s3.valid_mask("lfr", {"LQSF": q}, "GIFAPAR").tolist() == [True, False, True, False, False]
    conf = np.array([8 | 1024, 8, 8 | 16384, 2 | 1024, 8 | 1024])
    vals = {"exception": np.array([0, 0, 0, 0, 0.0]), "LST_unc": np.array([0.5, 0.5, 0.5, 0.5, 3.0])}
    assert s3.valid_mask("lst", {"confidence_in": conf}, None, vals).tolist() == [True, True, False, False, False]
    assert s3.is_day({"confidence_in": conf}).tolist() == [True, False, False, True, True]
    vals["exception"][1] = 2
    assert not s3.valid_mask("lst", {"confidence_in": conf}, None, vals)[1]


def test_window_from_tie_points_and_flat_tie_orientation():
    rows, ncol = 200, 10
    lat = np.linspace(14.0, 13.0, rows)[:, None] + np.zeros((1, ncol))           # rows run north -> south
    lon = 74.5 + 0.2 * np.arange(ncol)[None, :] + np.zeros((rows, 1))           # tie columns every 64 px
    win = s3.window_from_latlon(lat, lon, [75.1, 13.4, 75.4, 13.6], col_step=64, margin=2)
    r = np.nonzero((lat[:, 0] >= 13.4) & (lat[:, 0] <= 13.6))[0]
    assert win[0] == slice(r.min() - 2, r.max() + 3)
    assert win[1].start <= 3 * 64 and win[1].stop >= 4 * 64                    # lon 75.1..75.4 -> tie cols 3..4
    assert s3.window_from_latlon(lat, lon, [80, 13.4, 81, 13.6]) is None        # outside the swath
    for order in ("C", "F"):                                                    # storage order is detected
        flat_lat, flat_lon = lat.ravel(order=order), lon.ravel(order=order)
        assert s3.flat_tie_window(flat_lat, flat_lon, ncol, [75.1, 13.4, 75.4, 13.6], margin=2) == win


def test_binning_to_grid_and_points():
    grid = s3.make_grid((500000, 1500000, 503000, 1502000), 1000)
    assert grid["shape"] == (2, 3)
    cells = np.array([0, 0, 0, 5, -1, 2])
    vals = np.array([1.0, 3.0, np.nan, 7.0, 99.0, 4.0])
    med, cnt = s3.bin_median(cells, vals, grid)
    assert med[0, 0] == 2.0 and cnt[0, 0] == 2                # NaN ignored, median of valid obs
    assert med[1, 2] == 7.0 and np.isnan(med[0, 1]) and cnt.sum() == 4   # outside (-1) ignored
    assert s3.bin_max(cells, vals, grid)[0, 0] == 3.0
    from pyproj import Transformer
    lon, lat = Transformer.from_crs(C.UTM, C.WGS84, always_xy=True).transform(
        [500500, 500600, 502500], [1501500, 1501500, 1500500])
    ids = s3.lonlat_to_cells(lon, lat, grid)
    assert ids.tolist() == [0, 0, 5]
    pts = np.array([[500550, 1501500], [510000, 1501500]])
    v = s3.swath_to_points(lon, lat, np.array([10.0, 20.0, 30.0]), np.array([True, True, True]), pts, 500)
    assert v[0] == pytest.approx(15.0) and np.isnan(v[1])


def test_clearest_scenes_and_overpass():
    from types import SimpleNamespace
    items = [SimpleNamespace(properties={"eo:cloud_cover": c, "sat:orbit_state": o})
             for c, o in [(50, "descending"), (5, "ascending"), (10, "descending"), (1, "descending")]]
    assert [i.properties["eo:cloud_cover"] for i in s3.choose(items, cap=2)] == [1, 5]
    day = s3.choose(items, cap=5, overpass="day")
    assert [i.properties["eo:cloud_cover"] for i in day] == [1, 10, 50]       # descending ~10:00 local


def test_band_mapping_and_indices_on_s3_bands():
    t = s3indices.band_mapping_table()
    m = dict(zip(t.s2_band, t.s3_band))
    assert m == {"B02": "Oa04", "B03": "Oa06", "B04": "Oa08", "B05": "Oa11", "B06": "Oa12", "B07": "Oa16",
                 "B08": "Oa17", "B8A": "Oa17", "B11": "S5", "B12": "S6"}
    assert (t.centre_offset_nm.abs() < 60).all()
    assert set(m.values()) <= set(s3.SYN_BANDS)                 # every mapped band exists in the product
    bands = {"Oa04": np.array([0.03]), "Oa06": np.array([0.06]), "Oa08": np.array([0.04]),
             "Oa11": np.array([0.10]), "Oa12": np.array([0.20]), "Oa16": np.array([0.25]),
             "Oa17": np.array([0.30]), "S5": np.array([0.15]), "S6": np.array([0.08])}
    ix = s3indices.compute(bands)
    assert ix["NDVI"][0] == pytest.approx((0.30 - 0.04) / (0.30 + 0.04), rel=1e-6)
    assert ix["NDRE"][0] == pytest.approx((0.30 - 0.10) / (0.30 + 0.10), rel=1e-6)
    assert ix["NDMI"][0] == pytest.approx((0.30 - 0.15) / (0.30 + 0.15), rel=1e-6)
    assert ix["MTCI"][0] == pytest.approx((0.20 - 0.10) / (0.10 - 0.04), rel=1e-6)
    av = s3indices.unavailable_table()
    assert len(av) == 15 and set(av.status) == {"formed", "approximate"}


def test_s3_feature_names_have_no_label_year():
    from s2yld import sensor_features as SF
    names = SF.feature_names(("s2", "s3opt", "lst"))
    assert names and not any("2025" in n or "_25" in n for n in names)
    X = pd.DataFrame({"lst_day_mean_dry_2023": [30.0], "Temp_Mean_C_2023": [24.5],
                      "lst_day_mean_dry_2024": [31.0], "Temp_Mean_C_2024": [25.0]})
    out = SF.add_derived(X)
    assert out["lst_minus_era5_2023"].iloc[0] == pytest.approx(5.5) and out["lst_minus_era5_2024"].iloc[0] == 6.0


def test_process_map_keeps_order_and_failed_marker_survives_pickling():
    import pickle

    from s2yld import ancillary as A
    from s2yld import s3 as S3
    assert A.process_map(abs, [-3, 1, -2, 5], workers=3) == [3, 1, 2, 5]
    assert A.process_map(abs, [-3, 1], workers=1) == [3, 1]
    assert S3._failed(pickle.loads(pickle.dumps(S3._FAILED))) and not S3._failed(None) and not S3._failed({})


def test_s3_scene_job_reports_failure_instead_of_raising(monkeypatch):
    from types import SimpleNamespace

    from s2yld import s3 as S3
    monkeypatch.setattr(S3, "read_scene", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("blob down")))
    monkeypatch.setattr("time.sleep", lambda s: None)        # the retry waits are default arguments
    monkeypatch.setattr("s2yld.imagery.forget_token", lambda *a, **k: None)
    assert S3._failed(S3._read_scene_job((SimpleNamespace(id="x"), "syn", (0, 0, 1, 1), True)))


def test_process_map_timeout_kills_stuck_items_and_keeps_order():
    import time

    from s2yld import ancillary as A
    t0 = time.monotonic()
    # one item sleeps past the limit: killed and marked; the others still come back in input order
    out = A.process_map(time.sleep, [0, 30, 0], workers=2, timeout=2, on_timeout="stuck", log=lambda m: None)
    assert out == [None, "stuck", None] and time.monotonic() - t0 < 20
    # an item that raises gets the marker too, also with a single worker; good items are unaffected
    assert A.process_map(abs, [-3, "x", 4], workers=1, timeout=30, on_timeout="bad", log=lambda m: None) == [3, "bad", 4]
    assert A.process_map(abs, [], timeout=5) == []


def test_has_band_reports_missing_lfr_bands(tmp_path):
    """OLCI LFR composites before 2022 carry no GIFAPAR band; the map must check before reading it."""
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin

    from s2yld import msmaps
    path = tmp_path / "s3_lfr_2019_dry.tif"
    with rasterio.open(path, "w", driver="GTiff", width=2, height=2, count=2, dtype="float32", crs="EPSG:32643",
                       transform=from_origin(0, 2, 1, 1)) as dst:
        dst.write(np.ones((2, 2, 2), "float32"))
        dst.descriptions = ("OTCI", "n_valid_obs")
    assert msmaps.has_band(path, "OTCI") and not msmaps.has_band(path, "GIFAPAR")


def test_limits_without_finite_values_returns_default():
    import numpy as np

    from s2yld import msmaps
    assert msmaps.limits([np.full((2, 2), np.nan), None]) == (0.0, 1.0)
    assert msmaps.limits([]) == (0.0, 1.0)
    lo, hi = msmaps.limits([np.arange(100.0)])
    assert lo < hi
