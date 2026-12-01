#!/usr/bin/env python3
"""Build dist/yld_toolkit-<version>.zip for QGIS: Plugins → Manage and Install Plugins → Install from ZIP."""
from __future__ import annotations

import configparser
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "yld_toolkit"


def main() -> Path:
    meta = configparser.ConfigParser()
    meta.read(SRC / "metadata.txt")
    version = meta["general"]["version"]
    out = HERE / "dist" / f"yld_toolkit-{version}.zip"
    out.parent.mkdir(exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in sorted(SRC.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix != ".pyc":
                zf.write(f, Path("yld_toolkit") / f.relative_to(SRC))
    print(out)
    return out


if __name__ == "__main__":
    main()
