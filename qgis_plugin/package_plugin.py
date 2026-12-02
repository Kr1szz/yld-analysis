#!/usr/bin/env python3
"""Build dist/yld_toolkit-<version>.zip for QGIS: Plugins → Manage and Install Plugins → Install from ZIP.

The metadata is checked against the keys the QGIS plugin repository requires, the repository LICENSE is
added to the package, and caches, compiled files and dotfiles are left out.
"""
from __future__ import annotations

import argparse
import configparser
import re
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE / "yld_toolkit"
LICENSE = HERE.parent / "LICENSE"
REQUIRED = ("name", "qgisMinimumVersion", "description", "about", "version", "author", "email", "repository")


def read_metadata(path: Path = SRC / "metadata.txt") -> dict[str, str]:
    meta = configparser.ConfigParser(interpolation=None)
    meta.optionxform = str  # keys are case-sensitive (qgisMinimumVersion)
    meta.read(path, encoding="utf-8")
    if "general" not in meta:
        raise ValueError(f"{path} has no [general] section")
    g = dict(meta["general"])
    missing = [k for k in REQUIRED if not g.get(k, "").strip()]
    if missing:
        raise ValueError(f"metadata.txt is missing {missing}")
    if not re.fullmatch(r"\d+\.\d+\.\d+", g["version"]):
        raise ValueError(f"version {g['version']!r} is not MAJOR.MINOR.PATCH")
    for key in ("qgisMinimumVersion", "qgisMaximumVersion"):
        if key in g and not re.fullmatch(r"\d+\.\d+", g[key]):
            raise ValueError(f"{key} {g[key]!r} is not MAJOR.MINOR")
    return g


def package_files(src: Path = SRC) -> list[Path]:
    """Files that go into the zip: no caches, compiled files or dotfiles."""
    return [f for f in sorted(src.rglob("*")) if f.is_file()
            and not any(part.startswith(".") or part == "__pycache__" for part in f.relative_to(src).parts)
            and f.suffix not in (".pyc", ".pyo")]


def main(argv=None) -> Path:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, default=HERE / "dist")
    args = ap.parse_args(argv)
    version = read_metadata()["version"]
    if not LICENSE.exists():
        raise SystemExit(f"{LICENSE} is missing; the QGIS plugin repository requires a licence")
    out = args.out_dir / f"yld_toolkit-{version}.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in package_files():
            zf.write(f, Path("yld_toolkit") / f.relative_to(SRC))
        zf.write(LICENSE, "yld_toolkit/LICENSE")
    print(out)
    return out


if __name__ == "__main__":
    main()
