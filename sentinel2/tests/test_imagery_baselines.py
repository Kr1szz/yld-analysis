"""Dry-season composites that straddle the 04.00 processing baseline (Jan-Apr 2022): per-day BOA offset."""
from datetime import datetime
from types import SimpleNamespace

import numpy as np
import pytest
import pandas as pd
import xarray as xr

from s2yld import config as C
from s2yld import imagery as I


def _item(day, tile, pb):
    return SimpleNamespace(datetime=datetime(2022, 1, day, 5), properties={"s2:processing_baseline": pb,
                                                                           "s2:mgrs_tile": tile})


def test_newest_baseline_per_day_drops_older_tiles_of_that_day_only():
    items = [_item(10, "43PCR", "03.01"), _item(10, "43PCQ", "03.01"),
             _item(28, "43PCR", "04.00"), _item(28, "43PCQ", "03.01")]
    kept = I.newest_baseline_per_day(items)
    assert [(i.datetime.day, i.properties["s2:mgrs_tile"]) for i in kept] == [(10, "43PCR"), (10, "43PCQ"),
                                                                             (28, "43PCR")]


def _day(path, dn, baseline):
    import rasterio
    from rasterio.transform import from_origin
    data = np.repeat(np.asarray(dn, "uint16")[None], len(C.S2_BANDS), axis=0)
    with rasterio.open(path, "w", driver="GTiff", height=data.shape[1], width=data.shape[2], count=data.shape[0],
                       dtype="uint16", crs=C.UTM, transform=from_origin(500000, 1500000, 10, 10), nodata=0) as d:
        d.write(data)
        d.update_tags(processing_baseline=baseline)
    return path


def test_median_of_days_converts_each_day_with_its_own_offset(tmp_path):
    p = [_day(tmp_path / "a.tif", [[2500, 0, 2000]], "02.12"),        # 0.25, masked, 0.20
         _day(tmp_path / "b.tif", [[3500, 0, 4000]], "04.00"),        # 0.25 (+1000 DN offset), masked, 0.30
         _day(tmp_path / "c.tif", [[0, 0, 3000]], "02.12")]           # masked, masked, 0.30
    comp = I._median_of_days(p, block_rows=1)
    v = comp["B04"].values[0]
    assert v[0] == pytest.approx(0.25) and np.isnan(v[1]) and v[2] == pytest.approx(0.30)
    assert comp.x.values[0] == 500005 and comp.y.values[0] == 1499995      # pixel centres


def test_a_failed_day_is_retried_alone_and_cached_days_survive_a_restart(monkeypatch, tmp_path):
    items = [_item(10, "43PCR", "02.12"), _item(11, "43PCR", "02.12")]
    monkeypatch.setattr(I, "search_items", lambda *a, **k: items)
    monkeypatch.setattr(I, "_sign_items", lambda its: its)
    monkeypatch.setattr(I, "forget_token", lambda *a: None)
    monkeypatch.setattr(I.time, "sleep", lambda s: None)
    loads, fail11 = [], {"n": 2}

    def load(its, bounds, res):
        day = its[0].datetime.day
        loads.append(day)
        if day == 11 and fail11["n"] > 0:
            fail11["n"] -= 1
            raise RuntimeError("TIFFReadEncodedTile() failed")
        v = np.full((1, 2), 2500, "uint16")
        bands = {b: (("y", "x"), v) for b in C.S2_BANDS}
        bands["SCL"] = (("y", "x"), np.array([[4, 9]], "uint8"))        # second pixel: cloud
        return xr.Dataset(bands, coords={"x": [500005.0, 500015.0], "y": [1499995.0]})
    monkeypatch.setattr(I, "_load_day", load)
    written = {}

    def write(comp, out, meta):
        written.update(comp=comp)
        out.write_text("x")
    monkeypatch.setattr(I, "_write_stack", write)
    I.build_composite(2018, (0, 0, 1, 1), out_dir=tmp_path)
    assert loads == [10, 11, 11, 11]                   # day 10 once; day 11 retried on its own
    v = written["comp"]["B08"].values[0]
    assert v[0] == pytest.approx(0.25) and np.isnan(v[1])
    assert not list((tmp_path / "_daycache").rglob("*.tif"))          # day files removed once complete
    # an interrupted build keeps its finished days: the next run downloads only the rest
    loads.clear()
    fail11["n"] = 99
    with pytest.raises(RuntimeError):
        I.build_composite(2019, (0, 0, 1, 1), out_dir=tmp_path)
    assert (tmp_path / "_daycache" / "s2_2019_dry_10m").exists()
    loads.clear()
    fail11["n"] = 0
    I.build_composite(2019, (0, 0, 1, 1), out_dir=tmp_path)
    assert loads == [11]


def test_a_scene_unreadable_after_every_retry_is_left_out_and_recorded(monkeypatch, tmp_path):
    items = [_item(d, "43PCR", "05.10") for d in (10, 11, 12, 13)]
    monkeypatch.setattr(I, "search_items", lambda *a, **k: items)
    monkeypatch.setattr(I, "_sign_items", lambda its: its)
    monkeypatch.setattr(I, "forget_token", lambda *a: None)
    monkeypatch.setattr(I.time, "sleep", lambda s: None)

    def load(its, bounds, res):
        if its[0].datetime.day == 12:
            raise RuntimeError("TIFFFillTile:Read error; got 320812 bytes, expected 346161")
        v = np.full((1, 2), 2500 + 100 * its[0].datetime.day, "uint16")
        bands = {b: (("y", "x"), v) for b in C.S2_BANDS}
        bands["SCL"] = (("y", "x"), np.array([[4, 4]], "uint8"))
        return xr.Dataset(bands, coords={"x": [500005.0, 500015.0], "y": [1499995.0]})
    monkeypatch.setattr(I, "_load_day", load)
    written = {}
    monkeypatch.setattr(I, "_write_stack", lambda comp, out, meta: (written.update(comp=comp, meta=meta),
                                                                     out.write_text("x")))
    I.build_composite(2024, (0, 0, 1, 1), out_dir=tmp_path)
    assert written["meta"]["n_dates"] == "3"
    assert written["meta"]["dropped_unreadable_dates"] == "2022-01-12"
    # median of days 10, 11, 13 (baseline 05.10: DN - 1000 offset)
    assert written["comp"]["B04"].values[0, 0] == pytest.approx((3600 - 1000) / 10000)


def test_point_build_skips_only_a_persistently_unreadable_day(monkeypatch):
    from s2yld import pcpoints as P
    import time as _t
    monkeypatch.setattr(_t, "sleep", lambda s: None)
    monkeypatch.setattr(I, "forget_token", lambda *a: None)
    skipped = []
    ok = P.read_or_skip(lambda: "data", "2026-08-01", ["A"], skipped, log=lambda m: None)
    assert ok == "data" and skipped == []
    calls = []

    def broken():
        calls.append(1)
        raise RuntimeError("Read failed")
    assert P.read_or_skip(broken, "2026-08-03", ["S2B_X", "S2B_Y"], skipped, log=lambda m: None) is None
    assert skipped == ["S2B_X", "S2B_Y"] and len(calls) == 6          # every retry was tried first
