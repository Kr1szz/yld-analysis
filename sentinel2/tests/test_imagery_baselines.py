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
