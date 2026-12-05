"""Tests for the QGIS-independent part of the YLD Toolkit plugin (no QGIS needed)."""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from helpers import PLUGIN, REPO

from yld_toolkit import core


# ----------------------------------------------------------------------------- repository and commands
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
    assert "--experiments" not in cmd and "--combined-repeats" not in cmd


def test_combined_stage_options_only_apply_to_combined():
    cmd = core.pipeline_command(REPO, "py", stage="combined", experiments=True, repeats=3)
    assert cmd[cmd.index("--combined-repeats") + 1] == "3" and "--experiments" in cmd
    other = core.pipeline_command(REPO, "py", stage="animate", experiments=True, repeats=3)
    assert "--experiments" not in other and "--combined-repeats" not in other
    with pytest.raises(ValueError, match="repeats"):
        core.pipeline_command(REPO, "py", stage="combined", repeats=0)


def test_steps_parsing():
    assert core.parse_steps("all") == core.SENTINEL_STEPS
    assert core.parse_steps("") == ["train", "maps", "report"]
    assert core.parse_steps("maps maps,train") == ["train", "maps"]
    with pytest.raises(ValueError, match="Unknown"):
        core.parse_steps("train,deploy")
    with pytest.raises(ValueError):
        core.pipeline_command(REPO, "python3", stage="everything")


def test_predict_command_needs_an_existing_bundle_and_points(fake_repo, tmp_path):
    pts = tmp_path / "pts.csv"
    pts.write_text("point_id\n")
    cmd = core.predict_command(fake_repo, "py", pts, tmp_path / "out.csv")
    assert cmd[2].endswith("pipeline/run_combined.py") and cmd[3] == "predict"
    assert cmd[cmd.index("--bundle") + 1].endswith("combined_model.joblib")
    assert "--rainfall" not in cmd
    with pytest.raises(ValueError, match="Combined model not found"):
        core.predict_command(fake_repo, "py", pts, tmp_path / "o.csv", bundle=tmp_path / "none.joblib")
    with pytest.raises(ValueError, match="Points file"):
        core.predict_command(fake_repo, "py", tmp_path / "missing.csv", tmp_path / "o.csv")


def test_format_command_quotes_paths_with_spaces():
    text = core.format_command(["/usr/bin/python3", "/data/my repo/run.py", "--aoi", "all"])
    assert ("'/data/my repo/run.py'" in text) if os.name != "nt" else ('"/data/my repo/run.py"' in text)


def test_find_python_prefers_explicit_then_repo_venv(tmp_path):
    assert core.find_python("/opt/py", tmp_path) == "/opt/py"
    win = tmp_path / ".venv" / "Scripts" / "python.exe"
    win.parent.mkdir(parents=True)
    win.write_text("")
    assert core.find_python(None, tmp_path) == str(win)          # Windows layout is recognised
    posix = tmp_path / ".venv" / "bin" / "python"
    posix.parent.mkdir(parents=True)
    posix.write_text("")
    assert core.find_python(None, tmp_path) == str(posix)
    assert core.find_python(None, tmp_path / "elsewhere")        # falls back to PATH / this interpreter


def test_child_env_drops_qgis_python_paths():
    env = core.child_env({"PYTHONHOME": "/qgis", "PYTHONPATH": "/qgis/python", "PATH": "/bin"})
    assert "PYTHONHOME" not in env and "PYTHONPATH" not in env and env["PATH"] == "/bin"
    assert env["PYTHONUNBUFFERED"] == "1" and env["PYTHONIOENCODING"] == "utf-8"


# ----------------------------------------------------------------------------- layer discovery
def test_discover_layers_on_synthetic_repo(fake_repo):
    specs = core.discover_layers(fake_repo, "sringeri")
    names = [s.name for s in specs]
    assert all(s.path.exists() for s in specs)
    # years come from the files on disk, newest first, and only the newest FCC is visible
    fcc = [s for s in specs if s.style == "fcc" and "Jan-Apr" in s.name]
    assert [s.name for s in fcc] == ["FCC B8-B4-B3, 2024 (Jan-Apr)", "FCC B8-B4-B3, 2022 (Jan-Apr)"]
    assert [s.visible for s in fcc] == [True, False]
    assert "FCC B8-B4-B3, 2024 (Oct-Dec)" in names and "Sentinel-1 VH (dB), 2025" in names
    assert not any("2023" in n for n in names)
    # group order follows core.GROUPS, and vectors name their GeoPackage layer
    order = [core.GROUPS.index(s.group) for s in specs]
    assert order == sorted(order)
    assert all(s.sublayer for s in specs if s.kind == "vector")
    # the combined model's points and tables
    comb = [s for s in specs if s.group == "Combined model (rainfall + satellite)"]
    assert {s.style for s in comb} == {"combined_points", "table"}
    # the shared rainfall table is filtered to this taluk, so 'both' does not add it twice
    rain = next(s for s in specs if s.name.startswith("Monthly rainfall + gauge features"))
    assert rain.subset == "\"location\" = 'Sringeri'"
    # monthly layers only on request
    assert not any(s.temporal for s in specs)


def test_multisensor_groups_only_list_existing_layers(fake_repo):
    specs = core.discover_layers(fake_repo, "sringeri")
    by = {}
    for s in specs:
        by.setdefault(s.group, []).append(s)
    assert {s.style for s in by["Sentinel-1"]} == {"s1_fcc", "s1_db", "rvi"}
    assert all(s.rgb == core.S1_RGB for s in by["Sentinel-1"] if s.style == "s1_fcc")
    assert {s.style for s in by["Sentinel-3"]} == {"s3_fcc", "otci", "lst"}
    assert {s.name for s in by["Variants"]} == {"Land cover, sensor set s1", "P(At-risk) RF, sensor set s1",
                                                "Land cover, sensor set s2_only", "P(At-risk) RF, sensor set s2_only"}
    assert not any(s.visible for g in ("Sentinel-1", "Sentinel-3", "Variants") for s in by[g])
    # under Ancillary only the 3-band plantation radar layer, never a 4-band seasonal composite
    anc = [s for s in by.get("Ancillary", []) if "Sentinel-1" in s.name]
    assert [s.path.name for s in anc] == ["anc_s1_2025_dry.tif"]


def test_lean_load_drops_extras(fake_repo):
    full = core.discover_layers(fake_repo, "sringeri")
    lean = core.discover_layers(fake_repo, "sringeri", include_extras=False)
    assert len(lean) < len(full)
    assert not any(s.group == "Ancillary" for s in lean)
    assert not any(s.style == "table" and s.group.startswith("Combined") for s in lean)


def test_monthly_layers_carry_month_ranges(fake_repo):
    specs = core.discover_layers(fake_repo, "sringeri", include_monthly=True)
    monthly = [s for s in specs if s.temporal]
    assert {s.group for s in monthly} == set(core.MONTHLY_GROUPS) | {"Monitoring"}
    assert all(not s.visible for s in monthly)
    dec = next(s for s in monthly if s.name == "NDRE 2024-12")
    assert dec.temporal == ("2024-12-01T00:00:00", "2025-01-01T00:00:00")   # year rollover
    decline = [s.name for s in monthly if s.style == "decline"]
    assert decline == ["decline 2025-01", "decline 2024-12"]                # newest on top
    assert not any("fcc" in s.name.lower() for s in monthly)                # FCC stays a GIF


def test_month_range_edges():
    assert core.month_range(2023, 1) == ("2023-01-01T00:00:00", "2023-02-01T00:00:00")
    assert core.month_range(2025, 12) == ("2025-12-01T00:00:00", "2026-01-01T00:00:00")


def test_editable_reference_gpkg_replaces_the_csv(fake_repo):
    names = {s.name for s in core.discover_layers(fake_repo, "sringeri")}
    assert "Reference sample (to label)" in names
    gpkg = core.reference_gpkg(fake_repo, "sringeri")
    gpkg.write_text("")
    specs = core.discover_layers(fake_repo, "sringeri")
    ref = [s for s in specs if s.style == "reference"]
    assert len(ref) == 1 and ref[0].editable and ref[0].sublayer == "reference_points"


def test_improvement_layers_are_discovered(fake_repo):
    specs = core.discover_layers(fake_repo, "sringeri")
    by = {}
    for s in specs:
        by.setdefault(s.group, []).append(s)
    assert {s.style for s in by["Spread & uncertainty"]} == {"uncertainty", "hotspots"}
    grid = next(s for s in by["Spread & uncertainty"] if "100 m" in s.name)
    assert grid.xy == ("x", "y", core.UTM_EPSG) and "not significant" in grid.subset
    assert {s.style for s in by["Gardens & field visits"]} == {"gardens", "field_plan", "next_visits"}
    assert next(s for s in by["Gardens & field visits"] if s.style == "gardens").sublayer == "gardens"
    # only the newest monitor month without the monthly layers, and no time range
    mon = by["Monitoring"]
    assert [s.name for s in mon] == ["Monitor 2025-12: % persistent decline per garden", "Monitor 2025-12: top gardens"]
    assert not any(s.temporal for s in mon)
    hydro = {s.name: s.band for s in by["Drainage & soil"]}
    assert hydro["Height above nearest drainage (m)"] == 3 and hydro["Distance to OSM stream (m)"] == 6
    assert not any(s.visible for g in ("Spread & uncertainty", "Monitoring", "Drainage & soil") for s in by[g])
    # field labels appear once the QField import has written them
    (fake_repo / "outputs/fieldwork/sringeri/field_labels.csv").write_text("point_id,lon,lat,yld_severity\n")
    assert any(s.style == "field_labels" and s.visible for s in core.discover_layers(fake_repo, "sringeri"))


def test_monitor_months_get_time_ranges_with_the_monthly_layers(fake_repo):
    specs = core.discover_layers(fake_repo, "sringeri", include_monthly=True)
    mon = [s for s in specs if s.style == "monitor"]
    assert [s.temporal for s in mon] == [core.month_range(2025, 12), core.month_range(2025, 11)]
    assert sum(s.style == "monitor_top" for s in specs) == 1


def test_discover_layers_rejects_unknown_taluk(fake_repo):
    with pytest.raises(ValueError, match="aoi"):
        core.discover_layers(fake_repo, "../etc")


@pytest.mark.skipif(not (REPO / "sentinel2/data/imagery/sringeri/arecanut_confidence_RF.tif").exists(),
                    reason="imagery cache not present")
def test_discover_layers_on_this_repository():
    specs = core.discover_layers(REPO, "sringeri")
    names = {s.name for s in specs}
    assert {"Sringeri taluk", "Arecanut confidence (RF)", "P(At-risk), RandomForest",
            "FCC B8-B4-B3, 2025 (Jan-Apr)", "Monthly rainfall + gauge features, Sringeri"} <= names
    sulya = {s.name for s in core.discover_layers(REPO, "sulya")}
    assert "YLD proxy classes (GEE points)" not in sulya          # Sulya has no GEE sample points
    assert not any(n.startswith("P(At-risk)") for n in sulya)


# ----------------------------------------------------------------------------- tables and URIs
def test_acreage_summary_reads_final_map(fake_repo):
    rows = core.acreage_summary(fake_repo, "sringeri")
    assert [c for c, _, _ in rows] == ["Arecanut", "Forest & other tree crops", "Other vegetation", "Non-vegetation"]
    assert rows[0] == ("Arecanut", 12910.0, 29.1)
    assert core.acreage_summary(fake_repo, "sulya") == []        # not produced yet


def test_acreage_summary_raises_value_error_on_bad_tables(fake_repo):
    path = fake_repo / "outputs/sentinel2/sringeri/tables/plantation_acreage.csv"
    path.write_text("map,class,hectares\nFinal,Arecanut,1\n")
    with pytest.raises(ValueError, match="lacks columns"):
        core.acreage_summary(fake_repo, "sringeri")
    path.write_text("map,class,area_ha,pct_of_taluk\nFinal,Arecanut,,3\n")
    with pytest.raises(ValueError, match="bad number"):
        core.acreage_summary(fake_repo, "sringeri")


def test_csv_uris():
    uri = core.csv_points_uri(Path("/tmp/a b.csv"))
    assert uri.startswith("file:///tmp/a%20b.csv?") and "xField=lon" in uri and "crs=EPSG:4326" in uri
    assert "detectTypes=yes" in uri and "detectTypes=no" in core.csv_points_uri(Path("/t.csv"), detect_types=False)
    assert "geomType=none" in core.csv_table_uri(Path("/tmp/t.csv"))


# ----------------------------------------------------------------------------- plugin package
def test_plugin_modules_compile_and_metadata_is_complete():
    for py in PLUGIN.glob("*.py"):
        compile(py.read_text(), str(py), "exec")
    meta = (PLUGIN / "metadata.txt").read_text()
    for key in ("name", "qgisMinimumVersion", "qgisMaximumVersion", "supportsQt6", "description", "version",
                "author", "email", "about", "repository", "homepage", "changelog", "hasProcessingProvider"):
        assert f"\n{key}=" in meta
    assert (PLUGIN / "icon.png").exists()
