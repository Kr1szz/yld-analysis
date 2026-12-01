#!/usr/bin/env python3
"""Run the reproducible rainfall modelling, EDA, temporal, and reporting workflow."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rainfall_analysis.pipeline import REPORT_DIR, run  # noqa: E402

if __name__ == "__main__":
    result = run()
    print(f"Generated {REPORT_DIR / 'rainfall_analysis_report.md'}")
    print("Model metrics:")
    print(result["metrics"].to_string(index=False) if not result["metrics"].empty else "No evaluable metrics.")
