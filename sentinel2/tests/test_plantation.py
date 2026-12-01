"""Offline tests for phase 2: plantation rules/refinement, accuracy estimator, labelling kit I/O,
YLD label ingestion, OSM parsing and atlas-style map rendering."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from s2yld import config as C  # noqa: E402
from s2yld.accuracy import stratified_estimates  # noqa: E402
from s2yld.plantation import (CLASS_IDS, grade_arecanut, majority_filter, remove_small_patches,  # noqa: E402
                              weak_labels)

W = C.WORLDCOVER


# ------------------------------------------------------------------ weak labels
def test_weak_label_rules_assign_expected_classes():
    # columns: arecanut, forest, other veg, non-veg, ambiguous (tree mid-slope near village)
    nd_dry = np.array([0.80, 0.85, 0.35, 0.10, 0.80])
    nd_post = np.array([0.82, 0.86, 0.60, 0.12, 0.80])
    wc = np.array([W["tree"], W["tree"], W["grass"], W["water"], W["tree"]], dtype=float)
    slope = np.array([4.0, 30.0, 3.0, 0.0, 14.0])
    relel = np.array([5.0, 150.0, 4.0, 0.0, 35.0])
    dist = np.array([300.0, 2000.0, 100.0, 0.0, 300.0])
    lab = weak_labels(nd_dry, nd_post, wc, slope, relel, dist)
    assert list(lab) == [CLASS_IDS["Arecanut"], CLASS_IDS["Forest & other tree crops"],
                         CLASS_IDS["Other vegetation"], CLASS_IDS["Non-vegetation"], 0]


def test_weak_labels_skip_nan():
    lab = weak_labels(np.array([np.nan]), np.array([0.8]), np.array([10.0]), np.array([2.0]), np.array([1.0]),
                      np.array([10.0]))
    assert lab[0] == 0


# ------------------------------------------------------------------ refinement
def test_majority_filter_removes_isolated_pixel_and_keeps_nodata():
    cls = np.full((5, 5), 2, dtype="uint8")
    cls[2, 2] = 1
    cls[0, 0] = 0
    out = majority_filter(cls)
    assert out[2, 2] == 2 and out[0, 0] == 0


def test_small_arecanut_patch_goes_to_next_best_class():
    cls = np.full((6, 6), 2, dtype="uint8")
    cls[1:3, 1:3] = 1          # 4 px patch (small)
    prob = np.zeros((4, 6, 6), dtype="float32")
    prob[0] = 0.6              # arecanut most probable
    prob[2] = 0.3              # next best: other vegetation (id 3)
    out = remove_small_patches(cls, prob, target=1, min_px=10)
    assert (out[1:3, 1:3] == 3).all()


def test_grade_arecanut_levels_and_terrain_rule():
    cls = np.array([[1, 1, 1, 1, 2]], dtype="uint8")
    p = np.array([[0.9, 0.7, 0.55, 0.95, 0.9]], dtype="float32")
    slope = np.array([[5, 5, 5, 35, 5]], dtype="float32")
    relel = np.array([[10, 10, 10, 10, 10]], dtype="float32")
    conf, cons = grade_arecanut(cls, p, slope, relel)
    assert conf.tolist() == [[3, 2, 1, 1, 0]]
    assert cons.tolist() == [[1, 1, 2, 2, 2]]


# ------------------------------------------------------------------ accuracy (Olofsson et al. 2014 example)
def _olofsson_sample():
    cls = ["Deforestation", "Forest gain", "Stable forest", "Stable non-forest"]
    M = [[66, 0, 5, 4], [0, 55, 8, 12], [1, 0, 153, 11], [2, 1, 9, 313]]
    rows = [{"stratum": m, "map_class": m, "ref_class": r} for i, m in enumerate(cls) for j, r in enumerate(cls)
            for _ in range(M[i][j])]
    areas = {"Deforestation": 200000, "Forest gain": 150000, "Stable forest": 3200000, "Stable non-forest": 6450000}
    return pd.DataFrame(rows), areas, cls, np.array(M, float)


def test_stratified_estimator_reproduces_olofsson_example():
    df, areas, cls, M = _olofsson_sample()
    e = stratified_estimates(df, areas, cls)
    a = e["area"].set_index("class")
    assert a.loc["Deforestation", "area"] * 0.09 == pytest.approx(21158, abs=2)  # ha (30 m pixels)
    assert e["overall_accuracy"] == pytest.approx(0.9465, abs=1e-3)
    acc = e["accuracy"].set_index("class")
    assert acc.loc["Deforestation", "users_accuracy"] == pytest.approx(0.88, abs=1e-3)
    assert acc.loc["Deforestation", "producers_accuracy"] == pytest.approx(0.749, abs=2e-3)
    # SE by the closed-form expression of Olofsson et al. (2014), eq. 10
    Wi = np.array([areas[c] for c in cls]) / sum(areas.values())
    n_i = M.sum(axis=1)
    se = np.sqrt(np.sum(Wi ** 2 * (M[:, 0] / n_i) * (1 - M[:, 0] / n_i) / (n_i - 1)))
    assert a.loc["Deforestation", "area_prop_se"] == pytest.approx(se, rel=1e-9)


# ------------------------------------------------------------------ labelling kit I/O
def test_kml_round_trip_and_label_normalisation(tmp_path):
    from s2yld.labelkit import read_kml, read_reference, write_kml
    df = pd.DataFrame({"id": ["SRI001", "SRI002"], "lon": [75.2, 75.3], "lat": [13.4, 13.45],
                       "label": ["areca", "coffee"], "notes": ["", "shade"]})
    p = write_kml(df, tmp_path / "pts.kml")
    back = read_kml(p)
    assert back["id"].tolist() == ["SRI001", "SRI002"]
    assert back["lon"].tolist() == [75.2, 75.3]
    ref = read_reference(p)
    assert ref["ref_class"].tolist() == ["Arecanut", "Forest & other tree crops"]


def test_reference_csv_rejects_unknown_label(tmp_path):
    from s2yld.labelkit import read_reference
    p = tmp_path / "ref.csv"
    pd.DataFrame({"lon": [75.2], "lat": [13.4], "label": ["banana-ish"]}).to_csv(p, index=False)
    with pytest.raises(ValueError, match="Unknown reference label"):
        read_reference(p)


def test_reference_csv_requires_columns(tmp_path):
    from s2yld.labelkit import read_reference
    p = tmp_path / "ref.csv"
    pd.DataFrame({"x": [1], "y": [2]}).to_csv(p, index=False)
    with pytest.raises(ValueError, match="missing columns"):
        read_reference(p)


# ------------------------------------------------------------------ YLD labels
def test_yld_point_labels_and_matching(tmp_path):
    from s2yld.yld_labels import load_yld_file, match_to_points
    p = tmp_path / "yld.csv"
    pd.DataFrame({"lon": [75.20001, 75.3], "lat": [13.40001, 13.45], "label": ["YLD", 0]}).to_csv(p, index=False)
    kind, tab = load_yld_file(p)
    assert kind == "points" and tab["class"].tolist() == ["Suspected YLD", "Healthy"]
    pts = pd.DataFrame({"point_id": ["P001", "P002"], "lon": [75.2, 75.3], "lat": [13.4, 13.45]})
    m = match_to_points(tab, pts)
    assert dict(zip(m.point_id, m["class"])) == {"P001": "Suspected YLD", "P002": "Healthy"}


def test_yld_notebook_table_format(tmp_path):
    from s2yld.yld_labels import features_table_as_inputs, load_yld_file
    geo = '{"type":"Point","coordinates":[75.2,13.4]}'
    p = tmp_path / "nb.csv"
    pd.DataFrame({"system:index": ["a", "b"], "B2": [0.03, 0.04], "NDVI_2023": [0.8, 0.7],
                  "YLD_Hotspot_Flag": [0, 1], ".geo": [geo, geo]}).to_csv(p, index=False)
    kind, tab = load_yld_file(p)
    X, labels = features_table_as_inputs(tab)
    assert kind == "features" and list(X.columns) == ["B2", "NDVI_2023"]
    assert labels["class"].tolist() == ["Healthy", "Suspected YLD"]
    assert labels["lon"].tolist() == [75.2, 75.2]


# ------------------------------------------------------------------ OSM
def test_overpass_parser_fixture():
    from s2yld.osm import parse
    js = {"elements": [
        {"type": "way", "tags": {"highway": "primary", "name": "SH 27"},
         "geometry": [{"lat": 13.4, "lon": 75.2}, {"lat": 13.41, "lon": 75.21}]},
        {"type": "node", "lat": 13.42, "lon": 75.25, "tags": {"place": "town", "name": "Sringeri",
                                                               "population": "1000"}},
        {"type": "node", "lat": 13.43, "lon": 75.26, "tags": {"place": "village", "name": "Kigga"}},
    ]}
    roads, places = parse(js)
    assert len(roads) == 1 and roads.iloc[0]["highway"] == "primary"
    assert places["name"].tolist() == ["Sringeri", "Kigga"]
    assert places["population"].iloc[0] == 1000


# ------------------------------------------------------------------ models
def test_landcover_svm_pipeline_has_predict_proba():
    from s2yld.plantation import lc_pipelines
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.normal(size=(80, 5)), columns=list("abcde"))
    y = np.repeat([1, 2, 3, 4], 20)
    X.loc[:, "a"] += y
    pipe, _ = lc_pipelines()["SVM"]
    pipe.fit(X, y)
    assert pipe.predict_proba(X).shape == (80, 4)


# ------------------------------------------------------------------ atlas sheet rendering (synthetic)
def test_taluk_sheet_renders(tmp_path, monkeypatch):
    import geopandas as gpd
    import xarray as xr
    from shapely.geometry import box
    from s2yld import maps as M
    from s2yld.imagery import _write_stack
    monkeypatch.setattr(C, "MAPS", tmp_path)
    utm = C.UTM
    x0, y0, n = 510000.0, 1470000.0, 200
    xs = x0 + 10 * (np.arange(n) + 0.5)
    ys = y0 + 10 * n - 10 * (np.arange(n) + 0.5)
    rng = np.random.default_rng(1)
    ds = xr.Dataset({b: (("y", "x"), rng.uniform(0.02, 0.4, (n, n)).astype("float32")) for b in C.S2_BANDS},
                    coords={"x": xs, "y": ys})
    stack = tmp_path / "stack.tif"
    _write_stack(ds, stack, {"year": 2025})
    taluk = gpd.GeoDataFrame({"name": ["Sringeri"], "district": ["Chikmagalur"]},
                             geometry=[box(x0 + 200, y0 + 200, x0 + 1800, y0 + 1800)], crs=utm)
    district = gpd.GeoDataFrame({"name": ["Chikmagalur"]}, geometry=[box(x0, y0, x0 + 2000, y0 + 2000)], crs=utm)
    state = gpd.GeoDataFrame({"name": ["Karnataka"]}, geometry=[box(x0 - 5e4, y0 - 5e4, x0 + 5e4, y0 + 5e4)], crs=utm)
    L = {"state": state, "districts": district, "district": district, "taluks": taluk, "taluk": taluk}
    cls = np.zeros((n, n), dtype="uint8")
    cls[50:120, 50:120] = 1
    meta = {"transform": __import__("rasterio").transform.from_origin(x0, y0 + 10 * n, 10, 10), "shape": (n, n),
            "crs": utm}
    info = {"areca_ha": 49.0, "taluk_ha": 256.0, "areca_pct": 19.1, "highlights": "Synthetic test highlights."}
    p = M.taluk_sheet(L, stack, cls, meta, (x0, y0, x0 + 2000, y0 + 2000), info)
    assert p.exists() and p.stat().st_size > 20_000


# ------------------------------------------------------------------ rainfall gap filling in the EDA figure
def test_index_timeseries_marks_gaps_and_uses_complete_rain(tmp_path, monkeypatch):
    from s2yld import plots as P
    from s2yld.features import clean
    monkeypatch.setattr(C, "FIGURES", tmp_path)
    rng = np.random.default_rng(3)
    months = pd.date_range("2023-01-01", "2023-12-01", freq="MS")
    rows = []
    for m in months:
        n = 0 if m.month == 7 else (5 if m.month == 6 else 40)   # July: no data; June: thin
        for i in range(n):
            rows.append({"point_id": f"P{i:03d}", "date": m, "year": m.year, "month": m.month, "lon": 75.2,
                         "lat": 13.4, "B2": 0.03, "B3": 0.05, "B4": 0.04, "B5": 0.09, "B8": 0.3 + rng.normal(0, .01),
                         "B11": 0.17, "Dewpoint_Mean_C": 15.0, "Precip_Total_mm": 100.0,
                         "Relative_Humidity_Pct": 60.0, "Temp_Mean_C": 24.0})
    df = clean(pd.DataFrame(rows))
    rain = pd.DataFrame({"era5_mm": np.linspace(10, 900, 12), "gauge_wrd_sms_mm": np.nan}, index=months)
    p = P.index_timeseries(df, rain)
    assert p.exists() and p.stat().st_size > 20_000
    assert not rain["era5_mm"].isna().any()  # rainfall present even for the no-data month
