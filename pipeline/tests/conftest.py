"""Make the rainfall and s2yld packages importable for the combined tests."""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
for src in (REPO / "rainfall" / "src", REPO / "sentinel2" / "src"):
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
