"""Improvements G: ordinal metrics against known answers, proportional-odds fit, Frank & Hall probabilities."""
import numpy as np
import pandas as pd
import pytest

from s2yld import ordinal as O


def test_ordinal_metrics_known_answers():
    y = np.array([0, 0, 1, 1, 2, 2])
    perfect = np.eye(3)[y]
    m = O.ordinal_metrics(y, perfect)
    assert m["QWK"] == pytest.approx(1.0) and m["MAE_classes"] == 0 and m["Spearman_expected"] == pytest.approx(1.0)
    assert m["binary_Kappa"] == pytest.approx(1.0)
    off = np.eye(3)[np.array([1, 1, 2, 2, 2, 2])]                   # one class too high where possible
    m2 = O.ordinal_metrics(y, off)
    assert m2["MAE_classes"] == pytest.approx(4 / 6) and m2["QWK"] < 1
    # a two-class miss costs more than a one-class miss (quadratic weights)
    near = O.ordinal_metrics(np.array([0, 2, 0, 2]), np.eye(3)[[1, 2, 0, 2]])["QWK"]
    far = O.ordinal_metrics(np.array([0, 2, 0, 2]), np.eye(3)[[2, 2, 0, 2]])["QWK"]
    assert near > far


def _ordinal_data(n=600, seed=1):
    rng = np.random.default_rng(seed)
    Z = rng.normal(size=(n, 2))
    beta, cuts = np.array([1.5, -1.0]), np.array([-0.5, 1.0])
    P = O.proportional_odds_proba(Z, beta, cuts)
    y = np.array([rng.choice(3, p=p / p.sum()) for p in P])
    return Z, y, beta, cuts


def test_proportional_odds_recovers_known_parameters():
    Z, y, beta, cuts = _ordinal_data()
    b, c = O.fit_proportional_odds(Z, y, l2=0.0)
    assert np.allclose(b, beta, atol=0.25) and np.allclose(c, cuts, atol=0.25) and c[0] < c[1]


def test_proportional_odds_matches_statsmodels():
    sm = pytest.importorskip("statsmodels.miscmodels.ordinal_model")
    Z, y, _, _ = _ordinal_data(n=300, seed=3)
    b, c = O.fit_proportional_odds(Z, y, l2=0.0)
    res = sm.OrderedModel(y, Z, distr="logit").fit(method="bfgs", disp=False)
    assert np.allclose(b, res.params[:2], atol=1e-3)
    assert np.allclose(c, res.model.transform_threshold_params(res.params)[1:-1], atol=1e-3)


def _frame(n=90, seed=0):
    rng = np.random.default_rng(seed)
    X = pd.DataFrame(rng.normal(size=(n, 10)), columns=[f"f{i}" for i in range(10)])
    lat = X.f0 + 0.3 * rng.normal(size=n)
    y = np.digitize(lat, [-0.4, 0.6])
    return X, y


@pytest.mark.parametrize("cls", [O.FrankHall, O.OrdinalLogit, O.NominalRF])
def test_models_return_valid_probabilities(cls):
    X, y = _frame()
    P = cls(3).fit(X.iloc[:70], y[:70]).predict_proba(X.iloc[70:])
    assert P.shape == (20, 3) and np.allclose(P.sum(axis=1), 1) and (P >= 0).all()
    assert O.ordinal_metrics(y[70:], P)["Spearman_expected"] > 0.3     # learns the ordered signal


def test_frank_hall_falls_back_when_a_threshold_has_too_few_points():
    X, y = _frame()
    y = np.where(y == 2, 1, y)
    y[0] = 2                                                         # a single top-class point
    fh = O.FrankHall(3).fit(X, y)
    assert isinstance(fh.models_[1], float) and fh.models_[1] == pytest.approx(1 / len(y))
    P = fh.predict_proba(X)
    assert np.allclose(P.sum(axis=1), 1) and np.allclose(P[:, 2], 1 / len(y))


def test_target_prefers_field_severity_when_present():
    lab = pd.DataFrame({"point_id": [f"P{i}" for i in range(12)], "class": ["Healthy"] * 6 + ["Stressed"] * 6,
                        "lon": 0.0, "lat": 0.0})
    y, names, desc = O.target(lab)
    assert desc.startswith("proxy") and len(names) == 3 and set(y) == {0, 1}
    y2, names2, desc2 = O.target(lab.assign(yld_severity=[0, 1, 2, 3, 4, 0] * 2))
    assert desc2.startswith("field") and len(names2) == 5 and y2.max() == 4
