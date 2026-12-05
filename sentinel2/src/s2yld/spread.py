"""Spatial spread of YLD-like decline: hotspots and leakage-safe neighbourhood features (Improvements, Phase D).

Hotspots (descriptive):
- Getis-Ord Gi* with binary distance-band weights (self included), analytic z-scores (Getis & Ord 1995);
- local Moran's I with row-standardised distance-band weights and conditional-permutation pseudo p-values
  (Anselin 1995);
- Benjamini-Hochberg false-discovery-rate control across all locations.

Neighbourhood features (for the classifier): computed from TRAINING labels only. For a query point the features
describe the at-risk share of training points around it; a training point never counts itself. ``fold_features``
builds them per CV fold, so a test point never sees its own label or any other test label.

Plain numpy/scipy with sparse KD-tree weights (points and a 100 m grid): esda/libpysal are not needed.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

RADII_KM = (1, 2, 5)
NEIGHBOUR_FEATURES = [f"nb_atrisk_share_{r}km" for r in RADII_KM] + ["nb_atrisk_idw", "nb_dist_atrisk_m"]


# ----------------------------------------------------------------------------- weights and statistics
def distances(xy: np.ndarray, xy2: np.ndarray | None = None) -> np.ndarray:
    from scipy.spatial.distance import cdist
    return cdist(xy, xy if xy2 is None else xy2)


def band_weights(xy: np.ndarray, band_m: float, self_weight: bool):
    """Binary distance-band weights as a sparse CSR matrix (KD-tree pairs: fine for tens of thousands of cells)."""
    from scipy import sparse
    from scipy.spatial import cKDTree
    n = len(xy)
    pairs = cKDTree(xy).query_pairs(band_m, output_type="ndarray")
    i = np.concatenate([pairs[:, 0], pairs[:, 1]])
    j = np.concatenate([pairs[:, 1], pairs[:, 0]])
    w = sparse.csr_matrix((np.ones(len(i)), (i, j)), shape=(n, n))
    return w + sparse.identity(n, format="csr") if self_weight else w


def getis_ord_gi_star(values: np.ndarray, xy: np.ndarray, band_m: float) -> pd.DataFrame:
    """Gi* z-score and two-sided normal p-value per location (binary weights within ``band_m``, self included)."""
    x = np.asarray(values, float)
    n = len(x)
    w = band_weights(xy, band_m, self_weight=True)
    xbar, s = x.mean(), np.sqrt((x ** 2).mean() - x.mean() ** 2)
    wsum = np.asarray(w.sum(1)).ravel()          # binary weights: sum of w^2 = sum of w
    num = w @ x - xbar * wsum
    den = s * np.sqrt((n * wsum - wsum ** 2) / (n - 1))
    with np.errstate(all="ignore"):
        z = np.where(den > 0, num / den, 0.0)
    from scipy.stats import norm
    return pd.DataFrame({"gi_z": z, "gi_p": 2 * norm.sf(np.abs(z)), "n_neighbours": wsum - 1})


def local_moran(values: np.ndarray, xy: np.ndarray, band_m: float, permutations: int = 999,
                seed: int = 42) -> pd.DataFrame:
    """Local Moran's I (row-standardised band weights) with conditional-permutation pseudo p-values."""
    x = np.asarray(values, float)
    n = len(x)
    z = (x - x.mean()) / x.std()
    w = band_weights(xy, band_m, self_weight=False)
    k = np.asarray(w.sum(1)).ravel()
    with np.errstate(all="ignore"):
        lag = np.where(k > 0, (w @ z) / k, 0.0)
    I = z * lag
    rng = np.random.default_rng(seed)
    exceed = np.zeros(n)
    for i in range(n):
        ki = int(k[i])
        if ki == 0:
            exceed[i] = permutations
            continue
        others = np.delete(z, i)
        sims = np.array([others[rng.choice(n - 1, ki, replace=False)].mean() for _ in range(permutations)]) * z[i]
        exceed[i] = np.sum(sims >= I[i]) if I[i] >= 0 else np.sum(sims <= I[i])
    p = (exceed + 1) / (permutations + 1)
    quad = np.select([(z > 0) & (lag > 0), (z < 0) & (lag < 0), (z > 0) & (lag < 0), (z < 0) & (lag > 0)],
                     ["HH", "LL", "HL", "LH"], "none")
    return pd.DataFrame({"moran_I": I, "moran_p": p, "quadrant": quad, "n_neighbours": k})


def fdr_bh(p: np.ndarray) -> np.ndarray:
    """Benjamini-Hochberg adjusted q-values."""
    p = np.asarray(p, float)
    n = len(p)
    order = np.argsort(p)
    q = p[order] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(n)
    out[order] = np.minimum(q, 1.0)
    return out


def hotspot_class(z: np.ndarray, q: np.ndarray, alpha: float = 0.05) -> np.ndarray:
    return np.where(q <= alpha, np.where(z > 0, "hot", "cold"), "not significant")


# ----------------------------------------------------------------------------- neighbourhood features
def neighbour_features(train_xy: np.ndarray, train_y: np.ndarray, query_xy: np.ndarray,
                       query_is_train: bool = False, radii_km=RADII_KM, exclude: np.ndarray | None = None
                       ) -> pd.DataFrame:
    """At-risk context of each query point from labelled training points (metres; y = 1 at risk).

    With ``query_is_train`` the query rows are the training rows themselves and each excludes its own label;
    ``exclude`` (query x train booleans) drops any other pairs, e.g. the same point in another outcome year.
    Shares are NaN when no training point lies within the radius (missing stays missing)."""
    d = distances(query_xy, train_xy)
    y = np.asarray(train_y, float)
    if query_is_train:
        np.fill_diagonal(d, np.inf)
    if exclude is not None:
        d[exclude] = np.inf
    cols = {}
    for r in radii_km:
        m = d <= r * 1000
        cnt = m.sum(1)
        with np.errstate(all="ignore"):
            cols[f"nb_atrisk_share_{r}km"] = np.where(cnt > 0, (m * y).sum(1) / cnt, np.nan)
    with np.errstate(all="ignore"):
        wgt = np.where(np.isfinite(d), 1.0 / np.maximum(d, 50.0) ** 2, 0.0)   # 50 m floor: no infinite weights
        cols["nb_atrisk_idw"] = (wgt * y).sum(1) / wgt.sum(1)
    at = d[:, y == 1]
    cols["nb_dist_atrisk_m"] = at.min(1) if at.shape[1] else np.full(len(query_xy), np.nan)
    return pd.DataFrame(cols)[NEIGHBOUR_FEATURES]


def fold_features(xy: np.ndarray, y: np.ndarray, train_idx: np.ndarray, test_idx: np.ndarray
                  ) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Neighbourhood features for one CV fold from the fold's training labels only."""
    tr = neighbour_features(xy[train_idx], y[train_idx], xy[train_idx], query_is_train=True)
    te = neighbour_features(xy[train_idx], y[train_idx], xy[test_idx])
    return tr, te
