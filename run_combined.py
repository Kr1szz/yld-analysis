#!/usr/bin/env python3
"""Train or run the combined rainfall/YLD point pipeline from the project root."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT / "rainfall analysis"), str(ROOT / "sentinel-2 mappings" / "src")]

from s2yld.combined import main

if __name__ == "__main__":
    main()
