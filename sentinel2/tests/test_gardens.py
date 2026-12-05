"""Improvements H: garden segmentation, shape metrics and per-garden features on synthetic rasters (offline)."""
import numpy as np
import pandas as pd
import pytest
from rasterio.transform import from_origin

from s2yld import config as C
from s2yld import gardens as G


def test_opening_separates_gardens_joined_by_a_one_pixel_bridge():
    m = np.zeros((40, 80), bool)
    m[5:35, 5:35] = True
    m[5:35, 45:75] = True
    m[20, 35:45] = True                                        # one-pixel path between two gardens
    gid, info = G.segment(m, np.zeros(m.shape), res_m=10.0, min_ha=0.2, max_ha=50.0)
    assert info["gardens"] == 2 and gid[20, 40] == 0


def test_oversized_patch_is_split_along_the_texture_line_and_small_pieces_dropped():
    m = np.zeros((60, 130), bool)
    m[5:55, 5:125] = True                                      # 50 x 120 px = 60 ha at 10 m
    m[1:3, 1:3] = True                                         # 4 px = 0.04 ha: dropped
    tex = np.zeros(m.shape)
    tex[:, 64:66] = 1.0                                        # a bund / path line across the patch
    gid, info = G.segment(m, tex, res_m=10.0, min_ha=0.2, max_ha=20.0, window_m=400.0)
    assert info["split"] == 1 and info["gardens"] >= 2
    assert gid[2, 2] == 0
    left, right = gid[30, 20], gid[30, 110]
    assert left > 0 and right > 0 and left != right


def test_shape_metrics_of_a_square():
    gid = np.zeros((20, 20), "int32")
    gid[5:15, 5:15] = 1
    s = G.shape_metrics(gid, res_m=10.0).iloc[0]
    assert s.area_ha == pytest.approx(1.0) and s.perimeter_m == pytest.approx(400.0)
    assert s.compactness == pytest.approx(np.pi / 4) and s.elongation == 1


def test_garden_features_median_and_iqr():
    F = pd.DataFrame({"a": [1.0, 2, 3, 4, 10, 20], "b": [0.0, 0, 0, 0, 1, 1]})
    gid20 = np.array([1, 1, 1, 1, 2, 0])
    out = G.garden_features(F, gid20)
    assert out.loc[1, "a"] == 2.5 and out.loc[1, "iqr_a"] == pytest.approx(1.5)
    assert out.loc[2, "a"] == 10 and out.loc[2, "n_pixels_20m"] == 1 and 0 not in out.index


def test_points_are_assigned_to_their_garden():
    meta = {"transform": from_origin(500000, 1500000, 10, 10), "crs": C.UTM, "shape": (10, 10)}
    gid = np.zeros((10, 10), "int32")
    gid[:, :5] = 3
    import geopandas as gpd
    ll = gpd.GeoSeries(gpd.points_from_xy([500025, 500075], [1499955, 1499955]), crs=C.UTM).to_crs(C.WGS84)
    labels = pd.DataFrame({"point_id": ["A", "B"], "lon": ll.x, "lat": ll.y, "class": ["Stressed", "Healthy"]})
    lab = G.labelled(labels, gid, meta)
    assert list(lab.garden_id) == [3, 0] and list(lab.y) == [1, 0]


def test_digitised_gardens_file(tmp_path):
    import geopandas as gpd
    from shapely.geometry import box
    meta = {"transform": from_origin(500000, 1500000, 10, 10), "crs": C.UTM, "shape": (10, 10)}
    p = tmp_path / "g.gpkg"
    gpd.GeoDataFrame(geometry=[box(500000, 1499950, 500050, 1500000), box(500050, 1499900, 500100, 1499950)],
                     crs=C.UTM).to_file(p)
    gid = G.from_file(p, meta)
    assert set(np.unique(gid)) == {0, 1, 2} and (gid == 1).sum() == 25
