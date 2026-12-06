"""Improvements J: aois.yaml reproduces the two original AOIs exactly; added taluks and templates stay out of
--aoi all; start_year extends the composite years of an added taluk only."""
import pandas as pd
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


def test_every_taluk_runs_from_2018_and_added_ones_only_when_named():
    for key in ("koppa", "thirthahalli"):
        assert C.AOIS[key]["in_all"] is False
    for key in ("sringeri", "sulya", "koppa", "thirthahalli"):
        C.set_aoi(key)
        try:
            assert C.YEARS == tuple(range(2018, 2027)) and C.IMAGERY == C.DATA / "imagery" / key
        finally:
            C.set_aoi("sringeri")
    # the label years of the published model are not data years
    assert (C.BASELINE_YEAR, C.FINAL_YEAR) == (2023, 2025)


def test_start_year_still_overrides(tmp_path):
    assert C.years_for({"start_year": 2021}) == (2021, 2022, 2023, 2024, 2025, 2026)
    assert C.years_for({}) == C.DEFAULT_YEARS


def test_monthly_frames_start_in_2018_for_every_taluk():
    from s2yld import animate as A
    for key in ("sringeri", "koppa"):
        C.set_aoi(key)
        try:
            assert str(A.months()[0].date()) == "2018-01-01" and str(A.months()[-1].date()) == "2026-11-01"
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


def test_last_month_and_shown_years():
    assert C.LAST_MONTH == "2026-11"
    assert C.shown_years(range(2018, 2027)) == [2018, 2022, 2026] and C.shown_years([2023, 2025]) == [2023, 2025]
    assert C.season_complete(2026, (6, 7, 8, 9)) and not C.season_complete(2026, (10, 11, 12))


def test_backfill_years_use_the_light_recipe(monkeypatch):
    from s2yld import imagery as I
    calls = {}
    monkeypatch.setattr(I, "study_extent", lambda L, p: (0, 0, 1, 1))
    monkeypatch.setattr(I, "build_composite", lambda y, b, months=None, max_dates=12, resolution=10, tag="dry":
                        calls.setdefault((y, tag), (resolution, max_dates)) and None or C.IMAGERY / f"s2_{y}_{tag}.tif")
    monkeypatch.setattr(I, "write_index_rasters", lambda p: {})
    monkeypatch.setattr(C, "ensure_dirs", lambda: None)
    I.run_imagery({}, None, years=(2018, 2024, 2025, 2026))
    assert calls[(2025, "dry")] == (10, 12) and calls[(2024, "dry")] == (10, 12)
    assert calls[(2018, "dry")] == (20, 6) and calls[(2026, "dry")] == (20, 6)
    assert list(calls)[:2] == [(2025, "dry"), (2024, "post")]           # the plantation season first


def test_s3_products_per_taluk_and_run_s3_skips_the_others(monkeypatch, tmp_path):
    from s2yld import config as C
    from s2yld import s3 as S3
    try:
        C.set_aoi("sringeri")
        assert C.S3_PRODUCTS == ("syn", "lfr", "lst")
        for name in ("koppa", "thirthahalli"):
            C.set_aoi(name)
            assert C.S3_PRODUCTS == ("syn",)
        built = []
        monkeypatch.setattr(S3, "study_bounds", lambda: (0, 0, 1, 1))
        monkeypatch.setattr("s2yld.imagery._utm_to_lonlat_bbox", lambda b: b)
        monkeypatch.setattr(S3, "build_composite", lambda key, y, s, *a, **k: (built.append(key), (None, []))[1])
        monkeypatch.setattr(S3, "lst_point_monthly", lambda *a, **k: built.append("lst_points"))
        monkeypatch.setattr(C, "S3_OUT", tmp_path)
        S3.run_s3(pd.DataFrame({"point_id": ["a"]}), log=lambda m: None)
        assert set(built) == {"syn"}                     # no LFR, no LST composites, no LST point table
    finally:
        C.set_aoi("sringeri")


def test_s3_products_must_include_syn(tmp_path):
    from s2yld import config as C
    f = tmp_path / "aois.yaml"
    f.write_text("aois:\n  x:\n    taluk: X\n    district: Y\n    s3_products: [lst]\n")
    with pytest.raises(ValueError, match="syn"):
        C.load_aois(f)
