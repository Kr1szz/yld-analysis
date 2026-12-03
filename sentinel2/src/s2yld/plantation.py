"""Arecanut plantation mapping (project paper Step 4 "Find"; NRSC atlas methodology).

Classes: Arecanut | Forest & other tree crops (incl. coffee, shade trees) | Other vegetation
(paddy, fallow, grass) | Non-vegetation (built, bare, water).

Workflow (after the NRSC Coffee Plantation Atlas, p. 28):
  features  -> weak labels from strict rules -> RF / SVM / AdaBoost -> wall-to-wall prediction
  -> refinement (min-patch removal, 3x3 majority) -> plantation map -> acreage statistics
  -> accuracy assessment once reference labels exist (labelkit.py / accuracy.py).

Weak labels encode assumptions (arecanut = irrigated evergreen canopy on valley floors near
cultivation). Agreement with them is reported as "rule agreement", never as accuracy.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from scipy import ndimage
from sklearn.base import clone
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import AdaBoostClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import accuracy_score, cohen_kappa_score, confusion_matrix, f1_score
from sklearn.model_selection import GridSearchCV, GroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
from sklearn.utils.class_weight import compute_sample_weight

from . import config as C
from .ancillary import read_layers
from .imagery import read_stack
from .indices import raster_indices

R = C.RULES
CLASS_IDS = {name: i + 1 for i, name in enumerate(C.LC_CLASSES)}  # 0 = no data
ID_CLASS = {v: k for k, v in CLASS_IDS.items()}
SEASON_INDICES = ["NDVI", "NDRE", "NDMI", "EVI", "GNDVI", "SAVI", "MSI", "CIre", "MTCI", "IRECI", "PSRI", "BSI",
                  "NDWI", "NDBI", "RVI"]
DIFF_INDICES = ["NDVI", "NDRE", "NDMI", "EVI", "MSI"]
# Variables used to *select* weak-label pixels are excluded from the model, otherwise the
# classifier just re-learns the rules (e.g. "low terrain -> arecanut") and extrapolates them.
RULE_VARS = ["elevation", "slope", "relelev", "tpi", "dist_cultiv_m"]


# ------------------------------------------------------------------ base layers
class Base:
    """All per-pixel base layers held in memory (float32), on the composite grid."""

    def __init__(self, dry_path: Path, post_path: Path, anc: dict, taluk_utm, extra_layers: dict | None = None):
        dry, meta = read_stack(dry_path)
        post, _ = read_stack(post_path)
        self.meta = meta
        self.shape = meta["shape"]
        self.res = abs(meta["transform"].a)
        self.dry = {b: dry[b].values for b in C.S2_BANDS}
        self.post = {b: post[b].values for b in C.S2_BANDS}
        dem = read_layers(anc["dem"])
        self.terrain = {k: dem[k] for k in ("elevation", "slope", "relelev", "tpi")}
        self.wc = read_layers(anc["worldcover"])["worldcover"]
        self.s1 = read_layers(anc["s1"]) if anc.get("s1") else {}
        # multi-sensor extension: further layers on this grid (name -> array); none by default
        self.extra = dict(extra_layers or {})
        ndvi_d = _nd(self.dry["B08"], self.dry["B04"])
        self.texture = {"tex_ndvi_sd5": local_sd(ndvi_d, 5), "tex_ndvi_sd9": local_sd(ndvi_d, 9),
                        "tex_b8_sd5": local_sd(self.dry["B08"], 5)}
        valley_grass = (self.wc == C.WORLDCOVER["grass"]) & (self.terrain["relelev"] <= 30)
        cultiv = np.isin(self.wc, [C.WORLDCOVER["built"], C.WORLDCOVER["crop"]]) | valley_grass
        self.dist_cultiv = (ndimage.distance_transform_edt(~cultiv) * self.res).astype("float32") \
            if cultiv.any() else np.full(self.shape, 1e5, "float32")
        self.inside = ~geometry_mask(taluk_utm.geometry, out_shape=self.shape, transform=meta["transform"])

    def block(self, rows: slice, model_only: bool = True) -> pd.DataFrame:
        """Feature table for a row slice. model_only drops the rule variables (RULE_VARS)."""
        cols = {}
        d = {k: v[rows].ravel() for k, v in self.dry.items()}
        p = {k: v[rows].ravel() for k, v in self.post.items()}
        di, pi = raster_indices(d), raster_indices(p)
        for b in C.S2_BANDS:
            cols[f"dry_{b}"] = d[b]
            cols[f"post_{b}"] = p[b]
        for ix in SEASON_INDICES:
            cols[f"dry_{ix}"] = np.asarray(di[ix], dtype="float32")
            cols[f"post_{ix}"] = np.asarray(pi[ix], dtype="float32")
        for ix in DIFF_INDICES:
            cols[f"diff_{ix}"] = cols[f"post_{ix}"] - cols[f"dry_{ix}"]
        for k, v in {**self.texture, **self.terrain, **self.s1, **self.extra}.items():
            cols[k] = v[rows].ravel()
        cols["dist_cultiv_m"] = self.dist_cultiv[rows].ravel()
        out = pd.DataFrame(cols)
        if model_only:
            out = out.drop(columns=[c for c in RULE_VARS if c in out.columns])
        return out.replace([np.inf, -np.inf], np.nan)

    @property
    def feature_names(self) -> list[str]:
        return list(self.block(slice(0, 1)).columns)


def _nd(a, b):
    return (a - b) / (a + b + 1e-9)


def local_sd(a: np.ndarray, size: int) -> np.ndarray:
    a = np.where(np.isfinite(a), a, np.nanmedian(a)).astype("float64")
    m = ndimage.uniform_filter(a, size)
    m2 = ndimage.uniform_filter(a * a, size)
    return np.sqrt(np.clip(m2 - m * m, 0, None)).astype("float32")


# ------------------------------------------------------------------ weak labels
def weak_labels(ndvi_dry, ndvi_post, wc, slope, relelev, dist_cultiv) -> np.ndarray:
    """Strict, mutually exclusive rules -> class id (0 = unlabelled). Works on arrays of any shape."""
    W = C.WORLDCOVER
    valid = np.isfinite(ndvi_dry) & np.isfinite(ndvi_post) & np.isfinite(wc) & np.isfinite(slope)
    tree = wc == W["tree"]
    areca = (tree & (relelev <= R["areca_relelev_max_m"]) & (slope <= R["areca_slope_max_deg"])
             & (ndvi_dry >= R["areca_ndvi_min"]) & (ndvi_post >= R["areca_ndvi_min"])
             & (dist_cultiv <= R["areca_near_settle_m"]))
    forest = (tree & ((slope >= R["forest_slope_min_deg"]) | (relelev >= R["forest_relelev_min_m"]))
              & (dist_cultiv >= R["forest_far_settle_m"]) & (ndvi_dry >= R["areca_ndvi_min"]))
    other = ((np.isin(wc, [W["grass"], W["crop"], W["shrub"]]) & (ndvi_dry < R["other_ndvi_dry_max"]))
             | ((np.abs(ndvi_post - ndvi_dry) >= R["other_seasonal_amp_min"]) & (ndvi_dry < R["other_ndvi_dry_max"])
                & ~tree)) & (ndvi_dry >= R["nonveg_ndvi_max"])
    nonveg = np.isin(wc, [W["built"], W["bare"], W["water"]]) | (ndvi_dry < R["nonveg_ndvi_max"])
    stack = np.stack([areca, forest, other, nonveg]) & valid
    n = stack.sum(axis=0)
    lab = np.where(n == 1, np.argmax(stack, axis=0) + 1, 0)
    return lab.astype("uint8")


def base_weak_labels(base: Base) -> np.ndarray:
    nd = _nd(base.dry["B08"], base.dry["B04"])
    npo = _nd(base.post["B08"], base.post["B04"])
    lab = weak_labels(nd, npo, base.wc, base.terrain["slope"], base.terrain["relelev"], base.dist_cultiv)
    lab[~base.inside] = 0
    return lab


def sample_training(labels: np.ndarray, per_class: int = C.SAMPLES_PER_CLASS, block_px: int = 100,
                    max_per_block: int = 40, seed: int = C.SEED) -> pd.DataFrame:
    """Stratified sample of labelled pixels, capped per 1 km block to spread samples spatially."""
    rng = np.random.default_rng(seed)
    rows, cols = np.nonzero(labels)
    if len(rows) == 0:
        raise RuntimeError("No pixels satisfy the weak-label rules; check thresholds in config.RULES")
    df = pd.DataFrame({"row": rows, "col": cols, "cls": labels[rows, cols]})
    df["block"] = (df.row // block_px) * 10_000 + (df.col // block_px)
    df = df.sample(frac=1.0, random_state=seed)
    df = df.groupby(["cls", "block"], group_keys=False).head(max_per_block)
    out = df.groupby("cls").head(per_class)  # df is already shuffled -> random sample per class
    del rng
    return out.reset_index(drop=True)


def features_at(base: Base, rc: pd.DataFrame) -> pd.DataFrame:
    """Feature rows for arbitrary (row, col) pixels."""
    out = []
    for r, g in rc.groupby("row"):
        blk = base.block(slice(r, r + 1))
        out.append(blk.iloc[g["col"].values].set_index(g.index))
    return pd.concat(out).loc[rc.index]


# ------------------------------------------------------------------ models
def lc_pipelines() -> dict:
    imp = ("impute", SimpleImputer(strategy="median"))
    return {
        "RandomForest": (Pipeline([imp, ("model", RandomForestClassifier(n_estimators=300, class_weight="balanced",
                                                                         random_state=C.SEED, n_jobs=1))]),
                         {"model__max_depth": [12, None], "model__min_samples_leaf": [1, 3]}),
        "SVM": (Pipeline([imp, ("scale", StandardScaler()),
                          ("model", CalibratedClassifierCV(SVC(kernel="rbf", class_weight="balanced",
                                                               random_state=C.SEED), ensemble=False))]),
                {"model__estimator__C": [1, 10], "model__estimator__gamma": ["scale"]}),
        "AdaBoost": (Pipeline([imp, ("model", AdaBoostClassifier(
            estimator=DecisionTreeClassifier(max_depth=4, random_state=C.SEED), random_state=C.SEED))]),
                     {"model__n_estimators": [200], "model__learning_rate": [0.1, 0.5]}),
    }


def train_models(X: pd.DataFrame, y: np.ndarray, groups: np.ndarray, svm_max: int = 600,
                 names=None) -> dict:
    """Spatial GroupKFold rule-agreement for each model + final fits on all samples (``names``: subset)."""
    rows, final, cms, oof_all = [], {}, {}, {}
    labels = sorted(np.unique(y))
    for name, (pipe, grid) in lc_pipelines().items():
        if names is not None and name not in names:
            continue
        idx = np.arange(len(y))
        if name == "SVM" and len(y) > svm_max * len(labels):  # keep RBF-SVM tractable
            sub = pd.DataFrame({"i": idx, "y": y}).sample(frac=1.0, random_state=C.SEED).groupby("y").head(svm_max)
            idx = np.sort(sub["i"].values)
        Xs, ys, gs = X.iloc[idx], y[idx], groups[idx]
        fit_kw = {"model__sample_weight": compute_sample_weight("balanced", ys)} if name == "AdaBoost" else {}
        outer = GroupKFold(n_splits=5)
        pred = np.zeros(len(ys), dtype=int)
        for tr, te in outer.split(Xs, ys, gs):
            gsr = GridSearchCV(clone(pipe), grid, cv=GroupKFold(n_splits=3), scoring="f1_macro", n_jobs=-1)
            kw = {k: v[tr] for k, v in fit_kw.items()}
            gsr.fit(Xs.iloc[tr], ys[tr], groups=gs[tr], **kw)
            pred[te] = gsr.predict(Xs.iloc[te])
        cms[name] = confusion_matrix(ys, pred, labels=labels)
        oof_all[name] = pd.DataFrame({"y": ys, "pred": pred})
        per = f1_score(ys, pred, labels=labels, average=None)
        rows.append({"model": name, "n_samples": len(ys), "rule_agreement_OA": accuracy_score(ys, pred),
                     "rule_agreement_kappa": cohen_kappa_score(ys, pred),
                     "rule_agreement_F1_macro": f1_score(ys, pred, average="macro"),
                     **{f"F1_{ID_CLASS[c]}": v for c, v in zip(labels, per)}})
        gsr = GridSearchCV(clone(pipe), grid, cv=GroupKFold(n_splits=5), scoring="f1_macro", n_jobs=-1)
        gsr.fit(Xs, ys, groups=gs, **fit_kw)
        final[name] = gsr.best_estimator_
    rf = final["RandomForest"].named_steps["model"]
    imp = pd.Series(rf.feature_importances_, index=X.columns).sort_values(ascending=False)
    return {"metrics": pd.DataFrame(rows), "final": final, "confusion": cms, "labels": labels,
            "rf_importance": imp, "oof": oof_all}


# ------------------------------------------------------------------ prediction & refinement
def predict_map(base: Base, model, stride: int = 1, rows_per_chunk: int = 128,
                columns=None) -> tuple[np.ndarray, np.ndarray]:
    """Class ids and class-probability cube (n_classes, H, W) inside the taluk (``columns``: feature subset).

    stride > 1 predicts every n-th row/column and fills the gaps by nearest neighbour
    (used for the RBF-SVM, whose prediction cost grows with the number of support vectors)."""
    H, W = base.shape
    est = model.named_steps["model"]
    if hasattr(est, "n_jobs"):
        model.set_params(model__n_jobs=-1)
    classes = list(est.classes_)
    prob = np.full((len(classes), H, W), np.nan, dtype="float32")
    step = rows_per_chunk * stride
    for r0 in range(0, H, step):
        r1 = min(H, r0 + step)
        rows = np.arange(r0, r1, stride)
        mask = base.inside[rows][:, ::stride]
        if not mask.any():
            continue
        if stride == 1:
            X = base.block(slice(r0, r1))
        else:
            X = pd.concat([base.block(slice(rr, rr + 1)).iloc[::stride] for rr in rows], ignore_index=True)
        if columns is not None:
            X = X[list(columns)]
        m = mask.ravel()
        tmp = np.full((len(classes), m.size), np.nan, dtype="float32")
        tmp[:, m] = model.predict_proba(X[m]).T
        tmp = tmp.reshape(len(classes), len(rows), -1)
        if stride == 1:
            prob[:, r0:r1, :] = tmp
        else:
            up = np.repeat(np.repeat(tmp, stride, axis=1), stride, axis=2)[:, : r1 - r0, :W]
            prob[:, r0:r1, :] = up
    prob[:, ~base.inside] = np.nan
    prob = fill_inside_gaps(prob, base.inside)
    cls = np.zeros((H, W), dtype="uint8")
    ok = np.isfinite(prob).all(axis=0)
    cls[ok] = np.array(classes, dtype="uint8")[np.argmax(prob[:, ok], axis=0)]
    return cls, prob


def fill_inside_gaps(prob: np.ndarray, inside: np.ndarray) -> np.ndarray:
    """Fill inside-taluk pixels left unpredicted (e.g. strided SVM samples falling outside the boundary)
    with the nearest predicted pixel's probabilities."""
    ok = np.isfinite(prob).all(axis=0)
    gap = inside & ~ok
    if not gap.any() or not ok.any():
        return prob
    _, (ri, ci) = ndimage.distance_transform_edt(~ok, return_indices=True)
    out = prob.copy()
    out[:, gap] = prob[:, ri[gap], ci[gap]]
    return out


def majority_filter(cls: np.ndarray, n_classes: int = len(C.LC_CLASSES), size: int = 3) -> np.ndarray:
    """3x3 modal filter via per-class counts (fast); no-data (0) is preserved."""
    counts = np.stack([ndimage.uniform_filter((cls == k).astype("float32"), size) for k in range(1, n_classes + 1)])
    out = (np.argmax(counts, axis=0) + 1).astype("uint8")
    out[cls == 0] = 0
    return out


def remove_small_patches(cls: np.ndarray, prob: np.ndarray, target: int, min_px: int) -> np.ndarray:
    """Reassign target-class patches smaller than min_px (8-connected) to their next most probable class."""
    out = cls.copy()
    lab, n = ndimage.label(cls == target, structure=np.ones((3, 3)))
    if n == 0:
        return out
    sizes = ndimage.sum(np.ones_like(lab), lab, index=np.arange(1, n + 1))
    small = np.isin(lab, np.nonzero(sizes < min_px)[0] + 1)
    if small.any():
        p = prob[:, small].copy()
        p[target - 1] = -1
        out[small] = (np.argmax(p, axis=0) + 1).astype("uint8")
    return out


def refine(cls: np.ndarray, prob: np.ndarray, res: float) -> np.ndarray:
    min_px = max(1, int(round(C.MIN_PATCH_HA * 1e4 / (res * res))))
    out = majority_filter(cls)
    return remove_small_patches(out, prob, CLASS_IDS["Arecanut"], min_px)


# ------------------------------------------------------------------ outputs
def write_class_raster(cls: np.ndarray, meta: dict, path: Path):
    with rasterio.open(path, "w", driver="GTiff", height=cls.shape[0], width=cls.shape[1], count=1, dtype="uint8",
                       crs=meta["crs"], transform=meta["transform"], nodata=0, compress="deflate") as dst:
        dst.write(cls, 1)
        dst.write_colormap(1, {CLASS_IDS[c]: tuple(int(C.LC_COLORS[c][i:i + 2], 16) for i in (1, 3, 5)) + (255,)
                               for c in C.LC_CLASSES})
        dst.update_tags(**{f"class_{v}": k for k, v in CLASS_IDS.items()})


def write_prob_raster(prob: np.ndarray, meta: dict, path: Path):
    with rasterio.open(path, "w", driver="GTiff", height=prob.shape[1], width=prob.shape[2], count=1,
                       dtype="float32", crs=meta["crs"], transform=meta["transform"], nodata=np.nan,
                       compress="deflate") as dst:
        dst.write(prob[CLASS_IDS["Arecanut"] - 1], 1)
        dst.set_band_description(1, "P(Arecanut) Random Forest")


def acreage(cls: np.ndarray, res: float, inside: np.ndarray, label: str) -> pd.DataFrame:
    pix_ha = res * res / 1e4
    tot = inside.sum() * pix_ha
    rows = [{"map": label, "class": c, "area_ha": round(float((cls == CLASS_IDS[c]).sum() * pix_ha), 1)}
            for c in C.LC_CLASSES]
    nod = tot - sum(r["area_ha"] for r in rows)
    rows.append({"map": label, "class": "No data", "area_ha": round(nod, 1)})
    df = pd.DataFrame(rows)
    df["pct_of_taluk"] = (100 * df["area_ha"] / tot).round(2)
    df.attrs["taluk_ha"] = tot
    return df


def grade_arecanut(cls_rf: np.ndarray, p_areca: np.ndarray, slope: np.ndarray, relelev: np.ndarray):
    """Confidence levels for RF arecanut pixels and the conservative 4-class map.

    3 = high (P >= ARECA_P_HIGH), 2 = moderate (P >= ARECA_P_MOD), both also terrain-consistent
    (slope <= ARECA_MAX_SLOPE and <= ARECA_MAX_RELELEV m above the local valley floor);
    1 = possible (any other RF arecanut pixel); 0 = not arecanut. In the conservative map,
    'possible' pixels are folded into 'Forest & other tree crops' (ambiguous tree canopy)."""
    areca = cls_rf == CLASS_IDS["Arecanut"]
    terrain_ok = (slope <= C.ARECA_MAX_SLOPE) & (relelev <= C.ARECA_MAX_RELELEV)
    conf = np.zeros(cls_rf.shape, dtype="uint8")
    conf[areca] = 1
    conf[areca & terrain_ok & (p_areca >= C.ARECA_P_MOD)] = 2
    conf[areca & terrain_ok & (p_areca >= C.ARECA_P_HIGH)] = 3
    cons = cls_rf.copy()
    cons[conf == 1] = CLASS_IDS["Forest & other tree crops"]
    return conf, cons


def write_conf_raster(conf: np.ndarray, meta: dict, path: Path):
    with rasterio.open(path, "w", driver="GTiff", height=conf.shape[0], width=conf.shape[1], count=1, dtype="uint8",
                       crs=meta["crs"], transform=meta["transform"], nodata=255, compress="deflate") as dst:
        dst.write(conf, 1)
        dst.update_tags(**{f"level_{k}": v for k, v in C.ARECA_CONF.items()}, level_0="Not arecanut")


def highlights(cls: np.ndarray, base: Base) -> dict:
    """Atlas-style 'Highlights': where arecanut is concentrated (quadrants) and its elevation band."""
    areca = cls == CLASS_IDS["Arecanut"]
    inside = base.inside
    if not areca.any():
        return {"text": "No arecanut mapped.", "quadrants": {}}
    rr, cc = np.nonzero(inside)
    r_mid, c_mid = np.median(rr), np.median(cc)
    ar, ac = np.nonzero(areca)
    quad = pd.Series(np.where(ar < r_mid, "north", "south")).str.cat(np.where(ac < c_mid, "west", "east"), sep="-")
    share = (quad.value_counts(normalize=True) * 100).round(1)
    # share of each quadrant's own area that is arecanut (density)
    qa = pd.Series(np.where(rr < r_mid, "north", "south")).str.cat(np.where(cc < c_mid, "west", "east"), sep="-")
    dens = (quad.value_counts() / qa.value_counts() * 100).round(1)
    top = share.index[:2].tolist()
    elev = base.terrain["elevation"][areca]
    q10, q50, q90 = np.nanpercentile(elev, [10, 50, 90])
    relel = np.nanmedian(base.terrain["relelev"][areca])
    text = (f"Arecanut is concentrated in the {top[0]} and {top[1]} parts of the taluk "
            f"({share.iloc[0]:.0f}% and {share.iloc[1]:.0f}% of mapped area). Gardens lie mainly between "
            f"{q10:.0f} and {q90:.0f} m elevation (median {q50:.0f} m), on valley floors a median {relel:.0f} m "
            "above the local valley bottom.")
    return {"text": text, "quadrant_share_pct": share.to_dict(), "quadrant_density_pct": dens.to_dict(),
            "elev_p10_p50_p90": [float(q10), float(q50), float(q90)]}


def run_plantation(boundaries: dict) -> dict:
    """Full plantation workflow for the current AOI. Returns paths, metrics and arrays for maps."""
    C.ensure_dirs()
    dry = C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif"
    post = C.IMAGERY / f"s2_{C.PLANTATION_YEAR - 1}_post.tif"
    anc = {"dem": C.IMAGERY / "anc_dem.tif", "worldcover": C.IMAGERY / "anc_worldcover.tif",
           "s1": C.IMAGERY / f"anc_s1_{C.PLANTATION_YEAR}_dry.tif"}
    if not anc["s1"].exists():
        anc["s1"] = None
    base = Base(dry, post, anc, boundaries["taluk"].to_crs(C.UTM))
    weak = base_weak_labels(base)
    wl_counts = {ID_CLASS[k]: int((weak == k).sum()) for k in CLASS_IDS.values()}
    print(f"  weak-label pixels: {wl_counts}", flush=True)
    samp = sample_training(weak)
    X = features_at(base, samp)
    y = samp["cls"].values.astype(int)
    groups = samp["block"].values
    res = train_models(X, y, groups)
    print(res["metrics"].round(3).to_string(index=False), flush=True)

    out = {"base": base, "weak_counts": wl_counts, "train": res, "samples": samp, "maps": {}, "area": []}
    for name, stride in (("RandomForest", 1), ("AdaBoost", 1), ("SVM", 3)):
        cls, prob = predict_map(base, res["final"][name], stride=stride)
        cls_r = refine(cls, prob, base.res)
        p = C.IMAGERY / f"landcover_{name}.tif"
        write_class_raster(cls_r, base.meta, p)
        if name == "RandomForest":
            write_prob_raster(prob, base.meta, C.IMAGERY / "p_arecanut_RandomForest.tif")
            out["prob_rf"] = prob[CLASS_IDS["Arecanut"] - 1]
        out["maps"][name] = {"cls": cls_r, "path": p, "stride": stride}
        out["area"].append(acreage(cls_r, base.res, base.inside,
                                   f"{name} argmax (unconstrained){' 30 m' if stride > 1 else ''}"))
        del prob
    # Confidence grading + conservative map (the published plantation map).
    conf, cons = grade_arecanut(out["maps"]["RandomForest"]["cls"], out["prob_rf"], base.terrain["slope"],
                                base.terrain["relelev"])
    write_conf_raster(conf, base.meta, C.IMAGERY / "arecanut_confidence_RF.tif")
    write_class_raster(cons, base.meta, C.IMAGERY / "landcover_final.tif")
    out["conf"], out["final_cls"] = conf, cons
    out["area"].insert(0, acreage(cons, base.res, base.inside, "Final (RF, confidence-graded)"))
    pix_ha = base.res ** 2 / 1e4
    conf_tab = pd.DataFrame([{"level": v, "area_ha": round(float((conf == k).sum() * pix_ha), 1)}
                             for k, v in sorted(C.ARECA_CONF.items(), reverse=True)])
    conf_tab["cumulative_ha"] = conf_tab["area_ha"].cumsum()
    conf_tab.to_csv(C.TABLES / "arecanut_confidence_area.csv", index=False)
    out["conf_table"] = conf_tab
    area = pd.concat(out["area"], ignore_index=True)
    area.to_csv(C.TABLES / "plantation_acreage.csv", index=False)
    res["metrics"].to_csv(C.TABLES / "plantation_rule_agreement.csv", index=False)
    res["rf_importance"].rename("importance").to_csv(C.TABLES / "plantation_rf_importance.csv")
    pd.Series(wl_counts, name="pixels").to_csv(C.TABLES / "plantation_weak_label_pixels.csv")
    out["area_table"] = area
    out["highlights"] = highlights(cons, base)
    out["taluk_ha"] = float(base.inside.sum() * base.res ** 2 / 1e4)
    return out
