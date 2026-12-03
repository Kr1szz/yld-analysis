"""Run-manifest helpers of the merged runner (no subprocesses, temporary folders only)."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path

RUNNER = Path(__file__).resolve().parents[1] / "run_pipeline.py"
spec = importlib.util.spec_from_file_location("run_pipeline", RUNNER)
rp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rp)


def test_input_hashes_match_sha256_and_ignore_missing(tmp_path):
    raw = tmp_path / "rainfall" / "data" / "raw"
    raw.mkdir(parents=True)
    (raw / "a.xlsx").write_bytes(b"abc")
    hashes = rp.input_hashes(["rainfall/data/raw/*.xlsx", "nothing/*.csv"], root=tmp_path)
    assert hashes == {"rainfall/data/raw/a.xlsx": hashlib.sha256(b"abc").hexdigest()}


def test_record_stage_keeps_other_stages_and_overwrites_its_own(tmp_path):
    manifest = tmp_path / "outputs" / "run_manifest.json"
    kw = dict(manifest=manifest, root=tmp_path, versions={"pandas": "x"}, git={"commit": "c0", "dirty": False})
    rp.record_stage("rainfall", "/usr/bin/python3", {"stage": "rainfall"}, 0.0, 5.0, **kw)
    rp.record_stage("combined", "/usr/bin/python3", {"stage": "combined"}, 10.0, 20.0, **kw)
    rp.record_stage("rainfall", "/usr/bin/python3", {"stage": "rainfall", "again": True}, 30.0, 31.5, **kw)
    data = json.loads(manifest.read_text())
    assert set(data) == {"rainfall", "combined"}
    assert data["rainfall"]["args"]["again"] is True and data["rainfall"]["duration_s"] == 1.5
    assert data["combined"]["git"]["commit"] == "c0" and data["combined"]["started_utc"].startswith("1970-01-01T00:00:10")


def test_combined_stage_passes_window_source_and_sensors(monkeypatch):
    calls = []
    monkeypatch.setattr(rp, "run", lambda cmd, cwd: calls.append(cmd))
    rp.stage_combined(rp.COMBINED_OUTPUT, 5, False)                      # published run: explicit flat output
    rp.stage_combined(rp.COMBINED_OUTPUT, 5, False, "dry", "forecast", "lst,s2")  # variant: default folder
    published, variant = calls
    assert "--output" in published and published[published.index("--sensors") + 1] == "s2"
    assert "--output" not in variant and variant[variant.index("--sensors") + 1] == "s2,lst"
    import pytest
    with pytest.raises(SystemExit):
        rp.stage_combined(rp.COMBINED_OUTPUT, 5, True, "dry", "era5")    # experiments only for the published run
    assert len(calls) == 2                                               # ... and rejected before any training
