"""Monthly YLD monitoring for one month and taluk (Improvements J); see src/s2yld/monitor.py.

    python scripts/monitor.py --month 2025-12 --aoi sringeri
    python scripts/monitor.py --month 2026-10 --aoi all --top 30          # builds missing monthly composites
"""
from __future__ import annotations

import argparse
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from s2yld import config as C  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--month", required=True, help="YYYY-MM")
    ap.add_argument("--aoi", choices=list(C.AOIS) + ["all"], default="all")
    ap.add_argument("--top", type=int, default=20, help="gardens to list (default 20)")
    ap.add_argument("--no-download", action="store_true", help="use cached monthly composites only")
    ap.add_argument("--force", action="store_true", help="recompute even if the inputs are unchanged")
    args = ap.parse_args(argv)
    warnings.filterwarnings("ignore")
    from run_all import map_context
    from s2yld import monitor
    from s2yld.boundaries import load_boundaries
    for aoi in (list(C.ALL_AOIS) if args.aoi == "all" else [args.aoi]):
        C.set_aoi(aoi)

        def log(msg, aoi=aoi):
            print(f"[{time.strftime('%H:%M:%S')}] [{aoi}] {msg}", flush=True)
        Lu, extent = map_context(load_boundaries(taluk_file=C.BOUNDARY_FILE))
        res = monitor.run(args.month, Lu, extent, top_n=args.top, download=not args.no_download, force=args.force,
                          log=log)
        log(f"monitor {args.month} -> {res['report'].relative_to(ROOT.parent)}")


if __name__ == "__main__":
    main()
