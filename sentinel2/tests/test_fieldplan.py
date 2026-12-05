"""Improvements B: field schema, severity mapping, stratified sampler, labels-file path, evaluation (offline)."""
import numpy as np
import pandas as pd
import pytest
from rasterio.transform import from_origin

from s2yld import config as C
from s2yld import fieldplan as F
from s2yld.yld_labels import load_yld_file


def _field(n=6):
    return pd.DataFrame({"point_id": [f"P{i}" for i in range(n)], "lon": 75.2 + 0.001 * np.arange(n),
                         "lat": 13.4 + 0.001 * np.arange(n), "visit_date": "2026-11-20",
                         "yld_severity": [0, 1, 2, 3, 4, 2][:n], "drainage": ["good", "Poor", "", "moderate",
                                                                               "good", "poor"][:n],
                         "surveyor": "A", "photo_ref": "", "notes": ""})


def test_valid_field_labels_are_cleaned():
    out = F.validate_field_labels(_field())
    assert list(out["yld_severity"]) == [0, 1, 2, 3, 4, 2]
    assert out["drainage"].tolist()[:3] == ["good", "poor", np.nan] or pd.isna(out["drainage"].iloc[2])
    assert "garden_area_ha" in out and pd.api.types.is_datetime64_any_dtype(out["visit_date"])


@pytest.mark.parametrize("col,val,msg", [("yld_severity", 5, "yld_severity"), ("yld_severity", 1.5, "yld_severity"),
                                         ("drainage", "wet", "drainage"), ("visit_date", "not a date", "visit_date"),
                                         ("lat", 123, "lat")])
def test_invalid_field_labels_are_rejected(col, val, msg):
    df = _field()
    df[col] = df[col].astype(object)
    df.loc[1, col] = val
    with pytest.raises(ValueError, match=msg):
        F.validate_field_labels(df)


def test_missing_and_duplicate_ids_are_rejected():
    with pytest.raises(ValueError, match="missing required"):
        F.validate_field_labels(_field().drop(columns=["yld_severity"]))
    df = _field()
    df.loc[2, "point_id"] = "P0"
    with pytest.raises(ValueError, match="duplicate"):
        F.validate_field_labels(df)


def test_severity_to_binary_uses_the_threshold(monkeypatch):
    assert list(F.severity_to_class([0, 1, 2, 4])) == ["Healthy", "Healthy", "Suspected YLD", "Suspected YLD"]
    assert list(F.severity_to_class([1, 2], threshold=3)) == ["Healthy", "Healthy"]
    monkeypatch.setattr(C, "FIELD_SEVERITY_THRESHOLD", 1)
    assert list(F.severity_to_class([0, 1])) == ["Healthy", "Suspected YLD"]


def test_labels_file_accepts_the_field_schema_and_keeps_severity(tmp_path):
    p = tmp_path / "field.csv"
    _field().to_csv(p, index=False)
    kind, df = load_yld_file(p)
    assert kind == "field"
    assert list(df["class"]) == ["Healthy", "Healthy", "Suspected YLD", "Suspected YLD", "Suspected YLD",
                                 "Suspected YLD"]
    assert "yld_severity" in df


def _grid(n=120, res=10.0, seed=0):
    rng = np.random.default_rng(seed)
    score = rng.random((n, n))
    unc = score * 0.2 + rng.random((n, n)) * 0.05     # uncertainty rises with the score, as in the real maps
    meta = {"transform": from_origin(500000, 1500000, res, res), "crs": C.UTM, "shape": (n, n)}
    return score, unc, meta


def test_terciles_within_bands_fill_every_stratum():
    score, unc, meta = _grid()
    st, cut = F.strata(score, unc, np.ones(score.shape, bool))
    counts = np.bincount(st[st >= 0].ravel(), minlength=9)
    assert (counts > 0).all() and set(cut["unc_cuts"]) == {b[2] for b in C.PRIORITY_BANDS}


def test_sampler_respects_spacing_and_stratum_sizes():
    score, unc, meta = _grid()
    st, _ = F.strata(score, unc, np.ones(score.shape, bool))
    plan = F.draw_plan(st, meta, per_stratum=4, min_spacing_m=150.0)
    assert len(plan) == 36 and (plan.groupby("stratum_id").size() == 4).all()
    assert F.min_pairwise_m(plan) >= 150.0
    again = F.draw_plan(st, meta, per_stratum=4, min_spacing_m=150.0)
    pd.testing.assert_frame_equal(plan, again)                    # deterministic for the seed


def test_sampler_road_limit_and_short_strata():
    score, unc, meta = _grid(n=60)
    st, _ = F.strata(score, unc, np.ones(score.shape, bool))
    road = np.tile(np.arange(60, dtype=float) * 10, (60, 1))       # metres from a road along the left edge
    plan = F.draw_plan(st, meta, per_stratum=3, min_spacing_m=20.0, road_dist=road, max_road_m=100.0)
    assert (plan.road_m <= 100.0).all() and len(plan) == 27
    sparse = F.draw_plan(st, meta, per_stratum=50, min_spacing_m=200.0)  # cannot fit: draws fewer, never closer
    assert len(sparse) < 450 and F.min_pairwise_m(sparse) >= 200.0


def test_interior_drops_edge_pixels():
    m = np.zeros((7, 7), bool)
    m[1:6, 1:6] = True
    inner = F.interior(m)
    assert inner[3, 3] and not inner[1, 1] and inner.sum() < m.sum()


def test_evaluation_on_a_synthetic_score(monkeypatch):
    n = 50
    meta = {"transform": from_origin(500000, 1500000, 10, 10), "crs": C.UTM, "shape": (n, n)}
    score = np.tile(np.linspace(0, 1, n), (n, 1))                  # rises west -> east
    sc = {"score": score, "unc": np.zeros_like(score), "meta": meta}
    import geopandas as gpd
    xs = 500000 + 10 * np.array([2, 10, 20, 30, 40, 47, 48]) + 5
    g = gpd.GeoSeries(gpd.points_from_xy(xs, np.full(len(xs), 1500000 - 255.0)), crs=C.UTM).to_crs(C.WGS84)
    field = pd.DataFrame({"lon": g.x, "lat": g.y, "yld_severity": [0, 0, 1, 2, 3, 4, 4]})
    ev = F.evaluate(field, sc, sc, threshold=2)
    assert ev["spearman"][0] > 0.9 and ev["spearman"][2] == 7
    assert set(ev["bands"].band) <= {b[2] for b in C.PRIORITY_BANDS}
    assert ev["proxy_confusion"].sum() == 7 and ev["proxy_kappa"] > 0.5
