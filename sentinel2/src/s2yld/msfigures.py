"""Figures of the multi-sensor extension (PNG 300 dpi, style.apply(), one fixed colour per sensor,
MODEL_COLORS/MODEL_ORDER for models, variants told apart by hatching, left-aligned titles, a source note at the
bottom, no 3D or radar charts). Each function returns the written path or None when its inputs are missing."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from . import config as C
from . import style as S

MONTHS = pd.date_range(f"{min(C.YEARS)}-01-01", f"{max(C.YEARS)}-12-01", freq="MS")   # whole years for the grids;
# months after C.LAST_MONTH stay empty (NaN) instead of counting as zero scenes


def _save(fig, out_dir: Path, name: str, note: str | None = None) -> Path:
    if note:
        S.note(fig, note)
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / f"{name}.png"
    fig.savefig(p, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return p


def _rain() -> pd.Series | None:
    p = C.TABLES / "monthly_rainfall_complete.csv"
    if not p.exists():
        return None
    t = pd.read_csv(p, parse_dates=["date"]).set_index("date")
    g = t.get("gauge_wrd_sms_mm")
    return (g.where(g.notna(), t["era5_mm"]) if g is not None else t["era5_mm"]).reindex(MONTHS)


def with_rain_strip(width: float = 11, height: float = 4.6, rain: pd.Series | None = None):
    """Main panel plus a rainfall strip below it on a shared time axis (one quantity per axis, no twin axes)."""
    if rain is None:
        fig, ax = plt.subplots(figsize=(width, height * 0.8))
        return fig, ax, None
    fig, (ax, axr) = plt.subplots(2, 1, figsize=(width, height), sharex=True,
                                  gridspec_kw={"height_ratios": [3, 1], "hspace": 0.08})
    axr.bar(rain.index, rain.values, width=25, color=S.RAIN_CONTEXT)
    axr.set_ylabel("rain\n(mm/month)", fontsize=8)
    axr.tick_params(labelsize=8)
    return fig, ax, axr


# ----------------------------------------------------------------------------- Sentinel-1
def s1_figures(out_dir: Path) -> list[Path]:
    S.apply()
    out = []
    pm = C.IMAGERY / "s1_points_monthly.csv"
    if not pm.exists():
        return out
    t = pd.read_csv(pm, parse_dates=["date"])
    scenes = t.groupby("date").n_scenes.max().reindex(MONTHS, fill_value=0).astype(float)
    scenes[scenes.index > pd.Timestamp(f"{C.LAST_MONTH}-01")] = np.nan
    grid = scenes.values.reshape(len(C.YEARS), 12)
    fig, ax = plt.subplots(figsize=(10, 2.8))
    im = ax.imshow(grid, cmap=S.SEQ_BLUE, aspect="auto", vmin=0)
    for (r, c), v in np.ndenumerate(grid):
        if not np.isfinite(v):
            continue
        ax.text(c, r, int(v), ha="center", va="center", fontsize=8, color=S.INK if v < grid.max() * 0.6 else "white")
    ax.set_xticks(range(12), [m.strftime("%b") for m in MONTHS[:12]])
    ax.set_yticks(range(len(C.YEARS)), C.YEARS)
    ax.grid(False)
    ax.set_title(f"Sentinel-1 scenes per month, {C.TALUK_NAME}", loc="left")
    fig.colorbar(im, ax=ax, label="scenes (S1A, descending)")
    out.append(_save(fig, out_dir, "eda_s1_availability_heatmap",
                     "Sentinel-1 RTC IW at the GEE points; radar is unaffected by monsoon cloud."))

    g = t.groupby("date")
    fig, ax, _ = with_rain_strip(rain=_rain())
    for col, lab, color in (("s1_vh_db", "VH (dB)", S.SENSOR_COLORS["S1"]),):
        med, q1, q3 = g[col].median(), g[col].quantile(0.25), g[col].quantile(0.75)
        ax.fill_between(med.index, q1, q3, color=color, alpha=0.18, lw=0)
        ax.plot(med.index, med.values, color=color, lw=2, marker="o", ms=4, label=f"{lab}, median and IQR")
        ax.annotate(lab, (med.index[-1], med.values[-1]), xytext=(4, 0), textcoords="offset points", color=S.INK_2)
    ax.set_ylabel("VH backscatter (dB)")
    ax.set_title(f"Monthly Sentinel-1 VH at the sample points, with rainfall, {C.TALUK_NAME}", loc="left")
    ax.legend(loc="lower left")
    out.append(_save(fig, out_dir, "eda_s1_monthly_timeseries_rainfall",
                     "Wet canopy and soil raise VH in the monsoon; lower strip: monthly rainfall (gauge, ERA5 in gaps)."))

    lab = C.TABLES / "labels.csv"
    if lab.exists() and C.HAS_POINTS:
        L = pd.read_csv(lab)[["point_id", "class"]]
        d = t[t.date.dt.year.isin([C.BASELINE_YEAR, C.MID_YEAR])].merge(L, on="point_id")
        d["season"] = np.where(d.date.dt.month.isin(C.MONSOON_MONTHS), "monsoon",
                               np.where(d.date.dt.month.isin(C.DRY_MONTHS), "dry", "other"))
        d = d[d.season.ne("other")]
        classes = [c for c in C.CLASS_ORDER if c in set(d["class"])]
        fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), sharey=False)
        for ax, (col, name) in zip(axes, (("s1_vh_db", "VH (dB)"), ("s1_vh_vv_db", "VH - VV (dB)"),
                                          ("s1_rvi", "RVI"))):
            pos, data, cols = [], [], []
            for i, s in enumerate(("dry", "monsoon")):
                for j, c in enumerate(classes):
                    v = d[(d.season == s) & (d["class"] == c)].groupby("point_id")[col].median().dropna()
                    data.append(v.values)
                    pos.append(i * (len(classes) + 1) + j)
                    cols.append(C.CLASS_COLORS[c])
            bp = ax.boxplot(data, positions=pos, widths=0.7, patch_artist=True, showfliers=False)
            for patch, c in zip(bp["boxes"], cols):
                patch.set(facecolor=c, alpha=0.6, edgecolor=S.INK_2)
            ax.set_xticks([(len(classes) - 1) / 2, len(classes) + 1 + (len(classes) - 1) / 2], ["dry", "monsoon"])
            ax.set_title(name, loc="left")
        from matplotlib.patches import Patch
        axes[-1].legend(handles=[Patch(facecolor=C.CLASS_COLORS[c], alpha=0.6, label=c) for c in classes],
                        loc="upper left", bbox_to_anchor=(1.01, 1))
        fig.suptitle(f"Sentinel-1 by proxy YLD class, 2023-2024, {C.TALUK_NAME}", x=0.01, ha="left", weight="bold")
        out.append(_save(fig, out_dir, "eda_s1_by_class", "Per-point seasonal medians; proxy classes, not diagnoses."))

        pts = C.RAW / "sringeri_points.csv"
        if pts.exists():
            from .features import clean
            p = clean(pd.read_csv(pts, parse_dates=["date"]))
            p = p[~p.qa_contaminated][["point_id", "date", "NDRE"]]
            m = t.merge(p, on=["point_id", "date"]).dropna(subset=["s1_vh_db", "NDRE"])
            fig, axes = plt.subplots(1, 2, figsize=(10, 4))
            from scipy import stats
            for ax, col, lab2 in ((axes[0], "s1_vh_db", "VH (dB)"), (axes[1], "s1_rvi", "RVI")):
                mon = m.date.dt.month.isin(C.MONSOON_MONTHS)
                ax.scatter(m.loc[~mon, col], m.loc[~mon, "NDRE"], s=8, alpha=0.35, color=S.SENSOR_COLORS["S2"],
                           label="dry / other months")
                ax.scatter(m.loc[mon, col], m.loc[mon, "NDRE"], s=12, alpha=0.7, color=S.SENSOR_COLORS["S1"],
                           label="monsoon months")
                r = stats.spearmanr(m[col], m.NDRE).statistic
                ax.set_xlabel(f"Sentinel-1 {lab2}")
                ax.set_ylabel("Sentinel-2 NDRE")
                ax.set_title(f"{lab2} vs NDRE (Spearman {r:.2f}, n = {len(m)})", loc="left")
            axes[0].legend(loc="lower right")
            out.append(_save(fig, out_dir, "eda_s1_vs_ndre",
                             "Same point and month; structure (radar) vs greenness (red edge)."))
    return out


# ----------------------------------------------------------------------------- Sentinel-3
def s3_figures(out_dir: Path) -> list[Path]:
    from .s3indices import band_mapping_table
    S.apply()
    out = []
    used = C.S3_OUT / "tables" / "s3_scenes_used.csv"
    if used.exists():
        u = pd.read_csv(used, parse_dates=["datetime"])
        u["month"] = u.datetime.dt.to_period("M").dt.to_timestamp()
        piv = u.groupby(["product", "month"]).size().unstack(fill_value=0).reindex(columns=MONTHS, fill_value=0)
        fig, ax = plt.subplots(figsize=(11, 2.4))
        im = ax.imshow(piv.values, cmap=S.SEQ_BLUE, aspect="auto", vmin=0)
        ax.set_yticks(range(len(piv)), [p.upper() for p in piv.index])
        ax.set_xticks(range(0, len(MONTHS), 3), [m.strftime("%b %y") for m in MONTHS[::3]], rotation=0)
        ax.grid(False)
        ax.set_title(f"Sentinel-3 scenes used per month, {C.TALUK_NAME}", loc="left")
        fig.colorbar(im, ax=ax, label="scenes")
        out.append(_save(fig, out_dir, "eda_s3_availability_heatmap",
                         f"Clearest {C.S3_MAX_SCENES_PER_SEASON} scenes per built season; monsoon SYN counted only. "
                         "Planetary Computer holds far fewer Sentinel-3 items after June 2023."))
    t = band_mapping_table()
    fig, ax = plt.subplots(figsize=(11, 3.6))
    for i, r in t.iterrows():
        ax.barh(i + 0.18, r.s2_width_nm, left=r.s2_centre_nm - r.s2_width_nm / 2, height=0.32,
                color=S.SENSOR_COLORS["S2"], label="Sentinel-2" if i == 0 else None)
        ax.barh(i - 0.18, r.s3_width_nm, left=r.s3_centre_nm - r.s3_width_nm / 2, height=0.32,
                color=S.SENSOR_COLORS["S3 SYN"], label="Sentinel-3 (OLCI / SLSTR)" if i == 0 else None)
        ax.text(max(r.s2_centre_nm + r.s2_width_nm / 2, r.s3_centre_nm + r.s3_width_nm / 2) + 15, i,
                f"{r.s2_band} ~ {r.s3_band}", va="center", fontsize=8, color=S.INK_2)
    ax.set_yticks([])
    ax.set_xscale("log")
    ax.set_xticks([450, 550, 650, 750, 850, 1000, 1600, 2200], ["450", "550", "650", "750", "850", "1000", "1600",
                                                                  "2200"])
    ax.set_xlabel("wavelength (nm, log scale)")
    ax.set_title("Sentinel-2 bands and their nearest Sentinel-3 SYN bands (centre and width)", loc="left")
    ax.legend(loc="lower right")
    out.append(_save(fig, out_dir, "eda_s3_band_mapping",
                     "B6 maps to Oa12 because Oa13-Oa15 are not in the SYN product; B8 (broad) and B8A share Oa17."))

    from .s3 import composite_path
    syn = composite_path("syn", C.PLANTATION_YEAR, "dry")
    lc = C.IMAGERY / "landcover_final.tif"
    if syn.exists() and lc.exists():
        from .comparison import _aggregate
        from .msmaps import read
        from .plantation import ID_CLASS
        cls, cm = read(lc)
        bands = ["Oa04", "Oa06", "Oa08", "Oa11", "Oa12", "Oa16", "Oa17", "S5", "S6"]
        cent = dict(zip(t.s3_band, t.s3_centre_nm))
        vals = {b: read(syn, b) for b in bands}
        meta = next(iter(vals.values()))[1]
        fig, ax = plt.subplots(figsize=(9, 4))
        for cid, name in ID_CLASS.items():
            if cid == 0:
                continue
            share = _aggregate((cls == cid).astype(float), cm, meta)
            pure = share >= 0.8
            if pure.sum() < 5:
                continue
            med = [np.nanmedian(vals[b][0][pure]) for b in bands]
            ax.plot([cent[b] for b in bands], med, marker="o", color=C.LC_COLORS[name], label=f"{name} (n = {pure.sum()})")
        ax.set_xscale("log")
        ax.set_xlabel("wavelength (nm)")
        ax.set_ylabel("surface reflectance")
        ax.set_title(f"Sentinel-3 SYN signatures of near-pure cells, Jan-Apr {C.PLANTATION_YEAR}, {C.TALUK_NAME}",
                     loc="left")
        ax.legend(loc="upper left", fontsize=8)
        out.append(_save(fig, out_dir, "eda_s3_class_signatures",
                         "Cells >= 80% one class in the Sentinel-2 final map; mirrors plant_class_signatures. "
                         "Few arecanut cells are pure at 300 m."))

    lst = C.IMAGERY / "s3_lst_points_monthly.csv"
    pts = C.RAW / "sringeri_points.csv"
    if lst.exists() and C.HAS_POINTS and pts.exists():
        L = pd.read_csv(lst, parse_dates=["date"])
        P = pd.read_csv(pts, parse_dates=["date"])[["point_id", "date", "Temp_Mean_C"]]
        m = L.merge(P, on=["point_id", "date"]).dropna(subset=["lst_day_mean_c", "Temp_Mean_C"])
        if len(m):
            fig, ax = plt.subplots(figsize=(5.5, 5))
            ax.scatter(m.Temp_Mean_C, m.lst_day_mean_c, s=8, alpha=0.4, color=S.SENSOR_COLORS["S3 LST"])
            lim = [min(m.Temp_Mean_C.min(), m.lst_day_mean_c.min()), max(m.Temp_Mean_C.max(), m.lst_day_mean_c.max())]
            ax.plot(lim, lim, color=S.MUTED, lw=1, label="1:1")
            from .comparison import agreement_stats
            st = agreement_stats(m.Temp_Mean_C.values, m.lst_day_mean_c.values)
            ax.set_xlabel("ERA5 daily mean air temperature (deg C)")
            ax.set_ylabel("SLSTR daytime LST (deg C)")
            ax.set_title(f"LST vs ERA5 air temperature: r {st['pearson_r']:.2f}, bias {st['bias']:+.1f} C, "
                         f"n {st['n']}", loc="left", fontsize=10)
            ax.legend(loc="upper left")
            out.append(_save(fig, out_dir, "eda_lst_vs_era5",
                             "Skin temperature at ~10:00 vs 2 m daily mean air temperature: a positive bias is expected."))
        g = L.groupby("date").lst_day_mean_c
        fig, ax, _ = with_rain_strip(rain=_rain())
        med = g.median().reindex(MONTHS)
        ax.fill_between(MONTHS, g.quantile(0.25).reindex(MONTHS), g.quantile(0.75).reindex(MONTHS),
                        color=S.SENSOR_COLORS["S3 LST"], alpha=0.2, lw=0)
        ax.plot(MONTHS, med.values, color=S.SENSOR_COLORS["S3 LST"], marker="o", ms=4, label="daytime LST, median and IQR")
        ax.set_ylabel("LST (deg C)")
        ax.set_title(f"Monthly daytime LST at the sample points, {C.TALUK_NAME}", loc="left")
        ax.legend(loc="lower left")
        out.append(_save(fig, out_dir, "eda_lst_monthly_timeseries",
                         "Gaps: months with no clear daytime overpass (monsoon cloud) or no Sentinel-3 item."))
    return out


# ----------------------------------------------------------------------------- experiments
def experiment_figures(variant: str) -> list[Path]:
    S.apply()
    out = []
    fdir = C.variant_dir(variant, "figures")
    tdir = C.variant_dir(variant, "tables")
    base_t = C.variant_dir("baseline", "tables")
    if (tdir / "classification_metrics.csv").exists() and (base_t / "classification_metrics.csv").exists():
        b = pd.read_csv(base_t / "classification_metrics.csv").set_index("model")
        v = pd.read_csv(tdir / "classification_metrics.csv").set_index("model")
        metrics = ["Kappa", "F1_macro", "Recall_atrisk", "ROC_AUC"]
        models = [m for m in S.MODEL_ORDER if m in v.index]
        fig, axes = plt.subplots(1, len(metrics), figsize=(13, 3.6), sharey=False)
        for ax, met in zip(axes, metrics):
            for i, m in enumerate(models):
                for j, (tab, hatch, lab) in enumerate(((b, "", "S2 baseline"), (v, S.VARIANT_HATCH.get(variant, "//"),
                                                                                   variant))):
                    ax.bar(i * 3 + j, tab.loc[m, f"{met}_mean"], yerr=tab.loc[m, f"{met}_std"], width=0.9,
                           color=S.MODEL_COLORS[m], hatch=hatch, edgecolor="white", capsize=2,
                           label=lab if (i == 0 and ax is axes[0]) else None)
            ax.set_xticks([i * 3 + 0.5 for i in range(len(models))], models, fontsize=8)
            ax.set_title(met.replace("_", " "), loc="left")
        axes[0].legend(loc="lower left", fontsize=8)
        out.append(_save(fig, fdir, "clf_metric_comparison_ablation",
                         f"Mean +/- SD over {C.CV_REPEATS} distinct spatial repeats; plain = S2 baseline, hatched = "
                         f"'{variant}'. Proxy labels; descriptive."))
        from sklearn.metrics import roc_curve
        bo = pd.read_csv(base_t / "classification_oof_predictions.csv")
        vo = pd.read_csv(tdir / "classification_oof_predictions.csv")
        fig, axes = plt.subplots(1, len(models), figsize=(4 * len(models), 3.8))
        for ax, m in zip(np.atleast_1d(axes), models):
            for o, ls, lab in ((bo, "-", "S2 baseline"), (vo, "--", variant)):
                g = o[(o.model == m) & o.prob_atrisk.notna()]
                fpr, tpr, _ = roc_curve(g.y_true, g.prob_atrisk)
                ax.plot(fpr, tpr, ls=ls, color=S.MODEL_COLORS[m], label=lab)
            ax.plot([0, 1], [0, 1], color=S.MUTED, lw=0.8)
            ax.set_title(m, loc="left")
            ax.set_xlabel("false positive rate")
            ax.legend(loc="lower right", fontsize=8)
        np.atleast_1d(axes)[0].set_ylabel("true positive rate")
        out.append(_save(fig, fdir, "clf_roc_pr_ablation", "Pooled out-of-fold predictions over repeats."))
    pi = tdir / "classification_permutation_importance.csv"
    if pi.exists():
        imp = pd.read_csv(pi, index_col=0)
        col = "RandomForest" if "RandomForest" in imp else imp.columns[0]
        s = imp[col].sort_values(ascending=True).tail(15)
        new = [i.startswith(("s1_", "ds1_", "s3_", "ds3_", "lst_", "dlst_")) for i in s.index]
        fig, ax = plt.subplots(figsize=(7, 5))
        ax.barh(range(len(s)), s.values, color=[S.SENSOR_COLORS["S1"] if n else S.MUTED for n in new])
        ax.set_yticks(range(len(s)), s.index, fontsize=8)
        ax.set_title(f"Permutation importance, Random Forest, '{variant}'", loc="left")
        ax.set_xlabel("drop in macro F1")
        out.append(_save(fig, fdir, "clf_permutation_importance",
                         "Coloured bars: features from the added sensors; grey: Sentinel-2 and weather."))
    mt = tdir / "missingness_train_vs_test.csv"
    if mt.exists():
        m = pd.read_csv(mt).sort_values("missing_overall")
        fig, ax = plt.subplots(figsize=(7, max(2.5, 0.22 * len(m))))
        y = np.arange(len(m))
        ax.barh(y + 0.2, m.missing_train, height=0.4, color=S.SENSOR_COLORS["S2"], label="training folds")
        ax.barh(y - 0.2, m.missing_test, height=0.4, color=S.SENSOR_COLORS["S1"], label="test folds")
        ax.set_yticks(y, m.feature, fontsize=7)
        ax.set_xlabel("share of points missing")
        ax.set_title(f"Missing values of the added features, '{variant}'", loc="left")
        ax.legend(loc="lower right")
        out.append(_save(fig, fdir, "missingness_train_vs_test", "Imputed only inside each fold (median)."))
    ri = tdir / "plantation_rf_importance.csv"
    if ri.exists():
        s = pd.read_csv(ri, index_col=0)["importance"].sort_values().tail(15)
        new = [i.startswith(("s1", "s3_", "lst_")) for i in s.index]
        fig, ax = plt.subplots(figsize=(7, 5))
        ax.barh(range(len(s)), s.values, color=[S.SENSOR_COLORS["S1"] if n else S.SENSOR_COLORS["S2"] for n in new])
        ax.set_yticks(range(len(s)), s.index, fontsize=8)
        ax.set_title(f"Plantation Random Forest importance, '{variant}'", loc="left")
        out.append(_save(fig, fdir, "plant_rf_importance", "Impurity importance on the weak-label training sample."))
    pa = tdir / "plantation_acreage.csv"
    if pa.exists():
        a = pd.read_csv(pa)
        fig, ax = plt.subplots(figsize=(7, 3))
        ax.barh(a["class"], a["area_ha"], color=[C.LC_COLORS.get(c, S.MUTED) for c in a["class"]])
        for i, v in enumerate(a["area_ha"]):
            ax.text(v, i, f" {v:,.0f} ha", va="center", fontsize=8)
        ax.set_title(f"Final-map area by class, '{variant}', {C.TALUK_NAME}", loc="left")
        out.append(_save(fig, fdir, "plant_acreage", "Confidence-graded final map of this sensor set."))
    return out


def regression_grid_figure(out_dir: Path) -> Path | None:
    p = C.EXP_OUT / "tables" / "regression_ablation_grid.csv"
    if not p.exists():
        return None
    S.apply()
    g = pd.read_csv(p)
    g = g[g.model.isin(["RandomForest", "Persistence"])]
    order = [v for v in ("base", "gauge", "s1", "lst", "gauge_s1", "gauge_lst", "gauge_s1_lst") if v in set(g.variant)]
    fig, ax = plt.subplots(figsize=(8, 3.6))
    rf = g[g.model == "RandomForest"].set_index("variant").reindex(order)
    ax.bar(range(len(order)), rf.MAE, color=S.MODEL_COLORS["RandomForest"],
           hatch=None, edgecolor="white")
    for i, v in enumerate(rf.MAE):
        ax.text(i, v, f"{v:.4f}", ha="center", va="bottom", fontsize=8)
    pers = g[g.model == "Persistence"].MAE
    if len(pers):
        ax.axhline(pers.iloc[0], color=S.MUTED, ls="--", lw=1)
        ax.text(len(order) - 0.5, pers.iloc[0], " persistence", va="bottom", color=S.MUTED, fontsize=8)
    ax.set_xticks(range(len(order)), [o.replace("_", "+") for o in order])
    ax.set_ylabel("MAE, next-month NDRE (2025 hold-out)")
    ax.set_title(f"Next-month NDRE regression: added month-t predictors, {C.TALUK_NAME}", loc="left")
    return _save(fig, out_dir, "reg_ablation_grid", "Random Forest; identical rows and models for every variant; "
                                                       "predictors joined on the origin month only.")


# ----------------------------------------------------------------------------- comparison
def comparison_figures(out_dir: Path) -> list[Path]:
    S.apply()
    out = []
    tdir = C.CMP_OUT / "tables"
    rain = _rain()
    # availability timeline
    series = {}
    s2 = C.TABLES / "monthly_raster_summary.csv"
    if s2.exists():
        t = pd.read_csv(s2, parse_dates=["date"]).set_index("date")
        series["S2"] = (t.valid_fraction * 100).reindex(MONTHS)
    pm = C.IMAGERY / "s1_points_monthly.csv"
    if pm.exists():
        t = pd.read_csv(pm, parse_dates=["date"])
        series["S1"] = (t.groupby("date").n_scenes.max().reindex(MONTHS) > 0) * 100.0
    lst = C.IMAGERY / "s3_lst_points_monthly.csv"
    if lst.exists():
        t = pd.read_csv(lst, parse_dates=["date"])
        series["S3 LST"] = (t.groupby("date").lst_day_mean_c.apply(lambda v: v.notna().mean()) * 100).reindex(MONTHS)
    if series:
        fig, ax, _ = with_rain_strip(rain=rain)
        for name, s in series.items():
            ax.plot(MONTHS, s.values, marker="o", ms=4, color=S.SENSOR_COLORS[name], label=name)
            last = s.dropna()
            if len(last):
                ax.annotate(name, (last.index[-1], last.values[-1]), xytext=(5, 0), textcoords="offset points",
                            color=S.INK_2, fontsize=8)
        ax.set_ylabel("usable observations (%)")
        ax.set_ylim(-5, 105)
        ax.set_title(f"When each sensor can see the gardens, {C.TALUK_NAME}", loc="left")
        ax.legend(loc="lower left")
        out.append(_save(fig, out_dir, "cmp_availability_timeline",
                         "S2: clear share of the taluk in the monthly composite; S1: a scene exists; S3 LST: share of "
                         "sample points with a clear daytime value. Lower strip: rainfall."))
    m2 = tdir / "m2_spatial_fitness.csv"
    if m2.exists():
        t = pd.read_csv(m2)
        fig, ax = plt.subplots(figsize=(7, 3.4))
        colors = [S.SENSOR_COLORS["S2"], S.SENSOR_COLORS["S1"], S.SENSOR_COLORS["S3 SYN"], S.SENSOR_COLORS["S3 LST"]]
        ax.bar(range(len(t)), t.pure_cell_share * 100, color=colors[:len(t)])
        for i, (v, r) in enumerate(zip(t.pure_cell_share, t.resolution_m)):
            ax.text(i, v * 100, f"{v * 100:.0f}%", ha="center", va="bottom", fontsize=9)
        ax.set_xticks(range(len(t)), [f"{s}\n{r} m" for s, r in zip(t.sensor, t.resolution_m)], fontsize=8)
        ax.set_ylabel("cells >= 80% arecanut (%)")
        ax.set_title(f"How often a pixel is a pure arecanut garden, {C.TALUK_NAME}", loc="left")
        out.append(_save(fig, out_dir, "cmp_pure_pixel_share", "Among cells containing any arecanut in the "
                                                               "Sentinel-2 final map."))
    m3 = tdir / "m3_cross_sensor_consistency.csv"
    if m3.exists():
        t = pd.read_csv(m3)
        t = t[t.comparison.str.contains("S3 SYN|OTCI")]
        if len(t):
            from .comparison import _aggregate
            from .msmaps import read
            from .s3 import composite_path
            from .s3indices import index_path
            yr = C.FINAL_YEAR
            pairs = [(ix, C.IMAGERY / f"s2_{yr}_dry_{ix}.tif", index_path(yr, "dry", ix), ix) for ix in ("NDVI", "NDRE", "NDMI")]
            pairs = [p for p in pairs if p[1].exists() and p[2].exists()]
            if pairs:
                fig, axes = plt.subplots(1, len(pairs), figsize=(4.2 * len(pairs), 4))
                for ax, (ix, s2p, s3p, band) in zip(np.atleast_1d(axes), pairs):
                    f, fm = read(s2p)
                    c, cm = read(s3p, band)
                    a = _aggregate(f, fm, cm)
                    ok = np.isfinite(a) & np.isfinite(c)
                    ax.scatter(a[ok], c[ok], s=4, alpha=0.3, color=S.SENSOR_COLORS["S3 SYN"])
                    lo, hi = np.nanpercentile(np.r_[a[ok], c[ok]], [1, 99])
                    ax.plot([lo, hi], [lo, hi], color=S.MUTED, lw=1)
                    r = t[(t.comparison.str.contains(f"S3 SYN {ix}")) & (t.year == yr)]
                    if len(r):
                        r = r.iloc[0]
                        ax.set_title(f"{ix}: r {r.pearson_r:.2f}, RMSE {r.rmse:.3f}, bias {r.bias:+.3f}",
                                     loc="left", fontsize=9)
                    ax.set_xlabel(f"Sentinel-2 {ix} at 300 m")
                    ax.set_ylabel(f"Sentinel-3 {ix}")
                out.append(_save(fig, out_dir, "cmp_cross_sensor_scatter",
                                 f"Jan-Apr {yr}, cloud-free 300 m cells; grey line 1:1."))
    m4 = tdir / "m4_separability_features.csv"
    if m4.exists():
        t = pd.read_csv(m4)
        t = t.sort_values("jm", ascending=False).groupby("sensor").head(6)
        if len(t):
            piv = t.pivot_table(index="feature", columns="class_pair", values="jm")
            dv = t.pivot_table(index="feature", columns="class_pair", values="cohens_d")
            fig, ax = plt.subplots(figsize=(6, max(3, 0.28 * len(piv))))
            im = ax.imshow(piv.values, cmap=S.SEQ_BLUE, vmin=0, vmax=2, aspect="auto")
            for (r, c), v in np.ndenumerate(piv.values):
                d = dv.values[r, c]
                ax.text(c, r, f"JM {v:.2f}\nd {d:+.2f}", ha="center", va="center", fontsize=7,
                        color="white" if v > 1.2 else S.INK)
            ax.set_yticks(range(len(piv)), piv.index, fontsize=7)
            ax.set_xticks(range(len(piv.columns)), piv.columns, fontsize=8)
            ax.grid(False)
            ax.set_title("Class separability of the strongest features per sensor", loc="left")
            fig.colorbar(im, ax=ax, label="Jeffries-Matusita (0-2)")
            out.append(_save(fig, out_dir, "cmp_separability_heatmap",
                             "Gaussian JM and Cohen's d; YLD proxy classes derive from Sentinel-2, so S2 is favoured."))
    m5 = tdir / "m5_performance_by_sensor_set.csv"
    if m5.exists():
        t = pd.read_csv(m5)
        y = t[t.task.str.startswith("YLD") & t.model.eq("RandomForest")]
        if len(y):
            order = [v for v in ("baseline", "s1", "s3opt", "lst", "s1_lst", "all", "s1_only", "s3opt_only")
                     if v in set(y.sensor_set)]
            y = y.set_index("sensor_set").reindex(order)
            fig, ax = plt.subplots(figsize=(7.5, 0.45 * len(order) + 1.2))
            for i, (v, r) in enumerate(y.iterrows()):
                ax.errorbar(r.kappa_mean, i, xerr=r.kappa_sd, fmt="o", color=S.MODEL_COLORS["RandomForest"], capsize=3)
                if "delta_kappa_vs_s2" in y and pd.notna(r.get("delta_kappa_vs_s2")):
                    ax.text(r.kappa_mean + r.kappa_sd + 0.01, i,
                            f"delta {r.delta_kappa_vs_s2:+.3f} [{r.ci_low:+.2f}, {r.ci_high:+.2f}]",
                            va="center", fontsize=8, color=S.INK_2)
            ax.axvline(y.loc["baseline", "kappa_mean"] if "baseline" in y.index else 0, color=S.MUTED, ls="--", lw=1)
            ax.set_yticks(range(len(order)), order)
            ax.invert_yaxis()
            ax.set_xlabel("kappa (mean +/- SD over repeats); text: paired delta vs S2 and bootstrap 95% CI")
            ax.set_title(f"YLD classifier by sensor set (Random Forest), {C.TALUK_NAME}", loc="left")
            out.append(_save(fig, out_dir, "cmp_performance_by_sensor_set",
                             "Same points, folds, repeats and grids; proxy labels from Sentinel-2. Descriptive."))
            summ = tdir / "sensor_comparison_summary.csv"
            if summ.exists():
                s = pd.read_csv(summ)
                s = s[s.sensor.isin(["S2", "S1", "S3 SYN", "S3 LST"])]
                fig, ax = plt.subplots(figsize=(7, 4.2))
                for _, r in s.iterrows():
                    k = r.get("yld_rf_kappa_with_s2", np.nan)
                    av = r.get("months_with_obs_annual", np.nan)
                    if not np.isfinite(av):
                        continue
                    ax.scatter(r.nominal_resolution_m, av * 100, s=80 + 600 * max(0, k if np.isfinite(k) else 0),
                               color=S.SENSOR_COLORS[r.sensor], edgecolor="white", zorder=3)
                    ax.annotate(f"{r.sensor}\nkappa {k:.2f}" if np.isfinite(k) else r.sensor,
                                (r.nominal_resolution_m, av * 100), xytext=(8, 4), textcoords="offset points",
                                fontsize=8, color=S.INK_2)
                ax.set_xscale("log")
                ax.set_xlabel("nominal resolution (m, log)")
                ax.set_ylabel("months with a usable observation (%)")
                ax.set_title("Resolution vs availability vs YLD kappa (with S2)", loc="left")
                out.append(_save(fig, out_dir, "cmp_tradeoff", "Dot size: Random Forest kappa of S2 + that sensor."))
    return out


def rainfall_coverage_figure(coverage: pd.DataFrame, taluk: str, out_dir: Path, name: str | None = None) -> Path:
    """forecast_coverage_monsoon_<taluk>: usable forecasts and missing lag inputs per month."""
    S.apply()
    c = coverage.copy()
    c["date"] = pd.to_datetime(c["date"])
    fig, ax = plt.subplots(figsize=(10, 3.6))
    x = np.arange(len(c))
    colors = [S.SENSOR_COLORS["S2"] if obs else "#d03b3b" for obs in c.target_observed]
    ax.bar(x, c.missing_input_features, color=colors)
    for i, r in enumerate(c.itertuples()):
        ax.text(i, r.missing_input_features + 0.1, f"{r.months_since_observation:.0f} mo", ha="center", fontsize=7,
                color=S.INK_2)
    ax.set_xticks(x, [d.strftime("%b %y") for d in c.date], rotation=45, fontsize=8)
    ax.set_ylabel("missing lag inputs (of 9)")
    ax.set_title(f"Rainfall forecasts for the dry+monsoon fusion window, {taluk}", loc="left")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=S.SENSOR_COLORS["S2"], label="target month observed"),
                       Patch(color="#d03b3b", label="target month in the 2023 gauge gap")], loc="upper right")
    return _save(fig, out_dir, name or f"forecast_coverage_monsoon_{taluk.lower()}",
                 "Every forecast is fitted only on months before its target; text: months since the last observation.")
