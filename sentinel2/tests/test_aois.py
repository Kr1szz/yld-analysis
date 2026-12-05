"""Improvements J: aois.yaml reproduces the two original AOIs exactly; added taluks and templates stay out of
--aoi all; start_year extends the composite years of an added taluk only."""
import pytest

from s2yld import config as C

ORIGINAL = {
    "sringeri": {"taluk": "Sringeri", "taluk_aliases": ("sringeri", "shringeri"),
                 "district": "Chikkamagaluru",
                 "district_aliases": ("chikmagalur", "chikkamagaluru", "chikkamagalur", "chickmagalur"),
                 "has_points": True},
    "sulya": {"taluk": "Sulya", "taluk_aliases": ("sulya", "sullia", "sulia"),
              "district": "Dakshina Kannada", "district_aliases": ("dakshinakannada", "dakshin kannad"),
              "has_points": False},
}


def test_yaml_reproduces_the_original_aois_exactly():
    state, enabled, templates = C.load_aois()
    assert state == "Karnataka" and {k: enabled[k] for k in ORIGINAL} == ORIGINAL
    assert C.ALL_AOIS == ["sringeri", "sulya"]                 # what --aoi all runs, as before


def test_added_taluks_run_from_2018_only_when_named():
    for key, taluk in (("koppa", "Koppa"), ("thirthahalli", "Tirthahalli")):
        assert C.AOIS[key]["taluk"] == taluk and C.AOIS[key]["in_all"] is False
        C.set_aoi(key)
        try:
            assert C.YEARS == tuple(range(2018, 2026)) and C.IMAGERY == C.DATA / "imagery" / key
        finally:
            C.set_aoi("sringeri")
    assert C.YEARS == C.DEFAULT_YEARS == (2023, 2024, 2025)    # the published taluks keep their years
    C.set_aoi("sulya")
    assert C.YEARS == (2023, 2024, 2025)
    C.set_aoi("sringeri")


def test_monthly_frames_start_with_the_taluk():
    from s2yld import animate as A
    assert A.months()[0] == A.months()[0].replace(year=2023, month=1)
    C.set_aoi("koppa")
    try:
        assert str(A.months()[0].date()) == "2018-01-01" and str(A.months()[-1].date()) == "2025-12-01"
    finally:
        C.set_aoi("sringeri")


def test_templates_are_disabled_and_refused():
    _, _, templates = C.load_aois()
    assert set(templates) == {"narasimharajapura"}
    assert not any(t["has_points"] for t in templates.values())
    with pytest.raises(ValueError, match="disabled template"):
        C.set_aoi("narasimharajapura")
    C.set_aoi("sringeri")


def test_set_aoi_binds_the_same_names_and_folders():
    C.set_aoi("sulya")
    try:
        assert (C.TALUK_NAME, C.DISTRICT_NAME, C.HAS_POINTS, C.BOUNDARY_FILE) == ("Sulya", "Dakshina Kannada", False,
                                                                                  None)
        assert C.IMAGERY == C.DATA / "imagery" / "sulya" and C.TABLES == C.OUT / "sulya" / "tables"
    finally:
        C.set_aoi("sringeri")


def test_an_enabled_template_with_a_boundary_file(tmp_path):
    y = tmp_path / "aois.yaml"
    y.write_text("state: Karnataka\naois:\n  koppa:\n    taluk: Koppa\n    taluk_aliases: [koppa]\n"
                 "    district: Chikkamagaluru\n    district_aliases: [chikmagalur]\n    has_points: false\n"
                 "    boundary_file: data/boundaries/koppa.gpkg\n    enabled: true\n")
    _, enabled, templates = C.load_aois(y)
    assert enabled["koppa"]["boundary_file"] == "data/boundaries/koppa.gpkg" and not templates
