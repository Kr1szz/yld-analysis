"""Known-answer tests for the sensor-comparison metrics (synthetic data, offline)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from s2yld import comparison as M  # noqa: E402


def test_jm_distance_limits_and_known_value():
    rng = np.random.default_rng(0)
    a = rng.normal(0, 1, (5000, 1))
    assert M.jm_distance(a, rng.normal(0, 1, (5000, 1))) == pytest.approx(0, abs=0.01)   # same class
    assert M.jm_distance(a, rng.normal(20, 1, (5000, 1))) == pytest.approx(2, abs=1e-6)   # separable
    # univariate equal variances: B = d^2 / 8 with d = 2 sigma -> JM = 2 (1 - exp(-0.5))
    b = rng.normal(2, 1, (20000, 1))
    assert M.jm_distance(rng.normal(0, 1, (20000, 1)), b) == pytest.approx(2 * (1 - np.exp(-0.5)), abs=0.02)


def test_cohens_d_and_jaccard():
    a, b = np.array([1.0, 2, 3, 4, 5]), np.array([3.0, 4, 5, 6, 7])
    assert M.cohens_d(b, a) == pytest.approx(2 / np.std(a, ddof=1))
    assert M.jaccard([1, 1, 0, 0], [1, 0, 1, 0]) == pytest.approx(1 / 3)


def test_pure_pixel_share_and_patches():
    areca = np.zeros((30, 30), bool)
    areca[:30, :30] = True          # one 30x30 block of arecanut: pure at 300 m
    areca[0, 0] = False             # one 10 m hole: 899/900 still >= 80%
    full = np.ones_like(areca)
    r = M.pure_pixel_share(areca, full, factor=30)
    assert r["cells_with_arecanut"] == 1 and r["pure_cell_share"] == 1.0
    mixed = np.zeros((30, 30), bool)
    mixed[:, :15] = True            # half arecanut: not pure
    assert M.pure_pixel_share(mixed, full, factor=30)["pure_cell_share"] == 0.0
    p = M.patch_sizes_ha(np.array([[1, 1, 0, 0], [0, 0, 0, 1]], bool), res=10)
    assert sorted(p.tolist()) == [0.01, 0.02]


def test_enl_and_box_filter():
    rng = np.random.default_rng(1)
    looks = 4
    speckle = rng.gamma(looks, 1 / looks, (200, 200))          # gamma speckle: ENL = looks
    homog = np.ones_like(speckle, bool)
    e = M.enl(speckle, homog, window=15)
    assert e == pytest.approx(looks, rel=0.25)
    assert M.enl(M.box3(speckle), homog, window=15) > 2 * e      # averaging raises the ENL
    assert np.isnan(M.enl(speckle, np.zeros_like(homog)))


def test_agreement_stats_known_answer():
    x = np.linspace(0, 1, 50)
    s = M.agreement_stats(x, 2 * x + 0.1)
    assert s["pearson_r"] == pytest.approx(1) and s["slope"] == pytest.approx(2) and s["intercept"] == pytest.approx(0.1)
    assert s["bias"] == pytest.approx(np.mean(x + 0.1)) and s["n"] == 50
    assert np.isnan(M.agreement_stats(np.array([1.0, np.nan]), np.array([1.0, 2.0]))["pearson_r"])


def test_gaps_and_coverage_shares():
    have = pd.to_datetime(["2023-01-01", "2023-02-01", "2023-06-01"])
    assert M.longest_gap_days(have, "2023-01-01", "2023-12-01") == pytest.approx(6 * 30.44, abs=0.1)
    c = M.coverage_shares(have, "2023-01-01", "2023-12-01")
    assert c["months_with_obs_dry"] == 0.5 and c["months_with_obs_monsoon"] == 0.25


def test_priority_change_and_separability():
    rng = np.random.default_rng(2)
    p = rng.random(1000)
    same = M.priority_change(p, p)
    assert same["top10_jaccard"] == 1.0 and same["pixels_changing_band"] == 0
    other = M.priority_change(p, rng.random(1000))
    assert other["top10_jaccard"] < 0.3 and other["pixels_changing_band"] > 0
    X = pd.DataFrame({"good": np.r_[rng.normal(0, 1, 100), rng.normal(3, 1, 100)], "bad": rng.normal(0, 1, 200)})
    y = pd.Series(["A"] * 100 + ["B"] * 100)
    f, s = M.separability(X, y, {"S2": ["good"], "S1": ["bad"]})
    g = f.set_index("feature")
    assert g.loc["good", "jm"] > g.loc["bad", "jm"] and g.loc["good", "mutual_info"] > g.loc["bad", "mutual_info"]
    assert abs(g.loc["good", "cohens_d"]) > 2 and set(s.sensor) == {"S2", "S1"}
