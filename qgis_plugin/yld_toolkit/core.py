"""QGIS-independent logic of the YLD Toolkit plugin.

The module only imports the standard library. It finds the merged-pipeline repository, builds the
run_pipeline.py command line, lists the output layers the pipeline has produced for a taluk (with the style
each should get), and reads the acreage table. The QGIS parts (algorithms.py, styles.py) call these
functions, and the plugin tests exercise them without QGIS.
"""
from __future__ import annotations

import csv
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

RAINFALL_DIR = "rainfall"
SENTINEL_DIR = "sentinel2"
RUNNER = "pipeline/run_pipeline.py"
COMBINED_RUNNER = "pipeline/run_combined.py"

# Must match run_pipeline.py --stage choices (tested). "combined" and "animate" are opt-in stages.
STAGES = ["all", "rainfall", "sentinel", "combined", "animate", "comparison", "rain_yld"]
AOIS = ["sringeri", "sulya", "koppa", "thirthahalli"]   # enabled taluks of sentinel2/aois.yaml
PUBLISHED_AOIS = ["sringeri", "sulya"]                   # what "all" / "both" means (in_all in aois.yaml)
SENTINEL_STEPS = ["extract", "boundaries", "imagery", "ancillary", "plantation", "train", "maps", "report"]
# opt-in steps; never part of "all" (must match run_pipeline.py)
SENTINEL_OPT_IN_STEPS = ["s1", "s3", "experiments", "comparison", "features", "temporal", "monsoon", "sensors_monthly",
                         "rain_yld", "yld_spread", "fieldplan", "ordinal", "gardens", "next-visits", "qfield"]
DEFAULT_STEPS = "train,maps,report"

# Palettes mirror sentinel2/src/s2yld (config.py, maps.py, animate.py), so QGIS matches the PNG maps (tested).
LANDCOVER_CLASSES = [(1, "Arecanut", "#8c2d04"), (2, "Forest & other tree crops", "#1c5cab"),
                     (3, "Other vegetation", "#eda100"), (4, "Non-vegetation", "#898781")]
CONFIDENCE_CLASSES = [(3, "High confidence", "#8c2d04"), (2, "Moderate confidence", "#c8662b"),
                      (1, "Possible (low confidence)", "#f3c9a8")]
YLD_CLASSES = [("Healthy", "#0ca30c"), ("Stressed", "#fab219"), ("Suspected YLD", "#d03b3b"),
               ("Non-canopy", "#898781")]
DECLINE_CLASSES = [(1, "Healthy", "#b9dcb9"), (2, "Stressed", "#fab219"), (3, "Suspected decline", "#d03b3b"),
                   (4, "Persistent decline", "#6b1414")]
WORLDCOVER_CLASSES = [(10, "Tree cover", "#006400"), (20, "Shrubland", "#ffbb22"), (30, "Grassland", "#ffff4c"),
                      (40, "Cropland", "#f096ff"), (50, "Built-up", "#fa0000"), (60, "Bare / sparse", "#b4b4b4"),
                      (80, "Water", "#0064c8"), (90, "Herbaceous wetland", "#0096a0"), (95, "Mangroves", "#00cf75")]
RISK_RAMP = ["#fbe3d9", "#f3a98a", "#eb6834", "#b5302f", "#7a1d1d"]
ARECA_RAMP = ["#fff5eb", "#fdbe85", "#fd8d3c", "#d94701", "#8c2d04"]
GREENS = ["#f7fcf5", "#d3eecd", "#98d594", "#4bb062", "#157f3b", "#00441b"]   # matplotlib "Greens"
BLUES = ["#f7fbff", "#d0e1f2", "#94c4df", "#4a98c9", "#1764ab", "#08306b"]    # matplotlib "Blues"
# (ramp, value range) per index, as maps.index_maps
INDEX_STYLES = {"NDVI": (GREENS, (0.2, 0.9)), "NDRE": (GREENS, (0.15, 0.65)), "NDMI": (BLUES, (-0.1, 0.45))}
REFERENCE_LABELS = ["Arecanut", "Forest & other tree crops", "Other vegetation", "Non-vegetation"]
# multi-sensor layers (ramps match outputs/sentinel1|sentinel3 maps; tested against matplotlib)
ORANGES = ["#fff5eb", "#fdd9b4", "#fda762", "#f3701b", "#c54102", "#7f2704"]   # LST
YLGN = ["#ffffe5", "#e5f5ac", "#a2d88a", "#4cb063", "#15793e", "#004529"]      # GIFAPAR
# Improvements round layers (colours match the PNG maps: map_18 hotspots, map_23 garden priority, map_25 monitor)
HOTSPOT_CLASSES = [("hot", "#b2182b", "Hot spot (decline cluster)"), ("cold", "#2166ac", "Cold spot"),
                   ("not significant", "#d9d9d9", "Not significant")]
PRIORITY_BAND_CLASSES = [("Top 10%", "#b2182b"), ("Next 15%", "#ef8a62"), ("Remaining 75%", "#d9d9d9")]
SEVERITY_CLASSES = [(0, "0 none", "#1a9850"), (1, "1 slight", "#a6d96a"), (2, "2 moderate", "#fee08b"),
                    (3, "3 severe", "#f46d43"), (4, "4 crown reduction / dead", "#a50026")]
MONITOR_BINS = [(0, 5, "#fbe3d9"), (5, 10, "#f3a98a"), (10, 25, "#eb6834"), (25, 50, "#b5302f"),
                (50, 100.0001, "#7a1d1d")]
UTM_EPSG = "EPSG:32643"       # both taluks (sentinel2/src/s2yld/config.py UTM)
S1_RGB = (1, 2, 3)            # anc_s1_<year>_<season>.tif: VV dB, VH dB, VH-VV dB (+ RVI as band 4)
S3_SYN_FCC = (7, 3, 2)        # s3_syn_<year>_<season>.tif band order Oa04, Oa06, Oa08, Oa11, Oa12, Oa16, Oa17, S5, S6
VARIANTS = ["s2_only", "s1", "s3opt", "lst", "s1_lst", "all", "s1_only", "s3opt_only"]
# Sentinel-2 composite band order (1-based) in s2_<year>_<season>.tif
S2_BAND_INDEX = {b: i + 1 for i, b in enumerate(["B02", "B03", "B04", "B05", "B06", "B07", "B08", "B8A", "B11", "B12"])}

GROUPS = ["Boundaries & context", "Field points", "Combined model (rainfall + satellite)", "YLD risk",
          "Spread & uncertainty", "Gardens & field visits", "Monitoring", "Monthly YLD decline", "Plantation map",
          "Vegetation indices", "Monthly NDRE", "Monthly NDVI", "Sentinel-2 imagery", "Sentinel-1", "Sentinel-3",
          "Variants", "Drainage & soil", "Ancillary", "Rainfall (WRD-SMS)"]
MONTHLY_GROUPS = ("Monthly YLD decline", "Monthly NDRE", "Monthly NDVI")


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
    subset: str | None = None                     # provider filter, e.g. one taluk of a shared table
    temporal: tuple[str, str] | None = None       # ISO start/end for the Temporal Controller
    editable: bool = False
    rgb: tuple[int, int, int] | None = None       # band triple for multi-band composites
    xy: tuple[str, str, str] = ("lon", "lat", "EPSG:4326")   # x field, y field, CRS of a points CSV


def validate_repo(root: str | os.PathLike) -> Path:
    """Return the repository root, or raise ValueError if it is not the merged YLD pipeline."""
    p = Path(root).expanduser().resolve()
    missing = [n for n in (RUNNER, RAINFALL_DIR, SENTINEL_DIR) if not (p / n).exists()]
    if missing:
        raise ValueError(f"{p} is not the YLD repository (missing: {', '.join(missing)})")
    return p


def venv_python(folder: str | os.PathLike) -> Path | None:
    """The interpreter of ``<folder>/.venv`` on POSIX or Windows, if it exists."""
    for rel in (("bin", "python"), ("Scripts", "python.exe")):
        p = Path(folder) / ".venv" / Path(*rel)
        if p.exists():
            return p
    return None


def find_python(preferred: str | None = None, root: str | os.PathLike | None = None) -> str:
    """Interpreter for run_pipeline.py: never QGIS's own executable, which is not a Python CLI on every OS.

    Order: the explicit choice, the repository ``.venv``, then python3/python on PATH (skipping the
    Windows Store "python.exe" stub, which only opens the Store).
    """
    if preferred:
        return preferred
    if root is not None and (v := venv_python(root)):
        return str(v)
    for name in ("python3", "python"):
        exe = shutil.which(name)
        if exe and "WindowsApps" not in exe:
            return exe
    if Path(sys.executable).name.lower().startswith("python"):
        return sys.executable
    raise ValueError("No Python interpreter found; set the Python interpreter parameter")


def parse_steps(text: str) -> list[str]:
    text = (text or "").strip()
    if text in ("", "all"):
        return list(SENTINEL_STEPS) if text == "all" else DEFAULT_STEPS.split(",")
    known = SENTINEL_STEPS + SENTINEL_OPT_IN_STEPS
    steps = [s.strip() for s in re.split(r"[,\s]+", text) if s.strip()]
    bad = [s for s in steps if s not in known]
    if bad:
        raise ValueError(f"Unknown Sentinel-2 step(s): {', '.join(bad)}; choose from {', '.join(known)}")
    return sorted(dict.fromkeys(steps), key=known.index)


def pipeline_command(root: str | os.PathLike, python: str, stage: str = "all", aoi: str = "all",
                     steps: str = DEFAULT_STEPS, rainfall_features: bool = True, *, experiments: bool = False,
                     repeats: int | None = None) -> list[str]:
    """Argument list for run_pipeline.py (run with cwd = repository root)."""
    root = validate_repo(root)
    if stage not in STAGES:
        raise ValueError(f"stage must be one of {STAGES}")
    if aoi not in AOIS + ["all"]:
        raise ValueError(f"aoi must be one of {AOIS + ['all']}")
    if repeats is not None and repeats < 1:
        raise ValueError("repeats must be positive")
    cmd = [python, "-u", str(root / RUNNER), "--stage", stage, "--aoi", aoi,
           "--sentinel-step", ",".join(parse_steps(steps)),
           "--rainfall-features", "on" if rainfall_features else "off"]
    if stage == "combined":
        if repeats is not None:
            cmd += ["--combined-repeats", str(repeats)]
        if experiments:
            cmd.append("--experiments")
    return cmd


def predict_command(root: str | os.PathLike, python: str, points: str | os.PathLike, output: str | os.PathLike,
                    bundle: str | os.PathLike | None = None, rainfall: str | os.PathLike | None = None) -> list[str]:
    """Argument list for ``run_combined.py predict`` (the saved two-stage rainfall + satellite model)."""
    root = validate_repo(root)
    bundle = Path(bundle) if bundle else root / "outputs" / "combined" / "sringeri" / "models" / "combined_model.joblib"
    if not bundle.exists():
        raise ValueError(f"Combined model not found: {bundle}. Run the 'combined' stage first.")
    if not Path(points).exists():
        raise ValueError(f"Points file not found: {points}")
    cmd = [python, "-u", str(root / COMBINED_RUNNER), "predict", "--bundle", str(bundle), "--points", str(points),
           "--output", str(output)]
    if rainfall:
        cmd += ["--rainfall", str(rainfall)]
    return cmd


def format_command(cmd: list[str]) -> str:
    """Copy-pasteable command line for the log (paths with spaces are quoted)."""
    return subprocess.list2cmdline(cmd) if os.name == "nt" else shlex.join(cmd)


# ----------------------------------------------------------------------------- running the pipeline
class Cancelled(Exception):
    """The user cancelled a running subprocess; the whole process tree was stopped."""


def child_env(base: dict | None = None) -> dict:
    """Environment for the pipeline: no QGIS Python paths, unbuffered UTF-8 output."""
    env = dict(os.environ if base is None else base)
    for key in ("PYTHONHOME", "PYTHONPATH", "PYTHONSTARTUP", "PYTHONEXECUTABLE", "QGIS_PREFIX_PATH"):
        env.pop(key, None)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def terminate_tree(proc: subprocess.Popen, grace: float = 10.0) -> None:
    """Stop the process and everything it started (run_pipeline.py launches the stage scripts)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True, check=False)
        proc.wait()
        return
    try:
        os.killpg(proc.pid, signal.SIGTERM)  # the child leads its own session (start_new_session=True)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(proc.pid, signal.SIGKILL)  # stragglers in the group, or a parent that ignored SIGTERM
    except ProcessLookupError:
        pass
    proc.wait()


def run_streaming(cmd: list[str], cwd: str | os.PathLike, on_line, is_canceled, *, poll: float = 0.25,
                  grace: float = 10.0, env: dict | None = None) -> int:
    """Run ``cmd``, pass each output line to ``on_line`` and return the exit code.

    Output is read on a thread, so ``is_canceled`` is checked every ``poll`` seconds even while the
    pipeline is silent (training, downloads). Cancelling stops the whole process tree and raises
    :class:`Cancelled`.
    """
    kw = {}
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        kw["start_new_session"] = True
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding="utf-8", errors="replace", env=child_env() if env is None else env, **kw)
    lines: queue.Queue = queue.Queue()

    def reader():
        for line in proc.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=reader, daemon=True).start()
    try:
        while True:
            if is_canceled():
                terminate_tree(proc, grace)
                raise Cancelled(format_command(cmd))
            try:
                line = lines.get(timeout=poll)
            except queue.Empty:
                continue
            if line is None:
                break
            on_line(line.rstrip("\r\n"))
        return proc.wait()
    finally:
        proc.stdout.close()


def _years(folder: Path, pattern: str) -> list[int]:
    """Years in file names such as s2_<year>_dry.tif, newest first."""
    rx = re.compile(re.escape(pattern).replace(r"\*", r"(\d{4})") + "$")
    return sorted({int(m.group(1)) for f in folder.glob(pattern) if (m := rx.match(f.name))}, reverse=True)


def _has_bands(path: Path, n: int) -> bool:
    """True if a GeoTIFF has at least ``n`` bands (read from the header with the standard library only)."""
    if not path.exists():
        return False
    import struct
    try:
        with open(path, "rb") as fh:
            head = fh.read(8)
            order = "<" if head[:2] == b"II" else ">"
            if struct.unpack(order + "H", head[2:4])[0] != 42:
                return False  # BigTIFF or not a TIFF: assume a modern multi-band product
            fh.seek(struct.unpack(order + "I", head[4:8])[0])
            count = struct.unpack(order + "H", fh.read(2))[0]
            for _ in range(count):
                tag, typ, cnt, val = struct.unpack(order + "HHII", fh.read(12))
                if tag == 277:  # SamplesPerPixel
                    return (val & 0xFFFF if order == "<" else val >> 16) >= n
        return n <= 1
    except (OSError, ValueError, struct.error):  # empty or truncated file
        return False


def monthly_layers(img: Path) -> list[tuple[str, int, int, Path]]:
    """(kind, year, month, path) for every monthly raster written by the 'animate' stage."""
    rx = re.compile(r"s2_(\d{4})_(\d{2})_(NDVI|NDRE|decline)\.tif$")
    out = []
    for f in sorted((img / "monthly").glob("s2_*_*.tif")):
        if m := rx.match(f.name):
            out.append((m.group(3), int(m.group(1)), int(m.group(2)), f))
    return out


def monitor_months(root: Path, aoi: str) -> list[tuple[str, Path]]:
    """(YYYY-MM, run folder) of the monthly monitor runs with a unit table, newest first."""
    d = Path(root) / "outputs" / "monitoring" / aoi
    rx = re.compile(r"^\d{4}-\d{2}$")
    runs = [(f.name, f) for f in d.iterdir() if rx.match(f.name) and (f / "tables" / "unit_status.csv").exists()] \
        if d.exists() else []
    return sorted(runs, reverse=True)


def month_range(year: int, month: int) -> tuple[str, str]:
    """ISO start (inclusive) and end (exclusive) of a calendar month, for the Temporal Controller."""
    ny, nm = (year + 1, 1) if month == 12 else (year, month + 1)
    return f"{year:04d}-{month:02d}-01T00:00:00", f"{ny:04d}-{nm:02d}-01T00:00:00"


def discover_layers(root: str | os.PathLike, aoi: str, include_extras: bool = True,
                    include_monthly: bool = False) -> list[LayerSpec]:
    """Every pipeline output for one taluk that exists on disk, in the order it should appear (top first)."""
    root = validate_repo(root)
    if aoi not in AOIS:
        raise ValueError(f"aoi must be one of {AOIS}")
    s2 = root / SENTINEL_DIR
    img, bnd, out = s2 / "data" / "imagery" / aoi, s2 / "data" / "boundaries", root / "outputs" / "sentinel2" / aoi
    comb = root / "outputs" / "combined" / aoi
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
    ref_gpkg = reference_gpkg(root, aoi)
    if ref_gpkg.exists():
        add("Reference sample (editable labels)", ref_gpkg, "vector", g, "reference", sublayer="reference_points",
            visible=False, editable=True)
    else:
        add("Reference sample (to label)", out / "labelling" / "reference_points.csv", "points_csv", g, "reference",
            visible=False)

    g = "Combined model (rainfall + satellite)"
    add("Fused RF P(At-risk), features to 2024-04", comb / "tables" / "final_fit_predictions.csv", "points_csv", g,
        "combined_points", visible=False)
    if include_extras:
        add("Fusion: baseline vs fused metrics", comb / "tables" / "classification_comparison.csv", "table_csv", g,
            "table")
        add("Fusion: robustness deltas", comb / "experiments" / "tables" / "delta_summary.csv", "table_csv", g, "table")

    g = "YLD risk"
    for i, model in enumerate(("RandomForest", "SVM", "AdaBoost")):
        add(f"P(At-risk), {model}", img / f"risk_probability_{model}.tif", "raster", g, "risk", visible=i == 0)

    g = "Spread & uncertainty"
    feat = root / "outputs" / "features" / aoi / "tables"
    add("SD of P(At-risk) across models", img / "risk_sd_models.tif", "raster", g, "uncertainty", visible=False)
    add("dNDRE hot / cold spots (Gi*, 100 m cells, FDR)", feat / "hotspots_grid_100m.csv", "points_csv", g,
        "hotspots", visible=False, subset="\"hotspot\" <> 'not significant'", xy=("x", "y", UTM_EPSG))
    if include_extras:
        add("dNDRE hot / cold spots (Gi*, GEE points)", feat / "hotspots_points.csv", "points_csv", g, "hotspots",
            visible=False)

    g = "Gardens & field visits"
    field = root / "outputs" / "fieldwork" / aoi
    add("Field labels (visited)", field / "field_labels.csv", "points_csv", g, "field_labels")
    add("Next visits (active learning)", field / "next_visits.csv", "points_csv", g, "next_visits", visible=False)
    add("Field plan (stratified)", field / "field_plan.csv", "points_csv", g, "field_plan", visible=False)
    add("Gardens by priority band", root / "outputs" / "gardens" / aoi / "gardens.gpkg", "vector", g, "gardens",
        sublayer="gardens", visible=False)

    g = "Monitoring"
    for i, (month, run) in enumerate(monitor_months(root, aoi)):
        if i and not include_monthly:
            break                                    # older months only with the monthly layers
        y, m = (int(v) for v in month.split("-"))
        temporal = month_range(y, m) if include_monthly else None
        add(f"Monitor {month}: % persistent decline per garden", run / "tables" / "unit_status.csv", "points_csv",
            g, "monitor", visible=False, temporal=temporal)
        if i == 0:
            add(f"Monitor {month}: top gardens", run / "tables" / "top_gardens.csv", "points_csv", g, "monitor_top",
                visible=False)

    monthly = monthly_layers(img) if include_monthly else []

    def add_monthly(kind, group, style):
        for k, y, m, f in reversed(monthly):     # newest on top
            if k == kind:
                add(f"{kind} {y}-{m:02d}", f, "raster", group, style, visible=False, temporal=month_range(y, m))

    add_monthly("decline", "Monthly YLD decline", "decline")

    g = "Plantation map"
    add("Arecanut confidence (RF)", img / "arecanut_confidence_RF.tif", "raster", g, "confidence")
    add("Land cover (final)", img / "landcover_final.tif", "raster", g, "landcover", visible=False)
    if include_extras:
        add("P(Arecanut), RandomForest", img / "p_arecanut_RandomForest.tif", "raster", g, "areca_prob", visible=False)
        for model in ("RandomForest", "SVM", "AdaBoost"):
            add(f"Land cover, {model} (unconstrained)", img / f"landcover_{model}.tif", "raster", g, "landcover",
                visible=False)

    g = "Vegetation indices"
    dry_years = _years(img, "s2_*_dry.tif")
    for year in dry_years:
        for ix in ("NDRE", "NDVI", "NDMI"):
            if ix != "NDRE" and not include_extras:
                continue
            add(f"{ix} {year} (Jan-Apr)", img / f"s2_{year}_dry_{ix}.tif", "raster", g, f"index_{ix.lower()}",
                visible=False)
    add_monthly("NDRE", "Monthly NDRE", "index_ndre")
    add_monthly("NDVI", "Monthly NDVI", "index_ndvi")

    g = "Sentinel-2 imagery"
    for year in dry_years:
        add(f"FCC B8-B4-B3, {year} (Jan-Apr)", img / f"s2_{year}_dry.tif", "raster", g, "fcc",
            visible=year == dry_years[0])
    if include_extras:
        for year in _years(img, "s2_*_post.tif"):
            add(f"FCC B8-B4-B3, {year} (Oct-Dec)", img / f"s2_{year}_post.tif", "raster", g, "fcc", visible=False)

    # multi-sensor extension (only layers whose files exist are added)
    g = "Sentinel-1"
    for season, label in (("dry", "Jan-Apr"), ("monsoon", "Jun-Sep")):
        for year in _years(img, f"anc_s1_*_{season}.tif"):
            path = img / f"anc_s1_{year}_{season}_20m.tif"
            path = path if path.exists() else img / f"anc_s1_{year}_{season}.tif"
            if not _has_bands(path, 4):  # the 10 m plantation layer has no RVI and stays under Ancillary
                continue
            add(f"SAR FCC VV/VH/VH-VV, {year} ({label})", path, "raster", g, "s1_fcc", visible=False, rgb=S1_RGB)
            add(f"VH (dB), {year} ({label})", path, "raster", g, "s1_db", visible=False, band=2)
            add(f"RVI, {year} ({label})", path, "raster", g, "rvi", visible=False, band=4)
    g = "Sentinel-3"
    for year in _years(img, "s3_syn_*_dry.tif"):
        add(f"S3 FCC Oa17/Oa08/Oa06, {year} (Jan-Apr, 300 m)", img / f"s3_syn_{year}_dry.tif", "raster", g, "s3_fcc",
            visible=False, rgb=S3_SYN_FCC)
    for year in _years(img, "s3_lfr_*_dry.tif"):
        add(f"OTCI, {year} (Jan-Apr, 300 m)", img / f"s3_lfr_{year}_dry.tif", "raster", g, "otci", visible=False)
    for year in _years(img, "s3_lst_*_dry.tif"):
        add(f"LST day (deg C), {year} (Jan-Apr, 1 km)", img / f"s3_lst_{year}_dry.tif", "raster", g, "lst",
            visible=False)
    g = "Variants"
    for v in VARIANTS:
        add(f"Land cover, sensor set {v}", img / f"landcover_final_{v}.tif", "raster", g, "landcover", visible=False)
        add(f"P(At-risk) RF, sensor set {v}", img / f"risk_probability_RandomForest_{v}.tif", "raster", g, "risk",
            visible=False)

    g = "Drainage & soil"
    add("Topographic wetness index (30 m DEM)", img / "anc_hydro.tif", "raster", g, "twi", visible=False, band=1)
    add("Height above nearest drainage (m)", img / "anc_hydro.tif", "raster", g, "hand", visible=False, band=3)
    add("Distance to OSM stream (m)", img / "anc_hydro.tif", "raster", g, "dist_stream", visible=False, band=6)
    add("Clay 0-30 cm (%, SoilGrids 250 m)", img / "anc_soil.tif", "raster", g, "soil_clay", visible=False, band=1)

    if include_extras:
        g = "Ancillary"
        add("Elevation (Copernicus DEM)", img / "anc_dem.tif", "raster", g, "dem", visible=False, band=1)
        add("Slope (degrees)", img / "anc_dem.tif", "raster", g, "slope", visible=False, band=2)
        add("ESA WorldCover 2021", img / "anc_worldcover.tif", "raster", g, "worldcover", visible=False)
        s1_years = [y for y in _years(img, "anc_s1_*_dry.tif") if not _has_bands(img / f"anc_s1_{y}_dry.tif", 4)]
        for year in s1_years[:1]:  # the published 10 m plantation radar layer
            add(f"Sentinel-1 VH (dB), {year}", img / f"anc_s1_{year}_dry.tif", "raster", g, "gray", visible=False,
                band=2)

    g = "Rainfall (WRD-SMS)"
    add(f"Monthly rainfall + gauge features, {taluk}",
        root / "outputs" / "rainfall" / "analysis" / "rainfall_monthly_integration.csv", "table_csv", g, "table",
        subset=f"\"location\" = '{taluk}'")
    add(f"Monthly rainfall, {taluk} (ERA5 + gauge)", out / "tables" / "monthly_rainfall_complete.csv", "table_csv",
        g, "table", visible=False)
    return specs


def reference_gpkg(root: str | os.PathLike, aoi: str) -> Path:
    """Editable copy of the reference sample (created by the 'Prepare reference labelling layer' tool)."""
    return Path(root) / "outputs" / "sentinel2" / aoi / "labelling" / "reference_points.gpkg"


def acreage_summary(root: str | os.PathLike, aoi: str) -> list[tuple[str, float, float]]:
    """(class, hectares, % of taluk) rows of the final plantation map, or [] if not produced yet.

    Raises ValueError (never KeyError) when the table exists but its columns or values are not as expected.
    """
    path = validate_repo(root) / "outputs" / "sentinel2" / aoi / "tables" / "plantation_acreage.csv"
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        need = {"map", "class", "area_ha", "pct_of_taluk"}
        if not need <= set(reader.fieldnames or ()):
            raise ValueError(f"{path.name} lacks columns {sorted(need - set(reader.fieldnames or ()))}")
        rows = []
        for r in reader:
            if r["map"].startswith("Final") and r["class"] != "No data":
                try:
                    rows.append((r["class"], float(r["area_ha"]), float(r["pct_of_taluk"])))
                except ValueError as exc:
                    raise ValueError(f"{path.name}: bad number in row {r}") from exc
    return rows


def csv_points_uri(path: Path, x: str = "lon", y: str = "lat", crs: str = "EPSG:4326",
                   detect_types: bool = True) -> str:
    """QGIS delimited-text URI for a lon/lat CSV. ``detect_types=False`` keeps every field as text (an empty
    'label' column would otherwise be typed as a number)."""
    return (f"{Path(path).resolve().as_uri()}?type=csv&delimiter=,&xField={x}&yField={y}&crs={crs}"
            f"&detectTypes={'yes' if detect_types else 'no'}")


def csv_table_uri(path: Path) -> str:
    """QGIS delimited-text URI for a CSV without geometry."""
    return f"{Path(path).resolve().as_uri()}?type=csv&delimiter=,&geomType=none&detectTypes=yes"
