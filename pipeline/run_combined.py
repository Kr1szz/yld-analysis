#!/usr/bin/env python3
"""Train or run the combined rainfall/YLD point pipeline.

    python pipeline/run_combined.py train --jobs 2 --repeats 1
    python pipeline/run_combined.py predict --bundle outputs/combined/sringeri/models/combined_model.joblib \\
        --points sentinel2/data/raw/sringeri_points.csv --output predictions.csv
"""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]  # repository root
sys.path[:0] = [str(ROOT / "rainfall" / "src"), str(ROOT / "sentinel2" / "src")]

from s2yld.combined import main

if __name__ == "__main__":
    main()
