#!/usr/bin/env python3
"""Merged YLD pipeline: rainfall analysis -> Sentinel-2 arecanut / YLD mapping -> combined YLD model.

Run from the repository root (paths are resolved from this file, so any working directory works):

    python pipeline/run_pipeline.py                          # rainfall + Sentinel-2 stages, both taluks
    python pipeline/run_pipeline.py --stage rainfall                  # rainfall analysis only
    python pipeline/run_pipeline.py --stage sentinel --aoi sringeri --sentinel-step train,report
    python pipeline/run_pipeline.py --sentinel-step all               # also re-download / rebuild imagery
    python pipeline/run_pipeline.py --rainfall-features off           # Sentinel-2 regression without gauge features
    python pipeline/run_pipeline.py --stage combined                  # rainfall-forecast + satellite YLD classifier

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

Each stage uses its folder's virtual environment when present (``sentinel2/.venv`` or the repository
``.venv``). Otherwise it uses this interpreter.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent  # pipeline/
ROOT = HERE.parent                       # repository root
RAINFALL_DIR = ROOT / "rainfall"
SENTINEL_DIR = ROOT / "sentinel2"
OUTPUTS = ROOT / "outputs"              # one folder for every stage: rainfall/, sentinel2/, combined/
INTEGRATION_CSV = OUTPUTS / "rainfall" / "analysis" / "rainfall_monthly_integration.csv"
COMBINED_OUTPUT = OUTPUTS / "combined" / "sringeri"
SENTINEL_STEPS = ["extract", "boundaries", "imagery", "ancillary", "plantation", "train", "maps", "report"]


def python_for(folder: Path) -> str:
    for venv in (folder / ".venv", ROOT / ".venv"):
        exe = venv / "bin" / "python"
        if exe.exists():
            return str(exe)
    return sys.executable


def run(cmd: list[str], cwd: Path) -> None:
    print(f"\n[{time.strftime('%H:%M:%S')}] $ (cd '{cwd.name}') {' '.join(cmd)}", flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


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


def stage_combined(output: Path) -> None:
    run([python_for(ROOT), str(HERE / "run_combined.py"), "train", "--output", str(output)], ROOT)


def parse_steps(text: str) -> list[str]:
    if text == "all":
        return list(SENTINEL_STEPS)
    steps = [s.strip() for s in text.split(",") if s.strip()]
    bad = [s for s in steps if s not in SENTINEL_STEPS]
    if bad:
        raise argparse.ArgumentTypeError(f"unknown Sentinel-2 step(s) {bad}; choose from {SENTINEL_STEPS} or 'all'")
    return sorted(steps, key=SENTINEL_STEPS.index)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=["all", "rainfall", "sentinel", "combined"], default="all",
                    help="'all' runs rainfall then sentinel; 'combined' is opt-in")
    ap.add_argument("--aoi", choices=["sringeri", "sulya", "all"], default="all")
    ap.add_argument("--sentinel-step", type=parse_steps, default=parse_steps("train,maps,report"),
                    help="comma-separated Sentinel-2 steps or 'all' (default: train,maps,report; "
                         "imagery is cached under sentinel2/data/imagery)")
    ap.add_argument("--rainfall-features", choices=["on", "off"], default="on")
    ap.add_argument("--combined-output", type=Path, default=COMBINED_OUTPUT,
                    help="output folder for --stage combined (must be empty or absent)")
    args, extra = ap.parse_known_args(argv)  # anything else is passed through to run_all.py
    t0 = time.time()
    if args.stage in ("all", "rainfall"):
        stage_rainfall()
    if args.stage in ("all", "sentinel"):
        stage_sentinel(args.aoi, args.sentinel_step, args.rainfall_features, extra)
    if args.stage == "combined":
        stage_combined(args.combined_output)
    print(f"\nMerged pipeline finished in {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
