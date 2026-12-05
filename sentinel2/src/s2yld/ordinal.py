"""Ordinal severity models (Improvements G), Sringeri only (labelled points).

Target: the proxy classes Healthy < Stressed < Suspected YLD, or the field severity 0-4 when the labels table
carries ``yld_severity`` (``--yld-labels-file`` in the Phase B schema).

Models, on the published spatial folds (same blocks, repeats and seeds as models.run_classification) and the
published preprocessing (median impute, correlation filter, RF-based selection of 8 features):
- Frank & Hall: K-1 Random Forests for P(y > k), combined into class probabilities;
- ordinal logistic regression (proportional odds, maximum likelihood with scipy and a small ridge penalty; the
  unpenalised fit matches statsmodels OrderedModel, checked in the tests, so statsmodels is not a dependency);
- a nominal multi-class Random Forest that ignores the order, as the reference.

Metrics: quadratic weighted kappa, MAE in classes, Spearman rho of the expected severity, plus the binary at-risk
metrics (y >= 1) derived from the ordinal predictions. Map: map_22_predicted_severity (arecanut only).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

PROXY_ORDER = ["Healthy", "Stressed", "Suspected YLD"]
MIN_CLASS = 2           # a threshold model needs this many points above and below it in the training fold


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "ordinal" / C.AOI
    return base / kind if kind else base


# ============================================================================= models
def _prep():
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline

    from .models import CorrelationFilter, _selector
    return Pipeline([("impute", SimpleImputer(strategy="median")), ("corr", CorrelationFilter()),
                     ("select", _selector())])


class FrankHall:
    """K-1 binary Random Forests for P(y > k); P(y = k) = P(y > k-1) - P(y > k), clipped and renormalised.
    A threshold with fewer than MIN_CLASS training points on either side falls back to the training share."""

    def __init__(self, n_classes: int, seed: int = C.SEED):
        self.K, self.seed = n_classes, seed

    def fit(self, X, y):
        from sklearn.ensemble import RandomForestClassifier
        y = np.asarray(y, int)
        self.prep_ = _prep().fit(X, (y > 0).astype(int))
        Z = self.prep_.transform(X)
        self.models_ = []
        for k in range(self.K - 1):
            t = (y > k).astype(int)
            if min(t.sum(), len(t) - t.sum()) < MIN_CLASS:
                self.models_.append(float(t.mean()))
                continue
            m = RandomForestClassifier(n_estimators=300, min_samples_leaf=3, max_depth=6, class_weight="balanced",
                                       random_state=self.seed, n_jobs=1).fit(Z, t)
            self.models_.append(m)
        return self

    def predict_proba(self, X):
        Z = self.prep_.transform(X)
        gt = np.column_stack([np.full(len(Z), m) if isinstance(m, float) else m.predict_proba(Z)[:, 1]
                              for m in self.models_])
        gt = np.minimum.accumulate(gt, axis=1)              # P(y > k) must not rise with k
        P = np.column_stack([1 - gt[:, 0]] + [gt[:, k - 1] - gt[:, k] for k in range(1, self.K - 1)]
                            + [gt[:, -1]])
        P = np.clip(P, 0, None)
        return P / P.sum(axis=1, keepdims=True)


class OrdinalLogit:
    """Proportional-odds logistic regression on the standardised selected features."""

    def __init__(self, n_classes: int):
        self.K = n_classes

    def fit(self, X, y):
        from sklearn.preprocessing import StandardScaler
        y = np.asarray(y, int)
        self.prep_ = _prep().fit(X, (y > 0).astype(int))
        self.sc_ = StandardScaler().fit(self.prep_.transform(X))
        Z = self.sc_.transform(self.prep_.transform(X))
        self.present_ = np.unique(y)
        self.beta_, self.cuts_ = fit_proportional_odds(Z, np.searchsorted(self.present_, y))
        return self

    def predict_proba(self, X):
        Z = self.sc_.transform(self.prep_.transform(X))
        Pp = proportional_odds_proba(Z, self.beta_, self.cuts_)
        P = np.zeros((len(Z), self.K))
        P[:, self.present_] = Pp
        return P


def _sigmoid(v):
    return 1.0 / (1.0 + np.exp(-v))


def proportional_odds_proba(Z, beta, cuts):
    eta = Z @ beta
    cdf = _sigmoid(cuts[None, :] - eta[:, None])          # P(y <= k), k = 0..K-2
    cdf = np.column_stack([np.zeros(len(Z)), cdf, np.ones(len(Z))])
    return np.clip(np.diff(cdf, axis=1), 1e-12, None)


def fit_proportional_odds(Z, y, l2: float = 1.0):
    """Maximum likelihood with a small ridge penalty on beta (stable on ~90 points); cut points kept ordered by
    parametrising their increments on the log scale. Same model as statsmodels OrderedModel(distr='logit')."""
    from scipy.optimize import minimize
    K = int(y.max()) + 1
    p = Z.shape[1]
    if K < 2:
        return np.zeros(p), np.array([])
    prior = np.cumsum(np.bincount(y, minlength=K) / len(y))[:-1]
    c0 = np.log(np.clip(prior, 1e-3, 1 - 1e-3) / (1 - np.clip(prior, 1e-3, 1 - 1e-3)))
    theta0 = np.r_[np.zeros(p), c0[0], np.log(np.maximum(np.diff(c0), 1e-2))]

    def unpack(th):
        return th[:p], np.cumsum(np.r_[th[p], np.exp(th[p + 1:])])

    def nll(th):
        b, c = unpack(th)
        P = proportional_odds_proba(Z, b, c)
        return -np.log(P[np.arange(len(y)), y]).sum() + 0.5 * l2 * (b @ b)

    r = minimize(nll, theta0, method="L-BFGS-B")
    return unpack(r.x)


class NominalRF:
    def __init__(self, n_classes: int, seed: int = C.SEED):
        self.K, self.seed = n_classes, seed

    def fit(self, X, y):
        from sklearn.ensemble import RandomForestClassifier
        y = np.asarray(y, int)
        self.prep_ = _prep().fit(X, (y > 0).astype(int))
        self.m_ = RandomForestClassifier(n_estimators=300, min_samples_leaf=3, max_depth=6, class_weight="balanced",
                                         random_state=self.seed, n_jobs=1).fit(self.prep_.transform(X), y)
        return self

    def predict_proba(self, X):
        P = np.zeros((len(X), self.K))
        P[:, self.m_.classes_] = self.m_.predict_proba(self.prep_.transform(X))
        return P


MODELS = {"Frank-Hall RF": FrankHall, "Ordinal logistic": OrdinalLogit, "Nominal RF (reference)": NominalRF}


# ============================================================================= metrics
def ordinal_metrics(y, P) -> dict:
    from scipy.stats import spearmanr
    from sklearn.metrics import cohen_kappa_score

    from .models import classification_metrics
    y = np.asarray(y, int)
    pred = P.argmax(axis=1)
    expected = P @ np.arange(P.shape[1])
    out = {"QWK": float(cohen_kappa_score(y, pred, weights="quadratic")) if len(set(y)) > 1 else np.nan,
           "MAE_classes": float(np.mean(np.abs(pred - y))),
           "Spearman_expected": float(spearmanr(expected, y).statistic) if len(set(y)) > 1 else np.nan}
    yb, pb = (y >= 1).astype(int), (pred >= 1).astype(int)
    out.update({f"binary_{k}": v for k, v in classification_metrics(yb, pb, 1 - P[:, 0]).items()})
    return out


# ============================================================================= data
def target(labels: pd.DataFrame) -> tuple[pd.Series, list[str], str]:
    """Ordinal target per point_id, the class names, and a description."""
    lab = labels[labels["class"] != "Non-canopy"].set_index("point_id")
    if "yld_severity" in lab and lab["yld_severity"].notna().sum() >= 10:
        from .fieldplan import SEVERITY
        y = lab["yld_severity"].dropna().astype(int)
        return y, [f"{k} {v}" for k, v in SEVERITY.items()], "field severity 0-4"
    y = lab["class"].map({c: i for i, c in enumerate(PROXY_ORDER)}).dropna().astype(int)
    return y, PROXY_ORDER, "proxy classes Healthy < Stressed < Suspected YLD (NDRE change)"


def cross_validate(X: pd.DataFrame, labels: pd.DataFrame, repeats: int = C.CV_REPEATS, log=print) -> dict:
    from .models import spatial_folds
    y, names, desc = target(labels)
    lab = labels.set_index("point_id")
    ids = [i for i in X.index if i in y.index]
    Xv, yv = X.loc[ids], y.loc[ids].to_numpy()
    coords = lab.loc[ids, ["lon", "lat"]].to_numpy()
    K = len(names)
    folds, _ = spatial_folds(coords, repeats)               # the published folds
    rows, oof = [], []
    for name, cls in MODELS.items():
        for rep in range(repeats):
            P = np.full((len(yv), K), np.nan)
            for f in range(C.N_SPATIAL_GROUPS):
                tr, te = np.flatnonzero(folds[rep] != f), np.flatnonzero(folds[rep] == f)
                m = cls(K).fit(Xv.iloc[tr], yv[tr])
                P[te] = m.predict_proba(Xv.iloc[te])
            rows.append({"model": name, "repeat": rep, **ordinal_metrics(yv, P)})
            oof.append(pd.DataFrame(P, columns=[f"p_{k}" for k in range(K)]).assign(
                model=name, repeat=rep, point_id=ids, y_true=yv, y_pred=P.argmax(axis=1)))
        log(f"  ordinal {name}: QWK {np.mean([r['QWK'] for r in rows if r['model'] == name]):.3f}")
    per = pd.DataFrame(rows)
    summ = per.drop(columns="repeat").groupby("model", sort=False).agg(["mean", "std"])
    summ.columns = [f"{a}_{b}" for a, b in summ.columns]
    counts = pd.Series(yv).value_counts().reindex(range(K), fill_value=0)
    return {"per_repeat": per, "summary": summ.reset_index(), "oof": pd.concat(oof, ignore_index=True),
            "names": names, "target": desc, "counts": counts, "K": K, "X": Xv, "y": yv}


# ============================================================================= outputs
def confusion_figure(cv: dict) -> Path:
    import matplotlib.pyplot as plt
    from sklearn.metrics import confusion_matrix

    K, names = cv["K"], cv["names"]
    fig, axes = plt.subplots(1, len(MODELS), figsize=(4.2 * len(MODELS), 4.2))
    for ax, (name, o) in zip(axes, cv["oof"].groupby("model", sort=False)):
        cm = confusion_matrix(o.y_true, o.y_pred, labels=range(K)).astype(float)
        rowsum = cm.sum(axis=1, keepdims=True)
        share = np.divide(cm, rowsum, out=np.zeros_like(cm), where=rowsum > 0)
        ax.imshow(share, cmap="Blues", vmin=0, vmax=1)
        ax.grid(False)
        for i in range(K):
            for j in range(K):
                ax.text(j, i, f"{int(cm[i, j])}", ha="center", va="center", fontsize=9,
                        color="white" if share[i, j] > 0.6 else "black")
        ax.set_xticks(range(K), [n.replace(" ", "\n", 1) for n in names], fontsize=8)
        ax.set_yticks(range(K), names if ax is axes[0] else [""] * K, fontsize=8)
        ax.set_xlabel("Predicted")
        if ax is axes[0]:
            ax.set_ylabel("Proxy label")
        ax.set_title(name, fontsize=10, loc="left")
    fig.suptitle(f"Ordinal models, out-of-fold, {C.CV_REPEATS} repeats pooled ({C.TALUK_NAME})", x=0.01, ha="left",
                 fontsize=11, weight="bold")
    fig.text(0.01, 0.01, "Counts; shading = share of the true class. Spatial folds as in the published run.",
             fontsize=7, color="0.4")
    fig.tight_layout(rect=(0, 0.04, 1, 0.94))
    out_dir("figures").mkdir(parents=True, exist_ok=True)
    p = out_dir("figures") / "ordinal_confusion.png"
    fig.savefig(p, dpi=200)
    plt.close(fig)
    return p


def predict_map(cv: dict, L_utm, extent, log=print) -> Path | None:
    """Frank-Hall RF fitted on every labelled point, applied to arecanut pixels (20 m) -> expected severity and
    predicted class."""
    import rasterio
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from . import maps as M
    from .extract import load_points
    from .features import clean, season_summary
    from .msmaps import frame, masked, save, set_note, show
    stacks = {y: C.IMAGERY / f"s2_{y}_dry.tif" for y in (C.BASELINE_YEAR, C.MID_YEAR)}
    if not all(p.exists() for p in stacks.values()) or not (C.IMAGERY / "landcover_final.tif").exists():
        log("  map_22 skipped: dry stacks or the final land-cover map missing")
        return None
    pts = load_points()
    df = clean(pts)
    wx = {y: season_summary(df, y, months=C.DRY_MONTHS)[C.WEATHER_COLS] for y in stacks}
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        mask10 = src.read(1) == 1
    gpts = M._points_gdf(pts).set_index("point_id")
    wxo = {y: w.reindex(gpts.index) for y, w in wx.items()}
    F, valid, fmeta, _ = M.raster_feature_frame(stacks, wxo, np.c_[gpts.geometry.x, gpts.geometry.y], L_utm, 2,
                                                mask10=mask10)
    F = F[list(cv["X"].columns)]
    m = FrankHall(cv["K"]).fit(cv["X"], cv["y"])
    P = np.concatenate([m.predict_proba(F.iloc[i:i + 200_000]) for i in range(0, len(F), 200_000)])
    H, W = fmeta["shape"]
    exp = np.full(H * W, np.nan)
    exp[valid] = P @ np.arange(cv["K"])
    cls = np.full(H * W, np.nan)
    cls[valid] = P.argmax(axis=1)
    exp, cls = masked(exp.reshape(H, W), fmeta, L_utm), masked(cls.reshape(H, W), fmeta, L_utm)
    share = pd.Series(cls[np.isfinite(cls)]).value_counts(normalize=True).reindex(range(cv["K"]), fill_value=0)
    fig, axes, inset, lax = M.map_figure(2, f"Predicted YLD severity (ordinal), {C.TALUK_NAME} taluk",
                                         f"Frank & Hall Random Forests on the {cv['target']}; arecanut pixels only")
    hi = float(np.ceil(10 * np.nanpercentile(exp, 99)) / 10)          # the data use a fraction of 0..K-1
    im = show(axes[0], exp, fmeta, cmap="YlOrRd", vmin=0, vmax=max(hi, 0.5))
    cols = ["#d9d9d9", "#f4a582", "#b2182b", "#67001f", "#2d0010"][:cv["K"]]
    show(axes[1], cls, fmeta, cmap=ListedColormap(cols), vmin=-0.5, vmax=cv["K"] - 0.5)
    handles = [Patch(facecolor=c, label=f"{n} ({100 * share[i]:.1f}%)") for i, (c, n) in enumerate(zip(cols,
                                                                                                    cv["names"]))]
    frame(fig, axes, inset, lax, L_utm, extent, ["Expected severity (class units)", "Most likely class"], cbar=im,
          cbar_label="Expected severity (0 = Healthy, 1 = Stressed)", handles=handles, legend_y=0.62)
    set_note(fig, "Sentinel-2 L2A dry-season (Jan-Apr) 2023 and 2024 features, 20 m; ERA5 weather at the points. "
                  "Proxy labels from NDRE change, not field severity. UTM 43N.")
    return save(fig, out_dir("maps"), "map_22_predicted_severity")


def write_report(cv: dict, paths: dict) -> Path:
    s = cv["summary"].set_index("model")
    n = cv["counts"]
    L = [f"# Ordinal severity models: {C.TALUK_NAME}", "",
         f"Exploratory (not a pre-declared primary result). Target: {cv['target']}.", "",
         "Class counts: " + ", ".join(f"{name} {int(n[i])}" for i, name in enumerate(cv["names"])) + ".", ""]
    if cv["target"].startswith("proxy") and n.iloc[-1] < 10:
        L += [f"Only {int(n.iloc[-1])} points carry the top class, so in practice the models separate Healthy from "
              "Stressed; the top threshold falls back to the training share whenever a fold has fewer than "
              f"{MIN_CLASS} such points. The models are ready for field severity (0-4, Phase B schema), which is "
              "what they are for.", ""]
    L += ["Same spatial folds, repeats and preprocessing (impute, correlation filter, 8 RF-selected features) as "
          "the published binary classifiers.", "",
          "| Model | QWK | MAE (classes) | Spearman (expected severity) | Binary kappa | Binary recall at risk |",
          "|---|---:|---:|---:|---:|---:|"]
    for m, r in s.iterrows():
        L.append(f"| {m} | {r.QWK_mean:.3f} ± {r.QWK_std:.3f} | {r.MAE_classes_mean:.3f} | "
                 f"{r.Spearman_expected_mean:+.3f} | {r.binary_Kappa_mean:.3f} | {r.binary_Recall_atrisk_mean:.3f} |")
    pub = C.TABLES / "classification_metrics.csv"
    if pub.exists():
        b = pd.read_csv(pub).set_index("model")
        if "RandomForest" in b.index:
            r = b.loc["RandomForest"]
            L.append(f"| Published binary RF (reference) | | | | {r.Kappa_mean:.3f} | {r.Recall_atrisk_mean:.3f} |")
    L += ["", "Mean ± SD over repeats. Binary metrics: at risk = class >= 1 (Stressed or worse), from the ordinal "
          "predictions.", "", "## Files", ""]
    for k, p in paths.items():
        if p is not None:
            L.append(f"- {k}: `{Path(p).relative_to(out_dir())}`")
    L.append("- tables: `tables/ordinal_summary.csv`, `ordinal_per_repeat.csv`, `ordinal_oof.csv`")
    from .manifest import citation
    L += ["", citation()]
    p = out_dir() / "report.md"
    p.write_text("\n".join(L) + "\n")
    return p


def run(L_utm=None, extent=None, repeats: int = C.CV_REPEATS, log=print) -> dict | None:
    if not C.HAS_POINTS:
        log(f"  ordinal models skipped: {C.TALUK_NAME} has no labelled points")
        return None
    X = pd.read_csv(C.TABLES / "classification_features.csv", index_col="point_id")
    labels = pd.read_csv(C.TABLES / "labels.csv")
    cv = cross_validate(X, labels, repeats, log)
    out_dir("tables").mkdir(parents=True, exist_ok=True)
    cv["summary"].to_csv(out_dir("tables") / "ordinal_summary.csv", index=False, float_format="%.4f")
    cv["per_repeat"].to_csv(out_dir("tables") / "ordinal_per_repeat.csv", index=False, float_format="%.4f")
    cv["oof"].to_csv(out_dir("tables") / "ordinal_oof.csv", index=False, float_format="%.4f")
    paths = {"confusion figure": confusion_figure(cv)}
    if L_utm is not None:
        paths["severity map"] = predict_map(cv, L_utm, extent, log)
    cv["paths"] = paths
    cv["report"] = write_report(cv, paths)
    return cv
