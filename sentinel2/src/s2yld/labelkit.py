"""Labelling kit: stratified reference sample -> CSV + KML (Google Earth Pro) + image-chip sheets,
and ingestion of the labelled file for design-based accuracy assessment.

Strata = arecanut confidence levels (high / moderate / possible) + the three other classes of the
final map, so both commission and omission of arecanut can be estimated (see accuracy.py).
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.backends.backend_pdf import PdfPages

from . import config as C
from . import style as S
from .imagery import percentile_stretch, read_stack, rgb_array
from .plantation import CLASS_IDS, ID_CLASS

KML_NS = "http://www.opengis.net/kml/2.2"
STRATA = ["Arecanut - high", "Arecanut - moderate", "Arecanut - possible",
          "Forest & other tree crops", "Other vegetation", "Non-vegetation"]
ALIASES = {
    "arecanut": "Arecanut", "areca": "Arecanut", "areca nut": "Arecanut", "supari": "Arecanut",
    "forest": "Forest & other tree crops", "coffee": "Forest & other tree crops", "tree": "Forest & other tree crops",
    "trees": "Forest & other tree crops", "forest & other tree crops": "Forest & other tree crops",
    "rubber": "Forest & other tree crops", "coconut": "Forest & other tree crops",
    "other vegetation": "Other vegetation", "paddy": "Other vegetation", "rice": "Other vegetation",
    "fallow": "Other vegetation", "grass": "Other vegetation", "grassland": "Other vegetation",
    "non-vegetation": "Non-vegetation", "nonveg": "Non-vegetation", "built": "Non-vegetation",
    "water": "Non-vegetation", "bare": "Non-vegetation", "road": "Non-vegetation", "settlement": "Non-vegetation",
}


def strata_raster(final_cls: np.ndarray, conf: np.ndarray) -> np.ndarray:
    """0 = none, 1..6 = STRATA order."""
    st = np.zeros(final_cls.shape, dtype="uint8")
    st[conf == 3] = 1
    st[conf == 2] = 2
    st[conf == 1] = 3
    st[(final_cls == CLASS_IDS["Forest & other tree crops"]) & (conf == 0)] = 4
    st[final_cls == CLASS_IDS["Other vegetation"]] = 5
    st[final_cls == CLASS_IDS["Non-vegetation"]] = 6
    return st


def stratum_map_class(stratum: str) -> str:
    if stratum.startswith("Arecanut - high") or stratum.startswith("Arecanut - moderate"):
        return "Arecanut"
    if stratum == "Arecanut - possible":
        return "Forest & other tree crops"  # folded into tree crops in the final map
    return stratum


def draw_sample(strata: np.ndarray, meta: dict, p_areca: np.ndarray, per_stratum: int = C.LABELKIT_PER_STRATUM,
                seed: int = C.SEED) -> tuple[pd.DataFrame, dict]:
    rng = np.random.default_rng(seed)
    t = meta["transform"]
    rows, areas = [], {}
    pix_ha = abs(t.a * t.e) / 1e4
    for i, name in enumerate(STRATA, start=1):
        rr, cc = np.nonzero(strata == i)
        areas[name] = float(len(rr) * pix_ha)
        if len(rr) == 0:
            continue
        pick = rng.choice(len(rr), size=min(per_stratum, len(rr)), replace=False)
        for k in pick:
            x, y = t * (cc[k] + 0.5, rr[k] + 0.5)
            rows.append({"stratum": name, "row": int(rr[k]), "col": int(cc[k]), "x": x, "y": y,
                         "p_arecanut_rf": round(float(p_areca[rr[k], cc[k]]), 3)})
    df = pd.DataFrame(rows).sample(frac=1.0, random_state=seed).reset_index(drop=True)  # blind order
    g = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.x, df.y), crs=C.UTM).to_crs(C.WGS84)
    df["lon"], df["lat"] = g.geometry.x.round(6), g.geometry.y.round(6)
    df.insert(0, "id", [f"{C.AOI[:3].upper()}{i + 1:03d}" for i in range(len(df))])
    df["map_class"] = df["stratum"].map(stratum_map_class)
    df["label"] = ""
    df["notes"] = ""
    return df, areas


def write_kml(df: pd.DataFrame, path: Path) -> Path:
    ET.register_namespace("", KML_NS)
    kml = ET.Element(f"{{{KML_NS}}}kml")
    doc = ET.SubElement(kml, f"{{{KML_NS}}}Document")
    ET.SubElement(doc, f"{{{KML_NS}}}name").text = f"{C.TALUK_NAME} arecanut reference points"
    ET.SubElement(doc, f"{{{KML_NS}}}description").text = (
        "Set the 'label' field to one of: Arecanut, Forest & other tree crops, Other vegetation, Non-vegetation. "
        "Judge the 10 m pixel at the point. Do not look at the predicted class first.")
    for _, r in df.iterrows():
        pm = ET.SubElement(doc, f"{{{KML_NS}}}Placemark")
        ET.SubElement(pm, f"{{{KML_NS}}}name").text = r["id"]
        ed = ET.SubElement(pm, f"{{{KML_NS}}}ExtendedData")
        for key in ("label", "notes"):
            d = ET.SubElement(ed, f"{{{KML_NS}}}Data", name=key)
            ET.SubElement(d, f"{{{KML_NS}}}value").text = str(r.get(key, "") or "")
        pt = ET.SubElement(pm, f"{{{KML_NS}}}Point")
        ET.SubElement(pt, f"{{{KML_NS}}}coordinates").text = f"{r['lon']},{r['lat']},0"
    ET.ElementTree(kml).write(path, xml_declaration=True, encoding="UTF-8")
    return path


def read_kml(path: Path) -> pd.DataFrame:
    ns = {"k": KML_NS}
    root = ET.parse(path).getroot()
    rows = []
    for pm in root.iter(f"{{{KML_NS}}}Placemark"):
        name = (pm.findtext("k:name", default="", namespaces=ns) or "").strip()
        coords = pm.findtext(".//k:coordinates", default="", namespaces=ns).strip().split(",")
        rec = {"id": name, "lon": float(coords[0]), "lat": float(coords[1])}
        for d in pm.iter(f"{{{KML_NS}}}Data"):
            rec[d.get("name")] = (d.findtext("k:value", default="", namespaces=ns) or "").strip()
        desc = pm.findtext("k:description", default="", namespaces=ns) or ""
        m = re.search(r"label\s*[:=]\s*([^\n;<]+)", desc, flags=re.I)
        if m and not rec.get("label"):
            rec["label"] = m.group(1).strip()
        rows.append(rec)
    return pd.DataFrame(rows)


def normalise_label(v) -> str | None:
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return None
    t = re.sub(r"\s+", " ", str(v).strip().lower())
    if not t:
        return None
    if t in ALIASES:
        return ALIASES[t]
    for c in C.LC_CLASSES:
        if t == c.lower():
            return c
    raise ValueError(f"Unknown reference label {v!r}. Use one of {C.LC_CLASSES} (or aliases: {sorted(ALIASES)}).")


def read_reference(path: Path) -> pd.DataFrame:
    """CSV (id/lon/lat/label), KML (from write_kml or Google Earth Pro) or GeoJSON/GPKG with a 'label' field."""
    path = Path(path)
    suf = path.suffix.lower()
    if suf == ".csv":
        df = pd.read_csv(path)
    elif suf == ".kml":
        df = read_kml(path)
    elif suf in (".geojson", ".json", ".gpkg", ".shp"):
        g = gpd.read_file(path).to_crs(C.WGS84)
        df = pd.DataFrame(g.drop(columns="geometry"))
        df["lon"], df["lat"] = g.geometry.x, g.geometry.y
    else:
        raise ValueError(f"Unsupported reference file type: {suf}")
    missing = {"lon", "lat", "label"} - set(df.columns)
    if missing:
        raise ValueError(f"Reference file {path.name} is missing columns {sorted(missing)}")
    df["ref_class"] = df["label"].map(normalise_label)
    return df


def attach_strata(ref: pd.DataFrame, strata: np.ndarray, meta: dict) -> pd.DataFrame:
    """Look up the stratum and map class at each labelled point (points outside the taluk are dropped)."""
    g = gpd.GeoDataFrame(ref, geometry=gpd.points_from_xy(ref.lon, ref.lat), crs=C.WGS84).to_crs(C.UTM)
    inv = ~meta["transform"]
    cols, rows = inv * (g.geometry.x.values, g.geometry.y.values)
    rows, cols = np.floor(rows).astype(int), np.floor(cols).astype(int)
    H, W = strata.shape
    ok = (rows >= 0) & (rows < H) & (cols >= 0) & (cols < W)
    st = np.zeros(len(g), dtype=int)
    st[ok] = strata[rows[ok], cols[ok]]
    out = pd.DataFrame(ref).assign(stratum=[STRATA[s - 1] if s > 0 else None for s in st])
    out = out[out["stratum"].notna()].copy()
    out["map_class"] = out["stratum"].map(stratum_map_class)
    return out


# ------------------------------------------------------------------ chip sheets
def chip_sheets(df: pd.DataFrame, dry_path: Path, post_path: Path, out_dir: Path, per_page: int = 6,
                half_m: float = C.CHIP_HALF_M) -> list[Path]:
    """Per point: FCC, true colour and dry-vs-post NDVI change, 600 m windows, crosshair on the pixel."""
    ds, meta = read_stack(dry_path)
    dp, _ = read_stack(post_path)
    res = abs(meta["transform"].a)
    hw = int(round(half_m / res))
    fcc = percentile_stretch(rgb_array(ds, "FCC"), gamma=0.85)
    tc = percentile_stretch(rgb_array(ds, "TrueColour"), gamma=0.85)
    nd = lambda d: (d["B08"].values - d["B04"].values) / (d["B08"].values + d["B04"].values + 1e-9)
    dndvi = nd(dp) - nd(ds)
    pages, pdf_path = [], out_dir / "reference_chips.pdf"
    H, W = meta["shape"]
    with PdfPages(pdf_path) as pdf:
        for start in range(0, len(df), per_page):
            chunk = df.iloc[start:start + per_page]
            fig, axes = plt.subplots(len(chunk), 3, figsize=(9, 3.0 * len(chunk)))
            axes = np.atleast_2d(axes)
            for (_, r), axr in zip(chunk.iterrows(), axes):
                r0, r1 = max(0, r["row"] - hw), min(H, r["row"] + hw)
                c0, c1 = max(0, r["col"] - hw), min(W, r["col"] + hw)
                cy, cx = r["row"] - r0, r["col"] - c0
                for ax, img, ttl in ((axr[0], fcc[r0:r1, c0:c1], "FCC (B8-B4-B3), dry 2025"),
                                     (axr[1], tc[r0:r1, c0:c1], "True colour, dry 2025"),
                                     (axr[2], dndvi[r0:r1, c0:c1], "NDVI change Oct-Dec vs Jan-Apr (blue = greener)")):
                    if img.ndim == 3:
                        ax.imshow(img, interpolation="nearest")
                    else:
                        ax.imshow(img, cmap=S.DIVERGING, vmin=-0.3, vmax=0.3, interpolation="nearest")
                    ax.plot([cx], [cy], marker="+", color="yellow", markersize=14, mew=1.6)
                    ax.add_patch(plt.Rectangle((cx - 0.5, cy - 0.5), 1, 1, fill=False, ec="yellow", lw=1))
                    ax.set_xticks([])
                    ax.set_yticks([])
                    ax.set_title(ttl, fontsize=8, loc="left", weight="normal")
                axr[0].set_ylabel(f"{r['id']}\n{r['lat']:.5f}N {r['lon']:.5f}E", fontsize=8, rotation=0,
                                  ha="right", va="center", labelpad=8)
            fig.suptitle(f"{C.TALUK_NAME} reference points {start + 1}-{start + len(chunk)} "
                         "(600 m windows; label the pixel under the crosshair)", x=0.01, ha="left", fontsize=10,
                         weight="bold")
            fig.tight_layout()
            p = out_dir / f"chips_{start // per_page + 1:03d}.png"
            fig.savefig(p, dpi=110)
            pdf.savefig(fig)
            plt.close(fig)
            pages.append(p)
    return pages + [pdf_path]


def build_labelkit(final_cls: np.ndarray, conf: np.ndarray, p_areca: np.ndarray, meta: dict) -> dict:
    out = C.LABELLING
    out.mkdir(parents=True, exist_ok=True)
    strata = strata_raster(final_cls, conf)
    df, areas = draw_sample(strata, meta, p_areca)
    # Blind CSV for labelling (no predicted class shown), plus a key kept separately.
    df[["id", "lon", "lat", "label", "notes"]].to_csv(out / "reference_points.csv", index=False)
    df.to_csv(out / "reference_points_key.csv", index=False)
    pd.Series(areas, name="area_ha").rename_axis("stratum").to_csv(out / "strata_area_ha.csv")
    write_kml(df, out / "reference_points.kml")
    chips = chip_sheets(df, C.IMAGERY / f"s2_{C.PLANTATION_YEAR}_dry.tif",
                        C.IMAGERY / f"s2_{C.PLANTATION_YEAR - 1}_post.tif", out)
    return {"n_points": len(df), "strata_area_ha": areas, "chips": chips, "dir": out}


def assess(reference_file: Path, final_cls: np.ndarray, conf: np.ndarray, meta: dict) -> dict | None:
    """Design-based accuracy + area estimate of the final map from a labelled reference file."""
    from .accuracy import stratified_estimates
    ref = read_reference(reference_file)
    ref = ref[ref["ref_class"].notna()]
    if ref.empty:
        print("  reference file has no labels yet; skipping accuracy assessment", flush=True)
        return None
    strata = strata_raster(final_cls, conf)
    s = attach_strata(ref, strata, meta)
    t = meta["transform"]
    pix_ha = abs(t.a * t.e) / 1e4
    areas = {name: float((strata == i).sum() * pix_ha) for i, name in enumerate(STRATA, start=1)}
    est = stratified_estimates(s, areas, C.LC_CLASSES)
    est["area"].to_csv(C.TABLES / "reference_area_estimates.csv", index=False)
    est["accuracy"].to_csv(C.TABLES / "reference_accuracy.csv", index=False)
    est["confusion_counts"].to_csv(C.TABLES / "reference_confusion_counts.csv")
    return est
