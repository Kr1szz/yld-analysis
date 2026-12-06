"""Second outcome year and temporal validation (Improvements, Phase A): offline, synthetic point tables."""
import numpy as np
import pandas as pd
import pytest

from s2yld import config as C
from s2yld import temporal as T


def _table(n=30, seed=0, years=(2023, 2024, 2025, 2026)):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        lon, lat = 75.2 + rng.uniform(0, 0.1), 13.4 + rng.uniform(0, 0.1)
        drift = rng.normal(0, 0.03)
        for y in years:
            for m in range(1, 13):
                b8 = 0.30 + 0.02 * np.sin(m) + drift * (y - 2023) + rng.normal(0, 0.005)
                rows.append({"point_id": f"P{i:03d}", "date": pd.Timestamp(y, m, 1), "year": y, "month": m,
                             "lon": lon, "lat": lat, "B2": 0.03, "B3": 0.05, "B4": 0.04, "B5": 0.12, "B8": b8,
                             "B11": 0.15, "Dewpoint_Mean_C": 18 + rng.normal(), "Precip_Total_mm": 100 + rng.normal(),
                             "Relative_Humidity_Pct": 80 + rng.normal(), "Temp_Mean_C": 23 + rng.normal()})
    df = pd.DataFrame(rows)
    from s2yld.indices import ndmi, ndre, ndvi
    df["NDMI"], df["NDRE"], df["NDVI"] = ndmi(df.B8, df.B11), ndre(df.B8, df.B5), ndvi(df.B8, df.B4)
    return df


def test_label_years_setter_validates_and_restores():
    with pytest.raises(ValueError):
        C.set_label_years(2024, 2025)                    # no room for two predictor years before the final year
    with T.label_years(2024, 2026):
        assert (C.BASELINE_YEAR, C.MID_YEAR, C.FINAL_YEAR, C.LABEL_BASE_YEAR) == (2024, 2025, 2026, 2024)
    with T.label_years(2018, 2025):                      # long label: 2018-to-2025 change, predictors 2023 and 2024
        assert (C.BASELINE_YEAR, C.MID_YEAR, C.FINAL_YEAR, C.LABEL_BASE_YEAR) == (2023, 2024, 2025, 2018)
        assert C.run_tag() == "gee_labels_2018_2025"
    assert (C.BASELINE_YEAR, C.MID_YEAR, C.FINAL_YEAR, C.LABEL_BASE_YEAR) == (2023, 2024, 2025, 2023)
    assert C.run_tag() == ""


def test_long_label_uses_the_label_base_year_and_two_year_predictors():
    from s2yld.features import classification_features, clean
    from s2yld.labels import derive_labels
    df = clean(_table(years=(2018, 2023, 2024, 2025)))
    with T.label_years(2018, 2025):
        lab, _ = derive_labels(df)
        X = classification_features(df[df.year.isin([2023, 2024])])
    assert "NDVI_2018" in lab and "NDRE_2025" in lab and "NDRE_2023" not in lab
    assert "dNDRE_23_24" in X and not any("2018" in c or "2025" in c for c in X.columns)


def test_default_feature_names_unchanged():
    from s2yld.features import classification_features, clean
    X = classification_features(clean(_table(years=(2023, 2024))))
    assert "dNDRE_23_24" in X and "NDRE_2023" in X and "NDRE_2024" in X


def test_relative_names_align_the_two_folds():
    raw = _table()
    X1, lab1, _ = T.fold_data(raw, T.TRAIN_YEARS)
    X2, lab2, _ = T.fold_data(raw, T.TEST_YEARS)
    assert list(X1.columns) == list(X2.columns)
    assert "NDRE_p1" in X1 and "dNDRE_p1_p2" in X1 and not any(c.endswith("2023") for c in X1)
    # fold 2 predictors are 2024-25: its p1 equals fold 1's p2
    np.testing.assert_allclose(X2["NDRE_p1"], X1["NDRE_p2"])


def test_training_fold_never_sees_the_test_year():
    raw = _table()
    X1, lab1, _ = T.fold_data(raw, T.TRAIN_YEARS)
    changed = raw.copy()
    sel = changed.year.eq(2026)
    changed.loc[sel, ["NDRE", "NDVI", "NDMI", "B8"]] *= 0.5
    changed.loc[sel, "Temp_Mean_C"] += 5
    X1b, lab1b, _ = T.fold_data(changed, T.TRAIN_YEARS)
    pd.testing.assert_frame_equal(X1, X1b)
    pd.testing.assert_frame_equal(lab1, lab1b)
    _, lab2b, _ = T.fold_data(changed, T.TEST_YEARS)
    _, lab2, _ = T.fold_data(raw, T.TEST_YEARS)
    assert not lab2.dNDRE_adj.equals(lab2b.dNDRE_adj)


def test_spread_features_exclude_the_same_point():
    train = pd.DataFrame({"point_id": ["A", "B", "C"], "lon": [75.0, 75.001, 75.3], "lat": [13.0, 13.0, 13.3],
                          "y": [1, 0, 0]})
    query = pd.DataFrame({"point_id": ["A", "B"], "lon": [75.0, 75.001], "lat": [13.0, 13.0]})
    f = T.spread_features(train, query)
    assert f.loc["A", "nb_atrisk_share_1km"] == 0.0       # only B nearby; A's own label is excluded
    assert f.loc["B", "nb_atrisk_share_1km"] == 1.0       # A is at risk
    assert np.isinf(f.loc["A", "nb_dist_atrisk_m"])      # the only at-risk point is A itself


def test_consistency_flags_material_disagreement():
    gee = _table(n=10, years=(2023,))
    pc = gee.copy()
    pc["NDRE"] = pc["NDRE"] + 0.2                           # large bias
    cons, _ = T.consistency(gee, pc, years=(2023, 2023))
    c = cons.set_index("variable")
    assert bool(c.loc["NDRE", "material"]) and not bool(c.loc["B8", "material"])
    assert c.loc["B8", "r"] == pytest.approx(1.0) and c.loc["NDRE", "bias_pc_minus_gee"] == pytest.approx(0.2)


def test_era5_cache_is_extended_backwards_once(monkeypatch, tmp_path):
    from s2yld import weather as W
    pts = pd.DataFrame({"point_id": ["a", "b"], "lon": [75.2, 75.3], "lat": [13.4, 13.5]})
    calls = []

    def fake(points, start, end, batch):
        calls.append((start, end))
        dates = pd.date_range(start, end, freq="MS")
        return pd.DataFrame([{"point_id": p, "date": d, **{c: 1.0 for c in C.WEATHER_COLS}}
                             for p in points.point_id for d in dates])
    monkeypatch.setattr(W, "_fetch_era5_points", fake)
    out = tmp_path / "era5.csv"
    a = W.fetch_era5_weather(pts, "2023-01-01", "2023-12-31", out=out)
    assert calls == [("2023-01-01", "2023-12-31")] and len(a) == 24
    assert len(W.fetch_era5_weather(pts, "2023-01-01", "2023-12-31", out=out)) == 24 and len(calls) == 1  # cached
    b = W.fetch_era5_weather(pts, "2018-01-01", "2023-12-31", out=out)
    assert calls[-1] == ("2018-01-01", "2022-12-31")   # only the missing earlier months are fetched
    assert len(b) == 2 * 72 and not b.duplicated(["point_id", "date"]).any()
    assert len(W.fetch_era5_weather(pts, "2018-01-01", "2023-12-31", out=out)) == 144 and len(calls) == 2
