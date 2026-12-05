"""Full time-series features from the monthly Sentinel-2 composites (Improvements, Phase E).

The seasonal medians used so far keep two numbers per year. Here every clear month up to the predictor cutoff
(``CUTOFF``, the end of the 2024 dry season, so nothing from the label period 2025 is used) contributes:

- harmonic regression y(t) = m + b t + sum_k [a_k cos(2 pi k t) + c_k sin(2 pi k t)], t in years, k = 1, 2:
  mean (m + b t at the window centre), trend b (per year), amplitude and peak month of each harmonic, residual SD;
  at least ``MIN_OBS`` valid months, otherwise missing;
- Theil-Sen slope (median of pairwise slopes, per year);
- the largest negative break in NDRE: the split (both sides >= ``MIN_SEG`` months) with the most negative
  difference of means, its size and the month it starts;
- the number of valid months.

All functions take a (time x columns) array with NaN for missing months, so points (columns = points) and pixels
(columns = pixels) share one code path. Pixels: the features are computed once on the 40 m monthly grid and
written to ``ts_features.tif``; points sample that raster, so a point and its pixel get the same values.
"""
from __future__ import annotations

import warnings
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

CUTOFF = pd.Timestamp(f"{C.MID_YEAR}-04-01")   # last month used: April of the second predictor year (2024)
START = pd.Timestamp(f"{C.BASELINE_YEAR}-01-01")
MIN_OBS = 8
MIN_SEG = 3
HARMONICS = 2
INDICES = ("NDRE", "NDVI")


def months() -> pd.DatetimeIndex:
    return pd.date_range(START, CUTOFF, freq="MS")


def decimal_years(dates) -> np.ndarray:
    d = pd.DatetimeIndex(dates)
    return (d.year + (d.month - 0.5) / 12).to_numpy(float)


def design(t: np.ndarray, k: int = HARMONICS) -> np.ndarray:
    tc = t - t.mean()
    cols = [np.ones_like(t), tc]
    for h in range(1, k + 1):
        cols += [np.cos(2 * np.pi * h * t), np.sin(2 * np.pi * h * t)]
    return np.column_stack(cols)


def harmonic_fit(t: np.ndarray, Y: np.ndarray, k: int = HARMONICS, min_obs: int = MIN_OBS) -> dict[str, np.ndarray]:
    """Per-column weighted least squares (weights = valid mask). Returns arrays of length n_columns."""
    X = design(t, k)
    M = np.isfinite(Y).astype(float)                     # T x P
    Yz = np.where(M > 0, Y, 0.0)
    XtX = np.einsum("ti,tj,tp->pij", X, X, M)            # P x q x q
    Xty = np.einsum("ti,tp->pi", X, Yz)
    n = M.sum(0)
    ok = n >= min_obs
    q = X.shape[1]
    beta = np.full((Y.shape[1], q), np.nan)
    if ok.any():
        A, b = XtX[ok], Xty[ok]
        cond = np.linalg.cond(A)
        good = np.isfinite(cond) & (cond < 1e10)
        idx = np.flatnonzero(ok)[good]
        beta[idx] = np.linalg.solve(A[good], b[good][..., None])[..., 0]
    fitted = X @ np.nan_to_num(beta).T                   # T x P
    resid = np.where(M > 0, Y - fitted, np.nan)
    with np.errstate(all="ignore"):
        dof = n - q
        rsd = np.sqrt(np.nansum(resid ** 2, 0) / np.where(dof > 0, dof, np.nan))
    out = {"mean": beta[:, 0], "trend": beta[:, 1], "resid_sd": np.where(np.isfinite(beta[:, 0]), rsd, np.nan),
           "n_obs": n}
    for h in range(1, k + 1):
        a, c = beta[:, 2 * h], beta[:, 2 * h + 1]
        out[f"amp{h}"] = np.hypot(a, c)
        # peak of a cos(2 pi h t) + c sin(2 pi h t): 2 pi h t = atan2(c, a); expressed as month of year (0-12)
        out[f"peak{h}"] = (np.mod(np.arctan2(c, a) / (2 * np.pi * h), 1.0 / h) * 12)
    return out


def theil_sen(t: np.ndarray, Y: np.ndarray, min_obs: int = 3) -> np.ndarray:
    """Median of pairwise slopes per column (NaN pairs ignored)."""
    i, j = np.triu_indices(len(t), 1)
    dt = (t[j] - t[i])[:, None]
    s = (Y[j] - Y[i]) / dt
    with np.errstate(all="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)       # all-NaN columns
        med = np.nanmedian(s, axis=0)
    return np.where(np.isfinite(Y).sum(0) >= min_obs, med, np.nan)


def largest_negative_break(t: np.ndarray, Y: np.ndarray, min_seg: int = MIN_SEG) -> tuple[np.ndarray, np.ndarray]:
    """Most negative (mean after - mean before) over splits with >= min_seg valid months on each side;
    returns (magnitude, decimal year at which the later segment starts)."""
    M = np.isfinite(Y)
    Yz = np.where(M, Y, 0.0)
    cs, cn = np.cumsum(Yz, 0), np.cumsum(M, 0)
    tot_s, tot_n = cs[-1], cn[-1]
    best = np.full(Y.shape[1], np.nan)
    when = np.full(Y.shape[1], np.nan)
    for s in range(1, len(t)):
        nb, sb = cn[s - 1], cs[s - 1]
        na, sa = tot_n - nb, tot_s - sb
        ok = (nb >= min_seg) & (na >= min_seg)
        with np.errstate(all="ignore"):
            d = np.where(ok, sa / na - sb / nb, np.nan)
        better = np.isfinite(d) & (~np.isfinite(best) | (d < best))
        best[better], when[better] = d[better], t[s]
    return best, when


def features(t: np.ndarray, stacks: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """Named feature arrays from {index: T x P array}."""
    out = {}
    for ix, Y in stacks.items():
        p = ix.lower()
        h = harmonic_fit(t, Y)
        for k in ("mean", "trend", "amp1", "peak1", "amp2", "peak2", "resid_sd"):
            out[f"ts_{p}_{k}"] = h[k]
        out[f"ts_{p}_theilsen"] = theil_sen(t, Y)
        if ix == "NDRE":
            out["ts_n_obs"] = h["n_obs"]
            mag, when = largest_negative_break(t, Y)
            out["ts_ndre_break_mag"], out["ts_ndre_break_time"] = mag, when
    return out


FEATURE_ORDER = ([f"ts_ndre_{k}" for k in ("mean", "trend", "amp1", "peak1", "amp2", "peak2", "resid_sd", "theilsen")]
                 + ["ts_n_obs", "ts_ndre_break_mag", "ts_ndre_break_time"]
                 + [f"ts_ndvi_{k}" for k in ("mean", "trend", "amp1", "peak1", "amp2", "peak2", "resid_sd", "theilsen")])


# ----------------------------------------------------------------------------- rasters, points, pixels
def raster_path() -> Path:
    return C.IMAGERY / "ts_features.tif"


def build_raster(out: Path | None = None, chunk: int = 50_000, log=print) -> Path:
    """Features for every 40 m monthly-grid cell from the cached monthly composites (no network)."""
    import rasterio

    from .ancillary import write_layers
    from .imagery import monthly_paths
    out = out or raster_path()
    if out.exists():
        return out
    dates = months()
    ref = None
    stacks = {}
    for ix in INDICES:
        layers = []
        for d in dates:
            p = monthly_paths(d.year, d.month)[ix]
            if p.exists():
                with rasterio.open(p) as src:
                    a = src.read(1).astype("float32")
                    if ref is None:
                        ref = {"crs": src.crs, "transform": src.transform, "shape": (src.height, src.width)}
                    if src.nodata is not None and np.isfinite(src.nodata):
                        a[a == src.nodata] = np.nan
            else:
                a = None
            layers.append(a)
        if ref is None:
            raise FileNotFoundError("no monthly composites (run the animate step)")
        stacks[ix] = np.stack([np.full(ref["shape"], np.nan, "float32") if a is None else a for a in layers])
    T = len(dates)
    t = decimal_years(dates)
    P = ref["shape"][0] * ref["shape"][1]
    res = {n: np.full(P, np.nan, "float32") for n in FEATURE_ORDER}
    flat = {ix: s.reshape(T, P) for ix, s in stacks.items()}
    for a in range(0, P, chunk):
        sl = slice(a, min(a + chunk, P))
        f = features(t, {ix: flat[ix][:, sl].astype("float64") for ix in INDICES})
        for n in FEATURE_ORDER:
            res[n][sl] = f[n]
    n_months = sum(any(monthly_paths(d.year, d.month)[ix].exists() for ix in INDICES) for d in dates)
    write_layers({n: v.reshape(ref["shape"]) for n, v in res.items()}, ref, out,
                 {"source": "monthly Sentinel-2 composites (40 m, SCL-masked medians)",
                  "window": f"{dates[0]:%Y-%m}..{dates[-1]:%Y-%m}", "months_with_data": n_months,
                  "harmonics": HARMONICS, "min_obs": MIN_OBS, "min_segment": MIN_SEG})
    log(f"  time series: {len(FEATURE_ORDER)} features from {n_months}/{T} months -> {out.name}")
    return out


def point_features(points: pd.DataFrame, canopy_ids=None) -> pd.DataFrame:
    from .sensor_features import _point_xy, _read, sample_points
    path = raster_path()
    if not path.exists():
        raise FileNotFoundError(f"{path.name} is missing (build it with timeseries.build_raster)")
    ids, x, y = _point_xy(points)
    cols = {}
    for n in FEATURE_ORDER:
        arr, meta = _read(path, n)
        cols[n] = sample_points(arr, meta, x, y)
    return pd.DataFrame(cols, index=pd.Index(ids, name="point_id"))


def pixel_features(grid: dict, canopy_flat=None) -> dict[str, np.ndarray]:
    from .sensor_features import _read, to_grid
    path = raster_path()
    if not path.exists():
        raise FileNotFoundError(f"{path.name} is missing (build it with timeseries.build_raster)")
    cols = {}
    for n in FEATURE_ORDER:
        arr, meta = _read(path, n)
        cols[n] = to_grid(arr, meta, grid).ravel()
    return cols
