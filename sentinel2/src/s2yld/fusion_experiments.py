"""Robustness and significance of the rainfall–satellite fusion gain.

Writes ``outputs/combined/<aoi>/experiments/``. Every variant uses the same labelled points, the same
seeded geographic folds (``models.spatial_folds``: repeat ``r`` is the r-th distinct block allocation) and the same parameter grids as
the headline experiment; only the rainfall series behind the six ``rain_cov`` features changes:

* ``forecast``        the cutoff-respecting one-month-ahead forecasts (the real result)
* ``era5_filled``     forecasts whose input history has gauge gaps filled with taluk-mean ERA5
* ``observed_oracle`` same-month observed gauge rainfall (upper bound; not deployable)
* ``shuffled_k``      the forecast values permuted across months (negative control)

Statistics: per-repeat deltas against the satellite baseline, a point bootstrap of the delta, an exact
McNemar test on majority-vote predictions, and a permutation p-value against the shuffled controls.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import binomtest

from rainfall_analysis.model.core import TARGET
from rainfall_analysis.model.forecast import forecast_months

from . import config as C
from . import style as S
from .combined import DEFAULT_BOUNDARY, DEFAULT_OUTPUT, prepare_inputs
from .fusion import build_features, forecast_dates
from .models import classification_metrics, run_classification

S.apply()
ERA5_CSV = C.RAW / "era5_monthly_sringeri.csv"
METRICS = ["Kappa", "F1_macro", "Recall_atrisk", "ROC_AUC"]


# ----------------------------------------------------------------------------- rainfall variants
def taluk_era5(path: Path = ERA5_CSV) -> pd.Series:
    """Monthly ERA5 precipitation averaged over the sample points (mm), indexed by first-of-month date."""
    e = pd.read_csv(path, parse_dates=["date"])
    return e.groupby("date")["era5_precip_mm"].mean().rename("era5_mm")


def fill_gauge_gaps(history: pd.DataFrame, era5: pd.Series, location: str = "Sringeri") -> pd.DataFrame:
    """Fill missing gauge months of one location with ERA5; observed gauge values are never replaced.

    ``forecast_months`` truncates the history before each target month, so a filled month can only ever
    act as an *input* for later targets, never as a target or as same-month information.
    """
    h = history[history.location.eq(location)].copy()
    h["date"] = pd.to_datetime(h.date)
    fill = h[TARGET].isna() & h.date.isin(era5.index)
    h["filled_from_era5"] = fill
    h.loc[fill, TARGET] = h.loc[fill, "date"].map(era5).to_numpy()
    return h


def era5_filled_forecasts(history: pd.DataFrame, era5: pd.Series, location: str = "Sringeri") -> pd.DataFrame:
    filled = fill_gauge_gaps(history, era5, location)
    forecasts, _ = forecast_months(filled[["location", "date", TARGET]], location, forecast_dates())
    return forecasts


def shuffled_forecasts(forecasts: pd.DataFrame, seed: int) -> pd.DataFrame:
    """Permute the forecast values across months; dates and cutoff metadata are unchanged."""
    f = forecasts.copy()
    values = f.predicted_rainfall_mm.to_numpy()
    rng = np.random.default_rng(seed)
    perm = rng.permutation(len(values))
    while len(values) > 1 and np.array_equal(perm, np.arange(len(values))):
        perm = rng.permutation(len(values))
    f["predicted_rainfall_mm"] = values[perm]
    return f


def observed_oracle(history: pd.DataFrame, location: str = "Sringeri") -> pd.DataFrame:
    """Same-month observed rainfall in forecast-table form (missing months stay missing)."""
    h = history[history.location.eq(location)].assign(date=lambda d: pd.to_datetime(d.date)).set_index("date")
    dates = forecast_dates()
    month_end = dates + pd.offsets.MonthEnd(0)
    return pd.DataFrame({"location": location, "date": dates, "issued_at": month_end,
                         "model_training_end": month_end,
                         "predicted_rainfall_mm": h[TARGET].reindex(dates).to_numpy(),
                         "source": "observed same month (oracle)"})


# ----------------------------------------------------------------------------- statistics
def _kappa(y, p) -> float:
    """Cohen's kappa for binary 0/1 arrays (same value as sklearn, without its overhead)."""
    po = np.mean(y == p)
    pe = np.mean(y) * np.mean(p) + (1 - np.mean(y)) * (1 - np.mean(p))
    return float((po - pe) / (1 - pe)) if pe < 1 else 0.0


def _f1_macro(y, p) -> float:
    out = []
    for cls in (0, 1):
        tp = np.sum((p == cls) & (y == cls))
        fp = np.sum((p == cls) & (y != cls))
        fn = np.sum((p != cls) & (y == cls))
        out.append(2 * tp / (2 * tp + fp + fn) if (2 * tp + fp + fn) else 0.0)
    return float(np.mean(out))


def _aligned(oof: pd.DataFrame, model: str) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Return y (n,) and predictions (repeats, n) for one model, points in sorted order."""
    g = oof[oof.model.eq(model)].sort_values(["repeat", "point_id"])
    ids = sorted(g.point_id.unique())
    preds = np.stack([r.set_index("point_id").loc[ids, "y_pred"].to_numpy() for _, r in g.groupby("repeat")])
    y = g[g.repeat.eq(g.repeat.min())].set_index("point_id").loc[ids, "y_true"].to_numpy()
    return y, preds, ids


def bootstrap_delta(oof_base: pd.DataFrame, oof_var: pd.DataFrame, model: str, n_boot: int = 2000,
                    seed: int = C.SEED) -> dict:
    """Point bootstrap of (variant − baseline) for kappa and macro-F1, averaged over repeats."""
    y, pb, ids_b = _aligned(oof_base, model)
    y2, pv, ids_v = _aligned(oof_var, model)
    if ids_b != ids_v or not np.array_equal(y, y2):
        raise ValueError("Baseline and variant must be evaluated on the same points")
    reps = min(len(pb), len(pv))
    pb, pv = pb[:reps], pv[:reps]
    rng = np.random.default_rng(seed)
    n = len(y)
    dk, df = np.empty(n_boot), np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        yb = y[idx]
        dk[b] = np.mean([_kappa(yb, pv[r, idx]) - _kappa(yb, pb[r, idx]) for r in range(reps)])
        df[b] = np.mean([_f1_macro(yb, pv[r, idx]) - _f1_macro(yb, pb[r, idx]) for r in range(reps)])
    point_k = np.mean([_kappa(y, pv[r]) - _kappa(y, pb[r]) for r in range(reps)])
    point_f = np.mean([_f1_macro(y, pv[r]) - _f1_macro(y, pb[r]) for r in range(reps)])
    return {"model": model, "repeats": reps, "n_points": n, "n_boot": n_boot,
            "delta_kappa": point_k, "kappa_ci_low": np.quantile(dk, 0.025), "kappa_ci_high": np.quantile(dk, 0.975),
            "p_boot_kappa_le_0": float(np.mean(dk <= 0)),
            "delta_f1_macro": point_f, "f1_ci_low": np.quantile(df, 0.025), "f1_ci_high": np.quantile(df, 0.975)}


def mcnemar(oof_base: pd.DataFrame, oof_var: pd.DataFrame, model: str) -> dict:
    """Exact McNemar test on per-point correctness of majority-vote predictions over repeats."""
    y, pb, _ = _aligned(oof_base, model)
    _, pv, _ = _aligned(oof_var, model)
    vote_b = (pb.mean(axis=0) > 0.5).astype(int)
    vote_v = (pv.mean(axis=0) > 0.5).astype(int)
    ok_b, ok_v = vote_b == y, vote_v == y
    b = int(np.sum(ok_b & ~ok_v))   # baseline right, variant wrong
    c = int(np.sum(~ok_b & ok_v))   # baseline wrong, variant right
    p = binomtest(c, b + c, 0.5).pvalue if b + c else 1.0
    return {"model": model, "baseline_only_correct": b, "variant_only_correct": c, "both_correct": int(np.sum(ok_b & ok_v)),
            "both_wrong": int(np.sum(~ok_b & ~ok_v)), "p_value_exact": float(p)}


def per_repeat(oof: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (model, rep), g in oof.groupby(["model", "repeat"]):
        rows.append({"model": model, "repeat": rep, **classification_metrics(g.y_true, g.y_pred, g.prob_atrisk)})
    return pd.DataFrame(rows)


# ----------------------------------------------------------------------------- experiment
def run(*, output: Path = DEFAULT_OUTPUT / "experiments", repeats: int = 5, permutations: int = 19,
        perm_repeats: int = 2, jobs: int = 2, n_boot: int = 2000, boundary_path: Path = DEFAULT_BOUNDARY) -> dict:
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output directory is not empty: {output}. Choose a new --output directory.")
    if perm_repeats > repeats or permutations < 1:
        raise ValueError("perm_repeats must not exceed repeats and permutations must be positive")
    d = prepare_inputs(boundary_path=boundary_path)
    points, labels, eligible, history = d["points"], d["labels"], d["eligible"], d["rainfall"]
    all_models = ["RandomForest", "SVM", "AdaBoost"]

    def fused_for(rain: pd.DataFrame, oracle: bool = False) -> pd.DataFrame:
        _, fused, _ = build_features(points, rain, oracle=oracle)
        return fused.reindex(eligible)

    def evaluate(X, models, reps, final=False):
        return run_classification(X, labels, reps, model_names=models, n_jobs=jobs, fit_final=final)["oof"]

    rain_inputs = {"forecast": d["forecasts"],
                   "era5_filled": era5_filled_forecasts(history, taluk_era5()),
                   "observed_oracle": observed_oracle(history)}
    print(f"Experiments: {len(eligible)} points, {repeats} repeats; baseline ...", flush=True)
    oof = {"baseline": evaluate(d["base"], all_models, repeats)}
    for name, rain in rain_inputs.items():
        models = all_models if name == "forecast" else ["RandomForest"]
        print(f"  variant {name} ({', '.join(models)}) ...", flush=True)
        oof[name] = evaluate(fused_for(rain, oracle=name == "observed_oracle"), models, repeats)

    # Per-repeat metrics and deltas against the baseline
    reps = {k: per_repeat(v).assign(variant=k) for k, v in oof.items()}
    metrics = pd.concat(reps.values(), ignore_index=True)
    deltas = []
    for name in rain_inputs:
        v = reps[name].set_index(["model", "repeat"])
        b = reps["baseline"].set_index(["model", "repeat"]).loc[v.index]
        deltas.append((v[METRICS] - b[METRICS]).add_prefix("delta_").reset_index().assign(variant=name))
    deltas = pd.concat(deltas, ignore_index=True)
    summary = (deltas.groupby(["variant", "model"])
               .agg(**{f"{m}_mean": (f"delta_{m}", "mean") for m in METRICS},
                    **{f"{m}_std": (f"delta_{m}", "std") for m in METRICS},
                    kappa_positive_repeats=("delta_Kappa", lambda s: int((s > 0).sum())),
                    repeats=("delta_Kappa", "size")).reset_index())
    boot = pd.DataFrame([{"variant": name, **bootstrap_delta(oof["baseline"], oof[name], m, n_boot)}
                         for name in rain_inputs for m in sorted(oof[name].model.unique())])
    mcn = pd.DataFrame([{"variant": name, **mcnemar(oof["baseline"], oof[name], m)}
                        for name in rain_inputs for m in sorted(oof[name].model.unique())])

    # Permutation control (Random Forest, first perm_repeats repeats)
    def kappa_over(o, model="RandomForest"):
        g = o[o.model.eq(model) & (o.repeat < perm_repeats)]
        return float(np.mean([_kappa(r.y_true.to_numpy(), r.y_pred.to_numpy()) for _, r in g.groupby("repeat")]))

    base_k = kappa_over(oof["baseline"])
    real_delta = kappa_over(oof["forecast"]) - base_k
    null = []
    for k in range(1, permutations + 1):
        print(f"  shuffled control {k}/{permutations} ...", flush=True)
        o = evaluate(fused_for(shuffled_forecasts(d["forecasts"], seed=C.SEED + 1000 + k)), ["RandomForest"],
                     perm_repeats)
        null.append({"permutation": k, "delta_kappa": kappa_over(o) - base_k})
    null = pd.DataFrame(null)
    p_perm = (1 + int((null.delta_kappa >= real_delta).sum())) / (permutations + 1)
    perm = {"model": "RandomForest", "repeats": perm_repeats, "permutations": permutations,
            "real_delta_kappa": real_delta, "null_mean": float(null.delta_kappa.mean()),
            "null_std": float(null.delta_kappa.std(ddof=1)) if permutations > 1 else float("nan"),
            "p_value": p_perm}

    # Write
    tables, figures = output / "tables", output / "figures"
    for p in (tables, figures):
        p.mkdir(parents=True, exist_ok=True)
    pd.concat([r.assign(variant=k) for k, r in rain_inputs.items()], ignore_index=True)[
        ["variant", "date", "predicted_rainfall_mm"]].to_csv(tables / "rainfall_inputs.csv", index=False)
    metrics.to_csv(tables / "per_repeat_metrics.csv", index=False)
    deltas.to_csv(tables / "per_repeat_deltas.csv", index=False)
    summary.to_csv(tables / "delta_summary.csv", index=False)
    boot.to_csv(tables / "bootstrap_ci.csv", index=False)
    mcn.to_csv(tables / "mcnemar.csv", index=False)
    null.to_csv(tables / "permutation_null.csv", index=False)
    (tables / "permutation_test.json").write_text(json.dumps(perm, indent=2))
    figs = [_plot_deltas(boot, figures), _plot_null(null, real_delta, p_perm, perm_repeats, figures)]
    meta = {"repeats": repeats, "permutations": permutations, "perm_repeats": perm_repeats, "n_boot": n_boot,
            "seed": C.SEED, "n_points": len(eligible), "label_source": d["label_source"],
            "era5_filled_months": [str(x.date()) for x in fill_gauge_gaps(history, taluk_era5())
                                   .query("filled_from_era5").date]}
    (output / "metadata.json").write_text(json.dumps(meta, indent=2))
    _report(output, summary, boot, mcn, perm, meta, figs)
    return {"summary": summary, "bootstrap": boot, "mcnemar": mcn, "permutation": perm, "output": output}


# ----------------------------------------------------------------------------- figures and report
LABELS = {"forecast": "Rainfall forecasts", "era5_filled": "Forecasts, ERA5-filled gap",
          "observed_oracle": "Observed rainfall (oracle)"}


def _plot_deltas(boot: pd.DataFrame, folder: Path) -> Path:
    rows = boot.sort_values(["variant", "model"], key=lambda s: s.map({"forecast": 0, "era5_filled": 1,
                                                                        "observed_oracle": 2}).fillna(s))
    fig, ax = plt.subplots(figsize=(9, 0.55 * len(rows) + 1.4))
    ylab = [f"{LABELS[r.variant]} · {r.model}" for r in rows.itertuples()]
    y = np.arange(len(rows))[::-1]
    for yi, r in zip(y, rows.itertuples()):
        color = S.SERIES[0] if r.kappa_ci_low > 0 else S.MUTED
        ax.plot([r.kappa_ci_low, r.kappa_ci_high], [yi, yi], color=color, lw=2.2)
        ax.plot(r.delta_kappa, yi, "o", color=color, ms=7)
    ax.axvline(0, color=S.INK_2, lw=1)
    ax.set_yticks(y, ylab)
    ax.set(xlabel="Δκ versus satellite-only baseline (mean over repeats, 95% bootstrap CI)",
           title="Fusion gain by rainfall source")
    fig.tight_layout()
    S.note(fig, "Blue: 95% interval excludes zero. Same points, folds and grids for every variant.")
    path = folder / "delta_kappa_by_variant.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def _plot_null(null: pd.DataFrame, real: float, p: float, reps: int, folder: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8, 3.6))
    ax.hist(null.delta_kappa, bins=min(12, max(4, len(null) // 2)), color=S.BLUE_RAMP[1], edgecolor="white",
            label="Shuffled rainfall (negative control)")
    ax.axvline(real, color=S.SERIES[1], lw=2.5, label=f"Real forecasts: Δκ = {real:.3f}")
    ax.axvline(0, color=S.INK_2, lw=1)
    ax.set(xlabel=f"Δκ versus satellite-only baseline (Random Forest, {reps} repeats)", ylabel="Permutations",
           title=f"Permutation control: p = {p:.3f}")
    ax.legend(loc="upper left")
    fig.tight_layout()
    path = folder / "permutation_null.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    return path


def _report(output, summary, boot, mcn, perm, meta, figs):
    cols = ["variant", "model", "repeats", "Kappa_mean", "Kappa_std", "kappa_positive_repeats", "F1_macro_mean",
            "Recall_atrisk_mean", "ROC_AUC_mean"]
    lines = ["# Fusion robustness and significance", "",
             f"{meta['n_points']} labelled points ({meta['label_source']}); {meta['repeats']} spatial repeats "
             "with the same seeded geographic folds for every variant. Deltas are variant minus satellite-only "
             "baseline.", "",
             "## Per-repeat deltas", "", summary[cols].to_markdown(index=False, floatfmt=".3f"), "",
             f"## Bootstrap 95% intervals (points resampled, B = {meta['n_boot']})", "",
             boot[["variant", "model", "delta_kappa", "kappa_ci_low", "kappa_ci_high", "p_boot_kappa_le_0",
                   "delta_f1_macro", "f1_ci_low", "f1_ci_high"]].to_markdown(index=False, floatfmt=".3f"), "",
             f"![Delta kappa by variant](figures/{Path(figs[0]).name})", "",
             "## McNemar test (majority vote over repeats)", "",
             mcn.to_markdown(index=False, floatfmt=".3f"), "",
             "## Shuffled-rainfall control", "",
             f"Random Forest, repeats 0–{perm['repeats'] - 1}: real Δκ = {perm['real_delta_kappa']:.3f}; "
             f"{perm['permutations']} shuffled forecasts give Δκ {perm['null_mean']:.3f} ± {perm['null_std']:.3f}; "
             f"permutation p = {perm['p_value']:.3f}.", "",
             f"![Permutation control](figures/{Path(figs[1]).name})", "",
             "## Notes", "",
             "- `era5_filled` fills these gauge months with taluk-mean ERA5 for forecast inputs only: "
             + ", ".join(meta["era5_filled_months"]) + ".",
             "- `observed_oracle` uses same-month observed rainfall: an upper bound that is not available at "
             "forecast time and must not be deployed.",
             "- Labels are proxies; these tests measure agreement with the proxy, not disease detection.", ""]
    (output / "report.md").write_text("\n".join(lines))
