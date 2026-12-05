"""Hydrology on synthetic surfaces (Improvements, Phase C)."""
import numpy as np

from s2yld import hydro as H


def test_fill_removes_pits_and_keeps_drainage():
    z = np.full((7, 7), 10.0)
    z[0, :] = z[:, 0] = z[-1, :] = z[:, -1] = 5.0      # rim lower than the plateau: everything drains outward
    z[3, 3] = 1.0                                      # a pit in the middle
    f = H.fill_depressions(z)
    assert f[3, 3] > 10.0 - 1e-9                       # pit filled up to its spill level
    rec = H.d8_receivers(f)
    interior = [(r, c) for r in range(1, 6) for c in range(1, 6)]
    assert all(rec[r * 7 + c] >= 0 for r, c in interior)   # every interior cell has a receiver
    assert np.all(f >= z)


def test_valley_accumulates_to_the_outlet_and_twi_is_highest_on_the_channel():
    rows, cols, cell = 21, 15, 30.0
    y, x = np.mgrid[0:rows, 0:cols]
    z = 100 + 2.0 * np.abs(x - 7) + 0.5 * y           # V-shaped valley draining to row 0, channel at column 7
    f = H.fill_depressions(z)
    rec = H.d8_receivers(f)
    acc = H.flow_accumulation(f, rec)
    assert acc[0, 7] == acc.max() and acc[0, 7] > rows        # the outlet collects the valley
    assert np.all(np.diff(acc[::-1, 7]) > 0)                   # accumulation grows downstream along the channel
    t = H.twi(acc, H.slope_tan(z, cell), cell)
    assert t[10, 7] > t[10, 2] and t[10, 7] > t[10, 12]        # wetter on the channel than on the slopes
    stream = acc >= 10
    h = H.hand(z, f, rec, stream)
    assert np.allclose(h[stream], 0) and h[10, 1] > h[10, 5] > 0   # height grows away from the channel


def test_twi_on_a_planar_slope_matches_the_formula():
    rows, cols, cell = 9, 9, 30.0
    y, _ = np.mgrid[0:rows, 0:cols]
    z = 0.1 * cell * y.astype(float)                    # 10% slope, flows to row 0
    f = H.fill_depressions(z)
    acc = H.flow_accumulation(f, H.d8_receivers(f))
    t = H.twi(acc, H.slope_tan(z, cell), cell)
    r = 4                                               # row 4: cells r..rows-1 drain through it
    assert acc[r, 4] == rows - r
    assert np.isclose(t[r, 4], np.log((rows - r) * cell / 0.1))


def test_block_mean_and_repeat_round_trip():
    a = np.arange(36, dtype=float).reshape(6, 6)
    m = H.block_mean(a, 3)
    assert m.shape == (2, 2) and m[0, 0] == a[:3, :3].mean()
    up = H.block_repeat(m, (7, 7), 3)
    assert up.shape == (7, 7) and np.isnan(up[6]).all() and up[0, 0] == m[0, 0]


def test_distance_to_stream():
    mask = np.zeros((5, 5), bool)
    mask[2, :] = True
    d = H.distance_to(mask, 10.0)
    assert d[2, 0] == 0 and d[0, 0] == 20 and np.isinf(H.distance_to(np.zeros((2, 2), bool), 10)).all()


def test_waterways_parse_and_cache(tmp_path):
    from s2yld import waterways
    js = {"elements": [{"type": "way", "tags": {"waterway": "river", "name": "Tunga"},
                        "geometry": [{"lon": 75.2, "lat": 13.4}, {"lon": 75.25, "lat": 13.42}]},
                       {"type": "way", "tags": {"waterway": "stream"}, "geometry": [{"lon": 75.2, "lat": 13.4}]},
                       {"type": "node", "lat": 1, "lon": 2}]}
    calls = []
    path = tmp_path / "w.gpkg"
    w = waterways.load((75.1, 13.3, 75.3, 13.5), path, fetcher=lambda q: calls.append(q) or js)
    assert list(w.waterway) == ["river"] and "waterway" in calls[0]
    again = waterways.load((75.1, 13.3, 75.3, 13.5), path, fetcher=lambda q: 1 / 0)  # cached: no fetch
    assert len(again) == 1
    assert waterways.load((0, 0, 1, 1), tmp_path / "x.gpkg", fetcher=lambda q: None) is None


def test_soil_depth_weighting_build_and_skip(tmp_path):
    import rasterio
    from rasterio.transform import from_origin

    from s2yld import soil
    w = soil.weighted_depth_mean({"0-5cm": np.array([10.0, np.nan]), "5-15cm": np.array([20.0, np.nan]),
                                  "15-30cm": np.array([40.0, 30.0])})
    assert np.isclose(w[0], (5 * 10 + 10 * 20 + 15 * 40) / 30) and w[1] == 30.0

    def fake(prop, depth, box, cache_dir):           # constant coverage in the stored integer units
        p = tmp_path / f"{prop}_{depth}.tif"
        val = {"clay": 300, "sand": 450, "bdod": 130}[prop]
        with rasterio.open(p, "w", driver="GTiff", height=8, width=8, count=1, dtype="int16", crs="EPSG:4326",
                           transform=from_origin(box[0], box[3], (box[2] - box[0]) / 8, (box[3] - box[1]) / 8),
                           nodata=0) as dst:
            dst.write(np.full((1, 8, 8), val, dtype="int16"))
        return p
    grid = {"crs": "EPSG:4326", "transform": from_origin(75.1, 13.5, 0.01, 0.01), "shape": (5, 5)}
    out = soil.build_soil(grid, (75.1, 13.45, 75.15, 13.5), tmp_path / "anc_soil.tif", tmp_path, fetcher=fake,
                          log=lambda m: None)
    with rasterio.open(out) as s:
        names, a = s.descriptions, s.read()
    got = dict(zip(names, a[:, 2, 2]))
    assert np.isclose(got["soil_clay_0_30"], 30) and np.isclose(got["soil_sand_0_30"], 45)
    assert np.isclose(got["soil_bdod_0_30"], 1.3) and np.isclose(got["soil_drainage_proxy"], 15)
    assert soil.build_soil(grid, (75.1, 13.45, 75.15, 13.5), tmp_path / "none.tif", tmp_path,
                           fetcher=lambda *a: None, log=lambda m: None) is None
    assert not (tmp_path / "none.tif").exists()


def test_drainage_point_and_pixel_features_agree(tmp_path, monkeypatch):
    import geopandas as gpd
    import pandas as pd
    import rasterio
    from rasterio.transform import from_origin

    from s2yld import config as C, drainage_features as D
    from s2yld.ancillary import write_layers
    monkeypatch.setattr(C, "IMAGERY", tmp_path)
    t = from_origin(500000, 1500000, 10, 10)
    grid = {"crs": C.UTM, "transform": t, "shape": (20, 20)}
    rng = np.random.default_rng(0)
    write_layers({n: rng.normal(size=(20, 20)).astype("float32") for n in ("twi", "flow_acc_log", "hand",
                                                                           "dist_drainage_m")}, grid,
                 tmp_path / "anc_hydro.tif")
    xy = gpd.GeoSeries(gpd.points_from_xy([500055.0, 500101.0], [1499955.0, 1499801.0]), crs=C.UTM).to_crs(C.WGS84)
    pts = pd.DataFrame({"point_id": ["A", "B"], "lon": xy.x, "lat": xy.y})
    P = D.point_features(pts)
    X = D.pixel_features(grid)
    assert list(P.columns) == ["twi", "flow_acc_log", "hand", "dist_drainage_m"] == D.feature_names()
    for pid, (r, c) in {"A": (4, 5), "B": (19, 10)}.items():
        for n in P.columns:
            assert np.isclose(P.loc[pid, n], X[n].reshape(20, 20)[r, c])
    monkeypatch.setattr(C, "IMAGERY", tmp_path / "none")
    import pytest
    with pytest.raises(FileNotFoundError):
        D.point_features(pts)
