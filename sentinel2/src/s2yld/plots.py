"""EDA, label and model-diagnostic figures (static PNG, 300 dpi)."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import precision_recall_curve, roc_curve

from . import config as C
from . import style as S
from .features import SPECTRAL

S.apply()


def _save(fig, name: str, out: Path | None = None) -> Path:
    out = out or C.FIGURES
    out.mkdir(parents=True, exist_ok=True)
    p = out / f"{name}.png"
    fig.savefig(p)
    plt.close(fig)
    return p


# ---------------------------------------------------------------- EDA
def availability_heatmap(df: pd.DataFrame) -> Path:
    months = pd.date_range(df.date.min(), df.date.max(), freq="MS")
    piv = (df.assign(ok=np.where(df.qa_contaminated, 0.5, 1.0))
           .pivot_table(index="point_id", columns="date", values="ok", aggfunc="max")
           .reindex(columns=months).fillna(0))
    fig, ax = plt.subplots(figsize=(12, 6.5))
    from matplotlib.colors import ListedColormap
    cmap = ListedColormap([S.GRID, "#f3a98a", "#256abf"])
    ax.imshow(piv.values, aspect="auto", cmap=cmap, vmin=0, vmax=1, interpolation="nearest")
    ax.set_xticks(range(len(months)))
    ax.set_xticklabels([m.strftime("%b\n%Y") if m.month == 1 else m.strftime("%b") for m in months], fontsize=7)
    ax.set_yticks([])
    ax.set_ylabel("100 sample points")
    ax.grid(False)
    ax.set_title("Observation availability by point and month (monsoon cloud gaps)")
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color="#256abf", label="Observed"), Patch(color="#f3a98a", label="Observed, flagged cloud/haze"),
                       Patch(color=S.GRID, label="Missing (cloud)")], loc="upper left", bbox_to_anchor=(1.0, 1.0))
    return _save(fig, "eda_availability_heatmap")


def _gap_spans(months: pd.DatetimeIndex, present: pd.Series):
    """Contiguous [start, end) spans of months with no data (present == 0/False), half-month padded."""
    half = pd.Timedelta(days=15)
    spans = []
    for m in months[~present.reindex(months).fillna(0).astype(bool).values]:
        lo, hi = m - half, m + pd.offsets.MonthBegin(1) - half
        if spans and lo <= spans[-1][1] + pd.Timedelta(days=1):
            spans[-1][1] = hi
        else:
            spans.append([lo, hi])
    return spans


MIN_POINTS_RELIABLE = 30  # months with fewer cloud-free points are shown as hollow, unconnected markers


def index_timeseries(df: pd.DataFrame, rain: pd.DataFrame | None = None) -> Path:
    """Monthly index medians/IQR with explicit gaps, plus calendar-complete rainfall.

    rain: table from weather.monthly_rainfall (ERA5 for every month + optional gauge). Falls back
    to the GEE weather columns, which are missing whenever there is no cloud-free observation."""
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    d = df[~df.qa_contaminated]
    months = pd.date_range(df.date.min(), df.date.max(), freq="MS")
    n = d.groupby("date").size().reindex(months).fillna(0).astype(int)
    empty = n.index[n == 0]
    thin = n.index[(n > 0) & (n < MIN_POINTS_RELIABLE)]
    ok = n >= MIN_POINTS_RELIABLE
    half = pd.Timedelta(days=15)

    fig, axes = plt.subplots(4, 1, figsize=(12, 11), sharex=True, gridspec_kw={"height_ratios": [1, 1, 1, 1]})
    spans = _gap_spans(months, n)  # contiguous empty months -> one band
    for ax in axes:
        for lo, hi in spans:
            ax.axvspan(lo, hi, color=S.GRID, alpha=0.9, lw=0, zorder=0)
    for ax, ix, col in zip(axes, ["NDVI", "NDRE", "NDMI"], S.SERIES):
        q = d.groupby("date")[ix].quantile([0.25, 0.5, 0.75]).unstack().reindex(months)
        qo = q.where(ok, np.nan)  # only well-sampled months are connected and shaded
        ax.fill_between(qo.index, qo[0.25], qo[0.75], color=col, alpha=0.18, linewidth=0)
        ax.plot(qo.index, qo[0.5], color=col, marker="o", markersize=4)
        ax.plot(thin, q.loc[thin, 0.5], linestyle="none", marker="o", markersize=7, markerfacecolor="white",
                markeredgecolor=col, markeredgewidth=1.6)
        for m in thin:
            ax.annotate(f"n={n[m]}", (m, q.loc[m, 0.5]), xytext=(0, -13), textcoords="offset points",
                        ha="center", fontsize=7.5, color=S.INK_2)
        ax.set_ylabel(ix)
        ax.margins(y=0.14)
        ax.set_title(f"{ix}: monthly median and interquartile range across sample points", fontsize=10)
    axes[0].legend(handles=[Patch(color=S.SERIES[0], alpha=0.18, label="IQR across points"),
                            Line2D([], [], color=S.SERIES[0], marker="o", markersize=4, label="Median"),
                            Line2D([], [], linestyle="none", marker="o", markersize=7, markerfacecolor="white",
                                   markeredgecolor=S.SERIES[0], markeredgewidth=1.6,
                                   label=f"Median from < {MIN_POINTS_RELIABLE} points (unreliable)"),
                            Patch(color=S.GRID, label="No cloud-free Sentinel-2 observation")],
                   loc="lower left", ncols=2, fontsize=8)

    ax = axes[3]
    if rain is not None:
        r = rain.reindex(months)
        ax.bar(r.index, r["era5_mm"], width=20, color=S.BLUE_RAMP[4], label="ERA5 reanalysis (mean of points)",
               zorder=2)
        _plot_gauge(ax, r)
        ax.set_title("Monthly total precipitation: ERA5 for every month (incl. cloud-gap months) and rain gauge",
                     fontsize=10)
        ax.legend(loc="upper left", fontsize=8)
        note = ("Grey bands: no cloud-free Sentinel-2 data that month (indices cannot be observed; rainfall is "
                "still shown).\nERA5 from the Open-Meteo archive at all sample points (r = 0.997 vs the GEE ERA5 "
                "values on overlapping months). Gauge: rainfall-analysis project (WRD-SMS); hollow = 0 mm reported "
                "while ERA5 > 50 mm (suspect).")
    else:
        rr = df.groupby("date")["Precip_Total_mm"].mean().reindex(months)
        ax.bar(rr.index, rr.values, width=20, color=S.BLUE_RAMP[4])
        ax.set_title("Monthly total precipitation (ERA5 via GEE; missing in cloud-gap months)", fontsize=10)
        note = "Grey bands: no cloud-free Sentinel-2 data; GEE carries no weather for those months."
    ax.set_ylabel("Rainfall (mm)")
    fig.suptitle(f"{C.TALUK_NAME} sample points: vegetation indices and rainfall, 2023-2025", x=0.01, ha="left",
                 fontweight="bold")
    fig.tight_layout()
    S.note(fig, note + " Flagged cloud/haze rows excluded.")
    return _save(fig, "eda_index_timeseries_rainfall")


def monthly_boxplots(df: pd.DataFrame) -> Path:
    """Index distribution per calendar month (all years pooled), with the observation count per month."""
    from matplotlib.patches import Patch
    d = df[~df.qa_contaminated]
    n = d.groupby("month").size().reindex(range(1, 13)).fillna(0).astype(int)
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.9), sharex=True)
    for ax, ix, col in zip(axes, ["NDVI", "NDRE", "NDMI"], S.SERIES):
        data = [d.loc[d.month == m, ix].values for m in range(1, 13)]
        bp = ax.boxplot(data, widths=0.6, patch_artist=True, showfliers=False,
                        medianprops={"color": S.INK, "linewidth": 1.5})
        for m, b in zip(range(1, 13), bp["boxes"]):
            if n[m] < MIN_POINTS_RELIABLE:
                b.set(facecolor="white", edgecolor=col, hatch="////", alpha=1.0)
            else:
                b.set(facecolor=col, alpha=0.35, edgecolor=col)
        ax.set_xticks(range(1, 13), ["J", "F", "M", "A", "M", "J", "J", "A", "S", "O", "N", "D"])
        ax.margins(y=0.12)
        lo = ax.get_ylim()[0]
        for m in range(1, 13):
            ax.text(m, lo, f"{n[m]}", ha="center", va="bottom", fontsize=7, color=S.INK_2)
        ax.set_title(f"{ix} by calendar month (2023-2025 pooled)")
    axes[0].legend(handles=[Patch(facecolor="white", edgecolor=S.INK_2, hatch="////",
                                  label=f"< {MIN_POINTS_RELIABLE} observations (unreliable)")],
                   loc="upper right", fontsize=8)
    fig.tight_layout()
    S.note(fig, "Numbers along the bottom: point-observations per calendar month across the three years. "
                "Monsoon months are thin because of cloud (e.g. July: 2023 only).")
    return _save(fig, "eda_monthly_boxplots")


def correlation_heatmap(X: pd.DataFrame, name: str = "eda_feature_correlation", title: str | None = None) -> Path:
    r = X.corr()
    fig, ax = plt.subplots(figsize=(10, 8.5))
    im = ax.imshow(r.values, cmap=S.DIVERGING.reversed(), vmin=-1, vmax=1)
    ax.set_xticks(range(len(r)), r.columns, rotation=90, fontsize=8)
    ax.set_yticks(range(len(r)), r.index, fontsize=8)
    ax.grid(False)
    hi = (np.abs(r.values) > C.CORR_THRESHOLD) & ~np.eye(len(r), dtype=bool)
    yy, xx = np.where(hi)
    ax.scatter(xx, yy, s=6, color=S.INK, marker=".", label=f"|r| > {C.CORR_THRESHOLD}")
    fig.colorbar(im, ax=ax, shrink=0.8, label="Pearson r")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.18))
    ax.set_title(title or "Correlation between bands and vegetation indices (point-months)")
    return _save(fig, name)


def ndre_vs_rain(df: pd.DataFrame) -> Path:
    d = df[~df.qa_contaminated]
    fig, ax = plt.subplots(figsize=(7, 5))
    ax.scatter(d["Precip_Total_mm"], d["NDRE"], s=10, alpha=0.35, color=S.SERIES[0], linewidths=0)
    ax.set_xscale("symlog", linthresh=10)
    ax.set_xlabel("Monthly precipitation (mm, symlog)")
    ax.set_ylabel("NDRE")
    r = d[["Precip_Total_mm", "NDRE"]].corr(method="spearman").iloc[0, 1]
    ax.set_title(f"NDRE vs rainfall (Spearman rho = {r:.2f})")
    S.note(fig, "Only months with a cloud-free observation can appear here (NDRE needs an image).")
    return _save(fig, "eda_ndre_vs_rainfall")


# ---------------------------------------------------------------- labels
def label_histogram(labels: pd.DataFrame, info: dict) -> Path:
    can = labels[labels["class"] != "Non-canopy"]
    fig, ax = plt.subplots(figsize=(9, 4.8))
    bins = np.linspace(can.dNDRE_adj.min(), can.dNDRE_adj.max(), 25)
    present = [c for c in C.CLASS_ORDER if (can["class"] == c).any()]
    ax.hist([can.loc[can["class"] == c, "dNDRE_adj"] for c in present], bins=bins, stacked=True,
            color=[C.CLASS_COLORS[c] for c in present], edgecolor=S.SURFACE, linewidth=1,
            label=[f"{c} (n={(can['class'] == c).sum()})" for c in present])
    top = ax.get_ylim()[1] * 1.12
    ax.set_ylim(0, top)
    for z, lab in ((C.Z_STRESSED, "z = -0.5"), (C.Z_SUSPECTED, "z = -1.5")):
        x = info["mu"] + z * info["sd"]
        ax.axvline(x, color=S.INK_2, linewidth=1)
        ax.text(x, top * 0.98, f"{lab} ", color=S.INK_2, fontsize=8, va="top", ha="right")
    ax.set_xlabel("Weather-adjusted NDRE change, 2023 to 2025 dry season")
    ax.set_ylabel("Points")
    ax.set_title("Derived risk classes from adjusted NDRE decline")
    ax.legend(loc="upper right")
    S.note(fig, C.PROXY_NOTE + ". Suspected points with an NDMI drop > 0.05 are reassigned to Stressed (drought-like).")
    return _save(fig, "labels_dndre_histogram")


# ---------------------------------------------------------------- classification
def confusion_matrices(cms: dict, repeats: int) -> Path:
    fig, axes = plt.subplots(1, len(cms), figsize=(4.6 * len(cms), 4.4))
    names = ["Healthy", "At-risk"]
    for ax, (model, cm) in zip(np.atleast_1d(axes), cms.items()):
        norm = cm / cm.sum(axis=1, keepdims=True)
        ax.imshow(norm, cmap=S.SEQ_BLUE, vmin=0, vmax=1)
        for i in range(2):
            for j in range(2):
                ax.text(j, i, f"{norm[i, j]:.0%}\n({cm[i, j] / repeats:.0f})", ha="center", va="center",
                        color="#ffffff" if norm[i, j] > 0.55 else S.INK, fontsize=10)
        ax.set_xticks([0, 1], names)
        ax.set_yticks([0, 1], names)
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Actual (proxy)")
        ax.grid(False)
        ax.set_title(model)
    fig.suptitle("Spatial-CV confusion matrices (row-normalised; mean count per repeat)", x=0.01, ha="left",
                 fontweight="bold")
    fig.tight_layout()
    return _save(fig, "clf_confusion_matrices")


def roc_pr_curves(oof: pd.DataFrame) -> Path:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.6))
    for model, g in oof.groupby("model"):
        g = g.dropna(subset=["prob_atrisk"])
        col = S.MODEL_COLORS[model]
        fpr, tpr, _ = roc_curve(g.y_true, g.prob_atrisk)
        a1.plot(fpr, tpr, color=col, label=model)
        p, r, _ = precision_recall_curve(g.y_true, g.prob_atrisk)
        a2.plot(r, p, color=col, label=model)
    a1.plot([0, 1], [0, 1], color=S.AXIS, linewidth=1)
    a1.set(xlabel="False positive rate", ylabel="True positive rate", title="ROC (pooled out-of-fold)")
    base = oof.groupby(["model", "repeat"]).y_true.mean().iloc[0]
    a2.axhline(base, color=S.AXIS, linewidth=1)
    a2.text(1, base, " prevalence", color=S.MUTED, fontsize=8, va="bottom", ha="right")
    a2.set(xlabel="Recall (At-risk)", ylabel="Precision", title="Precision-recall")
    a1.legend(loc="lower right")
    fig.tight_layout()
    return _save(fig, "clf_roc_pr")


def metric_bars(summary: pd.DataFrame) -> Path:
    metrics = ["OA", "Kappa", "F1_macro", "ROC_AUC"]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    models = [m for m in S.MODEL_ORDER if m in set(summary.model)]
    w = 0.8 / len(models)
    x = np.arange(len(metrics))
    for i, m in enumerate(models):
        row = summary.set_index("model").loc[m]
        vals = [row[f"{k}_mean"] for k in metrics]
        errs = [row[f"{k}_std"] for k in metrics]
        ax.bar(x + (i - (len(models) - 1) / 2) * w, vals, w * 0.92, yerr=errs, color=S.MODEL_COLORS[m],
               label=m, error_kw={"ecolor": S.INK_2, "elinewidth": 1, "capsize": 2})
    for t, lab, xi in ((C.TARGET_OA, "OA target 0.85", 0), (C.TARGET_KAPPA, "Kappa target 0.80", 1)):
        ax.hlines(t, xi - 0.45, xi + 0.45, color=S.INK, linewidth=1.2)
        ax.text(xi, t + 0.02, lab, ha="center", fontsize=8, color=S.INK_2)
    ax.set_xticks(x, ["Overall accuracy", "Cohen's kappa", "Macro F1", "ROC AUC"])
    ax.set_ylim(min(0, ax.get_ylim()[0]), 1.05)
    ax.set_title("Healthy vs At-risk classification, repeated spatial CV (mean +/- sd)")
    ax.legend(loc="upper left", bbox_to_anchor=(1, 1))
    S.note(fig, C.PROXY_NOTE + ".")
    return _save(fig, "clf_metric_comparison")


def importance_plot(series: pd.Series, title: str, name: str, color=S.SERIES[0], top: int = 15) -> Path:
    s = series.sort_values(ascending=True).tail(top)
    fig, ax = plt.subplots(figsize=(8, 0.32 * len(s) + 1.4))
    ax.barh(s.index, s.values, color=color, height=0.65)
    ax.axvline(0, color=S.AXIS, linewidth=1)
    ax.set_title(title)
    ax.grid(axis="y", visible=False)
    return _save(fig, name)


def permutation_panel(perm: pd.DataFrame, top: int = 12) -> Path:
    used = perm[(perm.abs() > 1e-9).any(axis=1)]
    dropped = len(perm) - len(used)
    order = used.mean(axis=1).sort_values().tail(top).index
    fig, ax = plt.subplots(figsize=(9, 0.42 * len(order) + 1.7))
    y = np.arange(len(order))
    models = [m for m in S.MODEL_ORDER if m in perm.columns]
    h = 0.8 / len(models)
    for i, m in enumerate(models):
        ax.barh(y + (i - (len(models) - 1) / 2) * h, used.loc[order, m], h * 0.9, color=S.MODEL_COLORS[m], label=m)
    ax.set_yticks(y, order)
    ax.axvline(0, color=S.AXIS, linewidth=1)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Drop in macro F1 when permuted")
    ax.set_title("Permutation importance (final models, all labelled points)")
    ax.legend(loc="lower right")
    S.note(fig, f"Shows the {len(order)} most important features with a non-zero effect in any model; "
                f"{dropped} of {len(perm)} features had zero effect (removed by the correlation filter or not in "
                "the top-8 selection) and are omitted.")
    return _save(fig, "clf_permutation_importance")


# ---------------------------------------------------------------- regression
def regression_scatter(pred: pd.DataFrame, models=("RandomForest", "SVR", "AdaBoost")) -> Path:
    fig, axes = plt.subplots(1, len(models), figsize=(5 * len(models), 4.8), sharex=True, sharey=True)
    lo, hi = pred.target_NDRE.min(), pred.target_NDRE.max()
    for ax, m in zip(axes, models):
        ax.scatter(pred.target_NDRE, pred[m], s=10, alpha=0.45, color=S.MODEL_COLORS[m], linewidths=0)
        ax.plot([lo, hi], [lo, hi], color=S.INK_2, linewidth=1)
        mae = (pred[m] - pred.target_NDRE).abs().mean()
        ax.set_title(f"{m}  (MAE {mae:.4f})")
        ax.set_xlabel("Observed next-month NDRE")
    axes[0].set_ylabel("Predicted")
    fig.suptitle("Next-month NDRE: 2025 hold-out", x=0.01, ha="left", fontweight="bold")
    fig.tight_layout()
    return _save(fig, "reg_actual_vs_predicted")


def regression_residuals(pred: pd.DataFrame, models=("RandomForest", "SVR", "AdaBoost", "Persistence")) -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.6))
    data = [pred[m] - pred.target_NDRE for m in models]
    bp = ax.boxplot(data, widths=0.55, patch_artist=True, showfliers=False,
                    medianprops={"color": S.INK, "linewidth": 1.5})
    for b, m in zip(bp["boxes"], models):
        b.set(facecolor=S.MODEL_COLORS[m], alpha=0.45, edgecolor=S.MODEL_COLORS[m])
    ax.set_xticks(range(1, len(models) + 1), models)
    ax.axhline(0, color=S.INK_2, linewidth=1)
    ax.set_ylabel("Predicted - observed NDRE")
    ax.set_title("Residual distribution, 2025 hold-out")
    return _save(fig, "reg_residuals")


def regression_timeseries(pred: pd.DataFrame, models=("RandomForest", "SVR", "AdaBoost", "Persistence")) -> Path:
    """Hold-out means per target month on a full monthly calendar: lines break where there are no targets."""
    from matplotlib.patches import Patch
    g = pred.groupby("target_date")
    n = g.size()
    months = pd.date_range(f"{pd.Timestamp(n.index.min()).year}-01-01", f"{pd.Timestamp(n.index.max()).year}-12-01",
                           freq="MS")
    fig, ax = plt.subplots(figsize=(11, 4.8))
    for lo, hi in _gap_spans(months, n):
        ax.axvspan(lo, hi, color=S.GRID, alpha=0.9, lw=0, zorder=0)
    obs = g.target_NDRE.mean().reindex(months)
    ax.plot(obs.index, obs.values, color=S.INK, marker="o", markersize=5, label="Observed")
    for m in models:
        s_ = g[m].mean().reindex(months)
        ls = "--" if m == "Persistence" else "-"
        ax.plot(s_.index, s_.values, color=S.MODEL_COLORS[m], linestyle=ls, marker="o", markersize=4, label=m,
                linewidth=1.6)
    for d_, k in n.items():
        ax.annotate(f"n={k}", (d_, obs[d_]), xytext=(0, 8), textcoords="offset points", ha="center", fontsize=7,
                    color=S.INK_2)
    ax.set_ylabel("Mean NDRE across points")
    ax.set_title("2025 hold-out: observed vs predicted mean NDRE by target month")
    h, l_ = ax.get_legend_handles_labels()
    ax.legend(h + [Patch(color=S.GRID, label="No target observations (cloud)")], l_ + ["No target observations (cloud)"],
              loc="upper left", bbox_to_anchor=(1, 1))
    S.note(fig, "Targets are the next cloud-free observation of each point within two months; Jan 2025 has no target "
                "because its origin month (Dec 2024) is in the training period, and Jun-Oct 2025 have no observations.")
    return _save(fig, "reg_holdout_timeseries")


def regression_metric_bars(metrics: pd.DataFrame) -> Path:
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.2))
    m = metrics.set_index("model")
    order = [k for k in S.MODEL_ORDER if k in m.index]
    for ax, k in zip(axes, ["MAE", "RMSE"]):
        ax.bar(order, m.loc[order, k], color=[S.MODEL_COLORS[o] for o in order], width=0.6)
        for i, o in enumerate(order):
            ax.text(i, m.loc[o, k], f"{m.loc[o, k]:.4f}", ha="center", va="bottom", fontsize=8, color=S.INK_2)
        ax.set_title(f"{k} (lower is better)")
        ax.grid(axis="x", visible=False)
    fig.tight_layout()
    return _save(fig, "reg_metric_comparison")


def run_plots(df, X_clf, labels, label_info, clf, reg) -> list[Path]:
    try:
        from .weather import monthly_rainfall
        rain, _ = monthly_rainfall(df)
    except Exception as exc:  # network unavailable: fall back to GEE weather (gappy)
        print(f"  complete rainfall unavailable ({exc!s:.80}); using GEE weather only", flush=True)
        rain = None
    out = [availability_heatmap(df), index_timeseries(df, rain), monthly_boxplots(df),
           correlation_heatmap(df.loc[~df.qa_contaminated, SPECTRAL]), ndre_vs_rain(df),
           label_histogram(labels, label_info)]
    out += [confusion_matrices(clf["confusion"], C.CV_REPEATS), roc_pr_curves(clf["oof"]),
            metric_bars(clf["summary"]),
            importance_plot(clf["rf_selected"], "Random Forest importance (features kept by the selection funnel)",
                            "clf_rf_importance"),
            permutation_panel(clf["permutation"])]
    out += [regression_scatter(reg["predictions"]), regression_residuals(reg["predictions"]),
            regression_timeseries(reg["predictions"]), regression_metric_bars(reg["metrics"]),
            importance_plot(reg["rf_importance"], "Random Forest importance: next-month NDRE", "reg_rf_importance")]
    return out


# ---------------------------------------------------------------- rainfall (any AOI)
SUSPECT_ZERO_ERA5_MM = 50.0  # gauge reports 0 mm while ERA5 has more than this -> flagged as suspect


def _plot_gauge(ax, r: pd.DataFrame):
    if "gauge_wrd_sms_mm" not in r or not r["gauge_wrd_sms_mm"].notna().any():
        return 0
    gz = r["gauge_wrd_sms_mm"]
    suspect = (gz == 0) & (r["era5_mm"] > SUSPECT_ZERO_ERA5_MM)
    good = gz.notna() & ~suspect
    ax.plot(gz.index[good], gz[good], linestyle="none", marker="D", markersize=5.5, color=S.SERIES[1],
            markeredgecolor="white", markeredgewidth=0.6, label=f"WRD-SMS rain gauge, {C.TALUK_NAME}", zorder=3)
    if suspect.any():
        ax.plot(gz.index[suspect], gz[suspect], linestyle="none", marker="D", markersize=6, markerfacecolor="white",
                markeredgecolor=S.SERIES[1], markeredgewidth=1.4,
                label=f"Gauge 0 mm while ERA5 > {SUSPECT_ZERO_ERA5_MM:g} mm (suspect, likely unreported)", zorder=3)
    return int(suspect.sum())


def rainfall_figure(rain: pd.DataFrame) -> Path:
    """Calendar-complete monthly rainfall for the taluk (ERA5 grid mean + gauge)."""
    fig, ax = plt.subplots(figsize=(12, 4.6))
    ax.bar(rain.index, rain["era5_mm"], width=20, color=S.BLUE_RAMP[4],
           label=f"ERA5 reanalysis (mean of {int(rain['n_grid_points'].iloc[0])} points in the taluk)"
           if "n_grid_points" in rain else "ERA5 reanalysis", zorder=2)
    n_sus = _plot_gauge(ax, rain)
    ax.set_ylabel("Rainfall (mm)")
    ax.set_title(f"{C.TALUK_NAME} taluk: monthly rainfall, 2023-2025 (all 36 months)")
    ax.legend(loc="upper left", fontsize=8)
    suspect_txt = ""
    if n_sus:
        suspect_txt = f" and the {n_sus} suspect zero {'months are' if n_sus > 1 else 'month is'} hollow"
    S.note(fig, "ERA5 from the Open-Meteo archive. Gauge from the rainfall-analysis project (WRD-SMS); missing "
                f"months are blank{suspect_txt}.")
    return _save(fig, "eda_rainfall_monthly")


# ---------------------------------------------------------------- plantation diagnostics (any AOI)
def plantation_confusions(train: dict) -> Path:
    labs = [C.LC_CLASSES[i - 1] for i in train["labels"]]
    short = {"Arecanut": "Areca", "Forest & other tree crops": "Forest/trees", "Other vegetation": "Other veg",
             "Non-vegetation": "Non-veg"}
    cms = train["confusion"]
    fig, axes = plt.subplots(1, len(cms), figsize=(5.0 * len(cms), 4.8))
    for ax, (model, cm) in zip(np.atleast_1d(axes), cms.items()):
        norm = cm / cm.sum(axis=1, keepdims=True)
        ax.imshow(norm, cmap=S.SEQ_BLUE, vmin=0, vmax=1)
        for i in range(len(labs)):
            for j in range(len(labs)):
                ax.text(j, i, f"{norm[i, j]:.0%}", ha="center", va="center", fontsize=9,
                        color="#ffffff" if norm[i, j] > 0.55 else S.INK)
        ax.set_xticks(range(len(labs)), [short[l_] for l_ in labs], rotation=30, ha="right")
        ax.set_yticks(range(len(labs)), [short[l_] for l_ in labs])
        ax.set_xlabel("Predicted")
        ax.set_ylabel("Weak label (rules)")
        ax.grid(False)
        ax.set_title(model)
    fig.suptitle(f"{C.TALUK_NAME}: plantation models vs weak labels (spatial CV over 1 km blocks, row-normalised)",
                 x=0.01, ha="left", fontweight="bold")
    fig.tight_layout()
    S.note(fig, "Rule agreement, not accuracy: the reference is the automatic weak labels. Accuracy needs the "
                "labelling-kit reference points.")
    return _save(fig, "plant_rule_agreement_confusion")


def plantation_acreage_figure(area: pd.DataFrame, conf: pd.DataFrame, taluk_ha: float) -> Path:
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 4.8), gridspec_kw={"width_ratios": [1.15, 1]})
    final = area[area["map"].str.startswith("Final")].set_index("class")["area_ha"].reindex(C.LC_CLASSES)
    a1.barh(final.index[::-1], final.values[::-1], color=[C.LC_COLORS[c] for c in final.index[::-1]], height=0.6)
    for y, v in enumerate(final.values[::-1]):
        a1.text(v, y, f" {v:,.0f} ha ({100 * v / taluk_ha:.0f}%)", va="center", fontsize=8.5, color=S.INK_2)
    a1.set_xlim(0, final.max() * 1.35)
    a1.set_xlabel("Area (ha)")
    a1.set_title("Final land-cover map (RF, confidence-graded)")
    a1.grid(axis="y", visible=False)
    c = conf.set_index("level")["area_ha"]
    hi, mod, pos = (c.get(C.ARECA_CONF[k], 0) for k in (3, 2, 1))
    models = area[area["map"].str.contains("argmax")]
    rows = [("High only", hi), ("High + Moderate (published)", hi + mod), ("High + Moderate + Possible", hi + mod + pos)]
    rows += [(m.replace(" argmax (unconstrained)", " argmax"),
              float(models[(models["map"] == m) & (models["class"] == "Arecanut")]["area_ha"].iloc[0]))
             for m in models["map"].unique()]
    labels_, vals = zip(*rows)
    cols = ["#8c2d04", "#c8662b", "#f3c9a8"] + [S.MUTED] * (len(rows) - 3)
    a2.barh(range(len(rows))[::-1], vals, color=cols, height=0.6)
    a2.set_yticks(range(len(rows))[::-1], labels_)
    for y, v in zip(range(len(rows))[::-1], vals):
        a2.text(v, y, f" {v:,.0f}", va="center", fontsize=8.5, color=S.INK_2)
    a2.set_xlim(0, max(vals) * 1.25)
    a2.set_xlabel("Arecanut area (ha)")
    a2.set_title("Arecanut area by confidence level and model")
    a2.grid(axis="y", visible=False)
    from matplotlib.ticker import FuncFormatter
    for a in (a1, a2):
        a.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1000:g}k" if v else "0"))
    fig.suptitle(f"{C.TALUK_NAME}: acreage statistics ({taluk_ha:,.0f} ha taluk)", x=0.01, ha="left",
                 fontweight="bold")
    fig.tight_layout()
    S.note(fig, "Unvalidated first pass: the spread between bars is the uncertainty that the labelling-kit "
                "accuracy assessment resolves.")
    return _save(fig, "plant_acreage")


def plantation_signatures(samples: pd.DataFrame, dry_path, post_path) -> Path:
    """Median and IQR of key indices per weak-label class, dry season vs post-monsoon."""
    from .imagery import read_stack
    from .indices import raster_indices
    ds, _ = read_stack(dry_path)
    dp, _ = read_stack(post_path)
    r, c_ = samples["row"].values, samples["col"].values
    vals = {}
    for tag, d in (("Jan-Apr", ds), ("Oct-Dec", dp)):
        px = {b: d[b].values[r, c_] for b in C.S2_BANDS}
        ix = raster_indices(px)
        for k in ("NDVI", "NDRE", "NDMI", "PSRI"):
            vals[(k, tag)] = np.asarray(ix[k])
    df = pd.DataFrame({f"{k}|{t}": v for (k, t), v in vals.items()})
    df["cls"] = [C.LC_CLASSES[i - 1] for i in samples["cls"].values]
    fig, axes = plt.subplots(1, 4, figsize=(15, 4.4))
    x = np.arange(2)
    for ax, k in zip(axes, ("NDVI", "NDRE", "NDMI", "PSRI")):
        for i, cls in enumerate(C.LC_CLASSES):
            g = df[df["cls"] == cls]
            if g.empty:
                continue
            q = np.array([[g[f"{k}|{t}"].quantile(p) for t in ("Jan-Apr", "Oct-Dec")] for p in (0.25, 0.5, 0.75)])
            off = (i - 1.5) * 0.08
            ax.errorbar(x + off, q[1], yerr=[q[1] - q[0], q[2] - q[1]], color=C.LC_COLORS[cls], marker="o",
                        markersize=5, capsize=2, linewidth=1.6, label=cls)
        ax.set_xticks(x, ["Jan-Apr (dry)", "Oct-Dec (post-monsoon)"])
        ax.set_xlim(-0.4, 1.4)
        ax.set_title(k)
    h, l_ = axes[0].get_legend_handles_labels()
    fig.legend(h, l_, loc="lower center", ncols=len(l_), fontsize=9, bbox_to_anchor=(0.5, -0.02))
    fig.suptitle(f"{C.TALUK_NAME}: seasonal index signatures of the weak-label classes (median and IQR)",
                 x=0.01, ha="left", fontweight="bold")
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    S.note(fig, f"{len(df):,} training pixels. Arecanut is selected as evergreen (high NDVI in both seasons); "
                "the overlap with 'Forest & other tree crops' is why their rule agreement is lowest.")
    return _save(fig, "plant_class_signatures")


def run_plantation_plots(pl: dict) -> list[Path]:
    out = [plantation_confusions(pl["train"]),
           plantation_acreage_figure(pl["area_table"], pl["conf_table"], pl["taluk_ha"]),
           importance_plot(pl["train"]["rf_importance"], f"{C.TALUK_NAME}: Random Forest importance, plantation model",
                           "plant_rf_importance", top=20)]
    dry = C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif"
    post = C.IMAGERY / f"s2_{C.PLANTATION_YEAR - 1}_post.tif"
    if dry.exists() and post.exists():
        out.append(plantation_signatures(pl["samples"], dry, post))
    return out
