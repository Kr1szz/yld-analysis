"""Dry-season composites that straddle the 04.00 processing baseline (Jan-Apr 2022): per-day BOA offset."""
from datetime import datetime
from types import SimpleNamespace

import numpy as np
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


def test_offsets_follow_each_days_baseline():
    items = [_item(10, "43PCR", "03.01"), _item(28, "43PCR", "04.00")]
    times = xr.DataArray(pd.to_datetime(["2022-01-10", "2022-01-28"]), dims="time")
    off = I.mixed_baseline_offsets(items, times)
    assert list(off.values) == [0, C.BOA_OFFSET]
    # the same reflectance stored both ways comes back equal
    dn = xr.DataArray(np.array([2500.0, 3500.0]), dims="time", coords={"time": times})
    assert np.allclose(((dn - off) / C.QUANTIFICATION).values, [0.25, 0.25])


def test_a_failed_read_is_retried_with_fresh_signing(monkeypatch, tmp_path):
    items = [_item(10, "43PCR", "02.12")]
    monkeypatch.setattr(I, "search_items", lambda *a, **k: items)
    signed, calls = [], []
    monkeypatch.setattr(I, "_sign_items", lambda its: signed.append(1) or its)
    monkeypatch.setattr(I, "forget_token", lambda *a: None)
    monkeypatch.setattr(I.time, "sleep", lambda s: None)

    def flaky(*a):
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("TIFFReadEncodedTile() failed")
        return "comp"
    monkeypatch.setattr(I, "_dry_composite", flaky)
    monkeypatch.setattr(I, "_write_stack", lambda comp, out, meta: out.write_text(comp))
    out = I.build_composite(2018, (0, 0, 1, 1), out_dir=tmp_path)
    assert out.read_text() == "comp" and len(calls) == 3 and len(signed) == 3
    calls.clear()
    monkeypatch.setattr(I, "_dry_composite", lambda *a: (_ for _ in ()).throw(RuntimeError("still broken")))
    import pytest
    with pytest.raises(RuntimeError, match="still broken"):
        I.build_composite(2019, (0, 0, 1, 1), out_dir=tmp_path)
    assert not (tmp_path / "s2_2019_dry.tif").exists()        # a failure never leaves a composite behind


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
