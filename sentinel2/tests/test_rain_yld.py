"""Rainfall-YLD association stage (Spec 2): offline, synthetic data only."""
import numpy as np
import pandas as pd
import pytest

from s2yld import chirps as CH
from s2yld import rain_features as RF
from s2yld import rain_yld as R


def test_deseasonalise_removes_each_units_cycle():
    dates = pd.date_range("2017-01-01", "2022-12-01", freq="MS")
    rows = []
    for u, amp in (("a", 100.0), ("b", 300.0)):
        for d in dates:
            rows.append({"cell": u, "date": d, "mm": amp * np.sin(2 * np.pi * d.month / 12) + 50})
    df = pd.DataFrame(rows)
    an = R.deseasonalise(df, "mm", "cell")
    assert np.allclose(an, 0)


def test_first_difference_keeps_gaps_missing():
    s = pd.Series({2018: 1.0, 2019: 3.0, 2021: 4.0})
    d = R.first_difference(s)
    assert list(d.index) == [2019] and d.loc[2019] == 2.0       # 2020 missing -> no 2020 or 2021 difference


def test_block_bootstrap_ci_covers_the_true_correlation():
    rng = np.random.default_rng(0)
    hits = 0
    for k in range(20):
        x = rng.normal(size=60)
        y = 0.5 * x + rng.normal(scale=np.sqrt(1 - 0.25), size=60)
        r = R.corr_ci(x, y, block=3, n_boot=400, seed=k)
        hits += r["pearson_lo"] <= 0.5 <= r["pearson_hi"]
    assert hits >= 16                                           # ~95 % nominal; generous for 20 draws


def test_cluster_bootstrap_counts_clusters_not_points():
    rng = np.random.default_rng(1)
    g = np.repeat(np.arange(8), 10)
    x = np.repeat(rng.normal(size=8), 10)                       # rainfall shared within a cell
    y = x + rng.normal(size=80)
    r = R.corr_ci(x, y, groups=g, n_boot=300)
    assert r["n"] == 80 and r["n_clusters"] == 8


def test_panel_recovers_a_known_interaction():
    rng = np.random.default_rng(2)
    n = 600
    rain, twi = rng.normal(size=n), rng.normal(size=n)
    g = rng.integers(0, 60, n)
    y = 0.2 * rain - 0.1 * twi - 0.3 * rain * twi + rng.normal(scale=0.3, size=n)
    X = pd.DataFrame({"rain": rain, "twi": twi, "rain_x_twi": rain * twi})
    c = R.ols_cluster(y, X, g).set_index("term")
    assert c.loc["rain_x_twi", "coef"] == pytest.approx(-0.3, abs=0.05)
    assert c.loc["rain_x_twi", "p"] < 0.001 and c.loc["rain_x_twi", "n_clusters"] == 60


def test_partial_correlation_removes_a_shared_baseline():
    rng = np.random.default_rng(3)
    z = rng.normal(size=300)
    x = z + rng.normal(scale=0.3, size=300)
    y = -z + rng.normal(scale=0.3, size=300)
    assert R.corr_ci(x, y, n_boot=100)["pearson_r"] < -0.8
    assert abs(R.partial_corr_ci(x, y, z, n_boot=100)["partial_r"]) < 0.15


def test_bh_fdr():
    q = R.bh_fdr(np.array([0.01, 0.04, 0.03, np.nan, 0.5]))
    assert np.isnan(q[3]) and q[0] == pytest.approx(0.04) and q[4] == pytest.approx(0.5)


def test_wet_spell_and_heavy_days():
    assert CH.wet_spell_max(np.array([0, 3, 3, 3, 0, 5, 5, np.nan, 5])) == 3
    daily = pd.DataFrame({"lon": 75.0, "lat": 13.0, "date": pd.date_range("2023-06-01", periods=122, freq="D"),
                          "mm": [60.0] * 5 + [1.0] * 117})
    st = CH.monsoon_daily_stats(daily).iloc[0]
    assert st.heavy_days == 5 and st.wet_spell_max == 5 and st.n_days == 122


def _monthly(years=range(1991, 2025), cells=((75.0, 13.0), (75.05, 13.0))):
    rows = []
    for lon, lat in cells:
        for d in pd.date_range(f"{min(years)}-01-01", f"{max(years)}-12-01", freq="MS"):
            base = 600.0 if d.month in (6, 7, 8, 9) else 20.0
            bump = 1.5 if (d.year == 2023 and lon == 75.0 and d.month in (6, 7, 8, 9)) else 1.0
            rows.append({"date": d, "lon": lon, "lat": lat, "mm": base * bump})
    return pd.DataFrame(rows)


def test_rain_features_use_only_rain_before_the_predictor_cutoff():
    m = _monthly()
    t = RF.cell_table(m, None).set_index(["lon", "lat"])
    assert t.loc[(75.0, 13.0), "rain_monsoon_2023_mm"] == pytest.approx(3600)
    assert t.loc[(75.0, 13.0), "rain_monsoon_2023_anom_pct"] == pytest.approx(50)
    # changing anything after April 2024 (the predictor cutoff) must not change any feature
    m2 = m.copy()
    m2.loc[m2.date >= "2024-05-01", "mm"] *= 7
    pd.testing.assert_frame_equal(RF.cell_table(m, None), RF.cell_table(m2, None))


def test_point_rain_uses_previous_monsoons_only():
    m = _monthly(years=range(1991, 2026))
    pts = pd.DataFrame({"point_id": ["A", "B"], "lon": [75.001, 75.049], "lat": [13.0, 13.0]})
    pr = R.point_rain(pts, m, None)
    assert pr.loc["A", "monsoon_2023_anom_pct"] == pytest.approx(50) and pr.loc["B", "monsoon_2023_anom_pct"] == 0
    # 2025 rain (the outcome year) never enters the point predictors
    m2 = m.copy()
    m2.loc[m2.date.dt.year == 2025, "mm"] = 0
    pd.testing.assert_frame_equal(pr, R.point_rain(pts, m2, None))


def test_gauge_vs_grid_flag(monkeypatch, tmp_path):
    from s2yld import config as C
    monkeypatch.setattr(C, "AOI", "testaoi")
    monkeypatch.setattr(C, "OUTPUTS", tmp_path)
    monkeypatch.setattr(C, "RAW", tmp_path)
    monkeypatch.setattr(C, "TALUK_NAME", "Testaoi")
    (tmp_path / "rain_yld" / "testaoi" / "tables").mkdir(parents=True)
    dates = pd.date_range("2024-06-01", periods=4, freq="MS")
    monkeypatch.setattr(R, "chirps_taluk_monthly", lambda m, t: pd.Series([1000.0] * 4, index=dates, name="chirps_mm"))
    gauge = pd.Series([400.0, 950.0, 1600.0, np.nan], index=dates, name="gauge_mm")
    import s2yld.weather as W
    monkeypatch.setattr(W, "load_gauge", lambda loc: gauge)
    sa = R.source_agreement(None, pd.DataFrame())
    flags = sa["monthly"].set_index("date").gauge_disagrees_gt_50pct
    assert list(flags.iloc[:3]) == [True, False, True] and not flags.iloc[3]


def test_incidence_table_refuses_numbers_without_a_citation(tmp_path):
    p = tmp_path / "inc.csv"
    pd.DataFrame([{"taluk": "Sringeri", "incidence_pct": 12.0, "citation": ""},
                  {"taluk": "Sulya", "incidence_pct": np.nan, "citation": ""}],
                 columns=R.INCIDENCE_COLUMNS).to_csv(p, index=False)
    with pytest.raises(ValueError, match="Sringeri"):
        R.load_incidence(p)
    ok = pd.read_csv(p, dtype={"citation": "string"})
    ok.loc[0, "citation"] = "Author (2020), Journal"
    ok.to_csv(p, index=False)
    assert list(R.load_incidence(p).taluk) == ["Sringeri"]


def test_era5_point_weighting_follows_the_points(monkeypatch, tmp_path):
    from s2yld import config as C
    monkeypatch.setattr(C, "RAW", tmp_path)
    monkeypatch.setattr(C, "AOI", "testaoi")
    rows = [{"date": "2024-06-01", "era5_precip_mm": mm, "point_id": f"P{i}{k}", "era5_lat": lat, "era5_lon": 75.25}
            for i, (lat, mm, n) in enumerate(((13.25, 300.0, 1), (13.5, 100.0, 3))) for k in range(n)]
    pd.DataFrame(rows).to_csv(tmp_path / "era5_monthly_testaoi.csv", index=False)
    assert R.era5_taluk_monthly().iloc[0] == pytest.approx(200.0)                    # cell mean
    assert R.era5_taluk_monthly(point_weighted=True).iloc[0] == pytest.approx(150.0)  # 1 x 300 + 3 x 100


def test_point_associations_skip_rain_variables_without_data():
    rng = np.random.default_rng(4)
    ids = [f"P{i}" for i in range(40)]
    pr = pd.DataFrame({"chirps_cell": [str(i % 8) for i in range(40)], "monsoon_2023_mm": rng.normal(3000, 300, 40),
                       "heavy_days_2023": np.nan}, index=pd.Index(ids, name="point_id"))
    labels = pd.DataFrame({"point_id": ids, "dNDRE_adj": rng.normal(size=40), "NDRE_2023": rng.normal(size=40),
                           "class": ["Healthy", "Stressed"] * 20})
    tab = R.point_associations(pr, labels, None)["table"]
    assert set(tab.predictor) == {"monsoon_2023_mm"}


def test_chirps_centres_snap_back_to_the_5km_grid():
    df = pd.DataFrame({"lon": [75.03, 75.08, 75.12, 75.17], "lat": [13.38, 13.37, 13.43, 13.47]})
    out = CH.snap_centres(df)
    assert list(out.lon) == [75.025, 75.075, 75.125, 75.175] and list(out.lat) == [13.375, 13.375, 13.425, 13.475]


def test_rain_normal_is_1991_2017_and_refuses_a_short_cache():
    from s2yld import chirps
    assert (min(chirps.NORMAL_YEARS), max(chirps.NORMAL_YEARS)) == (1991, 2017)
    m = _monthly()
    m.loc[m.date.dt.year >= 2018, "mm"] *= 3              # the analysis years must not move the normal
    t = RF.cell_table(m, None).set_index(["lon", "lat"])
    assert t.loc[(75.05, 13.0), "rain_monsoon_clim_mm"] == pytest.approx(2400)
    with pytest.raises(RuntimeError, match="only 1 of 27 years"):
        RF.cell_table(_monthly(years=range(2017, 2025)), None)
