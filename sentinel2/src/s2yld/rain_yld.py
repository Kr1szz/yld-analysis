"""Rainfall-YLD association stage (Spec 2): how rainfall relates to YLD risk, with designs that can detect it.

Rules kept throughout (see the stage report): rainfall always comes BEFORE the vegetation outcome (previous
monsoon -> following dry season); no same-month joins except where a known artefact is reproduced and labelled;
the seasonal cycle is removed before any monthly correlation; yearly series use first differences as the primary
statistic; every effect has a bootstrap 95 % CI (cluster bootstrap over CHIRPS cells for points, moving-block for
time series), Pearson and Spearman, n and a Benjamini-Hochberg q-value across all tests of the stage. Results are
associations, never causal.

Designs here: (1) rainfall source agreement; (2) long yearly YLD index vs previous monsoon (both taluks, when the
2018-2026 dry-season composites exist); (3) rainfall x drainage at the Sringeri points; (4) lagged monthly
deseasonalised cross-correlation (Sringeri points); (5) taluk incidence template (values left for the user);
(6) field-label hook (skipped without field severity labels). Plus the regression checks from the earlier analysis.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

SEED = C.SEED
N_BOOT = 2000
MAX_LAG = 18
GAUGE_GRID_FLAG = 0.5          # gauge differs from the gridded mean by more than 50 %
YEARLY_YEARS = range(2018, 2027)   # first usable Sentinel-2 L2A dry season on Planetary Computer: 2018
BASELINE_YEARS = (2018, 2019)       # per-pixel NDRE baseline for the "fell > 1 SD" share (2017 is too sparse)
INCIDENCE_COLUMNS = ["taluk", "district", "state", "incidence_pct", "intensity_index", "survey_year",
                     "citation", "doi_or_url", "notes"]


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "rain_yld" / C.AOI
    return base / kind if kind else base


# ============================================================================= statistics
def deseasonalise(df: pd.DataFrame, value: str, unit: str) -> pd.Series:
    """value minus the unit's own calendar-month mean (the seasonal cycle of that unit)."""
    month = df["date"].dt.month
    clim = df.groupby([df[unit], month])[value].transform("mean")
    return df[value] - clim


def first_difference(s: pd.Series) -> pd.Series:
    """Year-to-year change of a yearly series indexed by consecutive years (gaps stay NaN)."""
    s = s.sort_index()
    full = s.reindex(range(int(s.index.min()), int(s.index.max()) + 1))
    return full.diff().dropna()


def _rank(a):
    return pd.Series(a).rank().to_numpy()


def _r(x, y, method):
    if method == "spearman":
        x, y = _rank(x), _rank(y)
    if np.std(x) == 0 or np.std(y) == 0:
        return np.nan
    return float(np.corrcoef(x, y)[0, 1])


def _p_from_r(r, n):
    from scipy import stats
    if not np.isfinite(r) or n < 4:
        return np.nan
    t = r * np.sqrt((n - 2) / max(1e-12, 1 - r ** 2))
    return float(2 * stats.t.sf(abs(t), n - 2))


def boot_indices(n: int, rng, groups=None, block: int | None = None) -> np.ndarray:
    """One bootstrap resample: iid, cluster (whole groups) or moving-block (contiguous blocks of a series)."""
    if groups is not None:
        g = np.asarray(groups)
        ids = np.unique(g)
        if not len(ids):
            return np.array([], dtype=int)
        pick = rng.choice(ids, size=len(ids), replace=True)
        return np.concatenate([np.flatnonzero(g == k) for k in pick])
    if block:
        starts = rng.integers(0, max(1, n - block + 1), size=int(np.ceil(n / block)))
        return np.concatenate([np.arange(s, min(n, s + block)) for s in starts])[:n]
    return rng.integers(0, n, size=n)


def corr_ci(x, y, groups=None, block=None, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Pearson and Spearman with bootstrap 95 % CIs (cluster/block aware), n and a t-test p-value."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    ok = np.isfinite(x) & np.isfinite(y)
    g = None if groups is None else np.asarray(groups)[ok]
    x, y = x[ok], y[ok]
    n = len(x)
    out = {"n": n, "n_clusters": int(len(np.unique(g))) if g is not None else n}
    rng = np.random.default_rng(seed)
    for m in ("pearson", "spearman"):
        r = _r(x, y, m) if n >= 4 else np.nan
        bs = []
        if np.isfinite(r):
            for _ in range(n_boot):
                i = boot_indices(n, rng, g, block)
                bs.append(_r(x[i], y[i], m))
        bs = np.array([b for b in bs if np.isfinite(b)])
        out[f"{m}_r"] = r
        out[f"{m}_lo"], out[f"{m}_hi"] = (np.percentile(bs, [2.5, 97.5]) if len(bs) > 50 else (np.nan, np.nan))
        out[f"{m}_p"] = _p_from_r(r, out["n_clusters"] if g is not None else n)
    return out


def residualise(v, z) -> np.ndarray:
    """v minus its least-squares fit on z (plus intercept)."""
    v, Z = np.asarray(v, float), np.column_stack([np.ones(len(v)), np.asarray(z, float)])
    beta, *_ = np.linalg.lstsq(Z, v, rcond=None)
    return v - Z @ beta


def partial_corr_ci(x, y, z, groups=None, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Correlation of x and y after removing a linear effect of z from both (refitted in each resample)."""
    x, y, z = (np.asarray(a, float) for a in (x, y, z))
    ok = np.isfinite(x) & np.isfinite(y) & np.isfinite(z)
    g = None if groups is None else np.asarray(groups)[ok]
    x, y, z = x[ok], y[ok], z[ok]
    r = _r(residualise(x, z), residualise(y, z), "pearson")
    rng = np.random.default_rng(seed)
    bs = []
    for _ in range(n_boot):
        i = boot_indices(len(x), rng, g)
        bs.append(_r(residualise(x[i], z[i]), residualise(y[i], z[i]), "pearson"))
    bs = np.array([b for b in bs if np.isfinite(b)])
    lo, hi = np.percentile(bs, [2.5, 97.5]) if len(bs) > 50 else (np.nan, np.nan)
    nc = len(np.unique(g)) if g is not None else len(x)
    return {"n": len(x), "n_clusters": nc, "partial_r": r, "partial_lo": lo, "partial_hi": hi,
            "partial_p": _p_from_r(r, nc - 1)}


def bh_fdr(p) -> np.ndarray:
    """Benjamini-Hochberg q-values (NaN p-values stay NaN)."""
    p = np.asarray(p, float)
    q = np.full_like(p, np.nan)
    ok = np.isfinite(p)
    if not ok.any():
        return q
    pv = p[ok]
    order = np.argsort(pv)
    ranked = pv[order] * len(pv) / np.arange(1, len(pv) + 1)
    qq = np.minimum.accumulate(ranked[::-1])[::-1]
    out = np.empty_like(pv)
    out[order] = np.minimum(qq, 1.0)
    q[ok] = out
    return q


def ols_cluster(y, X: pd.DataFrame, groups) -> pd.DataFrame:
    """OLS with an intercept and cluster-robust (CR1) standard errors."""
    from scipy import stats
    y = np.asarray(y, float)
    Xm = np.column_stack([np.ones(len(y)), X.to_numpy(float)])
    names = ["intercept", *X.columns]
    ok = np.isfinite(y) & np.isfinite(Xm).all(axis=1)
    y, Xm, g = y[ok], Xm[ok], np.asarray(groups)[ok]
    n, k = Xm.shape
    XtX_inv = np.linalg.pinv(Xm.T @ Xm)
    beta = XtX_inv @ Xm.T @ y
    e = y - Xm @ beta
    meat = np.zeros((k, k))
    ids = np.unique(g)
    for c in ids:
        s = Xm[g == c].T @ e[g == c]
        meat += np.outer(s, s)
    G = len(ids)
    adj = G / max(1, G - 1) * (n - 1) / max(1, n - k)
    V = adj * XtX_inv @ meat @ XtX_inv
    se = np.sqrt(np.clip(np.diag(V), 0, None))
    t = beta / np.where(se > 0, se, np.nan)
    p = 2 * stats.t.sf(np.abs(t), max(1, G - 1))
    return pd.DataFrame({"term": names, "coef": beta, "se_cluster": se, "t": t, "p": p, "n": n, "n_clusters": G})


# ============================================================================= data
def _taluk_cells(cells: pd.DataFrame, taluk_wgs84) -> pd.Series:
    """True for CHIRPS cells whose centre lies inside the taluk."""
    import geopandas as gpd
    pts = gpd.GeoSeries(gpd.points_from_xy(cells.lon, cells.lat), crs=C.WGS84)
    return pd.Series(pts.within(taluk_wgs84.union_all()).to_numpy(), index=cells.index)


def chirps_taluk_monthly(monthly: pd.DataFrame, taluk_wgs84) -> pd.Series:
    cells = monthly[["lon", "lat"]].drop_duplicates().reset_index(drop=True)
    inside = cells[_taluk_cells(cells, taluk_wgs84)]
    m = monthly.merge(inside, on=["lon", "lat"])
    return m.groupby("date").mm.mean().rename("chirps_mm")


def era5_taluk_monthly(point_weighted: bool = False) -> pd.Series | None:
    """Monthly ERA5 precipitation: mean of the grid cells, or (point_weighted) the mean over the points, which
    weights each 0.25 deg cell by how many points fall in it (the convention of the quoted 2,644 mm)."""
    p = C.RAW / f"era5_monthly_{C.AOI}.csv"
    if not p.exists():
        return None
    e = pd.read_csv(p, parse_dates=["date"])
    if point_weighted and "point_id" in e:
        return e.groupby("date").era5_precip_mm.mean().rename("era5_mm")
    cells = e.groupby(["date", "era5_lat", "era5_lon"]).era5_precip_mm.mean()
    return cells.groupby("date").mean().rename("era5_mm")


# ============================================================================= 1. source agreement
def source_agreement(taluk_wgs84, monthly: pd.DataFrame) -> dict:
    from .weather import load_gauge
    g = load_gauge(C.TALUK_NAME)
    parts = [chirps_taluk_monthly(monthly, taluk_wgs84)]
    e = era5_taluk_monthly()
    if e is not None:
        parts.append(e)
    if g is not None:
        parts.append(g)
    t = pd.concat(parts, axis=1).sort_index()
    t.index.name = "date"
    grids = t[[c for c in ("chirps_mm", "era5_mm") if c in t]].mean(axis=1, skipna=True)
    if "gauge_mm" in t:
        rel = (t["gauge_mm"] - grids) / grids.where(grids > 0)
        t["gauge_minus_grid_pct"] = 100 * rel
        t["gauge_disagrees_gt_50pct"] = rel.abs() > GAUGE_GRID_FLAG
    t = t.reset_index()
    t["year"], t["month"] = t.date.dt.year, t.date.dt.month
    mons = t[t.month.isin(C.MONSOON_MONTHS)]
    srcs = [c for c in ("gauge_mm", "chirps_mm", "era5_mm") if c in t]
    seas = mons.groupby("year")[srcs].sum(min_count=4).reset_index()
    t.to_csv(out_dir("tables") / "rain_source_agreement.csv", index=False)
    seas.to_csv(out_dir("tables") / "rain_source_monsoon_totals.csv", index=False)
    return {"monthly": t, "monsoon": seas}


def source_figure(sa: dict) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    S.apply()
    t, seas = sa["monthly"], sa["monsoon"]
    cols = {"gauge_mm": ("WRD-SMS gauge", "#52514e"), "chirps_mm": ("CHIRPS v3 (5 km)", "#2a78d6"),
            "era5_mm": ("ERA5 (25 km)", "#eb6834")}
    fig, axes = plt.subplots(2, 1, figsize=(11, 6.6), gridspec_kw={"height_ratios": [1.4, 1]})
    ax = axes[0]
    tt = t[t.date >= "2017-01-01"]
    for c, (lab, col) in cols.items():
        if c in tt:
            ax.plot(tt.date, tt[c], color=col, lw=1.4, label=lab)
    if "gauge_disagrees_gt_50pct" in tt:
        f = tt[tt.gauge_disagrees_gt_50pct.fillna(False) & tt.month.isin(C.MONSOON_MONTHS)]
        ax.scatter(f.date, f.gauge_mm, s=28, facecolor="none", edgecolor="#d03b3b", lw=1.2, zorder=5,
                   label="monsoon month: gauge > 50 % off the grids")
    ax.set_ylabel("monthly rainfall (mm)")
    ax.legend(frameon=False, fontsize=8.5, ncol=2, loc="upper left")
    ax.set_title(f"Rainfall sources, {C.TALUK_NAME}", loc="left", fontsize=12, weight="bold")
    ax = axes[1]
    srcs = [c for c in cols if c in seas]
    w = 0.8 / len(srcs)
    for i, c in enumerate(srcs):
        ax.bar(seas.year + (i - (len(srcs) - 1) / 2) * w, seas[c], w * 0.95, color=cols[c][1], label=cols[c][0])
    ax.set_ylabel("June-September\ntotal (mm)")
    ax.set_xticks(seas.year)
    S.note(fig, "CHIRPS: mean of the 5 km cells whose centres fall inside the taluk. ERA5: mean of the 0.25 deg cells "
                "that contain the sample points (2023-2025 only).\nGauge: WRD-SMS taluk record (2021 onward; gaps "
                "where the record is missing).")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return _save(fig, "rain_source_comparison")


def _save(fig, name: str) -> Path:
    import matplotlib.pyplot as plt
    p = out_dir("figures") / f"{name}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=300)
    plt.close(fig)
    return p


# ============================================================================= 3. rainfall x drainage at points
POINT_RAIN = {
    "monsoon_2023_mm": "Jun-Sep 2023 total", "monsoon_2024_mm": "Jun-Sep 2024 total",
    "monsoon_2023_anom_pct": "Jun-Sep 2023 vs 1991-2017 mean (%)", "monsoon_2024_anom_pct": "Jun-Sep 2024 vs 1991-2017 mean (%)",
    "heavy_days_2023": "days >= 50 mm, Jun-Sep 2023", "heavy_days_2024": "days >= 50 mm, Jun-Sep 2024",
    "wet_spell_2023": "longest wet spell, 2023", "wet_spell_2024": "longest wet spell, 2024",
    "annual_2023_mm": "2023 annual total", "monsoon_clim_mm": "1991-2017 mean monsoon total",
}


def point_rain(points: pd.DataFrame, monthly: pd.DataFrame, daily: pd.DataFrame | None) -> pd.DataFrame:
    """CHIRPS rainfall of the cell containing each point (monsoons 2023 and 2024 precede the 2025 outcome)."""
    from .chirps import monsoon_daily_stats, nearest_cell
    cells = monthly[["lon", "lat"]].drop_duplicates().reset_index(drop=True)
    pts = points.drop_duplicates("point_id").set_index("point_id")
    idx = nearest_cell(cells, pts.lon, pts.lat)
    pc = cells.iloc[idx].reset_index(drop=True)
    pc.index = pts.index
    m = monthly.assign(year=monthly.date.dt.year, month=monthly.date.dt.month)
    mon = m[m.month.isin(C.MONSOON_MONTHS)].groupby(["lon", "lat", "year"]).mm.sum(min_count=4).unstack("year")
    ann = m.groupby(["lon", "lat", "year"]).mm.sum(min_count=12).unstack("year")
    from .chirps import normal_years
    clim = mon[normal_years(mon.columns)].mean(axis=1)
    key = pd.MultiIndex.from_frame(pc[["lon", "lat"]])
    out = pd.DataFrame(index=pts.index)
    out["chirps_cell"] = [f"{a:.3f},{b:.3f}" for a, b in zip(pc.lon, pc.lat)]
    for y in (2023, 2024):
        out[f"monsoon_{y}_mm"] = mon.get(y).reindex(key).to_numpy() if y in mon else np.nan
        out[f"monsoon_{y}_anom_pct"] = 100 * (out[f"monsoon_{y}_mm"] - clim.reindex(key).to_numpy()) / \
            clim.reindex(key).to_numpy()
    out["annual_2023_mm"] = ann.get(2023).reindex(key).to_numpy() if 2023 in ann else np.nan
    out["monsoon_clim_mm"] = clim.reindex(key).to_numpy()
    if daily is not None and len(daily):
        st = monsoon_daily_stats(daily)
        st = st[st.n_days >= 100].set_index(["lon", "lat", "year"])      # complete June-September only
        for y in (2023, 2024):
            k = pd.MultiIndex.from_arrays([pc.lon, pc.lat, np.full(len(pc), y)])
            out[f"heavy_days_{y}"] = st["heavy_days"].reindex(k).to_numpy()
            out[f"wet_spell_{y}"] = st["wet_spell_max"].reindex(k).to_numpy()
    return out


def point_associations(pr: pd.DataFrame, labels: pd.DataFrame, twi: pd.Series | None) -> dict:
    """Every rain variable vs dNDRE_adj and vs at-risk, raw and partial on 2023 NDRE; TWI terciles; interaction."""
    lab = labels[labels["class"] != "Non-canopy"].set_index("point_id")
    d = pr.join(lab[["dNDRE_adj", "NDRE_2023", "class"]], how="inner")
    d["at_risk"] = d["class"].isin(["Stressed", "Suspected YLD"]).astype(float)
    if twi is not None:
        d = d.join(twi.rename("twi"))
    rows = []
    for v in [c for c in POINT_RAIN if c in d and d[c].notna().sum() >= 10]:   # skip seasons not fetched yet
        for outcome in ("dNDRE_adj", "at_risk"):
            r = corr_ci(d[v], d[outcome], groups=d.chirps_cell)
            pr_ = partial_corr_ci(d[v], d[outcome], d["NDRE_2023"], groups=d.chirps_cell)
            rows.append({"design": "B points", "predictor": v, "predictor_label": POINT_RAIN[v], "outcome": outcome,
                         **r, **pr_})
    tab = pd.DataFrame(rows)
    ter_rows, coef = [], None
    if "twi" in d and d.twi.notna().sum() > 20:
        d["twi_tercile"] = pd.qcut(d.twi, 3, labels=["low TWI (dry)", "mid TWI", "high TWI (wet)"])
        for v in ("monsoon_2024_anom_pct", "monsoon_2023_anom_pct"):
            if v not in d:
                continue
            for t, g in d.groupby("twi_tercile", observed=True):
                ter_rows.append({"predictor": v, "tercile": str(t), **corr_ci(g[v], g.dNDRE_adj, groups=g.chirps_cell)})
        z = lambda s: (s - s.mean()) / s.std()          # noqa: E731
        X = pd.DataFrame({"rain_anom_2024_z": z(d.monsoon_2024_anom_pct), "twi_z": z(d.twi),
                          "NDRE_2023_z": z(d.NDRE_2023)})
        X["rain_x_twi"] = X.rain_anom_2024_z * X.twi_z
        coef = ols_cluster(d.dNDRE_adj, X, d.chirps_cell)
    return {"table": tab, "terciles": pd.DataFrame(ter_rows), "interaction": coef, "data": d}


def interaction_figure(pa: dict) -> Path | None:
    import matplotlib.pyplot as plt

    from . import style as S
    d = pa["data"]
    if "twi_tercile" not in d:
        return None
    S.apply()
    cols = {"low TWI (dry)": "#b5302f", "mid TWI": "#898781", "high TWI (wet)": "#1c5cab"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, v in zip(axes, ("monsoon_2023_anom_pct", "monsoon_2024_anom_pct")):
        for t, g in d.groupby("twi_tercile", observed=True):
            ok = g[[v, "dNDRE_adj"]].dropna()
            ax.scatter(ok[v], ok.dNDRE_adj, s=18, color=cols[str(t)], alpha=0.75, label=str(t), lw=0)
            if len(ok) > 4 and ok[v].std() > 0:
                b = np.polyfit(ok[v], ok.dNDRE_adj, 1)
                xs = np.linspace(ok[v].min(), ok[v].max(), 20)
                ax.plot(xs, np.polyval(b, xs), color=cols[str(t)], lw=1.6)
        ax.axhline(0, color="#c3c2b7", lw=0.8)
        ax.set_xlabel(f"{POINT_RAIN[v]}")
        ax.set_title(v.split("_")[1] + " monsoon", loc="left", fontsize=10.5)
    axes[0].set_ylabel("dNDRE_adj (2023 -> 2025 dry season)")
    axes[0].legend(frameon=False, fontsize=8.5)
    fig.suptitle(f"Rainfall anomaly x wetness (TWI) at the sample points, {C.TALUK_NAME}", x=0.01, ha="left",
                 fontsize=12, weight="bold")
    S.note(fig, "Each dot is a canopy point; colour = TWI tercile. Rainfall is the CHIRPS 5 km cell containing "
                "the point, so neighbouring points share a value. Associations, not causes.")
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    return _save(fig, "interaction_plot")


# ============================================================================= 4. lagged monthly
def lagged_monthly(points_df: pd.DataFrame, monthly: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Deseasonalised point NDRE anomalies vs deseasonalised CHIRPS rain anomalies of the point's cell, rain
    leading by 0..MAX_LAG months. Lag 0 is same-month (cloud-confounded) and shown for reference only."""
    from .chirps import nearest_cell
    from .features import clean
    p = clean(points_df)
    bad = p["qa_contaminated"] if "qa_contaminated" in p else pd.Series(False, index=p.index)
    p = p[~bad & p.NDRE.notna()][["point_id", "date", "NDRE", "lon", "lat"]].copy()
    lab = labels[labels["class"] != "Non-canopy"].set_index("point_id")["class"]
    p = p[p.point_id.isin(lab.index)]
    # NDRE anomaly: minus the point's mean and the pooled calendar-month effect (3 years per point is too few
    # for a per-point monthly climatology)
    p["dev"] = p.NDRE - p.groupby("point_id").NDRE.transform("mean")
    p["ndre_anom"] = p.dev - p.groupby(p.date.dt.month).dev.transform("mean")
    cells = monthly[["lon", "lat"]].drop_duplicates().reset_index(drop=True)
    pts = p.drop_duplicates("point_id").set_index("point_id")
    pc = cells.iloc[nearest_cell(cells, pts.lon, pts.lat)].reset_index(drop=True)
    pc.index = pts.index
    m = monthly.copy()
    m["cell"] = [f"{a:.3f},{b:.3f}" for a, b in zip(m.lon, m.lat)]
    m["rain_anom"] = deseasonalise(m, "mm", "cell")          # cell's own 2017-2026 monthly climatology
    rain = m.set_index(["cell", "date"]).rain_anom
    p["cell"] = p.point_id.map({k: f"{a:.3f},{b:.3f}" for k, a, b in zip(pc.index, pc.lon, pc.lat)})
    p["at_risk"] = p.point_id.map(lab).isin(["Stressed", "Suspected YLD"])
    rows = []
    for lag in range(0, MAX_LAG + 1):
        k = pd.MultiIndex.from_arrays([p.cell, p.date - pd.DateOffset(months=lag)])
        x = rain.reindex(k).to_numpy()
        for grp, sel in (("all canopy points", np.ones(len(p), bool)), ("at-risk", p.at_risk.to_numpy()),
                         ("healthy", ~p.at_risk.to_numpy())):
            r = corr_ci(x[sel], p.ndre_anom.to_numpy()[sel], groups=p.point_id.to_numpy()[sel], n_boot=500)
            rows.append({"design": "4 lagged monthly", "lag_months": lag, "group": grp,
                         "same_month_reference_only": lag == 0, **r})
    out = pd.DataFrame(rows)
    # difference at-risk minus healthy per lag, bootstrap over points
    rng = np.random.default_rng(SEED)
    diffs = []
    for lag in range(0, MAX_LAG + 1):
        k = pd.MultiIndex.from_arrays([p.cell, p.date - pd.DateOffset(months=lag)])
        x, y, g, a = rain.reindex(k).to_numpy(), p.ndre_anom.to_numpy(), p.point_id.to_numpy(), p.at_risk.to_numpy()
        ok = np.isfinite(x) & np.isfinite(y)
        x, y, g, a = x[ok], y[ok], g[ok], a[ok]
        obs = _r(x[a], y[a], "pearson") - _r(x[~a], y[~a], "pearson")
        bs = []
        for _ in range(300):
            i = boot_indices(len(x), rng, g)
            bs.append(_r(x[i][a[i]], y[i][a[i]], "pearson") - _r(x[i][~a[i]], y[i][~a[i]], "pearson"))
        bs = np.array([b for b in bs if np.isfinite(b)])
        lo, hi = np.percentile(bs, [2.5, 97.5]) if len(bs) > 50 else (np.nan, np.nan)
        diffs.append({"lag_months": lag, "diff_r_atrisk_minus_healthy": obs, "diff_lo": lo, "diff_hi": hi,
                      "diff_p_boot": float(2 * min((bs <= 0).mean(), (bs >= 0).mean())) if len(bs) else np.nan})
    return out.merge(pd.DataFrame(diffs), on="lag_months", how="left")


def lag_figure(lag: pd.DataFrame) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    S.apply()
    fig, axes = plt.subplots(2, 1, figsize=(10.5, 6.4), sharex=True, gridspec_kw={"height_ratios": [1.5, 1]})
    cols = {"all canopy points": "#0b0b0b", "at-risk": "#d03b3b", "healthy": "#0ca30c"}
    for grp, g in lag.groupby("group"):
        off = {"all canopy points": 0, "at-risk": -0.18, "healthy": 0.18}[grp]
        axes[0].errorbar(g.lag_months + off, g.pearson_r, yerr=[g.pearson_r - g.pearson_lo, g.pearson_hi - g.pearson_r],
                         fmt="o", ms=4, color=cols[grp], capsize=2, lw=1, label=grp)
    axes[0].axhline(0, color="#c3c2b7", lw=0.8)
    axes[0].axvspan(-0.5, 0.5, color="#efeeea", zorder=0)
    axes[0].set_ylabel("r (deseasonalised)")
    axes[0].legend(frameon=False, fontsize=8.5, ncol=3, loc="upper right")
    axes[0].set_title(f"Rain anomaly leading NDRE anomaly by k months, {C.TALUK_NAME} points", loc="left",
                      fontsize=12, weight="bold")
    d = lag.drop_duplicates("lag_months")
    axes[1].errorbar(d.lag_months, d.diff_r_atrisk_minus_healthy, yerr=[d.diff_r_atrisk_minus_healthy - d.diff_lo,
                     d.diff_hi - d.diff_r_atrisk_minus_healthy], fmt="s", ms=4, color="#52514e", capsize=2, lw=1)
    axes[1].axhline(0, color="#c3c2b7", lw=0.8)
    axes[1].axvspan(-0.5, 0.5, color="#efeeea", zorder=0)
    axes[1].set_ylabel("r(at-risk) - r(healthy)")
    axes[1].set_xlabel("lag (months; rain before NDRE)")
    axes[1].set_xticks(range(0, int(lag.lag_months.max()) + 1, 3))
    axes[1].set_xlim(-0.7, lag.lag_months.max() + 0.7)
    S.note(fig, "95 % CIs: cluster bootstrap over points. Lag 0 (shaded) is same-month and confounded by leftover\n"
                "monsoon cloud; reference only. NDRE: clear observations 2023-2025; rain: CHIRPS cell anomalies\n"
                "against the cell's own 2017-2026 monthly mean.")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    return _save(fig, "lagged_cross_correlation")


# ============================================================================= 2. long yearly series
def yearly_index(L_utm: dict, log=print) -> pd.DataFrame | None:
    """Dry-season (Jan-Apr) median NDRE/NDVI per year on a fixed arecanut mask, plus the share of arecanut
    pixels whose NDRE fell more than 1 SD below their own 2018-2019 baseline."""
    import rasterio
    from rasterio.warp import Resampling, reproject

    from .imagery import monthly_paths
    rows, stacks = [], {}
    grid = None
    for y in YEARLY_YEARS:
        arrs = {"NDRE": [], "NDVI": []}
        for m in C.DRY_MONTHS:
            p = monthly_paths(y, m)
            for ix in arrs:
                if p[ix].exists():
                    with rasterio.open(p[ix]) as src:
                        arrs[ix].append(src.read(1).astype("float32"))
                        grid = grid or {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width)}
        if not arrs["NDRE"]:
            continue
        with np.errstate(all="ignore"):
            stacks[y] = {ix: np.nanmedian(np.stack(v), axis=0) for ix, v in arrs.items() if v}
        rows.append({"year": y, "n_months": len(arrs["NDRE"])})
    if len(stacks) < 4 or grid is None:
        log(f"  yearly index skipped: {len(stacks)} dry seasons on disk (needs >= 4; long-series download pending)")
        return None
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        lc = src.read(1)
        mask = np.zeros(grid["shape"], "float32")
        reproject((lc == 1).astype("float32"), mask, src_transform=src.transform, src_crs=src.crs,
                  dst_transform=grid["transform"], dst_crs=grid["crs"], resampling=Resampling.average)
    areca = mask >= 0.5                                       # at least half of the 40 m cell is arecanut
    base_years = [y for y in BASELINE_YEARS if y in stacks]
    if base_years:
        with np.errstate(all="ignore"):
            b = np.stack([stacks[y]["NDRE"] for y in base_years])
            mu, sd = np.nanmean(b, axis=0), np.nanstd(b, axis=0)
            sd = np.where(len(base_years) > 1, np.maximum(sd, 0.02), 0.02)   # floor: 2 years give a noisy SD
    out = []
    for r in rows:
        s = stacks[r["year"]]
        v = s["NDRE"][areca]
        row = {**r, "ndre_median": float(np.nanmedian(v)), "ndvi_median": float(np.nanmedian(s["NDVI"][areca])),
               "valid_share": float(np.isfinite(v).mean())}
        if base_years:
            ok = np.isfinite(v) & np.isfinite(mu[areca])
            row["share_below_baseline_1sd"] = float(((v - mu[areca])[ok] < -sd[areca][ok]).mean())
        out.append(row)
    t = pd.DataFrame(out)
    t.to_csv(out_dir("tables") / "yearly_yld_index.csv", index=False)
    yearly_trend_map(L_utm, stacks, areca, grid)
    return t


def yearly_rain(monthly: pd.DataFrame, daily: pd.DataFrame | None, taluk_wgs84) -> pd.DataFrame:
    """Per year: the PREVIOUS monsoon total, heavy days and longest wet spell, and the previous calendar year."""
    tm = chirps_taluk_monthly(monthly, taluk_wgs84).to_frame()
    tm["year"], tm["month"] = tm.index.year, tm.index.month
    mon = tm[tm.month.isin(C.MONSOON_MONTHS)].groupby("year").chirps_mm.sum(min_count=4)
    ann = tm.groupby("year").chirps_mm.sum(min_count=12)
    out = pd.DataFrame({"prev_monsoon_mm": mon.rename(lambda y: y + 1),      # monsoon of t-1 -> dry season t
                        "prev_year_total_mm": ann.rename(lambda y: y + 1)})
    if daily is not None and len(daily):
        from .chirps import monsoon_daily_stats
        cells = daily[["lon", "lat"]].drop_duplicates().reset_index(drop=True)
        inside = cells[_taluk_cells(cells, taluk_wgs84)]
        st = monsoon_daily_stats(daily.merge(inside, on=["lon", "lat"]))
        st = st[st.n_days >= 100].groupby("year")[["heavy_days", "wet_spell_max"]].mean()
        out = out.join(st.rename(lambda y: y + 1).rename(columns={"heavy_days": "prev_heavy_days",
                                                                  "wet_spell_max": "prev_wet_spell"}))
    out.index.name = "year"
    return out


def yearly_correlations(idx: pd.DataFrame, yr: pd.DataFrame) -> pd.DataFrame:
    d = idx.set_index("year").join(yr, how="left")
    rows = []
    outcomes = [c for c in ("ndre_median", "ndvi_median", "share_below_baseline_1sd") if c in d]
    for o in outcomes:
        for v in yr.columns:
            for kind in ("first differences (primary)", "raw values (secondary)"):
                if kind.startswith("first"):
                    a, b = first_difference(d[v].dropna()), first_difference(d[o].dropna())
                    j = a.index.intersection(b.index)
                    x, y = a.loc[j], b.loc[j]
                else:
                    x, y = d[v], d[o]
                r = corr_ci(x, y, block=2, n_boot=N_BOOT)
                rows.append({"design": "A yearly", "outcome": o, "predictor": v, "statistic": kind, **r})
    return pd.DataFrame(rows)


def yearly_figure(idx: pd.DataFrame, yr: pd.DataFrame) -> Path:
    """Aligned panels (the spec's dual-axis figure, redrawn without a second axis): index above, rain below."""
    import matplotlib.pyplot as plt

    from . import style as S
    S.apply()
    d = idx.set_index("year").join(yr, how="left")
    fig, axes = plt.subplots(3, 1, figsize=(9.5, 7.4), sharex=True)
    axes[0].plot(d.index, d.ndre_median, marker="o", color="#1baf7a", lw=1.8)
    axes[0].set_ylabel("dry-season NDRE\n(arecanut median)")
    if "share_below_baseline_1sd" in d:
        axes[1].plot(d.index, 100 * d.share_below_baseline_1sd, marker="o", color="#d03b3b", lw=1.8)
    axes[1].set_ylabel("arecanut pixels > 1 SD\nbelow 2018-19 (%)")
    axes[2].bar(d.index, d.prev_monsoon_mm, color="#6da7ec")
    axes[2].set_ylabel("previous monsoon\n(CHIRPS mm)")
    axes[0].set_title(f"Yearly arecanut condition and the preceding monsoon, {C.TALUK_NAME}", loc="left",
                      fontsize=12, weight="bold")
    S.note(fig, "Aligned panels instead of a dual axis. Year t = dry season Jan-Apr of t; rainfall = Jun-Sep of t-1. "
                "Fixed arecanut mask (2025 plantation map, >= half a 40 m cell).")
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    return _save(fig, "yearly_index_vs_rain")


def first_difference_figure(idx: pd.DataFrame, yr: pd.DataFrame, cors: pd.DataFrame) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    S.apply()
    d = idx.set_index("year").join(yr, how="left")
    a, b = first_difference(d.prev_monsoon_mm.dropna()), first_difference(d.ndre_median.dropna())
    j = a.index.intersection(b.index)
    fig, ax = plt.subplots(figsize=(6.4, 5))
    ax.scatter(a.loc[j], b.loc[j], s=40, color="#2a78d6")
    for y in j:
        ax.annotate(str(y), (a.loc[y], b.loc[y]), xytext=(4, 3), textcoords="offset points", fontsize=8)
    c = cors[(cors.outcome == "ndre_median") & (cors.predictor == "prev_monsoon_mm") &
             cors.statistic.str.startswith("first")]
    if len(c):
        c = c.iloc[0]
        ax.set_title(f"Change in previous-monsoon rain vs change in NDRE\nr = {c.pearson_r:.2f} "
                     f"[{c.pearson_lo:.2f}, {c.pearson_hi:.2f}], n = {int(c.n)}", loc="left", fontsize=10.5)
    ax.axhline(0, color="#c3c2b7", lw=0.8)
    ax.axvline(0, color="#c3c2b7", lw=0.8)
    ax.set_xlabel("year-to-year change, previous monsoon (mm)")
    ax.set_ylabel("year-to-year change, dry-season NDRE")
    S.note(fig, "First differences remove a shared trend. With so few years, read the interval, not the point.")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    return _save(fig, "scatter_first_differences")


def yearly_trend_map(L_utm, stacks: dict, areca: np.ndarray, grid: dict) -> Path | None:
    """Theil-Sen slope of dry-season NDRE over the available years, arecanut only (diverging)."""
    from scipy.stats import theilslopes

    from . import maps as M
    from . import style as S
    years = sorted(stacks)
    if len(years) < 4:
        return None
    cube = np.stack([stacks[y]["NDRE"] for y in years])
    slope = np.full(grid["shape"], np.nan, "float32")
    rr, cc = np.nonzero(areca)
    yrs = np.array(years, float)
    for r, c in zip(rr, cc):
        v = cube[:, r, c]
        ok = np.isfinite(v)
        if ok.sum() >= 4:
            slope[r, c] = theilslopes(v[ok], yrs[ok])[0]
    import matplotlib.pyplot as plt
    S.apply()
    from .animate import Grid
    g = Grid(grid["transform"], grid["crs"], grid["shape"])
    fig, ax = plt.subplots(figsize=(8, 7))
    lim = np.nanpercentile(np.abs(slope), 98) if np.isfinite(slope).any() else 0.01
    im = ax.imshow(slope, extent=g.extent, cmap=S.DIVERGING, vmin=-lim, vmax=lim, interpolation="nearest", zorder=2)
    M.draw_borders(ax, L_utm, g.bounds, label_taluks=False)
    M.add_north_arrow(ax)
    M.add_scalebar(ax)
    ax.set_axis_off()
    cb = fig.colorbar(im, ax=ax, shrink=0.6)
    cb.set_label("NDRE change per year (Theil-Sen)")
    ax.set_title(f"Dry-season NDRE trend {years[0]}-{years[-1]}, arecanut, {C.TALUK_NAME}", loc="left",
                 fontsize=12, weight="bold")
    S.note(fig, "Red: declining canopy signal; blue: increasing. 40 m, Jan-Apr medians, fixed 2025 arecanut mask.")
    p = out_dir("maps") / f"map_ndre_trend_{years[0]}_{years[-1]}.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=300)
    fig.savefig(p.with_suffix(".pdf"))
    plt.close(fig)
    return p


# ============================================================================= regression checks
def regression_checks(points_df: pd.DataFrame, labels: pd.DataFrame) -> pd.DataFrame:
    """Re-derive the numbers quoted in the stage spec from the repo's own data (where they are reachable)."""
    from .features import clean
    from .weather import load_gauge
    rows = []
    p = clean(points_df)
    bad = p["qa_contaminated"] if "qa_contaminated" in p else pd.Series(False, index=p.index)
    rain = era5_taluk_monthly(point_weighted=True)
    if rain is not None:
        def pair(a, b):
            j = a.index.intersection(b.index)
            a, b = a.loc[j], b.loc[j]
            m = a.notna() & b.notna()
            return a[m], b[m]
        ds = lambda s: s - s.groupby(s.index.month).transform("mean")   # noqa: E731
        lag5 = rain.shift(5, freq="MS")
        src = "ERA5 at the points (point-weighted), clear-sky taluk mean"
        for ind in ("NDRE", "NDVI"):
            veg = p[~bad].groupby("date")[ind].mean()
            a, b = pair(rain, veg)
            rows.append({"check": f"same-month taluk rain vs taluk {ind}", "expected": -0.42,
                         "reproduced": _r(a.to_numpy(), b.to_numpy(), "pearson"), "n": len(a), "source": src})
            a, b = pair(lag5, veg)
            rows.append({"check": f"lag-5 rain vs taluk {ind}, raw", "expected": 0.72,
                         "reproduced": _r(a.to_numpy(), b.to_numpy(), "pearson"), "n": len(a), "source": src})
            rows.append({"check": f"lag-5 rain vs taluk {ind}, seasonal cycle removed", "expected": "~0 (disappears)",
                         "reproduced": _r(ds(a).to_numpy(), ds(b).to_numpy(), "pearson"), "n": len(a),
                         "source": src})
    g = load_gauge(C.TALUK_NAME)
    e = C.RAW / f"era5_monthly_{C.AOI}.csv"
    if e.exists():
        ee = pd.read_csv(e)
        rows.append({"check": "ERA5 grid cells covering the 100 points", "expected": 2,
                     "reproduced": int(ee[["era5_lat", "era5_lon"]].drop_duplicates().shape[0])})
        et = rain
        if g is not None and et is not None:
            sel = lambda s: s[(s.index.year == 2024) & s.index.month.isin(C.MONSOON_MONTHS)].sum()   # noqa: E731
            rows.append({"check": "2024 monsoon total, WRD-SMS gauge (mm)", "expected": 963, "reproduced": float(sel(g))})
            rows.append({"check": "2024 monsoon total, ERA5 at the points (mm)", "expected": 2644, "reproduced": float(sel(et))})
    cf = C.OUTPUTS / "combined" / C.AOI / "tables" / "combined_features.csv"
    if cf.exists():
        f = pd.read_csv(cf)
        idc = "point_id" if "point_id" in f else f.columns[0]
        lab = labels[labels["class"] != "Non-canopy"].set_index("point_id")
        d = f.set_index(idc)[["rain_cov_NDVI_2023"]].join(lab[["dNDRE_adj", "NDRE_2023"]], how="inner").dropna()
        rows.append({"check": "fusion rain_cov_NDVI_2023 vs dNDRE_adj", "expected": -0.47,
                     "reproduced": _r(d.rain_cov_NDVI_2023.to_numpy(), d.dNDRE_adj.to_numpy(), "pearson")})
        rows.append({"check": "... partial, controlling for 2023 NDRE", "expected": -0.22,
                     "reproduced": _r(residualise(d.rain_cov_NDVI_2023, d.NDRE_2023),
                                      residualise(d.dNDRE_adj, d.NDRE_2023), "pearson")})
    t = pd.DataFrame(rows)

    def ok(r):
        if isinstance(r.expected, str):
            return bool(abs(r.reproduced) < 0.2) if np.isfinite(r.reproduced) else False
        tol = 0.06 if abs(r.expected) < 2 else max(2, 0.05 * abs(r.expected))
        return bool(np.isfinite(r.reproduced) and abs(r.reproduced - r.expected) <= tol)
    if len(t):
        t["matches"] = t.apply(ok, axis=1)
        same_sign = lambda r: (not isinstance(r.expected, str) and np.isfinite(r.reproduced)   # noqa: E731
                               and np.sign(r.reproduced) == np.sign(r.expected))
        t["note"] = ["" if m else ("same sign, different magnitude" if same_sign(r) else "not reproduced")
                     for m, (_, r) in zip(t["matches"], t.iterrows())]
    t.to_csv(out_dir("tables") / "regression_checks.csv", index=False)
    return t


# ============================================================================= 5-6. incidence table and field hook
def incidence_template() -> Path:
    """outputs/rain_yld/taluk_incidence_reference.csv with empty values for the user (never invented)."""
    p = C.OUTPUTS / "rain_yld" / "taluk_incidence_reference.csv"
    p.parent.mkdir(parents=True, exist_ok=True)
    if not p.exists():
        rows = [{"taluk": t, "district": d, "state": "Karnataka"} for t, d in
                (("Sringeri", "Chikkamagaluru"), ("Sulya", "Dakshina Kannada"))]
        pd.DataFrame(rows, columns=INCIDENCE_COLUMNS).to_csv(p, index=False)
    return p


def load_incidence(path: Path | None = None) -> pd.DataFrame:
    """Rows with a value but no citation are refused: published numbers only, each with its source."""
    p = path or C.OUTPUTS / "rain_yld" / "taluk_incidence_reference.csv"
    t = pd.read_csv(p, dtype={c: "string" for c in ("taluk", "district", "state", "citation", "doi_or_url", "notes")})
    has_value = t[["incidence_pct", "intensity_index"]].notna().any(axis=1)
    no_cite = t["citation"].isna() | t["citation"].astype(str).str.strip().eq("")
    bad = has_value & no_cite
    if bad.any():
        raise ValueError(f"incidence rows without a citation: {list(t.loc[bad, 'taluk'])}")
    return t[has_value]


# ============================================================================= run + report
def run(L_utm: dict | None = None, labels_file: Path | None = None, log=print) -> dict:
    """Every design that the cached data supports for the current taluk."""
    from .boundaries import load_boundaries
    from .chirps import load_daily, load_monthly
    for k in ("tables", "figures", "maps"):
        out_dir(k).mkdir(parents=True, exist_ok=True)
    taluk_wgs84 = load_boundaries()["taluk"].to_crs(C.WGS84)
    monthly, daily = load_monthly(), load_daily()
    res = {"paths": []}
    sa = source_agreement(taluk_wgs84, monthly)
    res["sources"] = sa
    res["paths"].append(source_figure(sa))
    yr = yearly_rain(monthly, daily, taluk_wgs84)
    if L_utm is not None:
        idx = yearly_index(L_utm, log)
        if idx is not None:
            cors = yearly_correlations(idx, yr)
            res.update(yearly=idx, yearly_cors=cors)
            res["paths"] += [yearly_figure(idx, yr), first_difference_figure(idx, yr, cors)]
    if C.HAS_POINTS:
        from .extract import load_points
        pts = load_points()
        labels = pd.read_csv(C.TABLES / "labels.csv")
        pr = point_rain(pts, monthly, daily)
        twi = None
        try:
            from .drainage_features import point_features
            twi = point_features(pts)["twi"]
        except (FileNotFoundError, KeyError) as exc:
            log(f"  TWI unavailable ({exc}); terciles and interaction skipped")
        pa = point_associations(pr, labels, twi)
        res["points"] = pa
        if pa["interaction"] is not None:
            pa["interaction"].to_csv(out_dir("tables") / "panel_coefficients.csv", index=False)
        pa["terciles"].to_csv(out_dir("tables") / "tercile_correlations.csv", index=False)
        p = interaction_figure(pa)
        if p:
            res["paths"].append(p)
        lag = lagged_monthly(pts, monthly, labels)
        res["lagged"] = lag
        res["paths"].append(lag_figure(lag))
        res["checks"] = regression_checks(pts, labels)
    # one FDR family across every test of the stage for this taluk
    fam = []
    if "points" in res:
        fam.append(res["points"]["table"].assign(test_family="points", p=res["points"]["table"]["pearson_p"]))
    if "yearly_cors" in res:
        fam.append(res["yearly_cors"].assign(test_family="yearly", p=res["yearly_cors"]["pearson_p"]))
    if "lagged" in res:
        lg = res["lagged"][~res["lagged"].same_month_reference_only]
        fam.append(lg.assign(test_family="lagged", p=lg["pearson_p"]))
    if fam:
        allt = pd.concat(fam, ignore_index=True)
        allt["q_bh"] = bh_fdr(allt["p"].to_numpy())
        allt.to_csv(out_dir("tables") / "all_tests_with_fdr.csv", index=False)
        res["all_tests"] = allt
        if "points" in res:
            pt = allt[allt.test_family == "points"].drop(columns=["test_family", "p"])
            pt.to_csv(out_dir("tables") / "point_correlations.csv", index=False)
        if "yearly_cors" in res:
            allt[allt.test_family == "yearly"].drop(columns=["test_family", "p"]).to_csv(
                out_dir("tables") / "yearly_correlations.csv", index=False)
        if "lagged" in res:
            res["lagged"].to_csv(out_dir("tables") / "lagged_correlations.csv", index=False)
    res["incidence"] = incidence_template()
    if labels_file is None:
        log("  field-label design skipped: no --yld-labels-file with severity")
    res["report"] = write_report(res)
    return res


def _fmt_ci(r, lo, hi):
    return f"{r:+.2f} [{lo:+.2f}, {hi:+.2f}]" if np.isfinite(r) else "n/a"


def plain_answer(res: dict) -> str:
    """One paragraph: is rainfall associated with YLD risk here, how strongly, how sure."""
    bits = []
    allt = res.get("all_tests")
    strongest = None
    if allt is not None and len(allt):
        a = allt.dropna(subset=["pearson_r"]).copy()
        a["abs_r"] = a.pearson_r.abs()
        strongest = a.sort_values("abs_r", ascending=False).iloc[0]
        n_sig = int((a.q_bh < 0.05).sum())
        bits.append(f"Across {len(a)} rainfall-vegetation tests for {C.TALUK_NAME}, {n_sig} pass a 5 % false-discovery "
                    "rate.")
        bits.append(f"The largest association is {strongest.get('predictor')} vs {strongest.get('outcome', 'NDRE anomaly')} "
                    f"({strongest.get('test_family')}): r = {_fmt_ci(strongest.pearson_r, strongest.pearson_lo, strongest.pearson_hi)}, "
                    f"q = {strongest.q_bh:.2f}.")
        if n_sig == 0:
            bits.append("So, with the data available, rainfall is **not detectably associated** with the YLD-risk "
                        "proxy here; the intervals are wide enough that a moderate association cannot be ruled out "
                        "either.")
        else:
            bits.append("Some association is detectable, but it is an association with a proxy for decline, not "
                        "evidence that rainfall causes YLD.")
    else:
        bits.append("Not enough data was available to test an association for this taluk.")
    return " ".join(bits)


def write_report(res: dict) -> Path:
    L = [f"# Rainfall and YLD risk, {C.TALUK_NAME}", "", "**Plain answer.** " + plain_answer(res), ""]
    sa = res.get("sources")
    if sa is not None:
        from .chirps import NORMAL_LABEL, NORMAL_YEARS
        seas = sa["monsoon"]
        normal = seas[seas.year.isin(NORMAL_YEARS)].drop(columns="year").mean().to_frame().T
        table = pd.concat([normal.assign(year=f"{NORMAL_LABEL} mean"),
                           seas[seas.year >= min(C.YEARS)].astype({"year": str})], ignore_index=True)
        table = table[["year"] + [c for c in seas.columns if c != "year"]]
        L += ["## 1. Which rainfall to trust", "",
              f"June-September totals by source (taluk means), the analysis years and the CHIRPS {NORMAL_LABEL} "
              "normal (the gauge and ERA5 records do not reach back that far):", "",
              table.round(0).to_markdown(index=False), ""]
        if "gauge_disagrees_gt_50pct" in sa["monthly"]:
            f = sa["monthly"]
            fl = f[f.gauge_disagrees_gt_50pct.fillna(False) & f.month.isin(C.MONSOON_MONTHS)]
            L += [f"Monsoon months where the gauge differs from the gridded mean by more than 50 %: "
                  f"{', '.join(fl.date.dt.strftime('%Y-%m')) or 'none'}.", ""]
        L += ["Primary source: **CHIRPS v3** for every analysis (1991 onward; normal 1991-2017; 5 km cells, so the 100 points fall "
              "in several cells instead of ERA5's two, and no gaps). The gauge validates it where they overlap; ERA5 "
              "is kept for comparison only.", ""]
    if "yearly" in res:
        L += ["## 2. Long yearly series (design A)", "",
              "Earliest usable Sentinel-2 L2A dry season on Planetary Computer for these tiles: **2018** (2017 has 5 "
              "Jan-Apr dates; 2016 is not fully processed to L2A).", "",
              res["yearly"].round(3).to_markdown(index=False), ""]
        c = res["yearly_cors"]
        prim = c[c.statistic.str.startswith("first")]
        L += ["First differences (primary):", "",
              prim[["outcome", "predictor", "n", "pearson_r", "pearson_lo", "pearson_hi", "spearman_r"]].round(2)
              .to_markdown(index=False), ""]
    else:
        L += ["## 2. Long yearly series (design A)", "", "Pending: the 2018-2022 and 2026 dry-season composites are "
              "still downloading; rerun the stage when they are on disk.", ""]
    if "points" in res:
        t = res["all_tests"]
        t = t[t.test_family == "points"]
        L += ["## 3. Rainfall x drainage at the sample points (design B)", "",
              f"{int(res['points']['data'].chirps_cell.nunique())} CHIRPS cells cover the canopy points, so the "
              "effective sample for rainfall is the number of cells, not points; CIs resample whole cells.", "",
              t[["predictor", "outcome", "n", "n_clusters", "pearson_r", "pearson_lo", "pearson_hi", "partial_r",
                 "q_bh"]].round(3).to_markdown(index=False), ""]
        if res["points"]["interaction"] is not None:
            L += ["Interaction model (standardised; cluster-robust SE by CHIRPS cell): dNDRE_adj ~ rain anomaly 2024 "
                  "x TWI + 2023 NDRE", "", res["points"]["interaction"].round(4).to_markdown(index=False), ""]
    if "lagged" in res:
        lg = res["lagged"]
        a = lg[(lg.group == "all canopy points") & ~lg.same_month_reference_only]
        best = a.iloc[a.pearson_r.abs().argmax()]
        L += ["## 4. Lagged monthly (deseasonalised)", "",
              f"Strongest lag for all canopy points: {int(best.lag_months)} months, r = "
              f"{_fmt_ci(best.pearson_r, best.pearson_lo, best.pearson_hi)} (n = {int(best.n)} point-months). "
              "Lag 0 is same-month and shown only as the known cloud artefact.", ""]
    if "checks" in res:
        L += ["## Regression checks against the earlier analysis", "",
              res["checks"].round(3).to_markdown(index=False), ""]
    L += ["## Confounders", "",
          "- Handled: the seasonal cycle (deseasonalised monthly series); shared trends (first differences); "
          "baseline canopy condition (partial correlations on 2023 NDRE); same-month cloud contamination (no "
          "same-month joins); spatial clustering of rainfall (cluster bootstrap by CHIRPS cell).",
          "- Not handled: management (drainage maintenance, fungicide, fertiliser), garden age and variety, "
          "phytoplasma vector density, soil drainage beyond the 250 m SoilGrids layer, and the fact that the outcome "
          "is an NDRE-decline proxy, not field-confirmed YLD.", "",
          "Taluk incidence table (values for the user to fill, with citations): "
          f"`{res['incidence'].relative_to(C.OUTPUTS)}`.", ""]
    p = out_dir() / "report.md"
    p.write_text("\n".join(L))
    return p
