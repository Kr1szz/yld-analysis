"""Evaluation upgrades (Improvements, Phase F): offline, synthetic data."""
import numpy as np
import pytest

from s2yld import evaluation as E


def _gaussian_field(n=400, corr_m=3000.0, seed=0):
    """Points with an exponentially correlated field (correlation length corr_m) via Cholesky."""
    rng = np.random.default_rng(seed)
    xy = rng.uniform(0, 30000, (n, 2))
    from scipy.spatial.distance import cdist
    cov = np.exp(-cdist(xy, xy) / corr_m)
    v = np.linalg.cholesky(cov + 1e-8 * np.eye(n)) @ rng.normal(size=n)
    return xy, v


def test_variogram_range_tracks_correlation_length():
    xy, v = _gaussian_field(corr_m=2000.0)
    r_short = E.fit_spherical(E.empirical_variogram(xy, v))["range_m"]
    xy, v = _gaussian_field(corr_m=6000.0)
    r_long = E.fit_spherical(E.empirical_variogram(xy, v))["range_m"]
    assert r_long > r_short > 0


def test_white_noise_has_a_flat_variogram():
    rng = np.random.default_rng(3)
    xy = rng.uniform(0, 30000, (300, 2))
    vg = E.empirical_variogram(xy, rng.normal(size=300))
    assert vg.gamma.std() / vg.gamma.mean() < 0.15


def test_grid_blocks_and_block_size_keep_enough_blocks():
    xy = np.array([[0, 0], [10, 10], [1500, 0], [3100, 3100]], float)
    assert list(E.grid_blocks(xy, 1000)) == [0, 0, 1, 2]
    rng = np.random.default_rng(1)
    pts = rng.uniform(0, 20000, (100, 2))
    size, note = E.block_size([50000.0], pts, k=5)       # a range larger than the area is shrunk
    assert len(np.unique(E.grid_blocks(pts, size))) >= 10 and "shrunk" in note
    assert np.isnan(E.block_size([np.nan], pts)[0])


def test_reliability_and_entropy():
    y = np.array([0, 0, 1, 1])
    p = np.array([0.1, 0.1, 0.9, 0.9])
    r = E.reliability(y, p, n_bins=2)
    assert list(r.observed) == [0.0, 1.0] and list(r.n) == [2, 2]
    assert E.entropy(np.array([0.5]))[0] == pytest.approx(1.0)
    assert E.entropy(np.array([0.0, 1.0])).max() < 1e-6


def test_bivariate_classes():
    pr = np.array([0, 0, 2, -1])
    unc = np.array([0.01, 0.5, 0.5, 0.2])
    out = E.bivariate_class(pr, unc, unc_cuts=[0.1, 0.3])
    assert list(out) == [0, 2, 8, -1]


def _points(n=120, seed=0):
    import pandas as pd
    rng = np.random.default_rng(seed)
    lon, lat = 75.2 + rng.uniform(0, 0.2, n), 13.4 + rng.uniform(0, 0.2, n)
    f1 = rng.normal(size=n)
    risk = (f1 + rng.normal(0, 0.7, n)) > 0.4
    ids = [f"P{i:03d}" for i in range(n)]
    X = pd.DataFrame({"f1": f1, "f2": rng.normal(size=n), "f3": rng.normal(size=n)}, index=pd.Index(ids, name="point_id"))
    labels = pd.DataFrame({"point_id": ids, "lon": lon, "lat": lat,
                           "class": np.where(risk, "Stressed", "Healthy")})
    return X, labels


def test_run_classification_extra_model_blocks_and_calibration():
    import pandas as pd
    from s2yld import models as Md
    X, labels = _points()
    extra = {"Logistic": E.logistic_pipeline()}
    res = Md.run_classification(X, labels, 2, model_names=["Logistic"], extra_models=extra, fit_final=False, n_jobs=1)
    assert list(res["summary"].model) == ["Logistic"] and res["summary"].Kappa_mean.iloc[0] > 0.2
    # given blocks: every block lands wholly in one fold of every repeat
    from s2yld.config import WGS84, UTM
    import geopandas as gpd
    g = gpd.GeoSeries(gpd.points_from_xy(labels.lon, labels.lat), crs=WGS84).to_crs(UTM)
    blk = pd.Series(E.grid_blocks(np.column_stack([g.x, g.y]), 5000.0), index=labels.point_id)
    folds, used = Md.spatial_folds(labels[["lon", "lat"]].to_numpy(), 2, blocks=blk.to_numpy())
    assert (used == blk.to_numpy()).all()
    for f in folds:
        assert pd.DataFrame({"b": used, "f": f}).groupby("b").f.nunique().max() == 1
    res_b = Md.run_classification(X, labels, 2, model_names=["Logistic"], extra_models=extra, fit_final=False,
                                  n_jobs=1, blocks=blk)
    assert np.isfinite(res_b["summary"].Kappa_mean.iloc[0])
    res_c = Md.run_classification(X, labels, 2, model_names=["Logistic"], extra_models=extra, fit_final=False,
                                  n_jobs=1, calibrate="isotonic")
    p = res_c["oof"].prob_atrisk
    assert p.between(0, 1).all() and p.nunique() < res["oof"].prob_atrisk.nunique()   # isotonic steps
    with pytest.raises(ValueError):
        Md.run_classification(X, labels, 1, extra_models={"RandomForest": extra["Logistic"]}, fit_final=False)
    with pytest.raises(ValueError):
        Md.run_classification(X, labels, 1, model_names=["Logistic"], extra_models=extra, calibrate="platt")


def test_cv_blocks_tag_routes_outputs_away_from_the_published_folders():
    from s2yld import config as C
    from s2yld import temporal as T
    C.set_aoi("sringeri")
    published = C.TABLES
    try:
        C.CV_BLOCKS = "range"
        C.set_aoi("sringeri")
        assert C.run_tag() == "cv_range" and C.TABLES == C.OUTPUTS / "evaluation" / "sringeri" / "cv_range" / "tables"
        with T.label_years(2024, 2026):
            C.set_aoi("sringeri")
            assert C.run_tag() == "gee_labels_2024_2026_cv_range" and "temporal" in C.TABLES.parts
    finally:
        C.CV_BLOCKS = "kmeans"
        C.set_aoi("sringeri")
    assert C.run_tag() == "" and C.TABLES == published


def test_range_blocks_from_a_given_size():
    _, labels = _points(n=40)
    labels.loc[0, "class"] = "Non-canopy"
    b = E.range_blocks(labels, 4000.0)
    assert "P000" not in b.index and len(b) == 39 and b.nunique() > 1
    with pytest.raises(ValueError):
        E.range_blocks(labels, float("nan"))
