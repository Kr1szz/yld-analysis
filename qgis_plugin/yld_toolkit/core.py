"""QGIS-independent logic of the YLD Toolkit plugin.

The module only imports the standard library. It finds the merged-pipeline repository, builds the
run_pipeline.py command line, lists the output layers the pipeline has produced for a taluk (with the style
each should get), and reads the acreage table. The QGIS parts (algorithms.py, styles.py) call these
functions, and the plugin tests exercise them without QGIS.
"""
from __future__ import annotations

import csv
import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

RAINFALL_DIR = "rainfall"
SENTINEL_DIR = "sentinel2"
RUNNER = "pipeline/run_pipeline.py"

STAGES = ["all", "rainfall", "sentinel"]
AOIS = ["sringeri", "sulya"]
SENTINEL_STEPS = ["extract", "boundaries", "imagery", "ancillary", "plantation", "train", "maps", "report"]
DEFAULT_STEPS = "train,maps,report"

# Palettes mirror sentinel2/src/s2yld/config.py, so QGIS matches the PNG maps.
LANDCOVER_CLASSES = [(1, "Arecanut", "#8c2d04"), (2, "Forest & other tree crops", "#1c5cab"),
                     (3, "Other vegetation", "#eda100"), (4, "Non-vegetation", "#898781")]
CONFIDENCE_CLASSES = [(3, "High confidence", "#8c2d04"), (2, "Moderate confidence", "#e6550d"),
                      (1, "Possible (low confidence)", "#fdae6b")]
YLD_CLASSES = [("Healthy", "#0ca30c"), ("Stressed", "#fab219"), ("Suspected YLD", "#d03b3b"),
               ("Non-canopy", "#898781")]
WORLDCOVER_CLASSES = [(10, "Tree cover", "#006400"), (20, "Shrubland", "#ffbb22"), (30, "Grassland", "#ffff4c"),
                      (40, "Cropland", "#f096ff"), (50, "Built-up", "#fa0000"), (60, "Bare / sparse", "#b4b4b4"),
                      (80, "Water", "#0064c8"), (90, "Herbaceous wetland", "#0096a0"), (95, "Mangroves", "#00cf75")]
RISK_RAMP = ["#fbe3d9", "#f3a98a", "#eb6834", "#b5302f", "#7a1d1d"]
ARECA_RAMP = ["#fff5eb", "#fdbe85", "#fd8d3c", "#d94701", "#8c2d04"]
INDEX_RAMP = ["#a50026", "#f46d43", "#fee08b", "#d9ef8b", "#66bd63", "#006837"]
# Sentinel-2 composite band order (1-based) in s2_<year>_<season>.tif
S2_BAND_INDEX = {b: i + 1 for i, b in enumerate(["B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12"])}

GROUPS = ["Boundaries & context", "Field points", "YLD risk", "Plantation map", "Vegetation indices",
          "Sentinel-2 imagery", "Ancillary", "Rainfall (WRD-SMS)"]


@dataclass(frozen=True)
class LayerSpec:
    """One layer to add to QGIS: where it is, how to open and style it, and where it goes in the tree."""
    name: str
    path: Path
    kind: str            # "raster" | "vector" | "points_csv" | "table_csv"
    group: str
    style: str
    sublayer: str | None = None
    visible: bool = True
    band: int = 1


def validate_repo(root: str | os.PathLike) -> Path:
    """Return the repository root, or raise ValueError if it is not the merged YLD pipeline."""
    p = Path(root).expanduser().resolve()
    missing = [n for n in (RUNNER, RAINFALL_DIR, SENTINEL_DIR) if not (p / n).exists()]
    if missing:
        raise ValueError(f"{p} is not the YLD repository (missing: {', '.join(missing)})")
    return p


def find_python(preferred: str | None = None) -> str:
    """Interpreter for run_pipeline.py: never QGIS's own executable, which is not a Python CLI on every OS."""
    if preferred:
        return preferred
    for name in ("python3", "python"):
        exe = shutil.which(name)
        if exe:
            return exe
    if Path(sys.executable).name.lower().startswith("python"):
        return sys.executable
    raise ValueError("No Python interpreter found on PATH; set the Python interpreter parameter")


def parse_steps(text: str) -> list[str]:
    text = (text or "").strip()
    if text in ("", "all"):
        return list(SENTINEL_STEPS) if text == "all" else DEFAULT_STEPS.split(",")
    steps = [s.strip() for s in re.split(r"[,\s]+", text) if s.strip()]
    bad = [s for s in steps if s not in SENTINEL_STEPS]
    if bad:
        raise ValueError(f"Unknown Sentinel-2 step(s): {', '.join(bad)}; choose from {', '.join(SENTINEL_STEPS)}")
    return sorted(dict.fromkeys(steps), key=SENTINEL_STEPS.index)


def pipeline_command(root: str | os.PathLike, python: str, stage: str = "all", aoi: str = "all",
                     steps: str = DEFAULT_STEPS, rainfall_features: bool = True) -> list[str]:
    """Argument list for run_pipeline.py (run with cwd = repository root)."""
    root = validate_repo(root)
    if stage not in STAGES:
        raise ValueError(f"stage must be one of {STAGES}")
    if aoi not in AOIS + ["all"]:
        raise ValueError(f"aoi must be one of {AOIS + ['all']}")
    return [python, "-u", str(root / RUNNER), "--stage", stage, "--aoi", aoi,
            "--sentinel-step", ",".join(parse_steps(steps)),
            "--rainfall-features", "on" if rainfall_features else "off"]


def discover_layers(root: str | os.PathLike, aoi: str, include_extras: bool = True) -> list[LayerSpec]:
    """Every pipeline output for one taluk that exists on disk, in the order it should appear (top first)."""
    root = validate_repo(root)
    s2 = root / SENTINEL_DIR
    img, bnd, out = s2 / "data" / "imagery" / aoi, s2 / "data" / "boundaries", root / "outputs" / "sentinel2" / aoi
    taluk = aoi.capitalize()
    specs: list[LayerSpec] = []

    def add(name, path, kind, group, style, **kw):
        if Path(path).exists():
            specs.append(LayerSpec(name, Path(path), kind, group, style, **kw))

    g = "Boundaries & context"
    add(f"{taluk} taluk", bnd / f"admin_boundaries_{aoi}.gpkg", "vector", g, "taluk", sublayer="taluk")
    add("Neighbouring taluks", bnd / f"admin_boundaries_{aoi}.gpkg", "vector", g, "taluks", sublayer="taluks")
    add("District", bnd / f"admin_boundaries_{aoi}.gpkg", "vector", g, "district", sublayer="district")
    add("Places (OSM)", bnd / f"osm_{aoi}.gpkg", "vector", g, "places", sublayer="places")
    add("Major roads (OSM)", bnd / f"osm_{aoi}.gpkg", "vector", g, "roads", sublayer="roads")

    g = "Field points"
    add("YLD proxy classes (GEE points)", out / "tables" / "labels.csv", "points_csv", g, "yld_points")
    add("Reference sample (to label)", out / "labelling" / "reference_points.csv", "points_csv", g, "reference",
        visible=False)

    g = "YLD risk"
    for i, model in enumerate(("RandomForest", "SVM", "AdaBoost")):
        add(f"P(At-risk), {model}", img / f"risk_probability_{model}.tif", "raster", g, "risk", visible=i == 0)

    g = "Plantation map"
    add("Arecanut confidence (RF)", img / "arecanut_confidence_RF.tif", "raster", g, "confidence")
    add("Land cover (final)", img / "landcover_final.tif", "raster", g, "landcover", visible=False)
    if include_extras:
        add("P(Arecanut), RandomForest", img / "p_arecanut_RandomForest.tif", "raster", g, "areca_prob", visible=False)
        for model in ("RandomForest", "SVM", "AdaBoost"):
            add(f"Land cover, {model} (unconstrained)", img / f"landcover_{model}.tif", "raster", g, "landcover",
                visible=False)

    g = "Vegetation indices"
    for year in (2025, 2024, 2023):
        for ix in ("NDRE", "NDVI", "NDMI"):
            if ix != "NDRE" and not include_extras:
                continue
            add(f"{ix} {year} (Jan-Apr)", img / f"s2_{year}_dry_{ix}.tif", "raster", g, f"index_{ix.lower()}",
                visible=False)

    g = "Sentinel-2 imagery"
    for year in (2025, 2024, 2023):
        add(f"FCC B8-B4-B3, {year} (Jan-Apr)", img / f"s2_{year}_dry.tif", "raster", g, "fcc", visible=year == 2025)
    if include_extras:
        add("FCC B8-B4-B3, 2024 (Oct-Dec)", img / "s2_2024_post.tif", "raster", g, "fcc", visible=False)

    if include_extras:
        g = "Ancillary"
        add("Elevation (Copernicus DEM)", img / "anc_dem.tif", "raster", g, "dem", visible=False, band=1)
        add("Slope (degrees)", img / "anc_dem.tif", "raster", g, "slope", visible=False, band=2)
        add("ESA WorldCover 2021", img / "anc_worldcover.tif", "raster", g, "worldcover", visible=False)
        add("Sentinel-1 VH (dB), 2025", img / "anc_s1_2025_dry.tif", "raster", g, "gray", visible=False, band=2)

    g = "Rainfall (WRD-SMS)"
    add("Monthly rainfall + gauge features", root / "outputs" / "rainfall" / "analysis" / "rainfall_monthly_integration.csv", "table_csv",
        g, "table")
    add(f"Monthly rainfall, {taluk} (ERA5 + gauge)", out / "tables" / "monthly_rainfall_complete.csv", "table_csv",
        g, "table", visible=False)
    return specs


def acreage_summary(root: str | os.PathLike, aoi: str) -> list[tuple[str, float, float]]:
    """(class, hectares, % of taluk) rows of the final plantation map, or [] if not produced yet."""
    path = validate_repo(root) / "outputs" / "sentinel2" / aoi / "tables" / "plantation_acreage.csv"
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        return [(r["class"], float(r["area_ha"]), float(r["pct_of_taluk"])) for r in csv.DictReader(fh)
                if r["map"].startswith("Final") and r["class"] != "No data"]


def csv_points_uri(path: Path, x: str = "lon", y: str = "lat", crs: str = "EPSG:4326") -> str:
    """QGIS delimited-text URI for a lon/lat CSV."""
    return f"{Path(path).resolve().as_uri()}?type=csv&delimiter=,&xField={x}&yField={y}&crs={crs}&detectTypes=yes"


def csv_table_uri(path: Path) -> str:
    """QGIS delimited-text URI for a CSV without geometry."""
    return f"{Path(path).resolve().as_uri()}?type=csv&delimiter=,&geomType=none&detectTypes=yes"
