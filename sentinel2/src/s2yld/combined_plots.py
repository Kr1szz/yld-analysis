"""Figures for the combined rainfall + YLD experiment (outputs/combined/<aoi>/figures/).

Every figure is drawn from the CSV tables the training run saves, so ``run_combined.py figures`` can
redraw them for an existing run without retraining.
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score, roc_curve

from . import style as S

S.apply()

VARIANT_COLORS = {"satellite_baseline": S.MUTED, "rainfall_fused": S.SERIES[0]}
VARIANT_LABELS = {"satellite_baseline": "Satellite only", "rainfall_fused": "Satellite + rainfall forecast"}
MODELS = ["RandomForest", "SVM", "AdaBoost"]


def _save(fig, folder: Path, name: str) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def metric_comparison(metrics: pd.DataFrame, folder: Path) -> Path:
    """Baseline vs fused held-out scores for each classifier family."""
    panels = [("Kappa_mean", "Cohen's κ"), ("F1_macro_mean", "Macro F1"),
              ("Recall_atrisk_mean", "At-risk recall"), ("ROC_AUC_mean", "ROC AUC")]
    models = [m for m in MODELS if m in set(metrics.model)]
    fig, axes = plt.subplots(1, len(panels), figsize=(13, 3.6), sharey=False)
    x = np.arange(len(models))
    for ax, (col, title) in zip(axes, panels):
        for i, variant in enumerate(VARIANT_COLORS):
            vals = metrics[metrics.variant.eq(variant)].set_index("model").reindex(models)[col]
            bars = ax.bar(x + (i - 0.5) * 0.38, vals, 0.36, color=VARIANT_COLORS[variant],
                          label=VARIANT_LABELS[variant])
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, max(v, 0) + 0.015, f"{v:.2f}", ha="center",
                        va="bottom", fontsize=7.5, color=S.INK_2)
        ax.axhline(0, color=S.AXIS, lw=0.8)
        ax.set_xticks(x, models)
        ax.set_title(title)
        ax.set_ylim(min(-0.15, ax.get_ylim()[0]), 1.0)
    axes[0].legend(loc="upper left", fontsize=8)
    fig.suptitle("Held-out spatial CV: does adding rainfall forecasts help the YLD classifiers?",
                 x=0.01, ha="left", fontsize=12, fontweight="bold")
    fig.tight_layout()
    S.note(fig, "Same points, same geographic folds and grids for both variants. Labels are proxies "
                "(weather-adjusted NDRE decline 2023→2025), not field diagnoses.")
    return _save(fig, folder, "metric_comparison")


def roc_curves(oof: pd.DataFrame, folder: Path) -> Path:
    """Out-of-fold ROC curves, baseline vs fused, one panel per classifier."""
    models = [m for m in MODELS if m in set(oof.model)]
    fig, axes = plt.subplots(1, len(models), figsize=(4.2 * len(models), 4.0))
    for ax, model in zip(np.atleast_1d(axes), models):
        for variant, color in VARIANT_COLORS.items():
            d = oof[oof.model.eq(model) & oof.variant.eq(variant)].dropna(subset=["prob_atrisk"])
            if d.y_true.nunique() < 2:
                continue
            fpr, tpr, _ = roc_curve(d.y_true, d.prob_atrisk)
            auc = roc_auc_score(d.y_true, d.prob_atrisk)
            ax.plot(fpr, tpr, color=color, label=f"{VARIANT_LABELS[variant]} (AUC {auc:.2f})")
        ax.plot([0, 1], [0, 1], ls="--", color=S.AXIS, lw=1)
        ax.set(title=model, xlabel="False-positive rate", ylabel="True-positive rate", xlim=(0, 1), ylim=(0, 1.01))
        ax.legend(loc="lower right", fontsize=7.5)
    fig.tight_layout()
    S.note(fig, "Out-of-fold probabilities: every point is scored by a model that never saw its geographic group.")
    return _save(fig, folder, "roc_baseline_vs_fused")


def rainfall_forecasts(observed: pd.DataFrame, forecasts: pd.DataFrame, folder: Path,
                       location: str = "Sringeri", observed_label: str = "Observed WRD-SMS rainfall") -> Path:
    """Observed rainfall with the cutoff-respecting forecasts the classifiers receive."""
    obs = observed[observed.location.eq(location)].copy()
    obs["date"] = pd.to_datetime(obs.date)
    f = forecasts.assign(date=pd.to_datetime(forecasts.date))
    end = max(pd.Timestamp("2024-12-01"), f.date.max())
    obs = obs[(obs.date >= "2022-01-01") & (obs.date <= end)]
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.bar(obs.date, obs.rainfall, width=22, color=S.BLUE_RAMP[1], label=observed_label)
    missing = obs[obs.rainfall.isna()]
    if len(missing):
        ax.axvspan(missing.date.min() - pd.Timedelta(days=12), missing.date.max() + pd.Timedelta(days=12),
                   color=S.GRID, alpha=0.6, lw=0, label="Gauge gap (no observations)")
    ax.plot(f.date, f.predicted_rainfall_mm, "o", color=S.SERIES[1], ms=7,
            label="One-month-ahead forecast used as a feature")
    for _, r in f.iterrows():
        ax.annotate(f"{r.months_since_observation:.0f} mo", (r.date, r.predicted_rainfall_mm),
                    textcoords="offset points", xytext=(0, 8), ha="center", fontsize=7, color=S.INK_2)
    ax.set(title=f"Rainfall stage: forecasts feeding the YLD classifiers ({location})",
           ylabel="Monthly rainfall (mm)")
    ax.legend(loc="upper left", ncol=3)
    fig.tight_layout()
    S.note(fig, "Each forecast is fitted only on observations before its target month; labels show months since "
                "the latest observation (the Jan 2024 forecast follows the Apr-Dec 2023 gap).")
    return _save(fig, folder, "rainfall_forecasts")


def rain_cov_by_class(features: pd.DataFrame, labels: pd.DataFrame, folder: Path) -> Path:
    """Distribution of the six rainfall-interaction features for Healthy vs At-risk points."""
    cols = [c for c in features.columns if c.startswith("rain_cov_")]
    d = features[["point_id", *cols]].merge(labels[["point_id", "class"]], on="point_id")
    d["group"] = np.where(d["class"].eq("Healthy"), "Healthy", "At-risk")
    nrow = max(2, int(np.ceil(len(cols) / 3)))  # six published features -> 2 x 3; more for sensor variants
    fig, axes = plt.subplots(nrow, 3, figsize=(12, 3 * nrow), sharey=False)
    for ax in axes.ravel()[len(cols):]:
        ax.set_visible(False)
    for ax, col in zip(axes.ravel(), sorted(cols, key=lambda c: (c[-4:], c))):
        data = [d.loc[d.group.eq(g), col].dropna() for g in ("Healthy", "At-risk")]
        bp = ax.boxplot(data, tick_labels=["Healthy", "At-risk"], widths=0.5, patch_artist=True,
                        medianprops={"color": S.INK}, flierprops={"markersize": 3})
        for patch, color in zip(bp["boxes"], (S.SERIES[2], S.SERIES[1])):
            patch.set_facecolor(color)
            patch.set_alpha(0.55)
        ax.set_title(col.replace("rain_cov_", "").replace("_", " · "), fontsize=10)
        ax.axhline(0, color=S.AXIS, lw=0.8)
    fig.suptitle("Fusion features: covariance of each vegetation index with forecast rainfall (Jan–Apr)",
                 x=0.01, ha="left", fontsize=12, fontweight="bold")
    fig.tight_layout()
    S.note(fig, "rain_cov = mean((index − mean index) × (forecast mm − mean forecast mm) / 100) over Jan–Apr; "
                "at least three valid months required.")
    return _save(fig, folder, "rain_cov_by_class")


def draw_all(output: Path, observed: pd.DataFrame) -> list[Path]:
    """Redraw every combined-experiment figure from the tables of a finished run."""
    tables, figures = output / "tables", output / "figures"
    metrics = pd.read_csv(tables / "classification_comparison.csv")
    oof = pd.read_csv(tables / "oof_predictions.csv")
    forecasts = pd.read_csv(tables / "rainfall_forecasts.csv")
    features = pd.read_csv(tables / "combined_features.csv")
    labels = pd.read_csv(tables / "labels.csv")
    label = "Observed WRD-SMS rainfall"
    meta_p = output / "models" / "metadata.json"
    if meta_p.exists():
        import json
        if json.loads(meta_p.read_text()).get("rain_source") == "era5":
            label = "Taluk-mean ERA5 rainfall (rain source of this variant)"
    out = [metric_comparison(metrics, figures), roc_curves(oof, figures),
           rainfall_forecasts(observed, forecasts, figures, observed_label=label),
           rain_cov_by_class(features, labels, figures)]
    cov = tables / "forecast_coverage.csv"
    if cov.exists():  # multi-sensor variants: usable forecasts and missing lag inputs per month
        from .msfigures import rainfall_coverage_figure
        out.append(rainfall_coverage_figure(pd.read_csv(cov), "Sringeri", figures, name="forecast_coverage"))
    return out
