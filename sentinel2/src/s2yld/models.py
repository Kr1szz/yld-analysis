"""Random Forest, SVM/SVR and AdaBoost: risk classification and next-month NDRE regression.

Classification: per canopy point, binary Healthy (0) vs At-risk (1 = Stressed or Suspected YLD,
proxy labels). Features use 2023-2024 only. Repeated spatial GroupKFold (KMeans clusters on
coordinates) estimates performance; hyperparameters are tuned in an inner GroupKFold.
The pipeline includes median imputation, an unsupervised correlation filter (|r| > 0.90) and
RF-importance selection of the top 8 features, all fitted inside each training fold.

Regression: point-months, target = NDRE at the next observation (<= 2 months ahead).
Chronological split: train 2023-2024 origins, test 2025 origins. Inner GroupKFold by point.
"""
from __future__ import annotations

import hashlib
import platform
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import BaseEstimator, TransformerMixin, clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.cluster import KMeans
from sklearn.ensemble import (AdaBoostClassifier, AdaBoostRegressor, RandomForestClassifier,
                              RandomForestRegressor)
from sklearn.feature_selection import SelectFromModel
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.metrics import (accuracy_score, average_precision_score, cohen_kappa_score, confusion_matrix,
                             f1_score, mean_absolute_error, mean_squared_error, precision_score, r2_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC, SVR
from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor
from sklearn.utils.class_weight import compute_sample_weight

from . import config as C
from .features import REGRESSION_FEATURES

CLASS_NAMES = ["Healthy", "At-risk"]


class CorrelationFilter(BaseEstimator, TransformerMixin):
    """Drop the later of any feature pair with |Pearson r| above ``threshold`` (unsupervised)."""

    def __init__(self, threshold: float = C.CORR_THRESHOLD):
        self.threshold = threshold

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.abs(np.corrcoef(X, rowvar=False))
        r = np.nan_to_num(r)
        keep = []
        for j in range(X.shape[1]):
            if np.nanstd(X[:, j]) == 0:
                continue
            if all(r[j, k] <= self.threshold for k in keep):
                keep.append(j)
        self.keep_ = np.array(keep, dtype=int)
        self.n_features_in_ = X.shape[1]
        return self

    def transform(self, X):
        return np.asarray(X, dtype=float)[:, self.keep_]

    def get_support(self):
        mask = np.zeros(self.n_features_in_, bool)
        mask[self.keep_] = True
        return mask


def _selector(k: int = 8):
    return SelectFromModel(RandomForestClassifier(n_estimators=100, random_state=C.SEED, class_weight="balanced",
                                                  n_jobs=1),
                           max_features=k, threshold=-np.inf)


def classifier_pipelines() -> dict[str, tuple[Pipeline, dict]]:
    def pipe(est, scale=False):
        steps = [("impute", SimpleImputer(strategy="median")), ("corr", CorrelationFilter()),
                 ("select", _selector())]
        if scale:
            steps.append(("scale", StandardScaler()))
        steps.append(("model", est))
        return Pipeline(steps)

    return {
        "RandomForest": (pipe(RandomForestClassifier(n_estimators=200, class_weight="balanced",
                                                     random_state=C.SEED, n_jobs=1)),
                         {"model__max_depth": [3, 6, None], "model__min_samples_leaf": [1, 3]}),
        # SVC(probability=True) is deprecated in scikit-learn 1.9 -> explicit Platt calibration.
        "SVM": (pipe(CalibratedClassifierCV(SVC(kernel="rbf", class_weight="balanced", random_state=C.SEED),
                                            ensemble=False), scale=True),
                {"model__estimator__C": [0.3, 1, 3, 10], "model__estimator__gamma": ["scale", 0.05]}),
        "AdaBoost": (pipe(AdaBoostClassifier(estimator=DecisionTreeClassifier(max_depth=2, random_state=C.SEED),
                                             random_state=C.SEED)),
                     {"model__n_estimators": [50, 150], "model__learning_rate": [0.1, 0.5]}),
    }


def regressor_pipelines() -> dict[str, tuple[Pipeline, dict]]:
    imp = ("impute", SimpleImputer(strategy="median"))
    return {
        "RandomForest": (Pipeline([imp, ("model", RandomForestRegressor(n_estimators=200, random_state=C.SEED,
                                                                         n_jobs=1))]),
                         {"model__max_depth": [8, None], "model__min_samples_leaf": [2, 5]}),
        "SVR": (Pipeline([imp, ("scale", StandardScaler()), ("model", SVR(kernel="rbf"))]),
                {"model__C": [0.3, 1, 3], "model__epsilon": [0.005, 0.01], "model__gamma": ["scale"]}),
        "AdaBoost": (Pipeline([imp, ("model", AdaBoostRegressor(estimator=DecisionTreeRegressor(max_depth=4),
                                                                random_state=C.SEED))]),
                     {"model__n_estimators": [100, 300], "model__learning_rate": [0.05, 0.3]}),
    }


def spatial_groups(lonlat: np.ndarray, k: int = C.N_SPATIAL_GROUPS, seed: int = C.SEED) -> np.ndarray:
    """k KMeans clusters on coordinates (used for tuning the final models)."""
    return KMeans(n_clusters=k, n_init=10, random_state=seed).fit_predict(lonlat)


def spatial_blocks(lonlat: np.ndarray, n_blocks: int) -> np.ndarray:
    """Fixed spatial blocks: KMeans on coordinates with the project seed."""
    return KMeans(n_clusters=min(n_blocks, len(lonlat)), n_init=10, random_state=C.SEED).fit_predict(lonlat)


def spatial_folds(lonlat: np.ndarray, repeats: int, k: int = C.N_SPATIAL_GROUPS,
                  blocks_per_fold: int = C.BLOCKS_PER_FOLD,
                  blocks: np.ndarray | None = None) -> tuple[list[np.ndarray], np.ndarray]:
    """Fold ids for each repeat of blocked spatial CV, plus the block id of every point.

    Points are clustered once into ``k * blocks_per_fold`` spatial blocks. Each repeat shuffles the blocks
    (seed ``C.SEED + r``) and assigns whole blocks greedily to the currently smallest of ``k`` folds, so
    folds stay spatially separated and balanced. Re-seeding KMeans itself is not enough: on a small sample
    it converges to the same few partitions, which silently duplicates repeats. Every repeat here is
    checked to give a partition not seen before.

    ``blocks`` (one id per point, e.g. variogram-range grid cells from ``evaluation.grid_blocks``) replaces the
    KMeans blocks; the fold assignment is the same. None (the default) keeps the KMeans blocks.
    """
    if blocks is None:
        blocks = spatial_blocks(lonlat, k * blocks_per_fold)
    else:
        blocks = np.asarray(blocks)
        if len(blocks) != len(lonlat):
            raise ValueError("blocks needs one id per point")
    ids, sizes = np.unique(blocks, return_counts=True)
    folds, seen, attempt = [], set(), 0
    while len(folds) < repeats:
        rng = np.random.default_rng(C.SEED + attempt)
        attempt += 1
        if attempt > 100 * repeats:
            raise ValueError(f"Could not draw {repeats} distinct spatial partitions from {len(ids)} blocks")
        load, assign = np.zeros(k), {}
        for b in rng.permutation(len(ids)):
            f = int(rng.choice(np.flatnonzero(load == load.min())))
            assign[ids[b]] = f
            load[f] += sizes[b]
        fold = np.array([assign[b] for b in blocks])
        key = frozenset(frozenset(np.flatnonzero(fold == f)) for f in range(k))
        if key in seen or len(np.unique(fold)) < k:
            continue
        seen.add(key)
        folds.append(fold)
    return folds, blocks


def _fit_params(name: str, y) -> dict:
    # SVC/RF use class_weight; AdaBoost gets balanced sample weights.
    return {"model__sample_weight": compute_sample_weight("balanced", y)} if name == "AdaBoost" else {}


def classification_metrics(y, pred, prob) -> dict[str, float]:
    out = {"OA": accuracy_score(y, pred), "Kappa": cohen_kappa_score(y, pred),
           "F1_macro": f1_score(y, pred, average="macro"),
           "Precision_atrisk": precision_score(y, pred, zero_division=0),
           "Recall_atrisk": recall_score(y, pred, zero_division=0)}
    if len(np.unique(y)) == 2:
        out["ROC_AUC"] = roc_auc_score(y, prob)
        out["PR_AUC"] = average_precision_score(y, prob)
    return {k: float(v) for k, v in out.items()}


def run_classification(X: pd.DataFrame, labels: pd.DataFrame, repeats: int = C.CV_REPEATS,
                       *, model_names=None, n_jobs: int = -1, fit_final: bool = True,
                       fold_features=None, extra_models: dict | None = None, blocks: pd.Series | None = None,
                       calibrate: str | None = None) -> dict[str, Any]:
    """Repeated spatial CV (out-of-fold metrics) and, with ``fit_final``, final models on all points.

    ``fit_final=False`` skips the final fits and permutation importances; evaluation-only experiments
    (e.g. the fusion permutation control) need just the out-of-fold predictions.

    ``fold_features(coords_lonlat, y, train_idx, test_idx) -> (train_df, test_df)`` adds label-derived
    columns per outer fold from the fold's training labels only (e.g. spread.fold_features); the final models
    get them from all labels with ``test_idx = train_idx``. None (the default) changes nothing.

    Evaluation options (Improvements, Phase F; every default leaves the published run unchanged):
    ``extra_models`` adds ``{name: (pipeline, grid)}`` candidates (e.g. the logistic baseline);
    ``blocks`` (a Series of block ids indexed by point_id) replaces the KMeans CV blocks;
    ``calibrate="isotonic"|"sigmoid"`` wraps each tuned fold model in ``CalibratedClassifierCV`` fitted on
    group splits of that fold's training points only, so the test fold never informs the calibration.
    """
    if calibrate not in (None, "isotonic", "sigmoid"):
        raise ValueError("calibrate must be None, 'isotonic' or 'sigmoid'")
    if repeats < 1:
        raise ValueError("repeats must be positive")
    candidates = classifier_pipelines()
    if extra_models:
        clash = set(extra_models) & set(candidates)
        if clash:
            raise ValueError(f"extra_models names clash with built-in models: {sorted(clash)}")
        candidates = {**candidates, **extra_models}
    if model_names is not None:
        unknown = set(model_names) - set(candidates)
        if unknown or not model_names:
            raise ValueError(f"Choose classifier names from {sorted(candidates)}; unknown: {sorted(unknown)}")
        candidates = {name: candidates[name] for name in model_names}
    lab = labels.set_index("point_id")
    lab = lab[lab["class"] != "Non-canopy"]
    data = X.join(lab[["lon", "lat", "class"]], how="inner")
    y = data["class"].isin(["Stressed", "Suspected YLD"]).astype(int).values
    feats = [c for c in X.columns]
    Xv = data[feats]
    coords = data[["lon", "lat"]].values

    def fold_frames(tr, te):
        if fold_features is None:
            return Xv.iloc[tr], Xv.iloc[te]
        ftr, fte = fold_features(coords, y, tr, te)
        xtr = pd.concat([Xv.iloc[tr].reset_index(drop=True), ftr.reset_index(drop=True)], axis=1)
        xte = pd.concat([Xv.iloc[te].reset_index(drop=True), fte.reset_index(drop=True)], axis=1)
        return xtr, xte

    oof_rows, fold_rows, cms = [], [], {}
    given = None if blocks is None else blocks.reindex(data.index).to_numpy()
    if given is not None and pd.isna(given).any():
        raise ValueError("blocks is missing ids for some labelled points")
    fold_sets, blocks = spatial_folds(coords, repeats, blocks=given)  # identical folds for every model/variant
    for name, (pipe, grid) in candidates.items():
        cm_total = np.zeros((2, 2), int)
        for rep in range(repeats):
            folds = fold_sets[rep]
            prob = np.full(len(y), np.nan)
            pred = np.full(len(y), -1)
            for fold in range(C.N_SPATIAL_GROUPS):
                tr, te = np.flatnonzero(folds != fold), np.flatnonzero(folds == fold)
                inner = GroupKFold(n_splits=3)
                gs = GridSearchCV(clone(pipe), grid, scoring="f1_macro", cv=inner, n_jobs=n_jobs, error_score="raise")
                xtr, xte = fold_frames(tr, te)
                gs.fit(xtr, y[tr], groups=blocks[tr], **_fit_params(name, y[tr]))
                est = gs
                if calibrate is not None:
                    from sklearn.calibration import CalibratedClassifierCV
                    splits = list(GroupKFold(n_splits=3).split(xtr, y[tr], blocks[tr]))
                    est = CalibratedClassifierCV(clone(gs.best_estimator_), method=calibrate, cv=splits)
                    est.fit(xtr, y[tr], **_fit_params(name, y[tr]))
                prob[te] = est.predict_proba(xte)[:, 1]
                pred[te] = est.predict(xte)
                fm = (classification_metrics(y[te], pred[te], prob[te]) if len(np.unique(y[te])) > 1
                      else {"OA": float(accuracy_score(y[te], pred[te]))})
                fold_rows.append({"model": name, "repeat": rep, "fold": fold, "n_test": len(te),
                                  "best_params": str(gs.best_params_), **fm})
            cm_total += confusion_matrix(y, pred, labels=[0, 1])
            for pid, yt, yp, pp in zip(data.index, y, pred, prob):
                oof_rows.append({"model": name, "repeat": rep, "point_id": pid, "y_true": yt, "y_pred": yp,
                                 "prob_atrisk": pp})
        cms[name] = cm_total
    oof = pd.DataFrame(oof_rows)
    summary = []
    for name, g in oof.groupby("model"):
        per_rep = pd.DataFrame([classification_metrics(r.y_true, r.y_pred, r.prob_atrisk)
                                for _, r in g.groupby("repeat")])
        row = {"model": name, "n_points": int(len(y)), "n_atrisk": int(y.sum())}
        for c in per_rep.columns:
            row[f"{c}_mean"] = per_rep[c].mean()
            row[f"{c}_std"] = per_rep[c].std(ddof=1)
        row["meets_OA_target"] = bool(row["OA_mean"] >= C.TARGET_OA)
        row["meets_Kappa_target"] = bool(row["Kappa_mean"] >= C.TARGET_KAPPA)
        summary.append(row)
    summary = pd.DataFrame(summary)
    if not fit_final:
        return {"summary": summary, "folds": pd.DataFrame(fold_rows), "oof": oof, "confusion": cms,
                "final": {}, "features": feats, "y": pd.Series(y, index=data.index), "X": Xv}

    # Final models on all labelled points (tuned with spatial GroupKFold) for mapping/deployment.
    final, importances = {}, {}
    groups = spatial_groups(coords)
    if fold_features is not None:  # final fits: label context from all labels (each point excludes itself)
        everyone = np.arange(len(y))
        Xv, _ = fold_frames(everyone, everyone)
        Xv.index = data.index
        feats = list(Xv.columns)
    for name, (pipe, grid) in candidates.items():
        gs = GridSearchCV(clone(pipe), grid, scoring="f1_macro", cv=GroupKFold(n_splits=C.N_SPATIAL_GROUPS),
                          n_jobs=n_jobs)
        gs.fit(Xv, y, groups=groups, **_fit_params(name, y))
        final[name] = gs.best_estimator_
        pi = permutation_importance(gs.best_estimator_, Xv, y, n_repeats=10, random_state=C.SEED, n_jobs=n_jobs,
                                    scoring="f1_macro")
        importances[name] = pd.Series(pi.importances_mean, index=feats)
    reference = final.get("RandomForest", next(iter(final.values())))
    kept = np.array(feats)[reference.named_steps["corr"].get_support()]
    sel = kept[reference.named_steps["select"].get_support()]
    rf_imp = (pd.Series(final["RandomForest"].named_steps["model"].feature_importances_, index=sel)
              .sort_values(ascending=False) if "RandomForest" in final else pd.Series(dtype=float))
    return {"summary": summary, "folds": pd.DataFrame(fold_rows), "oof": oof, "confusion": cms,
            "final": final, "features": feats, "corr_kept": list(kept), "rf_selected": rf_imp,
            "permutation": pd.DataFrame(importances), "y": pd.Series(y, index=data.index), "X": Xv}


def regression_metrics(y, pred) -> dict[str, float]:
    return {"MAE": float(mean_absolute_error(y, pred)), "RMSE": float(np.sqrt(mean_squared_error(y, pred))),
            "R2": float(r2_score(y, pred)) if len(y) > 1 else float("nan")}


def run_regression(frame: pd.DataFrame, test_year: int = C.FINAL_YEAR,
                   feats: list[str] | None = None) -> dict[str, Any]:
    feats = list(feats or REGRESSION_FEATURES)
    train = frame[frame.year < test_year]
    test = frame[frame.year >= test_year]
    rows, preds, models = [], [], {}
    pred_frame = test[["point_id", "date", "target_date", "target_NDRE", "NDRE"]].copy()
    for name, (pipe, grid) in regressor_pipelines().items():
        gs = GridSearchCV(clone(pipe), grid, scoring="neg_mean_absolute_error", cv=GroupKFold(n_splits=5), n_jobs=-1)
        gs.fit(train[feats], train["target_NDRE"], groups=train["point_id"])
        p = gs.predict(test[feats])
        pred_frame[name] = p
        models[name] = gs.best_estimator_
        rows.append({"model": name, "split": "holdout_2025", "n_train": len(train), "n_test": len(test),
                     "best_params": str(gs.best_params_), "inner_cv_MAE": float(-gs.best_score_),
                     **regression_metrics(test["target_NDRE"], p)})
    pred_frame["Persistence"] = test["NDRE"].values
    rows.append({"model": "Persistence", "split": "holdout_2025", "n_train": 0, "n_test": len(test),
                 **regression_metrics(test["target_NDRE"], test["NDRE"])})
    rf = models["RandomForest"].named_steps["model"]
    imp = pd.Series(rf.feature_importances_, index=feats).sort_values(ascending=False)
    return {"metrics": pd.DataFrame(rows), "predictions": pred_frame, "final": models, "rf_importance": imp,
            "features": feats}


def save_bundle(model, path, features, kind: str, extra: dict | None = None, data: pd.DataFrame | None = None):
    fp = hashlib.sha256(pd.util.hash_pandas_object(data, index=True).values.tobytes()).hexdigest() \
        if data is not None else None
    joblib.dump({"model": model, "features": list(features), "kind": kind, "data_sha256": fp,
                 "versions": {"python": platform.python_version(), "sklearn": sklearn.__version__,
                              "numpy": np.__version__, "pandas": pd.__version__},
                 "seed": C.SEED, **(extra or {})}, path)


def predict(bundle_path, rows: pd.DataFrame) -> np.ndarray:
    b = joblib.load(bundle_path)
    X = rows[b["features"]]
    m = b["model"]
    return m.predict_proba(X)[:, 1] if hasattr(m, "predict_proba") and b["kind"] == "classifier" else m.predict(X)
