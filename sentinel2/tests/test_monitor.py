"""Improvements J: monthly monitor - bundle refusal, unit statistics, ranking, change classes (offline)."""
import numpy as np
import pandas as pd
import pytest

from s2yld import monitor as MO


def test_published_seasonal_bundle_is_refused_for_a_month():
    b = {"features": ["NDRE_2023", "NDRE_2024", "dNDRE_23_24", "Temp_Mean_C_2024"], "kind": "classifier"}
    assert MO.bundle_as_of(b) == pd.Timestamp("2024-04-30")
    ok, why = MO.check_bundle(b, pd.Timestamp("2026-10-01"), MO.MONTHLY_FEATURES)
    assert not ok and "schema mismatch" in why and "retrained" in why


def test_monthly_bundle_needs_the_matching_as_of():
    b = {"features": ["NDVI", "NDRE"], "feature_as_of": "2026-10-31"}
    assert MO.check_bundle(b, pd.Timestamp("2026-10-01"), MO.MONTHLY_FEATURES)[0]
    ok, why = MO.check_bundle(b, pd.Timestamp("2026-11-01"), MO.MONTHLY_FEATURES)
    assert not ok and "as-of mismatch" in why and "retraining" in why


def _scene():
    areca = np.zeros((6, 6), bool)
    areca[:, :4] = True
    uid = np.zeros((6, 6), "int32")
    uid[:3, :4], uid[3:, :4] = 1, 2
    cls = np.where(areca, 1, 0).astype("uint8")
    cls[0, :2] = 3                       # unit 1: 2 of 12 clear pixels suspected
    cls[3:, 0] = 0                       # unit 2: 3 cloudy pixels
    pers = np.zeros_like(areca)
    pers[0, 0] = True
    pers[4, 1:3] = True
    prev = np.zeros_like(areca)
    prev[4, 1] = prev[5, 3] = True
    return areca, uid, cls, pers, prev


def test_unit_status_counts_and_change():
    areca, uid, cls, pers, prev = _scene()
    s = MO.unit_status(uid, cls, pers, prev, areca).set_index("unit_id")
    assert s.loc[1, "clear_pixels"] == 12 and s.loc[2, "clear_pixels"] == 9
    assert s.loc[1, "pct_flagged_clear"] == pytest.approx(100 * 2 / 12)
    assert s.loc[2, "pct_persistent"] == pytest.approx(100 * 2 / 12)
    assert s.loc[2, "change_pct_persistent"] == pytest.approx(0.0)
    assert s.loc[1, "change_pct_persistent"] == pytest.approx(100 / 12)


def test_ranking_is_deterministic_and_skips_small_or_unflagged_units():
    st = pd.DataFrame({"unit_id": [1, 2, 3, 4, 5], "arecanut_pixels": [10, 10, 2, 10, 10],
                       "pct_persistent": [20.0, 20.0, 90.0, 0.0, 50.0], "pct_flagged_clear": [30.0, 40.0, 90.0, 0.0,
                                                                                            10.0],
                       "change_pct_persistent": [0.0, 0.0, 0.0, 0.0, 5.0]})
    top = MO.rank(st, top_n=3)
    assert list(top.unit_id) == [5, 2, 1] and list(top["rank"]) == [1, 2, 3]
    pd.testing.assert_frame_equal(top, MO.rank(st.sample(frac=1, random_state=1), top_n=3))


def test_change_classes():
    areca, uid, cls, pers, prev = _scene()
    ch = MO.change_map(pers, prev, cls, None, areca)
    assert ch[4, 1] == 2 and ch[4, 2] == 1 and ch[5, 3] == 3 and ch[0, 1] == 4 and ch[0, 0] == 1
    assert (ch[:, 4:] == 0).all() and ch[2, 2] == 5
