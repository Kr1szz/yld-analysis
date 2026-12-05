"""Monsoon cloud gaps in the optical record: recover what is really there, then estimate the rest (opt-in).

June to September brings ~86 % of the annual rain and near-continuous cloud. The standard recipe (scene cloud
cover below 80 %, the 4 clearest dates per month) keeps 0-2 dates in most monsoon months, so the monthly
composites and the point table are empty or nearly so. Three layers, each kept apart and labelled:

1. Recovery (real observations): every acquisition of the month regardless of scene cloud cover; the SCL mask
   decides pixel by pixel, and on the very cloudy scenes (> 80 %) pixels within a buffer of cloud or shadow are
   dropped as well. Written beside the published composites (``monthly_recovered/``) and, for the points, by
   ``pcpoints`` in monsoon months.
2. Radar estimate: Sentinel-1 (cloud-independent) VV/VH at the points, with each point's own clear-sky
   climatology, predicts NDRE/NDVI for months that stay empty. Trained on non-monsoon months only and validated on
   the monsoon observations that layer 1 recovered (the honest test: same season, unseen); used only where it
   beats the climatology on that test (leave one monsoon season out: the model sees the dry months and the
   other years' monsoon observations).
3. Harmonic estimate: the point's own seasonal model (``timeseries.harmonic_fit``), for display and as the
   fallback; validated the same way.

The published results never change: recovered composites sit in their own folder, and filled values carry a
``source`` column (observed / recovered / radar / harmonic) and the validation error of their method.
Outputs: ``outputs/gapfill/<taluk>/{figures,tables,report.md}``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

YEARS = C.YEARS   # 2018-2026
RECOVERY_MAX_DATES = 12
RECOVERY_MAX_CLOUD = 100.01
RECOVERY_BUFFER_PX = 1        # at 40 m: one pixel around cloud/shadow on scenes above 80 % cloud


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "gapfill" / C.AOI
    return base / kind if kind else base


def recovered_dir() -> Path:
    return C.IMAGERY / "monthly_recovered"


def _tag_state(paths: dict) -> tuple[float, int]:
    import json

    import rasterio
    if paths["empty"].exists():
        info = json.loads(paths["empty"].read_text())
        return float(info.get("valid_fraction", 0.0)), int(info.get("n_dates", 0))
    if paths["NDVI"].exists():
        with rasterio.open(paths["NDVI"]) as src:
            t = src.tags()
        return float(t.get("valid_fraction", "nan")), int(t.get("n_dates", 0))
    return np.nan, 0


def recover_monthly(L_utm: dict, years=YEARS, log=print) -> pd.DataFrame:
    """Rebuild every monsoon month with the recovery rule into ``monthly_recovered/``; before/after table."""
    import time

    from .animate import _inside_fn, study_bounds
    from .imagery import build_monthly_indices, monthly_paths
    bounds, inside = study_bounds(), _inside_fn(L_utm["taluk"][["geometry"]])
    for y in years:
        for m in C.MONSOON_MONTHS:
            vb, nb = _tag_state(monthly_paths(y, m))
            for attempt in range(4):
                try:
                    r = build_monthly_indices(y, m, bounds, inside, out_dir=recovered_dir(),
                                              max_dates=RECOVERY_MAX_DATES, max_cloud=RECOVERY_MAX_CLOUD,
                                              buffer_px=RECOVERY_BUFFER_PX)
                    break
                except Exception as exc:  # network: retry, never record a failed read as cloud
                    if attempt == 3:
                        raise
                    log(f"  recovery {y}-{m:02d}: retry after {exc!s:.80}")
                    time.sleep(30 * (attempt + 1))
            va, na = _tag_state(monthly_paths(y, m, recovered_dir()))
            log(f"  recovery {y}-{m:02d}: clear share {vb:.2f} -> {va:.2f} ({nb} -> {na} dates)")
    return recovery_table(years)


def recovery_table(years=YEARS) -> pd.DataFrame | None:
    """Before/after table read from the composites' own tags (so a rebuilt standard composite is reflected)."""
    from .imagery import monthly_paths
    rows = []
    for y in years:
        for m in C.MONSOON_MONTHS:
            vb, nb = _tag_state(monthly_paths(y, m))
            va, na = _tag_state(monthly_paths(y, m, recovered_dir()))
            if na == 0 and np.isnan(va):
                continue                      # not recovered yet
            rows.append({"year": y, "month": m, "valid_fraction_standard": vb, "n_dates_standard": nb,
                         "valid_fraction_recovered": va, "n_dates_recovered": na})
    if not rows:
        return None
    out = pd.DataFrame(rows)
    out_dir("tables").mkdir(parents=True, exist_ok=True)
    out.to_csv(out_dir("tables") / "monsoon_recovery_rasters.csv", index=False)
    return out


# ----------------------------------------------------------------------------- points: radar and harmonic fill
S1_COLS = ["s1_vv_db", "s1_vh_db", "s1_vh_vv_db", "s1_rvi"]
INDICES = ("NDRE", "NDVI")
METHODS = ("point mean", "harmonic", "radar")


def calendar(points: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    ids = sorted(points.point_id.unique())
    months = pd.date_range(start, end, freq="MS")
    return pd.MultiIndex.from_product([ids, months], names=["point_id", "date"]).to_frame(index=False)


def _harmonic_predict(t_obs: np.ndarray, y_obs: np.ndarray, t_new: np.ndarray, min_obs: int = 8) -> np.ndarray:
    from .timeseries import design
    ok = np.isfinite(y_obs)
    if ok.sum() < min_obs:
        return np.full(len(t_new), np.nan)
    tt = np.concatenate([t_obs[ok], t_new])
    X = design(tt)               # one centring for fit and prediction
    beta, *_ = np.linalg.lstsq(X[: ok.sum()], y_obs[ok], rcond=None)
    return X[ok.sum():] @ beta


def _radar_frame(df: pd.DataFrame, point_mean: pd.Series, vh_mean: pd.Series) -> pd.DataFrame:
    """Radar predictors. ``vh_mean`` is each point's mean VH over the whole radar calendar (radar is not the
    target, so this leaks nothing), so ``vh_anomaly`` means the same thing in fitting, validation and filling."""
    X = df[S1_COLS].copy()
    X["month_sin"] = np.sin(2 * np.pi * df.date.dt.month / 12)
    X["month_cos"] = np.cos(2 * np.pi * df.date.dt.month / 12)
    X["point_mean"] = df.point_id.map(point_mean).to_numpy()
    X["vh_anomaly"] = df["s1_vh_db"].to_numpy() - df.point_id.map(vh_mean).to_numpy()
    return X


def fill_points(opt: pd.DataFrame, s1: pd.DataFrame, index: str = "NDRE", start: str | None = None,
                end: str | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Full point-month calendar for ``index``: observed values kept, gaps estimated by the method that did best
    on held-out monsoon observations. Returns (filled table, validation metrics). The calendar spans the optical
    table (first to last month, at most C.LAST_MONTH) unless ``start`` / ``end`` are given."""
    from sklearn.ensemble import HistGradientBoostingRegressor

    from .timeseries import decimal_years
    bad = opt["qa_contaminated"] if "qa_contaminated" in opt else pd.Series(False, index=opt.index)
    o = opt[~bad][["point_id", "date", index]].dropna()
    start = start or f"{pd.Timestamp(opt.date.min()):%Y-%m}-01"
    end = end or min(f"{pd.Timestamp(opt.date.max()):%Y-%m}-01", f"{C.LAST_MONTH}-01")
    cal = calendar(opt, start, end).merge(o, on=["point_id", "date"], how="left")
    cal = cal.merge(s1[["point_id", "date", *S1_COLS]], on=["point_id", "date"], how="left")
    cal["t"] = decimal_years(cal.date)
    monsoon = cal.date.dt.month.isin(C.MONSOON_MONTHS)
    train = cal[~monsoon & cal[index].notna()]
    point_mean = train.groupby("point_id")[index].mean()
    vh_mean = cal.groupby("point_id")["s1_vh_db"].mean()
    test = cal[monsoon & cal[index].notna()]

    # validation on the monsoon observations (none of them used for training)
    preds = {"point mean": test.point_id.map(point_mean).to_numpy()}
    h = np.full(len(test), np.nan)
    for i, (pid, row) in enumerate(zip(test.point_id, test.itertuples())):
        g = cal[(cal.point_id == pid) & cal[index].notna() & (cal.date != row.date)]
        h[i] = _harmonic_predict(g.t.to_numpy(), g[index].to_numpy(), np.array([row.t]))[0]
    preds["harmonic"] = h
    def radar_model(rows):
        rows = rows.dropna(subset=S1_COLS)
        m = HistGradientBoostingRegressor(max_depth=3, learning_rate=0.05, max_iter=300, random_state=C.SEED)
        return m.fit(_radar_frame(rows, point_mean, vh_mean), rows[index])
    # leave one monsoon season out: the model sees dry months and the OTHER years' monsoon observations
    r = np.full(len(test), np.nan)
    observed = cal[cal[index].notna()]
    for yr in sorted(test.date.dt.year.unique()):
        held = observed.date.dt.month.isin(C.MONSOON_MONTHS) & observed.date.dt.year.eq(yr)
        m_y = radar_model(observed[~held])
        sel = (test.date.dt.year.eq(yr) & test[S1_COLS].notna().all(axis=1)).to_numpy()
        r[sel] = m_y.predict(_radar_frame(test[sel], point_mean, vh_mean))
    preds["radar"] = r
    model = radar_model(observed)            # final model: every observation
    y = test[index].to_numpy()
    rows = []
    for mth, p in preds.items():
        s = np.isfinite(p)
        e = p[s] - y[s]
        rows.append({"index": index, "method": mth, "n_validation": int(s.sum()), "rmse": float(np.sqrt(np.mean(e ** 2))),
                     "mae": float(np.mean(np.abs(e))), "bias": float(np.mean(e)),
                     "r": float(np.corrcoef(p[s], y[s])[0, 1]) if s.sum() > 2 else np.nan})
    val = pd.DataFrame(rows)
    order = val[val.method != "point mean"].sort_values("rmse").method.tolist() + ["point mean"]
    rmse = val.set_index("method").rmse

    # fill every gap with the best available method (fall back down the ranking)
    out = cal[["point_id", "date", index]].copy()
    out["source"] = np.where(out[index].notna(), "observed", "none")
    out["est_rmse"] = np.where(out[index].notna(), 0.0, np.nan)
    gaps = out[index].isna().to_numpy()
    est = {"point mean": cal.point_id.map(point_mean).to_numpy()}
    hv = np.full(len(cal), np.nan)
    for pid, g in cal.groupby("point_id"):
        obs = g[g[index].notna()]
        hv[g.index] = _harmonic_predict(obs.t.to_numpy(), obs[index].to_numpy(), g.t.to_numpy())
    est["harmonic"] = hv
    rv = np.full(len(cal), np.nan)
    okc = cal[S1_COLS].notna().all(axis=1).to_numpy()
    rv[okc] = model.predict(_radar_frame(cal[okc], point_mean, vh_mean))
    est["radar"] = rv
    for mth in reversed(order):              # best method written last, so it wins where available
        sel = gaps & np.isfinite(est[mth])
        out.loc[sel, index] = est[mth][sel]
        out.loc[sel, "source"] = mth
        out.loc[sel, "est_rmse"] = rmse[mth]
    out = out.rename(columns={index: f"{index}_filled"})
    return out, val


def filled_path() -> Path:
    return C.RAW / f"{C.AOI}_points_gapfilled.csv"


def run_points(opt: pd.DataFrame | None = None, log=print) -> dict:
    """Layers 2-3 at the labelled points (Sringeri): filled NDRE/NDVI calendar + validation."""
    from .extract import load_points
    from .features import clean
    opt = clean(load_points()) if opt is None else opt
    s1p = C.IMAGERY / "s1_points_monthly.csv"
    if not s1p.exists():
        raise FileNotFoundError("s1_points_monthly.csv missing (run the s1 step)")
    s1 = pd.read_csv(s1p, parse_dates=["date"])
    end = min(opt.date.max(), s1.date.max()).strftime("%Y-%m-01")
    filled, vals = None, []
    for ix in INDICES:
        f, v = fill_points(opt, s1, ix, end=end)
        vals.append(v)
        filled = f if filled is None else filled.merge(f, on=["point_id", "date"], suffixes=("", f"_{ix}"))
    filled = filled.rename(columns={"source": "source_NDRE", "est_rmse": "est_rmse_NDRE",
                                    "source_NDVI": "source_NDVI", "est_rmse_NDVI": "est_rmse_NDVI"})
    val = pd.concat(vals, ignore_index=True)
    filled.to_csv(filled_path(), index=False, float_format="%.5f")
    out_dir("tables").mkdir(parents=True, exist_ok=True)
    val.to_csv(out_dir("tables") / "points_gapfill_validation.csv", index=False)
    cov = filled.assign(year=filled.date.dt.year, month=filled.date.dt.month)
    cov = cov.groupby(["year", "month"]).source_NDRE.value_counts().unstack(fill_value=0).reset_index()
    cov.to_csv(out_dir("tables") / "points_coverage_by_source.csv", index=False)
    log(f"  points gap-fill: {filled_path().name}; validation\n" + val.round(4).to_string(index=False))
    return {"filled": filled, "validation": val, "coverage": cov, "observed": opt}


def run(L_utm: dict | None = None, extent=None, log=print) -> dict:
    """Report the recovery table (if built), the point fill (Sringeri) and their figures."""
    for k in ("tables", "figures"):
        out_dir(k).mkdir(parents=True, exist_ok=True)
    res = {}
    rec = recovery_table()
    if rec is not None:
        res["recovery"] = rec
    if C.HAS_POINTS:
        res.update(run_points(log=log))
    paths = []
    if "recovery" in res:
        paths.append(recovery_figure(res["recovery"]))
    if "validation" in res:
        paths += [validation_figure(res["validation"]), example_series_figure(res["filled"], res["observed"])]
    res["paths"] = [p for p in paths if p is not None]
    res["report"] = write_report(res)
    return res


# ----------------------------------------------------------------------------- figures and report
def recovery_figure(rec: pd.DataFrame) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    lab = [f"{pd.Timestamp(int(y), int(m), 1):%b %Y}" for y, m in zip(rec.year, rec.month)]
    x = np.arange(len(rec))
    fig, ax = plt.subplots(figsize=(11, 4.4))
    ax.bar(x - 0.2, rec.valid_fraction_standard.fillna(0) * 100, 0.4, color=S.MUTED, label="Standard rule "
           "(scenes < 80 % cloud, 4 clearest dates)")
    ax.bar(x + 0.2, rec.valid_fraction_recovered.fillna(0) * 100, 0.4, color=S.SERIES[0],
           label="Recovery (every scene, SCL + buffer)")
    ax.set_xticks(x, lab, rotation=45, ha="right")
    ax.set_ylabel("Clear share of the taluk (%)")
    ax.set_ylim(0, 100)
    ax.legend(loc="upper right", fontsize=8.5)
    ax.grid(axis="y", color=S.GRID)
    fig.suptitle(f"Monsoon months: clear Sentinel-2 coverage before and after recovery, {C.TALUK_NAME}", x=0.01,
                 ha="left", fontsize=13, weight="bold")
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    S.note(fig, "40 m monthly composites; clear = not masked by SCL (cloud, shadow, cirrus) in any used scene. "
                "Real observations only; nothing is estimated here.")
    return save(fig, out_dir("figures"), "monsoon_recovery_coverage")


def validation_figure(val: pd.DataFrame) -> Path:
    """RMSE and bias per method on held-out monsoon observations: two aligned panels per index."""
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    y = np.arange(len(METHODS))[::-1]
    for ax, metric, label in ((axes[0], "rmse", "RMSE"), (axes[1], "bias", "Bias (estimate - observed)")):
        for k, ix in enumerate(INDICES):
            v = val[val["index"] == ix].set_index("method").reindex(METHODS)
            ax.barh(y + (0.18 if k == 0 else -0.18), v[metric], 0.34, color=S.SERIES[k], label=ix)
        ax.axvline(0, color=S.AXIS, lw=0.8)
        ax.set_xlabel(label)
        ax.grid(axis="x", color=S.GRID)
    axes[0].set_yticks(y, METHODS)
    axes[1].legend(loc="lower right")
    n = int(val.n_validation.max())
    fig.suptitle(f"How well can a cloudy month be estimated? {C.TALUK_NAME}", x=0.01, ha="left", fontsize=13,
                 weight="bold")
    fig.tight_layout(rect=(0, 0.06, 1, 0.92))
    S.note(fig, f"{n} real monsoon point-months held out (leave one monsoon season out for radar; leave one month "
                "out for the harmonic model). Radar = Sentinel-1 VV/VH/RVI + season + the point's clear-sky mean.")
    return save(fig, out_dir("figures"), "monsoon_fill_validation")


def example_series_figure(filled: pd.DataFrame, opt: pd.DataFrame, n: int = 4) -> Path:
    import matplotlib.pyplot as plt

    from . import style as S
    from .msmaps import save
    counts = filled[filled.source_NDRE.eq("observed")].groupby("point_id").size()
    counts = counts[counts >= 12].sort_values()            # canopy points with a usable record
    ids = list(counts.index[np.linspace(0, len(counts) - 1, n).astype(int)])
    fig, axes = plt.subplots(n, 1, figsize=(11, 2.1 * n + 0.8), sharex=True, sharey=True)
    for ax, pid in zip(np.atleast_1d(axes), ids):
        g = filled[filled.point_id == pid].sort_values("date")
        for d0 in pd.date_range(g.date.min(), g.date.max(), freq="YS"):
            ax.axvspan(d0 + pd.DateOffset(months=5), d0 + pd.DateOffset(months=9), color=S.GRID, alpha=0.5, lw=0)
        ob = g[g.source_NDRE.eq("observed")]
        ax.plot(g.date, g.NDRE_filled, color=S.AXIS, lw=0.8, zorder=1)
        ax.scatter(ob.date, ob.NDRE_filled, s=16, color=S.INK, zorder=3, label="observed")
        for src, col in (("radar", S.SERIES[1]), ("harmonic", S.SERIES[2]), ("point mean", S.MUTED)):
            e = g[g.source_NDRE.eq(src)]
            if len(e):
                ax.errorbar(e.date, e.NDRE_filled, yerr=e.est_rmse_NDRE, fmt="o", mfc="white", mec=col, ecolor=col,
                            ms=4, lw=0.8, capsize=0, zorder=2, label=f"estimated ({src})")
        ax.set_title(f"{pid}: {len(ob)} observed months", fontsize=9, loc="left")
        ax.set_ylabel("NDRE")
    h, lab = np.atleast_1d(axes)[0].get_legend_handles_labels()
    for ax in np.atleast_1d(axes)[1:]:
        for hh, ll in zip(*ax.get_legend_handles_labels()):
            if ll not in lab:
                h.append(hh)
                lab.append(ll)
    fig.legend(h, lab, loc="upper left", bbox_to_anchor=(0.01, 0.955), ncol=4, fontsize=8.5, frameon=False)
    fig.suptitle(f"Monthly NDRE with monsoon gaps estimated, {C.TALUK_NAME}", x=0.01, ha="left", fontsize=13,
                 weight="bold")
    fig.tight_layout(rect=(0, 0.04, 1, 0.92))
    S.note(fig, "Shaded: June-September. Hollow markers are estimates with +/- their validation RMSE; they are "
                "for continuity and display, not for labels or month-to-month change.")
    return save(fig, out_dir("figures"), "monsoon_example_series")


def write_report(res: dict) -> Path:
    lines = [f"# Monsoon cloud gaps ({C.TALUK_NAME})", "",
             "June to September is almost always cloudy. Three layers, kept apart; the published results are "
             "unchanged.", ""]
    if "recovery" in res:
        r = res["recovery"]
        lines += ["## 1. Recovery of real observations (40 m monthly composites)", "",
                  "Standard rule: scenes below 80 % cloud, the 4 clearest dates. Recovery: every acquisition, "
                  "pixel-level SCL masking, plus a one-pixel (40 m) buffer around cloud and shadow on scenes above "
                  "80 % cloud. Composites in `data/imagery/<taluk>/monthly_recovered/`.", "",
                  r.round(3).to_markdown(index=False), "",
                  f"Mean clear share over these months: {r.valid_fraction_standard.fillna(0).mean():.0%} -> "
                  f"{r.valid_fraction_recovered.fillna(0).mean():.0%}. Figure: "
                  "`figures/monsoon_recovery_coverage.png`.", ""]
    if "validation" in res:
        v = res["validation"]
        lines += ["## 2-3. Estimates for months that stay cloudy (labelled points)", "",
                  "Held-out real monsoon observations (none used to train the method that predicts them):", "",
                  v.round(4).to_markdown(index=False), "",
                  "Every gap is filled with the method that did best here (fallback down the ranking when its "
                  "inputs are missing). Table: `data/raw/sringeri_points_gapfilled.csv` (columns `NDRE_filled`, "
                  "`source_NDRE` = observed / radar / harmonic / point mean, `est_rmse_NDRE`, same for NDVI).", "",
                  "**Use:** continuity, display and seasonal summaries. The estimation error is larger than the "
                  "typical month-to-month change at a point, so estimated months must not drive labels or "
                  "month-level change detection; the classifier and labels keep using observed values only.", "",
                  "Figures: `figures/monsoon_fill_validation.png`, `figures/monsoon_example_series.png`.", ""]
    lines += ["## Limits", "",
              "- July is above 95 % scene cloud in every year; recovery adds little there and estimates dominate.",
              "- Wall-to-wall monthly estimates would need monthly Sentinel-1 rasters (only seasonal radar "
              "composites exist); the pixel maps show recovered real data only.",
              "- The radar model learns the dry-season optical-radar relation plus the other years' monsoon "
              "observations; C-band saturates over dense canopy, which limits what it can see.", ""]
    p = out_dir() / "report.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("\n".join(lines))
    return p
