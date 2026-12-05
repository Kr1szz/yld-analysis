"""Field-label tooling (Improvements B): where to go, what to record, and what the visits say about the maps.

Sampling design (``--step fieldplan``, both taluks)
- Domain: arecanut pixels of the final map inside the taluk, interior ones only (at least 7 of the 3x3 neighbours
  are arecanut), so a visit lands inside a garden rather than on its edge.
- Score: Sringeri, P(at-risk) of the published Random Forest risk map; uncertainty = SD of P(at-risk) across the
  three published models (RF, SVM, AdaBoost). Sulya has no labelled points and so no risk model: the score is the
  share of clear months of the last 24 (Jan 2024 - Dec 2025) in which the pixel was flagged Suspected (robust z of NDRE change vs
  the same month of 2018 <= -1.5, the proxy behind the YLD-spread animation), and the uncertainty is the
  Agresti-Coull standard error of that share (few clear months = uncertain).
- Strata: priority band (Top 10% / Next 15% / Remaining 75%, within-taluk percentile of the score) crossed with the
  uncertainty tercile (cut within each band) -> 9 strata, equal allocation by default.
- Minimum spacing between any two visits (default 300 m) and an optional maximum distance to an OSM road.
- Outputs: outputs/fieldwork/<taluk>/ field_plan.csv (+ a key with the stratum, kept apart so surveyors stay
  blind to the predicted priority), field_plan.kml, field_plan.gpkg, chips/reference_chips.pdf,
  maps/map_14_field_plan, tables/, report.md.

Field label schema (validated on load, see ``validate_field_labels``)
  point_id, lon, lat, visit_date, yld_severity (0-4), garden_area_ha (optional), drainage (good/moderate/poor),
  surveyor, photo_ref, notes.
  yld_severity: 0 none, 1 slight yellowing of the outer whorl, 2 moderate, 3 severe, 4 crown reduction / dead.
  Binary label for the classifiers: severity >= C.FIELD_SEVERITY_THRESHOLD (default 2) -> at risk.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

FIELD_COLUMNS = ["point_id", "lon", "lat", "visit_date", "yld_severity", "garden_area_ha", "drainage", "surveyor",
                 "photo_ref", "notes"]
REQUIRED = ["point_id", "lon", "lat", "visit_date", "yld_severity"]
SEVERITY = {0: "none", 1: "slight yellowing of the outer whorl", 2: "moderate", 3: "severe",
            4: "crown reduction / dead"}
DRAINAGE = ("good", "moderate", "poor")
UNC_LABELS = ("low", "mid", "high")
WINDOW_MONTHS = 24   # = animate.PERSIST_WINDOW_MONTHS: the score covers the last 24 months of data
MIN_CLEAR = 3


def out_dir(kind: str | None = None) -> Path:
    base = C.OUTPUTS / "fieldwork" / C.AOI
    return base / kind if kind else base


# ============================================================================= field label schema
def validate_field_labels(df: pd.DataFrame) -> pd.DataFrame:
    """Check the Phase B schema; return a cleaned copy (types coerced, optional columns added). Raises ValueError
    listing every problem found, so a surveyor can fix the file in one pass."""
    problems = []
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"field labels: missing required columns {missing}; expected {FIELD_COLUMNS}")
    out = df.copy()
    for c in FIELD_COLUMNS:
        if c not in out.columns:
            out[c] = np.nan if c == "garden_area_ha" else ""
    if out["point_id"].isna().any() or (out["point_id"].astype(str).str.strip() == "").any():
        problems.append("empty point_id")
    dup = out["point_id"][out["point_id"].duplicated()].astype(str).unique()
    if len(dup):
        problems.append(f"duplicate point_id {list(dup)[:5]}")
    for c, lo, hi in (("lon", -180, 180), ("lat", -90, 90)):
        v = pd.to_numeric(out[c], errors="coerce")
        bad = v.isna() | (v < lo) | (v > hi)
        if bad.any():
            problems.append(f"{c} not a coordinate in rows {list(np.flatnonzero(bad))[:5]}")
        out[c] = v
    d = pd.to_datetime(out["visit_date"], errors="coerce")
    if d.isna().any():
        problems.append(f"visit_date not a date in rows {list(np.flatnonzero(d.isna()))[:5]}")
    out["visit_date"] = d
    s = pd.to_numeric(out["yld_severity"], errors="coerce")
    bad = s.isna() | ~s.isin(list(SEVERITY))
    if bad.any():
        problems.append(f"yld_severity must be an integer 0-4 (rows {list(np.flatnonzero(bad))[:5]})")
    out["yld_severity"] = s.astype("Int64") if not bad.any() else s
    dr = out["drainage"].fillna("").astype(str).str.strip().str.lower()
    bad = ~dr.isin(DRAINAGE + ("",))
    if bad.any():
        problems.append(f"drainage must be one of {DRAINAGE} or empty (rows {list(np.flatnonzero(bad))[:5]})")
    out["drainage"] = dr.replace("", np.nan)
    ga = pd.to_numeric(out["garden_area_ha"], errors="coerce")
    if (ga < 0).any():
        problems.append("garden_area_ha negative")
    out["garden_area_ha"] = ga
    if problems:
        raise ValueError("field labels: " + "; ".join(problems))
    return out


def severity_to_class(sev, threshold: int | None = None) -> np.ndarray:
    """Binary label in the pipeline's class names: severity >= threshold -> 'Suspected YLD', else 'Healthy'."""
    t = C.FIELD_SEVERITY_THRESHOLD if threshold is None else threshold
    s = np.asarray(sev, dtype=float)
    return np.where(s >= t, "Suspected YLD", "Healthy")


def is_field_schema(df: pd.DataFrame) -> bool:
    return "yld_severity" in df.columns


# ============================================================================= score and uncertainty rasters
def _grid_meta(src) -> dict:
    return {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width)}


def model_score() -> dict | None:
    """P(at-risk) of the published RF risk map and the SD across the three published models (Sringeri)."""
    import rasterio
    paths = [C.IMAGERY / f"risk_probability_{m}.tif" for m in ("RandomForest", "SVM", "AdaBoost")]
    if not all(p.exists() for p in paths):
        return None
    grids = []
    for p in paths:
        with rasterio.open(p) as src:
            a = src.read(1).astype("float64")
            if src.nodata is not None and np.isfinite(src.nodata):
                a[a == src.nodata] = np.nan
            grids.append(a)
            meta = _grid_meta(src)
    G = np.stack(grids)
    return {"score": grids[0], "unc": np.nanstd(G, axis=0), "meta": meta, "source": "model",
            "score_label": "P(at-risk), Random Forest risk map",
            "unc_label": "SD of P(at-risk) across RF, SVM and AdaBoost"}


def proxy_score(dates=None) -> dict | None:
    """Share of clear months flagged Suspected in the last WINDOW_MONTHS months of data (decline proxy), with
    its Agresti-Coull SE."""
    from . import animate as A
    dates = sorted(dates or A.months())
    since = dates[-1] - pd.DateOffset(months=WINDOW_MONTHS - 1)
    dates = [d for d in dates if d >= since]
    first = next((r for d in dates if (r := A.read_month(d, "NDRE")) is not None), None)
    if first is None:
        return None
    grid = first[1]
    areca = A.arecanut_mask(grid)
    k = np.zeros(grid.shape, "int32")
    n = np.zeros(grid.shape, "int32")
    for d in dates:
        cur = A.read_month(d, "NDRE")
        ref = pd.Timestamp(A.BASELINE_YEAR, d.month, 1)
        base = A.read_month(ref, "NDRE")
        if cur is None or base is None:
            continue
        if A.cloud_missed(d, areca) is not None or A.cloud_missed(ref, areca) is not None:
            continue                       # cloud the SCL mask missed: not a clear month
        z = A.robust_z(cur[0] - base[0], areca)
        if z is None:
            continue
        cls = A.classify_decline(z)
        n += (cls > 0) & areca
        k += (cls == 3) & areca
    ok = areca & (n >= MIN_CLEAR)
    share = np.where(ok, k / np.maximum(n, 1), np.nan)
    pt = (k + 1.0) / (n + 2.0)
    se = np.where(ok, np.sqrt(pt * (1 - pt) / (n + 2.0)), np.nan)
    meta = {"transform": grid.transform, "crs": grid.crs, "shape": grid.shape}
    return {"score": share, "unc": se, "meta": meta, "source": "proxy", "n_clear": np.where(ok, n, 0),
            "score_label": f"share of clear months flagged Suspected, {since:%b %Y} - {dates[-1]:%b %Y}",
            "unc_label": "Agresti-Coull SE of that share"}


def interior(valid: np.ndarray, min_neighbours: int = 7) -> np.ndarray:
    from scipy import ndimage
    cnt = ndimage.convolve(valid.astype("int16"), np.ones((3, 3), "int16"), mode="constant", cval=0)
    return valid & (cnt >= min_neighbours)


def strata(score: np.ndarray, unc: np.ndarray, domain: np.ndarray) -> tuple[np.ndarray, dict]:
    """Stratum id 0..8 (band * 3 + uncertainty tercile), -1 outside the domain.

    Terciles are cut within each priority band: across the whole taluk, high P(at-risk) comes with high model
    disagreement, so taluk-wide terciles leave "Top 10%, low uncertainty" empty."""
    from .maps import priority_bands
    st = np.full(score.shape, -1, "int16")
    ok = domain & np.isfinite(score) & np.isfinite(unc)
    cuts = {}
    if not ok.any():
        return st, {"unc_cuts": cuts}
    band = priority_bands(score[ok])
    u = unc[ok]
    terc = np.zeros(len(u), "int16")
    for b in range(len(C.PRIORITY_BANDS)):
        m = band == b
        if m.any():
            c = np.nanquantile(u[m], [1 / 3, 2 / 3])
            terc[m] = np.digitize(u[m], c)
            cuts[C.PRIORITY_BANDS[b][2]] = tuple(float(v) for v in c)
    st[ok] = band * 3 + terc
    return st, {"unc_cuts": cuts}


def stratum_name(i: int) -> tuple[str, str]:
    return C.PRIORITY_BANDS[i // 3][2], UNC_LABELS[i % 3]


# ============================================================================= sampler
def draw_plan(st: np.ndarray, meta: dict, per_stratum: int, min_spacing_m: float = 300.0,
              road_dist: np.ndarray | None = None, max_road_m: float | None = None, seed: int = C.SEED,
              max_tries: int = 20_000) -> pd.DataFrame:
    """Random pixels per stratum, accepted only if >= min_spacing_m from every visit already accepted (across
    strata) and, when given, within max_road_m of a road. Strata are filled round-robin so no stratum takes the
    good spots of another."""
    rng = np.random.default_rng(seed)
    t = meta["transform"]
    pools = {}
    for s in range(9):
        rr, cc = np.nonzero(st == s)
        if road_dist is not None and max_road_m is not None:
            keep = road_dist[rr, cc] <= max_road_m
            rr, cc = rr[keep], cc[keep]
        order = rng.permutation(len(rr))
        pools[s] = (rr[order], cc[order], 0)
    acc_xy = np.empty((0, 2))
    rows = []
    taken = {s: 0 for s in pools}
    active = [s for s in pools if len(pools[s][0])]
    tries = 0
    while active and tries < max_tries * 9:
        for s in list(active):
            rr, cc, pos = pools[s]
            placed = False
            while pos < len(rr) and pos < max_tries:
                r, c = rr[pos], cc[pos]
                pos += 1
                tries += 1
                x, y = t @ (c + 0.5, r + 0.5)
                if len(acc_xy) and np.min(np.hypot(acc_xy[:, 0] - x, acc_xy[:, 1] - y)) < min_spacing_m:
                    continue
                acc_xy = np.vstack([acc_xy, [x, y]])
                band, unc = stratum_name(s)
                rows.append({"stratum_id": s, "priority_band": band, "uncertainty": unc, "row": int(r),
                             "col": int(c), "x": x, "y": y,
                             "road_m": float(road_dist[r, c]) if road_dist is not None else np.nan})
                taken[s] += 1
                placed = True
                break
            pools[s] = (rr, cc, pos)
            if taken[s] >= per_stratum or not placed:
                active.remove(s)
    return pd.DataFrame(rows, columns=["stratum_id", "priority_band", "uncertainty", "row", "col", "x", "y",
                                       "road_m"])


def min_pairwise_m(df: pd.DataFrame) -> float:
    if len(df) < 2:
        return float("nan")
    from scipy.spatial.distance import pdist
    return float(pdist(df[["x", "y"]].to_numpy()).min())


def road_distance(meta: dict, roads) -> np.ndarray | None:
    """Metres from each pixel centre to the nearest OSM road (rasterised on the score grid)."""
    if roads is None or not len(roads):
        return None
    from rasterio.features import rasterize
    from scipy import ndimage
    r = roads.to_crs(meta["crs"])
    on = rasterize(((g, 1) for g in r.geometry if g is not None and not g.is_empty), out_shape=meta["shape"],
                   transform=meta["transform"], fill=0, dtype="uint8", all_touched=True)
    if not on.any():
        return None
    return ndimage.distance_transform_edt(on == 0) * abs(meta["transform"].a)


# ============================================================================= outputs
def _lonlat(df: pd.DataFrame, crs) -> pd.DataFrame:
    import geopandas as gpd
    g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.x, df.y), crs=crs).to_crs(C.WGS84)
    df = df.copy()
    df["lon"], df["lat"] = g.geometry.x.round(6), g.geometry.y.round(6)
    return df


def write_kml(df: pd.DataFrame, path: Path) -> Path:
    import xml.etree.ElementTree as ET

    from .labelkit import KML_NS
    ET.register_namespace("", KML_NS)
    kml = ET.Element(f"{{{KML_NS}}}kml")
    doc = ET.SubElement(kml, f"{{{KML_NS}}}Document")
    ET.SubElement(doc, f"{{{KML_NS}}}name").text = f"{C.TALUK_NAME} YLD field visits"
    ET.SubElement(doc, f"{{{KML_NS}}}description").text = (
        "Record yld_severity 0-4 (0 none, 1 slight yellowing of the outer whorl, 2 moderate, 3 severe, "
        "4 crown reduction/dead), drainage (good/moderate/poor), garden_area_ha, surveyor, photo_ref, notes. "
        "Judge the garden around the point, not one palm.")
    for _, r in df.iterrows():
        pm = ET.SubElement(doc, f"{{{KML_NS}}}Placemark")
        ET.SubElement(pm, f"{{{KML_NS}}}name").text = r["point_id"]
        ed = ET.SubElement(pm, f"{{{KML_NS}}}ExtendedData")
        for key in FIELD_COLUMNS[3:]:
            d = ET.SubElement(ed, f"{{{KML_NS}}}Data", name=key)
            ET.SubElement(d, f"{{{KML_NS}}}value").text = ""
        pt = ET.SubElement(pm, f"{{{KML_NS}}}Point")
        ET.SubElement(pt, f"{{{KML_NS}}}coordinates").text = f"{r['lon']},{r['lat']},0"
    ET.ElementTree(kml).write(path, xml_declaration=True, encoding="UTF-8")
    return path


def chips(df: pd.DataFrame, out: Path, log=print) -> list[Path]:
    """Reuse the labelling-kit chip sheets (FCC, true colour, NDVI change) on the 10 m dry stack."""
    import rasterio

    from .labelkit import chip_sheets
    dry = C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif"
    post = C.IMAGERY / f"s2_{C.PLANTATION_YEAR - 1}_post.tif"
    if not (dry.exists() and post.exists()):
        log("  chips skipped: dry/post stacks missing")
        return []
    with rasterio.open(dry) as src:
        inv = ~src.transform
        rc = [inv @ (x, y) for x, y in zip(df.x, df.y)]
    d = df.assign(id=df.point_id, col=[int(c) for c, _ in rc], row=[int(r) for _, r in rc])
    out.mkdir(parents=True, exist_ok=True)
    return chip_sheets(d, dry, post, out)


def plan_map(L, extent, sc: dict, st: np.ndarray, plan: pd.DataFrame, spacing: float) -> Path:
    from matplotlib.colors import ListedColormap
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch

    from . import maps as M
    from .msmaps import frame, masked, save, set_note, show
    band = np.where(st >= 0, st // 3, np.nan).astype(float)
    band = masked(band, sc["meta"], L)
    cols = ["#b2182b", "#ef8a62", "#d9d9d9"]
    fig, axes, inset, lax = M.map_figure(1, f"YLD field-visit plan, {C.TALUK_NAME} taluk",
                                         f"{len(plan)} visits in arecanut gardens, stratified by priority band x "
                                         f"uncertainty tercile, >= {spacing:.0f} m apart")
    show(axes[0], band, sc["meta"], cmap=ListedColormap(cols), vmin=-0.5, vmax=2.5, alpha=0.85)
    markers = {"low": "o", "mid": "s", "high": "^"}
    fill = {C.PRIORITY_BANDS[i][2]: c for i, c in enumerate(cols)}
    for u, m in markers.items():
        p = plan[plan.uncertainty == u]
        axes[0].scatter(p.x, p.y, marker=m, s=30, c=p.priority_band.map(fill).tolist(), edgecolor="black",
                        linewidth=0.8, zorder=6)
    handles = [Patch(facecolor=c, label=f"{C.PRIORITY_BANDS[i][2]} priority") for i, c in enumerate(cols)]
    handles += [Line2D([], [], marker=m, linestyle="", markerfacecolor="white", markeredgecolor="black",
                       label=f"Visit, {u} uncertainty (fill = band)") for u, m in markers.items()]
    frame(fig, axes, inset, lax, L, extent, [""], handles=handles)
    src = ("Random Forest risk map (P(at-risk)); uncertainty = SD across RF, SVM and AdaBoost"
           if sc["source"] == "model" else
           f"Decline proxy: share of clear months flagged Suspected in the last {WINDOW_MONTHS} months (Sentinel-2 monthly NDRE, 40 m); "
           "uncertainty = its standard error")
    set_note(fig, f"Priority: {src}. Arecanut: final land-cover map. UTM 43N.")
    return save(fig, out_dir("maps"), "map_14_field_plan")


def write_report(info: dict) -> Path:
    plan, sc, tab = info["plan"], info["score"], info["strata_table"]
    L = [f"# Field-label plan: {C.TALUK_NAME}", "",
         "Where to visit arecanut gardens to collect YLD severity labels, and the form to fill in. "
         "Exploratory tooling: no field labels exist yet, so nothing here is a result.", "",
         "## Design", "",
         f"- Domain: interior arecanut pixels of the final land-cover map inside the taluk "
         f"({info['domain_ha']:.0f} ha).",
         f"- Priority score: {sc['score_label']}; bands are within-taluk percentiles "
         "(Top 10% / Next 15% / Remaining 75%).",
         f"- Uncertainty: {sc['unc_label']}; terciles cut within each priority band ("
         + "; ".join(f"{b}: {lo:.3f} / {hi:.3f}" for b, (lo, hi) in info["unc_cuts"].items())
         + "), so every band gets low-uncertainty gardens (with taluk-wide terciles the Sringeri top band had "
         "none: high risk comes with high model disagreement).",
         f"- {info['per_stratum']} visits per stratum (9 strata, target {9 * info['per_stratum']}); minimum spacing "
         f"{info['spacing']:.0f} m (achieved minimum {info['min_pair_m']:.0f} m); "
         + (f"at most {info['max_road_m']:.0f} m from an OSM road." if info["max_road_m"] else
            "no road-distance limit (distance to the nearest OSM road is listed per visit)."), ""]
    if sc["source"] == "proxy":
        L += [f"{C.TALUK_NAME} has no labelled GEE points and so no risk model; the score is the NDRE decline proxy "
              "behind the YLD-spread animation, not a model prediction.", ""]
    L += ["## Strata", "", "| Priority band | Uncertainty | Area (ha) | Target | Drawn |", "|---|---|---:|---:|---:|"]
    for _, r in tab.iterrows():
        L.append(f"| {r.priority_band} | {r.uncertainty} | {r.area_ha:.0f} | {r.target} | {r.drawn} |")
    L += ["", "## Files", "",
          "- `field_plan.csv`: the visit list for surveyors (point_id, lon, lat and the empty form columns). It does "
          "not show the priority band, so surveyors stay blind to the prediction.",
          "- `tables/field_plan_key.csv`: the same visits with stratum, score, uncertainty and road distance "
          "(for the analyst).",
          "- `field_plan.kml` (Google Earth / phone), `field_plan.gpkg` (QGIS; not tracked in git), "
          "`chips/reference_chips.pdf` (600 m image windows per visit; not tracked).",
          "- `maps/map_14_field_plan.png`.", "",
          "## Field form (schema checked on load)", "",
          "| Column | Content |", "|---|---|",
          "| point_id | as in field_plan.csv |", "| lon, lat | WGS84 degrees (phone GPS at the garden) |",
          "| visit_date | YYYY-MM-DD |",
          "| yld_severity | 0 none, 1 slight yellowing of the outer whorl, 2 moderate, 3 severe, "
          "4 crown reduction / dead |",
          "| garden_area_ha | optional |", "| drainage | good / moderate / poor |",
          "| surveyor, photo_ref, notes | free text |", "",
          f"Use the filled file with `--yld-labels-file`: severity >= {C.FIELD_SEVERITY_THRESHOLD} counts as at risk "
          "(`--severity-threshold` changes it) and the 0-4 severity is kept for ordinal models.", ""]
    ev = info.get("evaluation")
    if ev:
        L += ["## Field labels vs the maps", "", ev["text"], ""]
    from .manifest import citation
    L += ["", citation(), ""]
    p = out_dir() / "report.md"
    p.write_text("\n".join(L))
    return p


# ============================================================================= evaluation against field labels
def evaluate(field: pd.DataFrame, sc: dict, proxy: dict | None, threshold: int | None = None) -> dict:
    """Proxy labels and priority bands against field severity, at the field points."""
    from scipy.stats import spearmanr
    from sklearn.metrics import cohen_kappa_score, confusion_matrix

    import geopandas as gpd
    g = gpd.GeoDataFrame(field, geometry=gpd.points_from_xy(field.lon, field.lat), crs=C.WGS84)

    def sample(d, arr):
        gx = g.to_crs(d["crs"])
        inv = ~d["transform"]
        rc = [inv @ (x, y) for x, y in zip(gx.geometry.x, gx.geometry.y)]
        H, W = arr.shape
        return np.array([arr[int(r), int(c)] if 0 <= int(r) < H and 0 <= int(c) < W else np.nan for c, r in rc])

    t = C.FIELD_SEVERITY_THRESHOLD if threshold is None else threshold
    sev = field["yld_severity"].astype(float).to_numpy()
    out, lines = {}, []
    s = sample(sc["meta"], sc["score"])
    ok = np.isfinite(s) & np.isfinite(sev)
    allsc = sc["score"][np.isfinite(sc["score"])]
    if ok.sum() >= 3:
        rank = np.searchsorted(np.sort(allsc), s[ok]) / len(allsc)
        band = np.select([rank >= C.PRIORITY_BANDS[0][0], rank >= C.PRIORITY_BANDS[1][0]], [0, 1], 2)
        rho, p = spearmanr(s[ok], sev[ok])
        per = pd.DataFrame({"band": [C.PRIORITY_BANDS[b][2] for b in band], "severity": sev[ok]}).groupby(
            "band").severity.agg(["count", "mean"]).reset_index()
        out["bands"] = per
        out["spearman"] = (float(rho), float(p), int(ok.sum()))
        lines.append(f"Score vs field severity: Spearman rho = {rho:+.2f} (p = {p:.3f}, n = {ok.sum()}).")
        lines += ["", "| Priority band | Visits | Mean severity |", "|---|---:|---:|"]
        lines += [f"| {r.band} | {r['count']} | {r['mean']:.2f} |" for _, r in per.iterrows()]
    if proxy is not None:
        pv = sample(proxy["meta"], proxy["score"])
        ok = np.isfinite(pv) & np.isfinite(sev)
        if ok.sum() >= 3:
            pred = (pv[ok] >= 0.5).astype(int)        # persistent rule: Suspected in >= half the clear months
            obs = (sev[ok] >= t).astype(int)
            cm = confusion_matrix(obs, pred, labels=[0, 1])
            k = cohen_kappa_score(obs, pred) if len(set(obs)) > 1 or len(set(pred)) > 1 else float("nan")
            out["proxy_confusion"], out["proxy_kappa"] = cm, float(k)
            lines += ["", f"Proxy label (Suspected in >= half the clear months of the last {WINDOW_MONTHS}) vs field "
                          f"(severity >= {t}): kappa = {k:.2f}, n = {ok.sum()}.", "",
                      "| | proxy not at risk | proxy at risk |", "|---|---:|---:|",
                      f"| field not at risk | {cm[0, 0]} | {cm[0, 1]} |", f"| field at risk | {cm[1, 0]} | {cm[1, 1]} |"]
    out["text"] = "\n".join(lines) if lines else "No field point fell on a scored pixel."
    return out


# ============================================================================= run
def run(L_utm: dict, extent, roads=None, per_stratum: int | None = None, min_spacing_m: float | None = None,
        max_road_m: float | None = None, labels_file: Path | None = None, log=print) -> dict:
    import geopandas as gpd
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.warp import reproject

    from .plantation import CLASS_IDS
    per = per_stratum or C.FIELDPLAN_PER_STRATUM
    spacing = C.FIELDPLAN_MIN_SPACING_M if min_spacing_m is None else min_spacing_m
    sc = model_score() or proxy_score()
    if sc is None:
        raise FileNotFoundError("no risk rasters and no monthly composites: run train/maps or animate first")
    log(f"  field plan: score from the {'risk model' if sc['source'] == 'model' else 'decline proxy'}")
    # arecanut mask of the final map, resampled (mode) onto the score grid
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        cls = src.read(1)
        lc_meta = _grid_meta(src)
    areca = np.zeros(sc["meta"]["shape"], "uint8")
    reproject((cls == CLASS_IDS["Arecanut"]).astype("uint8"), areca, src_transform=lc_meta["transform"],
              src_crs=lc_meta["crs"], dst_transform=sc["meta"]["transform"], dst_crs=sc["meta"]["crs"],
              resampling=Resampling.mode)
    from . import maps as M
    inside = ~M._outside_mask(L_utm, sc["meta"])
    domain = interior((areca == 1) & inside & np.isfinite(sc["score"]))
    st, cut = strata(sc["score"], sc["unc"], domain)
    rd = road_distance(sc["meta"], roads)
    plan = draw_plan(st, sc["meta"], per, spacing, rd, max_road_m)
    if plan.empty:
        raise RuntimeError("field plan: no eligible pixels (check the road limit)")
    plan = _lonlat(plan, sc["meta"]["crs"])
    plan = plan.sample(frac=1.0, random_state=C.SEED).reset_index(drop=True)   # blind order
    plan.insert(0, "point_id", [f"{C.AOI[:3].upper()}F{i + 1:03d}" for i in range(len(plan))])
    plan["score"] = sc["score"][plan.row, plan.col].round(4)
    plan["score_uncertainty"] = sc["unc"][plan.row, plan.col].round(4)
    pix_ha = abs(sc["meta"]["transform"].a * sc["meta"]["transform"].e) / 1e4
    tab = pd.DataFrame([{"stratum_id": s, "priority_band": stratum_name(s)[0], "uncertainty": stratum_name(s)[1],
                         "area_ha": float((st == s).sum() * pix_ha), "target": per,
                         "drawn": int((plan.stratum_id == s).sum())} for s in range(9)])
    for k in ("maps", "tables"):
        out_dir(k).mkdir(parents=True, exist_ok=True)
    form = plan[["point_id", "lon", "lat"]].copy()
    for c in FIELD_COLUMNS[3:]:
        form[c] = ""
    form.to_csv(out_dir() / "field_plan.csv", index=False)
    plan.drop(columns=["row", "col"]).to_csv(out_dir("tables") / "field_plan_key.csv", index=False,
                                             float_format="%.2f")
    tab.to_csv(out_dir("tables") / "field_plan_strata.csv", index=False, float_format="%.1f")
    write_kml(plan, out_dir() / "field_plan.kml")
    gpd.GeoDataFrame(form, geometry=gpd.points_from_xy(plan.lon, plan.lat), crs=C.WGS84).to_file(
        out_dir() / "field_plan.gpkg", layer="field_plan", driver="GPKG")
    info = {"plan": plan, "score": sc, "strata_table": tab, "per_stratum": per, "spacing": spacing,
            "max_road_m": max_road_m, "min_pair_m": min_pairwise_m(plan), "unc_cuts": cut["unc_cuts"],
            "domain_ha": float(domain.sum() * pix_ha)}
    info["chips"] = chips(plan, out_dir("chips"), log)
    info["map"] = plan_map(L_utm, extent, sc, st, plan, spacing)
    if labels_file is not None:
        raw = pd.read_csv(labels_file)
        if is_field_schema(raw):
            field = validate_field_labels(raw)
            info["evaluation"] = evaluate(field, sc, sc if sc["source"] == "proxy" else proxy_score())
        else:
            log("  field evaluation skipped: labels file has no yld_severity column")
    info["report"] = write_report(info)
    log(f"  field plan: {len(plan)} visits, min spacing {info['min_pair_m']:.0f} m -> "
        f"{info['report'].relative_to(C.OUTPUTS.parent)}")
    return info


# ============================================================================= active learning: next visits
def garden_scores(sc: dict, gardens) -> pd.DataFrame:
    """Per garden: mean score and mean uncertainty over its pixels on the score grid, centroid, area."""
    from rasterio.features import rasterize
    g = gardens.to_crs(sc["meta"]["crs"])
    gid = rasterize(((geom, int(i)) for geom, i in zip(g.geometry, g.garden_id) if geom is not None),
                    out_shape=sc["meta"]["shape"], transform=sc["meta"]["transform"], fill=0, dtype="int32")
    ok = (gid > 0) & np.isfinite(sc["score"]) & np.isfinite(sc["unc"])
    n = int(gid.max()) + 1
    cnt = np.bincount(gid[ok], minlength=n)
    s = np.bincount(gid[ok], weights=sc["score"][ok], minlength=n) / np.maximum(cnt, 1)
    u = np.bincount(gid[ok], weights=sc["unc"][ok], minlength=n) / np.maximum(cnt, 1)
    c = g.geometry.representative_point()
    out = pd.DataFrame({"garden_id": g.garden_id.astype(int).to_numpy(), "x": c.x.to_numpy(), "y": c.y.to_numpy(),
                        "area_ha": (g.geometry.area / 1e4).to_numpy()})
    out["n_pixels"] = cnt[out.garden_id]
    out["score"], out["uncertainty"] = s[out.garden_id], u[out.garden_id]
    return out[out.n_pixels > 0].reset_index(drop=True)


def information_gain(score: np.ndarray, unc: np.ndarray) -> np.ndarray:
    """Expected information gain proxy: high P(at-risk) (within-taluk rank) x high uncertainty (rank), so a visit
    goes where the map says 'probably diseased' but is least sure."""
    r = lambda v: pd.Series(v).rank(pct=True).to_numpy()
    return r(score) * r(unc)


def rank_next_visits(gs: pd.DataFrame, visited: set, n: int, min_spacing_m: float, seed: int = C.SEED) -> pd.DataFrame:
    """Greedy: highest gain first, skipping visited gardens and any within min_spacing_m of one already picked.
    Exact ties are broken by a seeded random key, so the ranking is deterministic for a seed."""
    d = gs[~gs.garden_id.isin(visited)].sort_values("garden_id", kind="mergesort").copy()   # tie keys by garden
    d["gain"] = information_gain(d.score.to_numpy(), d.uncertainty.to_numpy())
    d["tie"] = np.random.default_rng(seed).random(len(d))
    d = d.sort_values(["gain", "tie"], ascending=[False, False], kind="mergesort")
    picked, xy = [], np.empty((0, 2))
    for _, r in d.iterrows():
        if len(xy) and np.min(np.hypot(xy[:, 0] - r.x, xy[:, 1] - r.y)) < min_spacing_m:
            continue
        picked.append(r)
        xy = np.vstack([xy, [r.x, r.y]])
        if len(picked) == n:
            break
    return pd.DataFrame(picked).drop(columns="tie").reset_index(drop=True)


def visited_gardens(labels_file: Path | None, gardens) -> set:
    """Gardens that already hold a field visit (points of a field-schema labels file)."""
    if labels_file is None or not Path(labels_file).exists():
        return set()
    import geopandas as gpd
    f = pd.read_csv(labels_file)
    if not {"lon", "lat"} <= set(f.columns):
        return set()
    pts = gpd.GeoDataFrame(f, geometry=gpd.points_from_xy(f.lon, f.lat), crs=C.WGS84).to_crs(gardens.crs)
    j = gpd.sjoin(pts, gardens[["garden_id", "geometry"]], how="inner", predicate="within")
    return set(j.garden_id.astype(int))


def next_visits(n: int = 30, min_spacing_m: float | None = None, labels_file: Path | None = None,
                log=print) -> dict:
    import geopandas as gpd
    gp = C.OUTPUTS / "gardens" / C.AOI / "gardens.gpkg"
    if not gp.exists():
        raise FileNotFoundError("next-visits needs the garden objects: run --step gardens first")
    sc = model_score() or proxy_score()
    if sc is None:
        raise FileNotFoundError("no risk rasters and no monthly composites")
    gardens = gpd.read_file(gp)[["garden_id", "geometry"]]
    gs = garden_scores(sc, gardens)
    visited = visited_gardens(labels_file, gardens)
    spacing = C.FIELDPLAN_MIN_SPACING_M if min_spacing_m is None else min_spacing_m
    nv = rank_next_visits(gs, visited, n, spacing)
    nv = _lonlat(nv, sc["meta"]["crs"])
    nv.insert(0, "point_id", [f"{C.AOI[:3].upper()}N{i + 1:03d}" for i in range(len(nv))])
    nv.insert(1, "visit_rank", np.arange(1, len(nv) + 1))
    form = nv[["point_id", "lon", "lat"]].copy()
    for c in FIELD_COLUMNS[3:]:
        form[c] = ""
    out_dir("tables").mkdir(parents=True, exist_ok=True)
    form.to_csv(out_dir() / "next_visits.csv", index=False)
    nv.to_csv(out_dir("tables") / "next_visits_key.csv", index=False, float_format="%.4f")
    write_kml(nv, out_dir() / "next_visits.kml")
    log(f"  next visits: {len(nv)} gardens ({len(visited)} already visited excluded), score from the "
        f"{'risk model' if sc['source'] == 'model' else 'decline proxy'}")
    return {"next": nv, "visited": visited, "score_source": sc["source"]}


# ============================================================================= QField round trip
def import_filled(gpkg: Path, labels_csv: Path, layer: str = "field_plan") -> pd.DataFrame:
    """Read the field_plan layer edited in QField, keep visited rows (severity filled), validate them against the
    schema and merge them into labels_csv (one row per point_id; the latest visit_date wins)."""
    import geopandas as gpd
    g = gpd.read_file(gpkg, layer=layer)
    if "lon" not in g or g["lon"].isna().any():
        g["lon"], g["lat"] = g.geometry.to_crs(C.WGS84).x.round(6), g.geometry.to_crs(C.WGS84).y.round(6)
    df = pd.DataFrame(g.drop(columns="geometry"))
    sev = df["yld_severity"].replace("", np.nan) if "yld_severity" in df else pd.Series(dtype=float)
    df = df[sev.notna()].copy()
    if df.empty:
        raise ValueError(f"{Path(gpkg).name}: no visited points (yld_severity empty everywhere)")
    df = validate_field_labels(df[[c for c in FIELD_COLUMNS if c in df.columns]])
    if Path(labels_csv).exists():
        old = validate_field_labels(pd.read_csv(labels_csv))
        df = pd.concat([old, df], ignore_index=True)
    df = df.sort_values(["point_id", "visit_date"]).drop_duplicates("point_id", keep="last").reset_index(drop=True)
    out = df.copy()
    out["visit_date"] = out["visit_date"].dt.strftime("%Y-%m-%d")
    out[FIELD_COLUMNS].to_csv(labels_csv, index=False)
    return df
