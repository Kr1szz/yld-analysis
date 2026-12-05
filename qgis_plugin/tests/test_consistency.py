"""The plugin mirrors names and palettes from the pipeline; these tests fail when the two drift apart."""
from __future__ import annotations

import ast
import re

import pytest
from helpers import PLUGIN, REPO

from yld_toolkit import core

RUN_PIPELINE = (REPO / "pipeline" / "run_pipeline.py").read_text()
RUN_ALL = (REPO / "sentinel2" / "scripts" / "run_all.py").read_text()
CONFIG = (REPO / "sentinel2" / "src" / "s2yld" / "config.py").read_text()
MAPS = (REPO / "sentinel2" / "src" / "s2yld" / "maps.py").read_text()
ANIMATE = (REPO / "sentinel2" / "src" / "s2yld" / "animate.py").read_text()


def _literal(src: str, name: str):
    """Value of a top-level ``NAME = <literal>`` assignment."""
    for node in ast.parse(src).body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) == name:
            return ast.literal_eval(node.value)
    raise AssertionError(f"{name} not found")


def test_stages_match_run_pipeline_choices():
    m = re.search(r'"--stage", choices=(\[[^\]]*\])', RUN_PIPELINE)
    assert m and ast.literal_eval(m.group(1)) == core.STAGES


def test_sentinel_steps_match_both_runners():
    assert _literal(RUN_PIPELINE, "SENTINEL_STEPS") == core.SENTINEL_STEPS
    assert _literal(RUN_ALL, "STEPS") == core.SENTINEL_STEPS
    assert _literal(RUN_PIPELINE, "SENTINEL_OPT_IN_STEPS") == core.SENTINEL_OPT_IN_STEPS
    assert set(core.SENTINEL_OPT_IN_STEPS) <= set(_literal(RUN_ALL, "OPT_IN_STEPS"))
    assert core.parse_steps("s1,report") == ["report", "s1"] and "s1" not in core.parse_steps("all")


def test_flags_sent_by_the_plugin_exist_in_run_pipeline():
    cmd = core.pipeline_command(REPO, "py", stage="combined", experiments=True, repeats=2)
    for flag in (a for a in cmd if a.startswith("--")):
        assert f'"{flag}"' in RUN_PIPELINE, flag


def test_class_palettes_match_config():
    lc = _literal(CONFIG, "LC_COLORS")
    assert {name: color for _, name, color in core.LANDCOVER_CLASSES} == lc
    yld = _literal(CONFIG, "CLASS_COLORS")
    assert dict(core.YLD_CLASSES) == yld


def test_confidence_palette_matches_the_confidence_map():
    m = re.search(r'cols = (\[[^\]]*\])\s*# possible -> moderate -> high', MAPS)
    possible, moderate, high = ast.literal_eval(m.group(1))
    assert {v: c for v, _, c in core.CONFIDENCE_CLASSES} == {1: possible, 2: moderate, 3: high}


def test_index_ramps_and_ranges_match_index_maps():
    m = re.search(r'cmaps = (\{[^}]*\})', MAPS)
    maps_styles = ast.literal_eval(m.group(1))
    for ix, (ramp, rng) in core.INDEX_STYLES.items():
        cmap, maps_rng = maps_styles[ix]
        assert rng == maps_rng, ix
        assert ramp == {"Greens": core.GREENS, "Blues": core.BLUES}[cmap], ix


def test_named_ramps_match_matplotlib():
    mpl = pytest.importorskip("matplotlib")
    for name, ramp in (("Greens", core.GREENS), ("Blues", core.BLUES), ("Oranges", core.ORANGES),
                       ("YlGn", core.YLGN)):
        cm = mpl.colormaps[name]
        assert ramp == [mpl.colors.to_hex(cm(i / (len(ramp) - 1))) for i in range(len(ramp))]


def test_decline_classes_match_the_animation():
    labels, colors = _literal(ANIMATE, "DECLINE"), _literal(ANIMATE, "DECLINE_COLORS")
    assert {v: (labels[v], colors[v]) for v in colors} == {v: (n, c) for v, n, c in core.DECLINE_CLASSES}


def test_reference_labels_match_the_land_cover_classes():
    assert core.REFERENCE_LABELS == _literal(CONFIG, "LC_CLASSES")


def test_every_style_used_by_discovered_layers_is_defined(tmp_path):
    from helpers import make_repo
    tree = ast.parse((PLUGIN / "styles.py").read_text())
    styles_dict = next(n.value for n in ast.walk(tree) if isinstance(n, ast.Assign)
                       and getattr(n.targets[0], "id", "") == "_STYLES")
    defined = {k.value for k in styles_dict.keys if k is not None}
    defined |= {f"index_{ix.lower()}" for ix in core.INDEX_STYLES}      # the ** expansion
    specs = core.discover_layers(make_repo(tmp_path / "r"), "sringeri", include_monthly=True)
    used = {s.style for s in specs} - {"table"}
    assert used <= defined, used - defined


def test_plugin_taluks_match_aois_yaml():
    yaml = pytest.importorskip("yaml")
    doc = yaml.safe_load((REPO / "sentinel2" / "aois.yaml").read_text())["aois"]
    assert core.AOIS == [k for k, a in doc.items() if a.get("enabled", True)]
    assert core.PUBLISHED_AOIS == [k for k in core.AOIS if doc[k].get("in_all", True)]
