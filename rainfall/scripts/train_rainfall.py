#!/usr/bin/env python3
"""Run the complete rainfall-only training and reporting pipeline."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rainfall_analysis.pipeline import run  # noqa: E402

if __name__ == "__main__":
    result = run()
    print(result["metrics"].to_string(index=False) if not result["metrics"].empty else "No evaluable metrics produced.")
