"""Improvements I: scene manifest write / replay round trip (offline: fake catalogue)."""
from types import SimpleNamespace

import pandas as pd
import pytest

from s2yld import config as C
from s2yld import manifest as MF


def _item(i, platform="sentinel-2a"):
    it = SimpleNamespace(id=f"S2X_{i}", collection_id="sentinel-2-l2a", datetime=pd.Timestamp(f"2025-01-{i + 1:02d}"),
                         properties={"platform": platform, "s2:processing_baseline": "05.11"})
    it.get_self_href = lambda: f"https://example.org/items/S2X_{i}?st=signed&sig=abc"
    return it


@pytest.fixture
def tmp_data(monkeypatch, tmp_path):
    monkeypatch.setattr(C, "DATA", tmp_path)
    monkeypatch.setattr(C, "USE_MANIFEST", False)
    return tmp_path


def test_key_is_canonical():
    a = MF.search_key(collection="c", bbox=[75.1234567, 13.0], query={"b": 1, "a": 2})
    b = MF.search_key(query={"a": 2, "b": 1}, bbox=[75.1234571, 13.0], collection="c")
    assert a == b and MF.search_key(collection="c", datetime=None) == MF.search_key(collection="c")


def test_live_search_is_recorded_unsigned_and_replayed_exactly(tmp_data, monkeypatch):
    calls = {"live": 0}

    def live():
        calls["live"] += 1
        return [_item(2), _item(0), _item(1)]

    got = MF.tracked_search("sentinel-2-l2a", live, bbox=[75, 13, 76, 14], datetime="2025-01-01/2025-04-30")
    assert [g.id for g in got] == ["S2X_2", "S2X_0", "S2X_1"] and calls["live"] == 1
    m = pd.read_csv(MF.path("s2"), dtype=str)
    assert list(m.item_id) == ["S2X_2", "S2X_0", "S2X_1"] and not m.item_href.str.contains(r"\?").any()
    assert (m.processing == "05.11").all() and (m.platform == "sentinel-2a").all()

    monkeypatch.setattr(C, "USE_MANIFEST", True)
    fetched = []

    def fake_fetch(collection, ids):
        fetched.append(ids)
        return [_item(int(i.split("_")[1])) for i in ids]

    def changed_catalogue():
        raise AssertionError("replay must not search")

    again = MF.tracked_search("sentinel-2-l2a", changed_catalogue, fetch=fake_fetch, bbox=[75, 13, 76, 14],
                              datetime="2025-01-01/2025-04-30")
    assert [g.id for g in again] == ["S2X_2", "S2X_0", "S2X_1"] and fetched == [["S2X_2", "S2X_0", "S2X_1"]]
    # an unrecorded search falls through to the live catalogue and is recorded
    new = MF.tracked_search("sentinel-2-l2a", lambda: [_item(5)], fetch=fake_fetch, bbox=[75, 13, 76, 14],
                            datetime="2026-01-01/2026-04-30")
    assert [g.id for g in new] == ["S2X_5"] and pd.read_csv(MF.path("s2")).search_key.nunique() == 2


def test_empty_search_is_recorded_and_replays_as_empty(tmp_data, monkeypatch):
    MF.tracked_search("sentinel-1-rtc", lambda: [], bbox=[1, 2, 3, 4], datetime="2023-12-01/2023-12-31")
    monkeypatch.setattr(C, "USE_MANIFEST", True)
    assert MF.tracked_search("sentinel-1-rtc", lambda: [_item(1)], fetch=lambda c, ids: ids,
                             bbox=[1, 2, 3, 4], datetime="2023-12-01/2023-12-31") == []


def test_rerecording_a_key_replaces_its_rows_and_citation_counts(tmp_data):
    MF.tracked_search("cop-dem-glo-30", lambda: [_item(0), _item(1)], bbox=[1, 2, 3, 4])
    MF.tracked_search("cop-dem-glo-30", lambda: [_item(3)], bbox=[1, 2, 3, 4])
    m = pd.read_csv(MF.path("dem"))
    assert list(m.item_id) == ["S2X_3"]
    MF.record_request("soilgrids", "clay_0-5cm_mean", "https://maps.isric.org/x")
    line = MF.citation()
    assert "manifest_dem.csv (1 items, 1 searches)" in line.replace("`", "") and "soilgrids" in line
