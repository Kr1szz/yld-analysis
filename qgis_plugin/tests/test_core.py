"""Tests for the QGIS-independent part of the YLD Toolkit plugin (no QGIS needed)."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

PLUGIN = Path(__file__).resolve().parents[1] / "yld_toolkit"
REPO = PLUGIN.parents[1]
sys.path.insert(0, str(PLUGIN.parent))

from yld_toolkit import core  # noqa: E402


def test_validate_repo_accepts_this_repository_and_rejects_others(tmp_path):
    assert core.validate_repo(REPO) == REPO
    with pytest.raises(ValueError, match="missing"):
        core.validate_repo(tmp_path)


def test_pipeline_command_is_built_for_run_pipeline():
    cmd = core.pipeline_command(REPO, "/usr/bin/python3", stage="sentinel", aoi="sringeri",
                                steps="report, train", rainfall_features=False)
    assert cmd[:3] == ["/usr/bin/python3", "-u", str(REPO / "pipeline" / "run_pipeline.py")]
    assert cmd[cmd.index("--stage") + 1] == "sentinel"
    assert cmd[cmd.index("--aoi") + 1] == "sringeri"
    assert cmd[cmd.index("--sentinel-step") + 1] == "train,report"   # pipeline order, not input order
    assert cmd[cmd.index("--rainfall-features") + 1] == "off"


def test_steps_parsing():
    assert core.parse_steps("all") == core.SENTINEL_STEPS
    assert core.parse_steps("") == ["train", "maps", "report"]
    assert core.parse_steps("maps maps,train") == ["train", "maps"]
    with pytest.raises(ValueError, match="Unknown"):
        core.parse_steps("train,deploy")
    with pytest.raises(ValueError):
        core.pipeline_command(REPO, "python3", stage="everything")


def test_run_pipeline_accepts_the_built_arguments():
    """The flags the plugin sends must exist in run_pipeline.py's parser."""
    src = (REPO / "pipeline" / "run_pipeline.py").read_text()
    for flag in ("--stage", "--aoi", "--sentinel-step", "--rainfall-features"):
        assert f'"{flag}"' in src


@pytest.mark.skipif(not (REPO / "sentinel2/data/imagery/sringeri/arecanut_confidence_RF.tif").exists(),
                    reason="imagery cache not built (run the imagery/plantation steps)")
def test_discover_layers_finds_existing_outputs_in_group_order():
    specs = core.discover_layers(REPO, "sringeri")
    assert specs and all(s.path.exists() for s in specs)
    names = {s.name for s in specs}
    assert {"Sringeri taluk", "Arecanut confidence (RF)", "P(At-risk), RandomForest",
            "FCC B8-B4-B3, 2025 (Jan-Apr)", "Monthly rainfall + gauge features"} <= names
    order = [core.GROUPS.index(s.group) for s in specs]
    assert order == sorted(order)
    assert all(s.sublayer for s in specs if s.kind == "vector")
    # without extras, model variants and ancillary layers are left out
    lean = core.discover_layers(REPO, "sringeri", include_extras=False)
    assert len(lean) < len(specs) and not any(s.group == "Ancillary" for s in lean)


@pytest.mark.skipif(not (REPO / "sentinel2/data/imagery/sulya/arecanut_confidence_RF.tif").exists(),
                    reason="imagery cache not built (run the imagery/plantation steps)")
def test_sulya_has_reference_sample_but_no_gee_points_or_risk():
    specs = core.discover_layers(REPO, "sulya")
    names = {s.name for s in specs}
    assert "Reference sample (to label)" in names and "Arecanut confidence (RF)" in names
    assert "YLD proxy classes (GEE points)" not in names        # Sulya has no GEE sample points
    assert not any(s.group == "YLD risk" for s in specs)


def test_acreage_summary_reads_final_map(tmp_path):
    rows = core.acreage_summary(REPO, "sringeri")
    if rows:
        classes = [c for c, _, _ in rows]
        assert classes[0] == "Arecanut" and "No data" not in classes
        assert abs(sum(p for _, _, p in rows) - 100) < 0.5


def test_csv_uris():
    uri = core.csv_points_uri(Path("/tmp/a b.csv"))
    assert uri.startswith("file:///tmp/a%20b.csv?") and "xField=lon" in uri and "crs=EPSG:4326" in uri
    assert "geomType=none" in core.csv_table_uri(Path("/tmp/t.csv"))


def test_palettes_match_pipeline_config():
    cfg = (REPO / "sentinel2/src/s2yld/config.py").read_text()
    for _, name, color in core.LANDCOVER_CLASSES:
        assert f'"{name}": "{color}"' in cfg
    for name, color in core.YLD_CLASSES:
        assert f'"{name}": "{color}"' in cfg


def test_every_style_name_used_by_layers_is_defined():
    tree = ast.parse((PLUGIN / "styles.py").read_text())
    styles_dict = next(n for n in ast.walk(tree) if isinstance(n, ast.Assign)
                       and getattr(n.targets[0], "id", "") == "_STYLES")
    defined = {k.value for k in styles_dict.value.keys}
    used = {s.style for aoi in core.AOIS for s in core.discover_layers(REPO, aoi)} - {"table"}
    assert used <= defined


def test_plugin_modules_compile_and_metadata_is_complete():
    for py in PLUGIN.glob("*.py"):
        compile(py.read_text(), str(py), "exec")
    meta = (PLUGIN / "metadata.txt").read_text()
    for key in ("name", "qgisMinimumVersion", "description", "version", "author", "email", "about",
                "repository", "hasProcessingProvider"):
        assert f"\n{key}=" in meta
    assert (PLUGIN / "icon.png").exists()
