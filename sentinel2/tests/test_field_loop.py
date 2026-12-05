"""Improvements J: active-learning ranking and the QField GeoPackage round trip (offline)."""
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
from shapely.geometry import box

from s2yld import config as C
from s2yld import fieldplan as F
from s2yld import qfield as Q


def _gardens(n=12):
    rng = np.random.default_rng(0)
    return pd.DataFrame({"garden_id": np.arange(1, n + 1), "x": 500000 + 100 * np.arange(n), "y": 1500000.0,
                         "area_ha": 1.0, "n_pixels": 5, "score": rng.random(n), "uncertainty": rng.random(n)})


def test_gain_prefers_high_risk_and_high_uncertainty():
    g = F.information_gain(np.array([0.9, 0.9, 0.1, 0.1]), np.array([0.9, 0.1, 0.9, 0.1]))
    assert g.argmax() == 0 and g.argmin() == 3


def test_next_visits_skip_visited_keep_spacing_and_are_deterministic():
    gs = _gardens()
    nv = F.rank_next_visits(gs, visited={int(gs.garden_id[0])}, n=4, min_spacing_m=250.0)
    assert len(nv) == 4 and gs.garden_id[0] not in set(nv.garden_id)
    xy = nv[["x", "y"]].to_numpy()
    d = np.hypot(*(xy[:, None, :] - xy[None, :, :]).transpose(2, 0, 1))
    assert d[np.triu_indices(len(xy), 1)].min() >= 250.0
    assert nv.gain.is_monotonic_decreasing
    pd.testing.assert_frame_equal(nv, F.rank_next_visits(gs.sample(frac=1, random_state=3), {int(gs.garden_id[0])},
                                                         4, 250.0))


def test_exact_ties_do_not_depend_on_row_order():
    gs = _gardens(20).assign(score=0.5, uncertainty=0.5)          # every gain equal
    a = F.rank_next_visits(gs, set(), 5, 0.0, seed=7)
    b = F.rank_next_visits(gs.iloc[::-1], set(), 5, 0.0, seed=7)
    assert list(a.garden_id) == list(b.garden_id)
    assert list(F.rank_next_visits(gs, set(), 5, 0.0, seed=8).garden_id) != list(a.garden_id)


def test_visited_gardens_from_a_labels_file(tmp_path):
    gd = gpd.GeoDataFrame({"garden_id": [7, 8]}, geometry=[box(0, 0, 100, 100), box(200, 0, 300, 100)],
                          crs=C.UTM)
    ll = gpd.GeoSeries(gpd.points_from_xy([50, 250, 150], [50, 50, 50]), crs=C.UTM).to_crs(C.WGS84)
    f = tmp_path / "labels.csv"
    pd.DataFrame({"point_id": ["a", "b", "c"], "lon": ll.x, "lat": ll.y}).to_csv(f, index=False)
    assert F.visited_gardens(f, gd) == {7, 8}
    assert F.visited_gardens(None, gd) == set()


@pytest.fixture
def field_out(monkeypatch, tmp_path):
    monkeypatch.setattr(C, "OUTPUTS", tmp_path)
    C.set_aoi("sringeri")
    d = F.out_dir()
    d.mkdir(parents=True)
    pd.DataFrame({"point_id": ["SRIF001", "SRIF002", "SRIF003"], "lon": [75.2, 75.21, 75.22],
                  "lat": [13.4, 13.41, 13.42]}).assign(**{c: "" for c in F.FIELD_COLUMNS[3:]}).to_csv(
        d / "field_plan.csv", index=False)
    pd.DataFrame({"point_id": ["SRIN001"], "lon": [75.25], "lat": [13.45]}).to_csv(d / "next_visits.csv", index=False)
    yield tmp_path
    C.set_aoi("sringeri")


def test_qfield_gpkg_and_import_round_trip(field_out, tmp_path):
    gpkg = Q.build_gpkg(Q.qfield_dir() / "t.gpkg")
    g = gpd.read_file(gpkg, layer="field_plan")
    assert list(g.point_id) == ["SRIF001", "SRIF002", "SRIF003", "SRIN001"]
    assert set(g.plan) == {"stratified", "next visit"} and g.yld_severity.isna().all()
    # a surveyor fills two points in QField
    g.loc[0, ["yld_severity", "visit_date", "drainage", "surveyor"]] = [3, "2026-11-20", "poor", "A"]
    g.loc[3, ["yld_severity", "visit_date", "drainage", "surveyor"]] = [0, "2026-11-21", "good", "A"]
    g.to_file(gpkg, layer="field_plan", driver="GPKG")
    out = tmp_path / "field_labels.csv"
    df = F.import_filled(gpkg, out)
    assert list(df.point_id) == ["SRIF001", "SRIN001"] and list(df.yld_severity) == [3, 0]
    back = pd.read_csv(out)
    assert list(back.columns) == F.FIELD_COLUMNS and list(back.drainage) == ["poor", "good"]
    # a revisit replaces the older row; a bad value is refused
    g.loc[0, ["yld_severity", "visit_date"]] = [4, "2026-12-01"]
    g.to_file(gpkg, layer="field_plan", driver="GPKG")
    df2 = F.import_filled(gpkg, out)
    assert len(df2) == 2 and int(df2.set_index("point_id").loc["SRIF001", "yld_severity"]) == 4
    g.loc[1, ["yld_severity", "visit_date"]] = [7, "2026-12-01"]
    g.to_file(gpkg, layer="field_plan", driver="GPKG")
    with pytest.raises(ValueError, match="yld_severity"):
        F.import_filled(gpkg, out)
