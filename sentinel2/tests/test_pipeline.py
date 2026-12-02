"""Offline tests: extraction, indices, IDs, DN offset, labels, leakage, models and map rendering."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from s2yld import config as C  # noqa: E402
from s2yld.extract import assign_point_ids, parse_lines  # noqa: E402
from s2yld.features import classification_features, clean, regression_frame  # noqa: E402
from s2yld.imagery import dn_to_reflectance, percentile_stretch  # noqa: E402
from s2yld.indices import ndmi, ndre, ndvi, point_indices  # noqa: E402
from s2yld.labels import derive_labels  # noqa: E402

ROW = ('0_0_0 0.2132 0.0409 0.0652 0.0629 0.1064 0.2866 13.77854766 0.14685872 0.45852417 0.6400572 '
       '8.745569304 55.71296264 23.11269316 2023-01{"geodesic":false,"type":"Point",'
       '"coordinates":[75.20686575495793,13.453618852616014]}')


# ------------------------------------------------------------------ extraction
def test_parse_row_and_scientific_notation():
    sci = ROW.replace("0.2866 13.77854766", "0.2866 -7.87E-05")
    df = parse_lines(["system:index B11 ...", ROW, sci])
    assert len(df) == 2
    assert df.loc[0, "B11"] == pytest.approx(0.2132)
    assert df.loc[1, "Dewpoint_Mean_C"] == pytest.approx(-7.87e-5)
    assert df.loc[0, "lat"] == pytest.approx(13.453618852616014)
    assert df.loc[0, "date"] == "2023-01"


def test_unparseable_row_raises():
    with pytest.raises(ValueError):
        parse_lines(["0_1_0 0.1 0.2 broken row"])


def test_point_ids_follow_coordinates_not_system_index():
    df = pd.DataFrame({"lon": [75.1, 75.2, 75.1], "lat": [13.4, 13.5, 13.4000000001],
                       "system_index": ["0_0_0", "0_1_0", "1_1_0"]})
    ids = assign_point_ids(df)["point_id"]
    assert ids[0] == ids[2] != ids[1]


@pytest.mark.skipif(not C.SOURCE_PDF.exists(), reason="source PDF not present")
def test_full_pdf_extraction_counts():
    pts = pd.read_csv(C.POINTS_CSV) if C.POINTS_CSV.exists() else None
    if pts is None:
        from s2yld.extract import extract
        pts, _ = extract()
    assert len(pts) == C.EXPECTED_ROWS
    assert pts["point_id"].nunique() == C.EXPECTED_POINTS
    assert not pts.duplicated(["point_id", "date"]).any()


# ------------------------------------------------------------------ indices
def test_indices_match_pdf_values():
    b4, b5, b8, b11 = 0.0629, 0.1064, 0.2866, 0.2132
    assert ndvi(b8, b4) == pytest.approx(0.6400572, abs=1e-6)
    assert ndre(b8, b5) == pytest.approx(0.45852417, abs=1e-6)
    assert ndmi(b8, b11) == pytest.approx(0.14685872, abs=1e-6)


def test_point_indices_columns():
    df = pd.DataFrame({"B2": [0.04], "B3": [0.065], "B4": [0.063], "B5": [0.106], "B8": [0.287], "B11": [0.213]})
    out = point_indices(df)
    for c in ["NDVI", "RVI", "SAVI", "EVI", "GNDVI", "NDRE", "NDMI", "MSI", "NDWI", "NDBI", "BSI"]:
        assert c in out and np.isfinite(out[c]).all()


# ------------------------------------------------------------------ imagery helpers
def test_dn_offset_removed_for_new_baseline():
    assert dn_to_reflectance(np.array([1358]), 5.10)[0] == pytest.approx(0.0358)
    assert dn_to_reflectance(np.array([358]), 3.01)[0] == pytest.approx(0.0358)
    assert np.isnan(dn_to_reflectance(np.array([0]), 5.10)[0])


def test_percentile_stretch_alpha():
    rgb = np.random.default_rng(0).random((10, 10, 3))
    rgb[0, 0, 1] = np.nan
    out = percentile_stretch(rgb)
    assert out.shape == (10, 10, 4)
    assert out[0, 0, 3] == 0 and out[1, 1, 3] == 1
    assert out[..., :3].min() >= 0 and out[..., :3].max() <= 1


# ------------------------------------------------------------------ labels & features
def synthetic_points(n_pts=40, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    decline = {f"P{i:03d}": (-0.12 if i < 3 else 0.0) for i in range(n_pts)}
    for i in range(n_pts):
        pid = f"P{i:03d}"
        for date in pd.date_range("2023-01-01", "2025-12-01", freq="MS"):
            if date.month in (6, 7, 8, 9):
                continue
            b4, b5, b2, b3 = 0.03, 0.08, 0.02, 0.04
            b8 = 0.30 + rng.normal(0, 0.005)
            if date.year == 2025:
                b8 += decline[pid]
            rows.append({"point_id": pid, "date": date, "year": date.year, "month": date.month,
                         "lon": 75.2 + 0.01 * (i % 7), "lat": 13.4 + 0.01 * (i // 7),
                         "B2": b2, "B3": b3, "B4": b4, "B5": b5, "B8": b8, "B11": 0.15,
                         "Dewpoint_Mean_C": 15 + rng.normal(), "Precip_Total_mm": 50 + rng.normal(0, 5),
                         "Relative_Humidity_Pct": 60.0, "Temp_Mean_C": 24 + rng.normal(0, 0.3)})
    return pd.DataFrame(rows)


def test_labels_flag_declining_points():
    df = clean(synthetic_points())
    lab, info = derive_labels(df)
    flagged = set(lab.loc[lab["class"].isin(["Suspected YLD", "Stressed"]), "point_id"])
    assert {"P000", "P001", "P002"} <= flagged
    assert lab.loc[lab.point_id == "P020", "class"].item() == "Healthy"


def test_drought_like_decline_is_not_suspected():
    raw = synthetic_points()
    m = (raw.year == 2025) & raw.point_id.isin(["P000", "P001", "P002"])
    raw.loc[m, "B11"] = 0.30  # strong NDMI drop alongside the NDRE decline
    lab, _ = derive_labels(clean(raw))
    assert not (lab.loc[lab.point_id.isin(["P000", "P001", "P002"]), "class"] == "Suspected YLD").any()


def test_classification_features_exclude_final_year():
    X = classification_features(clean(synthetic_points()))
    assert not any(str(C.FINAL_YEAR) in c or "_25" in c for c in X.columns)
    assert X.attrs["years_used"] == [C.BASELINE_YEAR, C.MID_YEAR]


def test_regression_target_is_future_and_gap_bounded():
    R = regression_frame(clean(synthetic_points()))
    assert (R["target_date"] > R["date"]).all()
    assert R["gap_ahead"].between(1, C.NEXT_MONTH_MAX_GAP).all()


# ------------------------------------------------------------------ models
def test_models_fit_and_predict_shapes():
    from s2yld.models import classifier_pipelines, regressor_pipelines
    rng = np.random.default_rng(1)
    X = pd.DataFrame(rng.normal(size=(60, 12)), columns=[f"f{i}" for i in range(12)])
    y = (X.f0 + rng.normal(0, 0.3, 60) > 0).astype(int)
    for name, (pipe, _) in classifier_pipelines().items():
        pipe.fit(X, y)
        p = pipe.predict_proba(X)
        assert p.shape == (60, 2)
    for name, (pipe, _) in regressor_pipelines().items():
        pipe.fit(X, X.f0)
        assert pipe.predict(X).shape == (60,)


def test_correlation_filter_drops_duplicates():
    from s2yld.models import CorrelationFilter
    rng = np.random.default_rng(2)
    a = rng.normal(size=100)
    X = np.c_[a, a * 2 + 0.001 * rng.normal(size=100), rng.normal(size=100)]
    cf = CorrelationFilter(0.9).fit(X)
    assert list(cf.keep_) == [0, 2]


# ------------------------------------------------------------------ maps (offline, synthetic)
def test_map_frame_renders(tmp_path, monkeypatch):
    import geopandas as gpd
    from shapely.geometry import box
    from s2yld import maps as M
    monkeypatch.setattr(C, "MAPS", tmp_path)
    utm = C.UTM
    state = gpd.GeoDataFrame({"name": ["Karnataka"]}, geometry=[box(400000, 1300000, 700000, 1600000)], crs=utm)
    districts = gpd.GeoDataFrame({"name": ["Chikmagalur", "Other"]},
                                 geometry=[box(500000, 1450000, 560000, 1520000), box(560000, 1450000, 620000, 1520000)],
                                 crs=utm)
    taluks = gpd.GeoDataFrame({"name": ["Sringeri", "Koppa"], "district": ["Chikmagalur"] * 2},
                              geometry=[box(510000, 1465000, 530000, 1490000), box(530000, 1465000, 550000, 1490000)],
                              crs=utm)
    L = {"state": state, "districts": districts, "district": districts.iloc[[0]], "taluks": taluks,
         "taluk": taluks.iloc[[0]]}
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy([515000, 535000], [1470000, 1480000]), crs=utm).to_crs(C.WGS84)
    points = pd.DataFrame({"point_id": ["P1", "P2"], "lon": pts.geometry.x, "lat": pts.geometry.y})
    inside = pd.DataFrame({"point_id": ["P1", "P2"], "inside": [True, False]})
    p = M.study_area_map(L, points, (505000, 1460000, 555000, 1495000), inside)
    assert p.exists() and p.stat().st_size > 10_000
    assert p.with_suffix(".pdf").exists()


# ------------------------------------------------------------------ merged rainfall pipeline
def test_gauge_features_join_on_origin_month_not_target():
    from s2yld.features import GAUGE_FEATURES, regression_features
    df = clean(synthetic_points())
    months = pd.date_range(df.date.min(), df.date.max(), freq="MS")
    # unique value per month, so origin-month and target-month joins are distinguishable
    gauge = pd.DataFrame({c: 100.0 + np.arange(len(months)) for c in GAUGE_FEATURES}, index=months)
    gauge.loc[months[2], "gauge_rain_mm"] = np.nan  # a missing gauge month must stay missing, never 0
    R = regression_frame(df, gauge=gauge)
    origin = R["date"].dt.to_period("M").dt.to_timestamp()
    target = R["target_date"].dt.to_period("M").dt.to_timestamp()
    ok = R["gauge_rain_mm"].notna()
    assert np.allclose(R.loc[ok, "gauge_rain_mm"], origin[ok].map(gauge["gauge_rain_mm"]))
    assert (R.loc[ok, "gauge_rain_mm"].values != target[ok].map(gauge["gauge_rain_mm"]).values).all()
    assert R.loc[origin == months[2], "gauge_rain_mm"].isna().all()
    assert (R["gauge_rain_mm"] != 0).all()
    assert set(GAUGE_FEATURES) <= set(regression_features(True))
    assert not set(GAUGE_FEATURES) & set(regression_features(False))


def test_regression_frame_without_gauge_has_no_gauge_columns():
    from s2yld.features import GAUGE_FEATURES
    R = regression_frame(clean(synthetic_points()))
    assert not set(GAUGE_FEATURES) & set(R.columns)


def test_load_gauge_features_keeps_missing_as_nan(tmp_path):
    from s2yld.weather import load_gauge_features
    csv = tmp_path / "integration.csv"
    pd.DataFrame({"location": ["Sringeri"] * 3 + ["Sulya"], "date": ["2023-01-01", "2023-02-01", "2023-03-01",
                                                                     "2023-01-01"],
                  "rainfall": [10.0, np.nan, 0.0, 5.0], "rainfall_missing": [False, True, False, False],
                  "rainfall_lag_1": [np.nan, 10.0, np.nan, np.nan], "rainfall_roll_sum_3": [np.nan] * 4,
                  "rainfall_roll_sum_6": [np.nan] * 4}).to_csv(csv, index=False)
    g = load_gauge_features("Sringeri", csv)
    assert len(g) == 3 and np.isnan(g["gauge_rain_mm"].iloc[1]) and g["gauge_rain_mm"].iloc[2] == 0.0
    assert load_gauge_features("Nowhere", csv) is None
    assert load_gauge_features("Sringeri", tmp_path / "missing.csv") is None


# ------------------------------------------------------------------ repeated spatial CV
def test_spatial_folds_are_distinct_balanced_and_block_preserving():
    from s2yld.models import spatial_folds
    rng = np.random.default_rng(1)
    xy = np.column_stack([75.2 + rng.random(72) * 0.2, 13.35 + rng.random(72) * 0.15])
    folds, blocks = spatial_folds(xy, repeats=5)
    assert len(folds) == 5
    parts = {frozenset(frozenset(np.flatnonzero(f == k)) for k in range(C.N_SPATIAL_GROUPS)) for f in folds}
    assert len(parts) == 5                                  # no duplicated repeat
    for f in folds:
        assert set(np.unique(f)) == set(range(C.N_SPATIAL_GROUPS))
        assert all(len(np.unique(f[blocks == b])) == 1 for b in np.unique(blocks))  # blocks never split
        sizes = np.bincount(f)
        assert sizes.max() - sizes.min() <= np.bincount(blocks).max()  # greedy balance
    # deterministic, and a shorter run is a prefix of a longer one (permutation tests use repeats 0..1)
    again, _ = spatial_folds(xy, repeats=2)
    assert all((a == b).all() for a, b in zip(again, folds[:2]))
