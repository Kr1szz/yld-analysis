"""Hotspot statistics and leakage-safe neighbourhood features (Improvements, Phase D)."""
import numpy as np

from s2yld import spread as S


def _grid(n=12, step=100.0):
    g = np.array([(i * step, j * step) for i in range(n) for j in range(n)])
    return g


def test_gi_star_finds_a_planted_cluster_and_not_random_noise():
    xy = _grid()
    rng = np.random.default_rng(1)
    noise = rng.normal(size=len(xy))
    hot = noise.copy()
    inside = (xy[:, 0] < 400) & (xy[:, 1] < 400)
    hot[inside] += 4
    g_hot = S.getis_ord_gi_star(hot, xy, 150)
    q = S.fdr_bh(g_hot.gi_p.values)
    cls = S.hotspot_class(g_hot.gi_z.values, q)
    assert (cls[inside] == "hot").mean() > 0.7 and (cls[~inside] == "hot").mean() < 0.05
    q0 = S.fdr_bh(S.getis_ord_gi_star(noise, xy, 150).gi_p.values)
    assert (q0 <= 0.05).mean() < 0.05


def test_local_moran_flags_high_high_cluster():
    xy = _grid(8)
    v = np.zeros(len(xy))
    inside = (xy[:, 0] < 300) & (xy[:, 1] < 300)
    v[inside] = 5
    v += np.random.default_rng(2).normal(scale=0.1, size=len(xy))
    m = S.local_moran(v, xy, 150, permutations=199)
    assert (m.quadrant[inside] == "HH").all() and (m.moran_p[inside] < 0.05).mean() > 0.8


def test_fdr_bh_known_values():
    # sorted p 0.01, 0.03, 0.04, 0.2 -> p*n/rank 0.04, 0.06, 0.0533, 0.2 -> running minimum from the top
    q = S.fdr_bh(np.array([0.01, 0.04, 0.03, 0.2]))
    assert np.allclose(q, [0.04, 0.16 / 3, 0.16 / 3, 0.2])


def test_neighbour_features_known_answer_and_self_exclusion():
    xy = np.array([[0, 0], [500, 0], [1500, 0], [6000, 0]], float)
    y = np.array([1, 0, 1, 0])
    f = S.neighbour_features(xy, y, xy, query_is_train=True)
    assert np.isclose(f.loc[0, "nb_atrisk_share_1km"], 0.0)          # only point 1 (healthy) within 1 km
    assert np.isclose(f.loc[1, "nb_atrisk_share_1km"], 1.0)          # point 0 at 500 m; itself excluded
    assert np.isclose(f.loc[0, "nb_atrisk_share_2km"], 0.5)          # points 1 and 2
    assert np.isnan(f.loc[3, "nb_atrisk_share_1km"])                 # nobody within 1 km: missing, not 0
    assert np.isclose(f.loc[0, "nb_dist_atrisk_m"], 1500)            # nearest OTHER at-risk point
    assert list(f.columns) == S.NEIGHBOUR_FEATURES


def test_test_labels_cannot_leak_into_neighbourhood_features():
    rng = np.random.default_rng(3)
    xy = rng.uniform(0, 10000, size=(60, 2))
    y = rng.integers(0, 2, 60)
    train, test = np.arange(40), np.arange(40, 60)
    tr1, te1 = S.fold_features(xy, y, train, test)
    y2 = y.copy()
    y2[test] = 1 - y2[test]                          # any change to test labels ...
    tr2, te2 = S.fold_features(xy, y2, train, test)
    assert tr1.equals(tr2) and te1.equals(te2)        # ... changes nothing
    # a perfectly predictive test label planted next to each test point cannot be seen either
    xy3 = np.vstack([xy, xy[test] + 1.0])
    y3 = np.concatenate([y, y[test]])
    tr3, te3 = S.fold_features(xy3, y3, train, test)
    assert te3.equals(te1)


def _toy_points(n=80, seed=3):
    import pandas as pd
    rng = np.random.default_rng(seed)
    lon, lat = 75.2 + rng.uniform(0, 0.2, n), 13.4 + rng.uniform(0, 0.2, n)
    cls = np.where(rng.random(n) < 0.4, "Suspected YLD", "Healthy")
    ids = [f"p{i:03d}" for i in range(n)]
    X = pd.DataFrame({"f1": rng.normal(size=n) + (cls != "Healthy"), "f2": rng.normal(size=n)},
                     index=pd.Index(ids, name="point_id"))
    labels = pd.DataFrame({"point_id": ids, "lon": lon, "lat": lat, "class": cls})
    return X, labels


def test_fold_hook_sees_disjoint_folds_and_default_is_unchanged():
    import pandas as pd

    from s2yld import config as C
    from s2yld import models as M
    X, labels = _toy_points()
    calls = []

    def hook(coords, y, tr, te):
        calls.append((tr.copy(), te.copy()))
        return (pd.DataFrame({"ctx": np.full(len(tr), y[tr].mean())}),
                pd.DataFrame({"ctx": np.full(len(te), y[tr].mean())}))

    kw = dict(repeats=1, model_names=["RandomForest"], n_jobs=1)
    base = M.run_classification(X, labels, **kw)
    same = M.run_classification(X, labels, fold_features=None, **kw)
    pd.testing.assert_frame_equal(base["oof"], same["oof"])
    hooked = M.run_classification(X, labels, fold_features=hook, **kw)
    cv, final = calls[:-1], calls[-1]
    assert len(cv) == C.N_SPATIAL_GROUPS
    for tr, te in cv:
        assert len(np.intersect1d(tr, te)) == 0 and len(tr) + len(te) == len(X)
    assert np.array_equal(final[0], np.arange(len(X))) and np.array_equal(final[1], np.arange(len(X)))
    assert hooked["features"] == ["f1", "f2", "ctx"]
    assert base["features"] == ["f1", "f2"]


def test_sparse_gi_star_matches_dense_formula():
    rng = np.random.default_rng(5)
    xy = rng.uniform(0, 2000, (150, 2))
    x = rng.normal(size=150)
    band = 300.0
    from scipy.spatial.distance import cdist
    w = (cdist(xy, xy) <= band).astype(float)            # dense, self included
    n, xbar, s = len(x), x.mean(), x.std()
    num = w @ x - xbar * w.sum(1)
    den = s * np.sqrt((n * (w ** 2).sum(1) - w.sum(1) ** 2) / (n - 1))
    np.testing.assert_allclose(S.getis_ord_gi_star(x, xy, band).gi_z.values, num / den, rtol=1e-10)


def test_dndre_grid_averages_arecanut_cells(tmp_path, monkeypatch):
    import rasterio
    from rasterio.transform import from_origin

    from s2yld import config as C
    from s2yld import featreport as F
    from s2yld.plantation import CLASS_IDS
    monkeypatch.setattr(C, "IMAGERY", tmp_path)
    tr = from_origin(500000, 1500000, 10, 10)
    prof = dict(driver="GTiff", height=40, width=40, count=1, crs="EPSG:32643", transform=tr)
    a0 = np.full((40, 40), 0.5, "float32")
    a1 = a0.copy()
    a1[:10, :10] = 0.3                                    # one 100 m cell declines
    lc = np.zeros((40, 40), "uint8")
    lc[:20, :] = CLASS_IDS["Arecanut"]                      # top half arecanut: 2 x 4 cells
    for name, arr, dt in ((f"s2_{C.BASELINE_YEAR}_dry_NDRE.tif", a0, "float32"),
                          (f"s2_{C.FINAL_YEAR}_dry_NDRE.tif", a1, "float32"), ("landcover_final.tif", lc, "uint8")):
        with rasterio.open(tmp_path / name, "w", dtype=dt, **prof) as dst:
            dst.write(arr, 1)
    cells, meta = F.dndre_grid()
    assert len(cells) == 8 and meta["shape"] == (4, 4)
    worst = cells.sort_values("dndre_z").iloc[0]
    assert (worst.row, worst.col) == (0, 0) and worst.dndre_z < -1
    assert np.allclose(cells.areca_share, 1.0)
