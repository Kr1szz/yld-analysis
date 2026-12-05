"""Planetary Computer point-month table (Improvements, Phase A): offline pieces."""
import numpy as np
import pandas as pd

from s2yld import config as C
from s2yld import pcpoints as P


def _scene(value=1000, shape=(20, 20)):
    return {b: np.full(shape, value, "uint16") for b in P.GEE_TO_PC.values()}


def test_nearest_pixel_handles_north_up_grids_and_outside_points():
    xs = np.arange(5, 200, 10.0)              # pixel centres, 10 m
    ys = np.arange(195, 0, -10.0)             # north-up: y decreases
    r, c = P.nearest_pixel(xs, ys, np.array([6.0, 44.0, 500.0]), np.array([194.0, 151.0, 50.0]))
    assert list(r) == [0, 4, -1] and list(c) == [0, 4, -1]


def test_scl_mask_and_monsoon_buffer():
    scl = np.full((20, 20), 4, "uint8")       # vegetation
    scl[10, 10] = 9                           # one cloud pixel
    rows, cols = np.array([10, 10, 2]), np.array([10, 12, 2])
    plain = P.scene_values(_scene(), scl, rows, cols, baseline=5.0)
    assert np.isnan(plain.B8[0]) and np.isfinite(plain.B8[1]) and np.isfinite(plain.B8[2])
    buffered = P.scene_values(_scene(), scl, rows, cols, baseline=5.0, buffer_px=3)
    assert np.isnan(buffered.B8[1]) and np.isfinite(buffered.B8[2])   # 2 px from the cloud: dropped
    # BOA offset for baseline >= 4: (1000 - 1000) / 10000 = 0
    assert plain.B8[2] == 0.0


def test_month_rows_median_counts_and_indices():
    a = pd.DataFrame({b: [0.1, np.nan] for b in P.GEE_TO_PC})
    b = pd.DataFrame({b: [0.3, 0.2] for b in P.GEE_TO_PC})
    a["B8"], b["B8"] = [0.4, np.nan], [0.6, 0.5]
    lonlat = pd.DataFrame({"lon": [75.1, 75.2], "lat": [13.4, 13.5]})
    m = P.month_rows([a, b], ["P1", "P2"], pd.Timestamp("2025-07-01"), lonlat)
    assert list(m.n_obs) == [2, 1] and m.B8.tolist() == [0.5, 0.5] and m.n_scenes.iloc[0] == 2
    assert {"NDVI", "NDRE", "NDMI", "source"} <= set(m.columns)
    empty = P.month_rows([], ["P1"], pd.Timestamp("2025-07-01"), lonlat.iloc[:1])
    assert empty.n_obs.iloc[0] == 0 and np.isnan(empty.B8.iloc[0])


def test_monsoon_rule_constants():
    assert set(C.MONSOON_MONTHS) == {6, 7, 8, 9}
    assert P.MONSOON_MAX_CLOUD > 100 and P.MONSOON_MAX_DATES > P.MAX_DATES


def test_buffer_only_when_every_tile_of_the_day_is_cloudy():
    from s2yld.imagery import MONTHLY_MAX_CLOUD, buffer_day
    assert not buffer_day([50.0, 99.0])            # the standard rule keeps this date: never masked further
    assert buffer_day([MONTHLY_MAX_CLOUD, 99.0])
    assert not buffer_day([])
