"""QField package (Improvements J, ``--step qfield``): a GeoPackage and a QGIS project for collecting field labels on a
phone, and the way back into the labels CSV.

outputs/fieldwork/<taluk>/qfield/ (not tracked; rebuild with the step)
- yld_field_<taluk>.gpkg: ``field_plan`` (the Phase B visits plus the active-learning next visits, with the empty
  form columns of the field schema), ``gardens`` (garden polygons with P(at-risk) / proxy score and priority band).
- yld_field_<taluk>.qgs: the project QField opens. Built by ``scripts/qfield_project.py`` inside QGIS's own Python
  (found through QGIS_PREFIX_PATH, /opt/qgis-git or /usr): value maps for yld_severity (0-4 with their meanings) and
  drainage, a date widget defaulting to today, a photo widget storing into DCIM/, point_id / lon / lat read-only,
  gardens styled by priority band, OpenStreetMap and Esri World Imagery basemaps. Without QGIS the GeoPackage is
  still written and the report says how to build the project later.
- Back from the field: ``fieldplan.import_filled(<gpkg>, <labels.csv>)`` (or ``--qfield-import``) validates the
  visited rows against the schema and merges them into the labels CSV used by ``--yld-labels-file``.
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C
from .fieldplan import FIELD_COLUMNS, out_dir as field_dir

BAND_COLORS = {"Top 10%": "#b2182b", "Next 15%": "#ef8a62", "Remaining 75%": "#d9d9d9"}


def qfield_dir() -> Path:
    return field_dir("qfield")


def plan_points() -> pd.DataFrame:
    """Stratified plan + next visits (Phase B form format), with a ``plan`` column saying which list a row is from."""
    rows = []
    for name, f in (("stratified", field_dir() / "field_plan.csv"), ("next visit", field_dir() / "next_visits.csv")):
        if f.exists():
            rows.append(pd.read_csv(f, dtype={"point_id": str}).assign(plan=name))
    if not rows:
        raise FileNotFoundError("no field_plan.csv / next_visits.csv: run --step fieldplan (and next-visits) first")
    df = pd.concat(rows, ignore_index=True).drop_duplicates("point_id")
    for c in FIELD_COLUMNS:
        if c not in df:
            df[c] = np.nan
    return df


def build_gpkg(path: Path) -> Path:
    import geopandas as gpd
    pts = plan_points()
    form = pd.DataFrame({"point_id": pts.point_id.astype(str), "plan": pts.plan, "lon": pts.lon, "lat": pts.lat,
                         "visit_date": pd.Series([None] * len(pts), dtype=object),
                         "yld_severity": pd.array([pd.NA] * len(pts), dtype="Int16"),
                         "garden_area_ha": np.nan, "drainage": pd.Series([None] * len(pts), dtype=object),
                         "surveyor": pd.Series([None] * len(pts), dtype=object),
                         "photo_ref": pd.Series([None] * len(pts), dtype=object),
                         "notes": pd.Series([None] * len(pts), dtype=object)})
    g = gpd.GeoDataFrame(form, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    g.to_file(path, layer="field_plan", driver="GPKG")
    gp = C.OUTPUTS / "gardens" / C.AOI / "gardens.gpkg"
    if gp.exists():
        gd = gpd.read_file(gp)
        keep = [c for c in ("garden_id", "area_ha", "p_atrisk", "priority_band") if c in gd.columns]
        gd = gd[keep + ["geometry"]].to_crs(C.WGS84)
        if "priority_band" not in gd:
            gd["priority_band"] = "not ranked"
        gd["priority_band"] = gd["priority_band"].fillna("not ranked")
        gd.to_file(path, layer="gardens", driver="GPKG")
    return path


def qgis_python() -> tuple[str, dict] | None:
    """(python executable, environment) able to import qgis.core, or None."""
    prefixes = [os.environ.get("QGIS_PREFIX_PATH"), "/opt/qgis-git", "/usr"]
    pys = [os.environ.get("QGIS_PYTHON"), str(C.ROOT.parent / ".venv-qgis" / "bin" / "python"), "python3"]
    for pre in [p for p in prefixes if p]:
        site = Path(pre) / "share" / "qgis" / "python"
        if not (site / "qgis").exists():
            continue
        env = {**os.environ, "QGIS_PREFIX_PATH": pre, "QT_QPA_PLATFORM": "offscreen",
               "PYTHONPATH": f"{site}" + (f":{os.environ['PYTHONPATH']}" if os.environ.get("PYTHONPATH") else "")}
        for py in [p for p in pys if p]:
            try:
                r = subprocess.run([py, "-c", "import qgis.core"], env=env, capture_output=True, timeout=60)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if r.returncode == 0:
                return py, env
    return None


def build_project(gpkg: Path, qgs: Path, log=print) -> Path | None:
    found = qgis_python()
    if found is None:
        log("  qfield: QGIS Python not found (set QGIS_PREFIX_PATH); GeoPackage written, project not built")
        return None
    py, env = found
    script = C.ROOT / "scripts" / "qfield_project.py"
    r = subprocess.run([py, str(script), str(gpkg), str(qgs), C.TALUK_NAME], env=env, capture_output=True, text=True,
                       timeout=300)
    if r.returncode != 0 or not qgs.exists():
        log(f"  qfield: project build failed: {(r.stderr or r.stdout).strip()[-300:]}")
        return None
    return qgs


def write_report(info: dict) -> Path:
    q = info["gpkg"].parent
    L = [f"# QField package: {C.TALUK_NAME}", "",
         f"- `{info['gpkg'].name}`: {info['n_points']} visits to make ({info['n_stratified']} from the stratified "
         f"plan, {info['n_next']} next visits), garden polygons by priority band.",
         (f"- `{info['qgs'].name}`: open it in QField (copy the whole `qfield/` folder to the phone, or use "
          "QFieldSync / QFieldCloud). Photos go to `DCIM/`." if info.get("qgs") else
          "- No QGIS project: QGIS Python was not found when the step ran. With QGIS installed run "
          f"`QGIS_PREFIX_PATH=<prefix> <qgis python> scripts/qfield_project.py {q.name}/{info['gpkg'].name} "
          f"{q.name}/yld_field_{C.AOI}.qgs {C.TALUK_NAME}`."), "",
         "## Form", "",
         "| Field | Widget |", "|---|---|",
         "| point_id, lon, lat, plan | read-only |", "| visit_date | date, defaults to today |",
         "| yld_severity | 0 none, 1 slight yellowing of the outer whorl, 2 moderate, 3 severe, 4 crown reduction / dead |",
         "| drainage | good / moderate / poor |", "| garden_area_ha | number (optional) |",
         "| photo_ref | camera; files saved in DCIM/ |", "| surveyor, notes | text |", "",
         "## Back from the field", "",
         "```bash",
         f"python scripts/run_all.py --aoi {C.AOI} --step qfield --qfield-import <edited>.gpkg   "
         "# -> outputs/fieldwork/<taluk>/field_labels.csv",
         f"python scripts/run_all.py --aoi {C.AOI} --step fieldplan --yld-labels-file "
         f"../outputs/fieldwork/{C.AOI}/field_labels.csv",
         "```", ""]
    p = field_dir() / "qfield_package.md"
    p.write_text("\n".join(L))
    return p


def run(log=print, import_file: Path | None = None) -> dict:
    from .fieldplan import import_filled
    if import_file is not None:
        out = field_dir() / "field_labels.csv"
        df = import_filled(import_file, out)
        log(f"  qfield import: {len(df)} visited points -> {out.relative_to(C.OUTPUTS.parent)}")
        return {"labels": out, "n": len(df)}
    gpkg = qfield_dir() / f"yld_field_{C.AOI}.gpkg"
    build_gpkg(gpkg)
    (qfield_dir() / "DCIM").mkdir(exist_ok=True)
    pts = plan_points()
    qgs = build_project(gpkg, qfield_dir() / f"yld_field_{C.AOI}.qgs", log)
    info = {"gpkg": gpkg, "qgs": qgs, "n_points": len(pts), "n_stratified": int((pts.plan == "stratified").sum()),
            "n_next": int((pts.plan == "next visit").sum())}
    info["report"] = write_report(info)
    log(f"  qfield: {gpkg.name}" + (f" + {qgs.name}" if qgs else " (no project)"))
    return info
