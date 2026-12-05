"""Monthly YLD monitoring from the repository root: runs sentinel2/scripts/monitor.py in the sentinel2 environment.

    python3 pipeline/run_monitor.py --month 2025-12 --aoi sringeri
    python3 pipeline/run_monitor.py --month 2026-10 --aoi all --top 30

Writes outputs/monitoring/<taluk>/<YYYY-MM>/{maps,tables,report.md}. Idempotent: a month whose inputs did not change
is not recomputed (add --force); monthly composites are cached under sentinel2/data/imagery/<taluk>/monthly/.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "pipeline"))


def main(argv: list[str] | None = None) -> int:
    from run_pipeline import SENTINEL_DIR, python_for
    args = sys.argv[1:] if argv is None else argv
    return subprocess.run([python_for(SENTINEL_DIR), "scripts/monitor.py", *args], cwd=SENTINEL_DIR).returncode


if __name__ == "__main__":
    sys.exit(main())
