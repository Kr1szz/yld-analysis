"""The install zip: valid metadata, a licence, and no caches or dotfiles."""
from __future__ import annotations

import importlib.util
import zipfile

import pytest
from helpers import PLUGIN

spec = importlib.util.spec_from_file_location("package_plugin", PLUGIN.parent / "package_plugin.py")
pkg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pkg)


def test_zip_contents(tmp_path):
    out = pkg.main(["--out-dir", str(tmp_path)])
    meta = pkg.read_metadata()
    assert out.name == f"yld_toolkit-{meta['version']}.zip"
    with zipfile.ZipFile(out) as zf:
        assert zf.testzip() is None
        names = zf.namelist()
    assert all(n.startswith("yld_toolkit/") for n in names)
    for needed in ("__init__.py", "metadata.txt", "icon.png", "LICENSE", "core.py", "compat.py", "algorithms.py"):
        assert f"yld_toolkit/{needed}" in names
    assert not any("__pycache__" in n or n.endswith(".pyc") or "/." in n for n in names)


def test_metadata_validation_rejects_bad_files(tmp_path):
    bad = tmp_path / "metadata.txt"
    bad.write_text("[general]\nname=x\n")
    with pytest.raises(ValueError, match="missing"):
        pkg.read_metadata(bad)
    good = (PLUGIN / "metadata.txt").read_text()
    bad.write_text(good.replace("version=", "version=v", 1))
    with pytest.raises(ValueError, match="MAJOR.MINOR.PATCH"):
        pkg.read_metadata(bad)
    meta = pkg.read_metadata()
    assert meta["supportsQt6"] == "True" and meta["qgisMaximumVersion"].startswith("4.")
