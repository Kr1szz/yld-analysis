"""Published results must not change: SHA-256 of every byte-stable result table, recorded before the
multi-sensor extension (fixtures/output_hashes.json).

* ``test_published_tables_are_unchanged`` (always): no writer has altered a published table.
* ``test_default_run_reproduces_published_tables`` (opt-in, ``YLD_REPRO_FULL=1``, about 15 min): reruns the
  default Sentinel-2 ``train`` step in place and the fusion ``train`` into a temporary folder, then compares
  hashes. With every new option off, the results must be identical byte for byte.

Model bundles (``*.joblib``, ``*.pkl``) and ``metadata.json`` are excluded: they embed library versions.

Regenerate the fixture only for an intended change of published results:
    .venv/bin/python pipeline/tests/test_reproducibility.py --update
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIXTURE = Path(__file__).with_name("fixtures") / "output_hashes.json"
PATTERNS = [
    "outputs/sentinel2/*/tables/classification_features.csv",
    "outputs/sentinel2/*/tables/classification_metrics.csv",
    "outputs/sentinel2/*/tables/classification_folds.csv",
    "outputs/sentinel2/*/tables/classification_oof_predictions.csv",
    "outputs/sentinel2/*/tables/regression_metrics.csv",
    "outputs/sentinel2/*/tables/regression_metrics_gauge_ablation.csv",
    "outputs/sentinel2/*/tables/regression_holdout_predictions.csv",
    "outputs/sentinel2/*/tables/labels.csv",
    "outputs/sentinel2/*/tables/plantation_*.csv",
    "outputs/combined/sringeri/tables/*.csv",
    "outputs/rainfall/models/model_metrics.csv",
    "outputs/rainfall/analysis/rainfall_monthly_integration.csv",
    "outputs/rainfall/data/cleaned_rainfall.csv",
]
COMBINED_TABLES = "outputs/combined/sringeri/tables/"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def current_hashes(root: Path = ROOT) -> dict[str, str]:
    files = sorted({Path(f) for pat in PATTERNS for f in glob.glob(str(root / pat))})
    return {str(f.relative_to(root)): sha256(f) for f in files}


def _fixture() -> dict[str, str]:
    return json.loads(FIXTURE.read_text())


def test_fixture_covers_every_result_family():
    fx = _fixture()
    assert len(fx) >= 25
    for family in ("outputs/sentinel2/sringeri/tables/", "outputs/sentinel2/sulya/tables/", COMBINED_TABLES,
                   "outputs/rainfall/"):
        assert any(k.startswith(family) for k in fx), family


def test_published_tables_are_unchanged():
    fx, now = _fixture(), current_hashes()
    missing = sorted(set(fx) - set(now))
    changed = sorted(k for k in fx if k in now and now[k] != fx[k])
    assert not missing, f"published tables missing: {missing}"
    assert not changed, f"published tables changed (rerun with all new options off must not alter them): {changed}"


@pytest.mark.skipif(os.environ.get("YLD_REPRO_FULL") != "1", reason="slow; set YLD_REPRO_FULL=1")
def test_default_run_reproduces_published_tables(tmp_path):
    py_s2 = ROOT / "sentinel2" / ".venv" / "bin" / "python"
    py_root = ROOT / ".venv" / "bin" / "python"
    subprocess.run([str(py_s2), "scripts/run_all.py", "--aoi", "sringeri", "--step", "train"],
                   cwd=ROOT / "sentinel2", check=True)
    out = tmp_path / "combined"
    subprocess.run([str(py_root), "pipeline/run_combined.py", "train", "--output", str(out), "--repeats", "5",
                    "--jobs", "4"], cwd=ROOT, check=True)
    fx = _fixture()
    now = current_hashes()
    changed = sorted(k for k in fx if not k.startswith(COMBINED_TABLES) and now.get(k) != fx[k])
    for k in (k for k in fx if k.startswith(COMBINED_TABLES)):
        if sha256(out / "tables" / Path(k).name) != fx[k]:
            changed.append(k)
    assert not changed, f"default run does not reproduce: {changed}"


if __name__ == "__main__" and "--update" in sys.argv:
    FIXTURE.parent.mkdir(exist_ok=True)
    FIXTURE.write_text(json.dumps(current_hashes(), indent=2, sort_keys=True) + "\n")
    print(f"wrote {len(current_hashes())} hashes to {FIXTURE.relative_to(ROOT)}")
