#!/usr/bin/env python3
"""Merged YLD pipeline: rainfall analysis -> Sentinel-2 arecanut / YLD mapping -> combined YLD model.

Run from the repository root (paths are resolved from this file, so any working directory works):

    python pipeline/run_pipeline.py                          # rainfall + Sentinel-2 stages, both taluks
    python pipeline/run_pipeline.py --stage rainfall                  # rainfall analysis only
    python pipeline/run_pipeline.py --stage sentinel --aoi sringeri --sentinel-step train,report
    python pipeline/run_pipeline.py --sentinel-step all               # also re-download / rebuild imagery
    python pipeline/run_pipeline.py --rainfall-features off           # Sentinel-2 regression without gauge features
    python pipeline/run_pipeline.py --stage combined                  # rainfall-forecast + satellite YLD classifier
    python pipeline/run_pipeline.py --stage combined --experiments    # + robustness and significance tests
    python pipeline/run_pipeline.py --stage animate --aoi sringeri    # monthly composites + GIFs (network)

Stage "rainfall" runs ``rainfall/scripts/analyze_rainfall.py``. It cleans the WRD-SMS gauge workbooks
(``rainfall/data/raw``), builds lag and accumulation features, trains the RF/SVR rainfall models and writes
everything under ``outputs/rainfall/`` (data, eda, analysis, figures, models, reports), including
``analysis/rainfall_monthly_integration.csv``.

Stage "sentinel" runs ``sentinel2/scripts/run_all.py``. Its next-month NDRE regression joins those gauge
features on the origin month, and its rainfall figures overlay the gauge series. Outputs go to
``outputs/sentinel2/<taluk>/``.

Stage "combined" runs ``pipeline/run_combined.py train``: historical rainfall forecasts feed the YLD classifiers,
compared with a satellite-only baseline on the same spatial folds. Outputs go to
``outputs/combined/sringeri/`` (or ``--combined-output``); the folder must be empty, so this stage only runs
when asked for explicitly.

Stage "animate" (opt-in) builds cloud-masked monthly Sentinel-2 composites for 2023-2025 (Planetary Computer;
cached under ``sentinel2/data/imagery/<aoi>/monthly/``) and writes month-by-month GIFs of NDVI, NDRE, false
colour, relative YLD decline and rainfall to ``outputs/sentinel2/<aoi>/animations/``.

Every completed stage is recorded in ``outputs/run_manifest.json`` (git commit, timing, interpreter, package
versions and SHA-256 of the stage inputs), so each result can be traced to the code and data that produced it.

Each stage uses its folder's virtual environment when present (``sentinel2/.venv`` or the repository
``.venv``). Otherwise it uses this interpreter.
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent  # pipeline/
ROOT = HERE.parent                       # repository root
RAINFALL_DIR = ROOT / "rainfall"
SENTINEL_DIR = ROOT / "sentinel2"
OUTPUTS = ROOT / "outputs"              # one folder for every stage: rainfall/, sentinel2/, combined/
INTEGRATION_CSV = OUTPUTS / "rainfall" / "analysis" / "rainfall_monthly_integration.csv"
COMBINED_OUTPUT = OUTPUTS / "combined" / "sringeri"
SENTINEL_STEPS = ["extract", "boundaries", "imagery", "ancillary", "plantation", "train", "maps", "report"]
# multi-sensor and feature steps: never part of "all", so the default run is unchanged
SENTINEL_OPT_IN_STEPS = ["s1", "s3", "experiments", "comparison", "features", "temporal", "monsoon", "sensors_monthly",
                         "rain_yld", "yld_spread", "fieldplan", "ordinal", "gardens", "next-visits", "qfield"]
MANIFEST = OUTPUTS / "run_manifest.json"
# Inputs whose SHA-256 is recorded for each stage (globs relative to the repository root).
STAGE_INPUTS = {
    "rainfall": ["rainfall/data/raw/*.xlsx"],
    "sentinel": ["sentinel2/data/raw/*", "sentinel2/data/boundaries/*.gpkg",
                 "outputs/rainfall/analysis/rainfall_monthly_integration.csv"],
    "animate": ["sentinel2/data/imagery/*/landcover_final.tif", "sentinel2/data/boundaries/*.gpkg",
                "outputs/rainfall/data/cleaned_rainfall.csv", "outputs/sentinel2/*/tables/monthly_rainfall_complete.csv"],
    "comparison": ["sentinel2/data/imagery/*/landcover_final.tif", "sentinel2/data/imagery/*/s1_points_monthly.csv",
                   "outputs/experiments/*/tables/*.csv"],
    "rain_yld": ["sentinel2/data/raw/chirps_monthly_*.csv", "sentinel2/data/raw/chirps_daily_monsoon_*.csv.gz",
                 "outputs/rainfall/data/cleaned_rainfall.csv", "outputs/sentinel2/*/tables/labels.csv"],
    "combined": ["rainfall/data/raw/*.xlsx", "sentinel2/data/raw/sringeri_points.csv",
                 "sentinel2/data/raw/era5_monthly_sringeri.csv", "sentinel2/data/boundaries/admin_boundaries_sringeri.gpkg"],
}
PACKAGES = ["numpy", "pandas", "scikit-learn", "scipy", "matplotlib", "geopandas", "rasterio"]


def python_for(folder: Path) -> str:
    for rel in (("bin", "python"), ("Scripts", "python.exe")):  # POSIX and Windows virtual environments
        venv = folder / ".venv" / Path(*rel)
        if venv.exists():
            return str(venv)
    return sys.executable


def run(cmd: list[str], cwd: Path) -> None:
    print(f"\n[{time.strftime('%H:%M:%S')}] $ (cd '{cwd.name}') {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


# ----------------------------------------------------------------------------- run manifest (provenance)
def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def input_hashes(patterns: list[str], root: Path = ROOT) -> dict[str, str]:
    files = sorted({Path(f) for pat in patterns for f in glob.glob(str(root / pat)) if Path(f).is_file()})
    return {str(f.relative_to(root)): sha256(f) for f in files}


def git_state(root: Path = ROOT) -> dict:
    def git(*a):
        return subprocess.run(["git", *a], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
    try:
        return {"commit": git("rev-parse", "HEAD"), "branch": git("rev-parse", "--abbrev-ref", "HEAD"),
                "dirty": bool(git("status", "--porcelain", "--untracked-files=no"))}
    except (OSError, subprocess.CalledProcessError):
        return {"commit": None, "branch": None, "dirty": None}


def package_versions(python: str) -> dict:
    code = ("import json, importlib.metadata as m\nout = {}\nfor p in %r:\n    try: out[p] = m.version(p)\n"
            "    except m.PackageNotFoundError: pass\nprint(json.dumps(out))" % (PACKAGES,))
    try:
        res = subprocess.run([python, "-c", code], capture_output=True, text=True, check=True)
        return json.loads(res.stdout)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
        return {}


def record_stage(stage: str, python: str, args: dict, started: float, finished: float, *,
                 manifest: Path = MANIFEST, root: Path = ROOT, versions: dict | None = None,
                 git: dict | None = None) -> dict:
    """Write the latest run of ``stage`` into the manifest, keeping the other stages' entries."""
    iso = lambda s: datetime.fromtimestamp(s, timezone.utc).isoformat(timespec="seconds")  # noqa: E731
    entry = {"started_utc": iso(started), "finished_utc": iso(finished),
             "duration_s": round(finished - started, 1), "args": args,
             "git": git if git is not None else git_state(root),
             "python": {"executable": str(Path(python).relative_to(root)) if Path(python).is_relative_to(root)
                        else python, "version": platform.python_version()},
             "packages": versions if versions is not None else package_versions(python),
             "inputs_sha256": input_hashes(STAGE_INPUTS[stage], root)}
    data = json.loads(manifest.read_text()) if manifest.exists() else {}
    data[stage] = entry
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    return entry


def _display_path(p: Path, root: Path = ROOT) -> str:
    """Repository-relative path for the manifest (no user home directories in tracked provenance)."""
    p = p.resolve()
    return str(p.relative_to(root)) if p.is_relative_to(root) else str(p)


# ----------------------------------------------------------------------------- stages
def stage_rainfall() -> None:
    run([python_for(RAINFALL_DIR), "scripts/analyze_rainfall.py"], RAINFALL_DIR)
    if not INTEGRATION_CSV.exists():
        raise SystemExit(f"rainfall stage did not produce {INTEGRATION_CSV.relative_to(ROOT)}")


def stage_sentinel(aoi: str, steps: list[str], rainfall_features: str, extra: list[str]) -> None:
    if rainfall_features == "on" and not INTEGRATION_CSV.exists():
        raise SystemExit(f"{INTEGRATION_CSV.relative_to(ROOT)} is missing: run the rainfall stage first "
                         "or pass --rainfall-features off")
    py = python_for(SENTINEL_DIR)
    for step in steps:
        run([py, "scripts/run_all.py", "--aoi", aoi, "--step", step, "--rainfall-features", rainfall_features,
             *extra], SENTINEL_DIR)


def stage_combined(output: Path, repeats: int, experiments: bool, window: str = "dry",
                   rain_source: str = "forecast", sensors: str = "s2") -> None:
    py = python_for(ROOT)
    extra_sensors = sorted({s.strip() for s in sensors.split(",") if s.strip()} - {"s2"})
    variant = (window, rain_source) != ("dry", "forecast") or bool(extra_sensors)
    if experiments and variant:
        raise SystemExit("--experiments applies to the published dry/forecast setting only")
    # a variant goes to outputs/combined/sringeri/variants/<window>_<rain_source>[_<sensors>]/ unless an output is given
    out = [] if variant and output == COMBINED_OUTPUT else ["--output", str(output)]
    run([py, str(HERE / "run_combined.py"), "train", *out, "--repeats", str(repeats), "--jobs", "4",
         "--combined-window", window, "--fusion-rain-source", rain_source,
         "--sensors", ",".join(["s2", *extra_sensors])], ROOT)
    if experiments:
        run([py, str(HERE / "run_combined.py"), "experiments", "--output", str(output / "experiments"),
             "--repeats", str(repeats), "--jobs", "4"], ROOT)


def stage_comparison(aoi: str) -> None:
    """Sensor comparison (M1-M7) per taluk, after the s1, s3 and experiments steps."""
    run([python_for(SENTINEL_DIR), "scripts/run_all.py", "--aoi", aoi, "--step", "comparison"], SENTINEL_DIR)


def stage_animate(aoi: str, workers: int) -> None:
    run([python_for(SENTINEL_DIR), "scripts/run_all.py", "--aoi", aoi, "--step", "animate", "--workers", str(workers)],
        SENTINEL_DIR)


def stage_rain_yld(aoi: str, rain_source: str) -> None:
    """Rainfall-YLD association (CHIRPS download is cached; the analysis is offline once it is on disk)."""
    run([python_for(SENTINEL_DIR), "scripts/run_all.py", "--aoi", aoi, "--step", "rain_yld",
         "--rain-source", rain_source], SENTINEL_DIR)


def parse_steps(text: str) -> list[str]:
    if text == "all":
        return list(SENTINEL_STEPS)
    known = SENTINEL_STEPS + SENTINEL_OPT_IN_STEPS
    steps = [s.strip() for s in text.split(",") if s.strip()]
    bad = [s for s in steps if s not in known]
    if bad:
        raise argparse.ArgumentTypeError(f"unknown Sentinel-2 step(s) {bad}; choose from {known} or 'all'")
    return sorted(steps, key=known.index)


def enabled_aois() -> list[str]:
    """Enabled taluks of sentinel2/aois.yaml (the file the Sentinel-2 pipeline reads)."""
    import yaml
    doc = yaml.safe_load((SENTINEL_DIR / "aois.yaml").read_text())
    return [k for k, a in doc["aois"].items() if a.get("enabled", True)]


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=["all", "rainfall", "sentinel", "combined", "animate", "comparison",
                                        "rain_yld"],
                    default="all", help="'all' runs rainfall then sentinel; 'combined', 'animate', "
                                        "'comparison' and 'rain_yld' are opt-in")
    ap.add_argument("--rain-source", choices=["auto", "chirps"], default="auto",
                    help="with --stage rain_yld: rainfall for the association designs (auto = CHIRPS; gauge and "
                         "ERA5 are compared in the source-agreement table; IMD needs a manual download)")
    ap.add_argument("--aoi", choices=enabled_aois() + ["all"], default="all",
                    help="a taluk of sentinel2/aois.yaml; 'all' = the taluks with in_all (Sringeri, Sulya)")
    ap.add_argument("--sentinel-step", type=parse_steps, default=parse_steps("train,maps,report"),
                    help="comma-separated Sentinel-2 steps or 'all' (default: train,maps,report; "
                         "imagery is cached under sentinel2/data/imagery)")
    ap.add_argument("--rainfall-features", choices=["on", "off"], default="on")
    ap.add_argument("--combined-output", type=Path, default=COMBINED_OUTPUT,
                    help="output folder for --stage combined (must be empty or absent)")
    ap.add_argument("--combined-repeats", type=int, default=5,
                    help="spatial CV repeats for the fusion stage (default 5)")
    ap.add_argument("--combined-window", choices=["dry", "dry+monsoon"], default="dry",
                    help="with --stage combined: dry (published) or dry+monsoon (Sentinel-1 x monsoon rain)")
    ap.add_argument("--fusion-rain-source", choices=["forecast", "era5"], default="forecast",
                    help="with --stage combined: gauge forecasts (published) or taluk-mean ERA5")
    ap.add_argument("--sensors", default="s2",
                    help="with --stage combined: comma list of extra sensors for the fusion run ('lst' adds "
                         "LST x rain features); s2 is always included")
    ap.add_argument("--experiments", action="store_true",
                    help="with --stage combined: also run the robustness experiments (bootstrap, McNemar, "
                         "ERA5/oracle variants, shuffled-rainfall control; about 30 min)")
    ap.add_argument("--animate-workers", type=int, default=3,
                    help="with --stage animate: monthly composites downloaded in parallel (default 3)")
    args, extra = ap.parse_known_args(argv)  # anything else is passed through to run_all.py
    t0 = time.time()
    settings = {k: (_display_path(v) if isinstance(v, Path) else v) for k, v in vars(args).items()}
    if extra:
        settings["passthrough"] = extra
    if args.stage in ("all", "rainfall"):
        s = time.time()
        stage_rainfall()
        record_stage("rainfall", python_for(RAINFALL_DIR), settings, s, time.time())
    if args.stage in ("all", "sentinel"):
        s = time.time()
        stage_sentinel(args.aoi, args.sentinel_step, args.rainfall_features, extra)
        record_stage("sentinel", python_for(SENTINEL_DIR), settings, s, time.time())
    if args.stage == "combined":
        s = time.time()
        stage_combined(args.combined_output, args.combined_repeats, args.experiments, args.combined_window,
                       args.fusion_rain_source, args.sensors)
        record_stage("combined", python_for(ROOT), settings, s, time.time())
    if args.stage == "comparison":
        s = time.time()
        stage_comparison(args.aoi)
        record_stage("comparison", python_for(SENTINEL_DIR), settings, s, time.time())
    if args.stage == "rain_yld":
        s = time.time()
        stage_rain_yld(args.aoi, args.rain_source)
        record_stage("rain_yld", python_for(SENTINEL_DIR), settings, s, time.time())
    if args.stage == "animate":
        s = time.time()
        stage_animate(args.aoi, args.animate_workers)
        record_stage("animate", python_for(SENTINEL_DIR), settings, s, time.time())
    print(f"\nMerged pipeline finished in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
