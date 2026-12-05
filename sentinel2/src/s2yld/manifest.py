"""Scene manifests (Improvements I): which catalogue items every imagery fetch used, and exact replay.

Every STAC search of the pipeline (Sentinel-2, Sentinel-1, Sentinel-3, Copernicus DEM, ESA WorldCover) goes
through ``tracked_search``. It appends one row per returned item to
``data/manifests/<aoi>/manifest_<product>.csv``:

    search_key, item_id, collection, datetime, platform, processing, item_href, recorded_at

``search_key`` is the search's own parameters (collection, bbox, dates, filter, limit) as canonical JSON, and the
rows are the raw search result *before* the pipeline's own choices (clearest dates, orbit filter, scene cap). With
``--use-manifest`` (``C.USE_MANIFEST``) a search whose key is in the manifest fetches exactly those item ids
(in the recorded order) instead of querying, so the same choices are made again even after the catalogue changes.
A key not yet recorded is searched normally and recorded.

``item_href`` is the unsigned STAC item URL; every asset href is reachable from it (the manifests stay small:
storing ~20 asset links per Sentinel-2 item would add tens of MB). SoilGrids (WCS, not STAC) is recorded with
the coverage request in ``manifest_soilgrids.csv``. Products fetched before manifests existed have none until
they are rebuilt.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from . import config as C

COLUMNS = ["search_key", "item_id", "collection", "datetime", "platform", "processing", "item_href", "recorded_at"]
PRODUCT_OF = {"sentinel-2-l2a": "s2", "sentinel-1-rtc": "s1", "cop-dem-glo-30": "dem", "esa-worldcover": "worldcover"}
PROCESSING_KEYS = ("s2:processing_baseline", "processing:version", "s1:processing_level", "s3:processing_baseline",
                   "processing:level", "version")


def product_name(collection: str) -> str:
    return PRODUCT_OF.get(collection, collection.replace("sentinel-3-", "s3_").replace("-", "_"))


def path(product: str) -> Path:
    return C.DATA / "manifests" / C.AOI / f"manifest_{product}.csv"


def search_key(**params) -> str:
    def norm(v):
        if isinstance(v, float):
            return round(v, 6)
        if isinstance(v, (list, tuple)):
            return [norm(x) for x in v]
        if isinstance(v, dict):
            return {k: norm(x) for k, x in sorted(v.items())}
        return v
    return json.dumps(norm({k: v for k, v in params.items() if v is not None}), sort_keys=True,
                      separators=(",", ":"))


def _unsigned(href: str | None) -> str:
    return (href or "").split("?", 1)[0]


def item_row(key: str, it) -> dict:
    props = getattr(it, "properties", {}) or {}
    proc = next((str(props[k]) for k in PROCESSING_KEYS if k in props), "")
    self_href = None
    try:
        self_href = it.get_self_href()
    except Exception:            # pystac items built in memory have no self link
        pass
    dt = getattr(it, "datetime", None) or props.get("datetime")
    return {"search_key": key, "item_id": it.id, "collection": getattr(it, "collection_id", "") or "",
            "datetime": pd.Timestamp(dt).isoformat() if dt is not None else "",
            "platform": props.get("platform", ""), "processing": proc, "item_href": _unsigned(self_href),
            "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S")}


def record(product: str, key: str, items) -> Path:
    p = path(product)
    p.parent.mkdir(parents=True, exist_ok=True)
    new = pd.DataFrame([item_row(key, it) for it in items], columns=COLUMNS)
    if new.empty:                # an empty search is recorded too, so a replay knows it was empty
        new = pd.DataFrame([{"search_key": key, "item_id": "", "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S")}],
                           columns=COLUMNS)
    if p.exists():
        old = pd.read_csv(p, dtype=str, keep_default_na=False)
        old = old[old.search_key != key]                         # the latest result for a key wins
        new = pd.concat([old, new.astype(str)], ignore_index=True)
    new.to_csv(p, index=False)
    return p


def recorded_ids(product: str, key: str) -> list[str] | None:
    """Item ids recorded for this search (in order), [] for a recorded empty search, None if not recorded."""
    p = path(product)
    if not p.exists():
        return None
    m = pd.read_csv(p, dtype=str, keep_default_na=False)
    m = m[m.search_key == key]
    if m.empty:
        return None
    return [i for i in m.item_id if i]


def fetch_ids(collection: str, ids: list[str]) -> list:
    import pystac_client
    if not ids:
        return []
    cat = pystac_client.Client.open(C.STAC_URL)
    got = {it.id: it for it in cat.search(collections=[collection], ids=ids, max_items=len(ids)).items()}
    missing = [i for i in ids if i not in got]
    if missing:
        raise RuntimeError(f"manifest replay: {len(missing)} items no longer in {collection} (e.g. {missing[0]})")
    return [got[i] for i in ids]


def tracked_search(collection: str, run, product: str | None = None, fetch=fetch_ids, **params) -> list:
    """``run()`` performs the live search and returns its items; ``params`` define the search key."""
    product = product or product_name(collection)
    key = search_key(collection=collection, **params)
    if C.USE_MANIFEST:
        ids = recorded_ids(product, key)
        if ids is not None:
            return fetch(collection, ids)
    items = list(run())
    record(product, key, items)
    return items


def record_request(product: str, key: str, url: str) -> Path:
    """Non-STAC downloads (SoilGrids WCS): one row per request."""
    p = path(product)
    p.parent.mkdir(parents=True, exist_ok=True)
    row = pd.DataFrame([{"search_key": key, "item_id": key, "collection": product, "datetime": "", "platform": "",
                         "processing": "", "item_href": url, "recorded_at": time.strftime("%Y-%m-%dT%H:%M:%S")}],
                       columns=COLUMNS)
    if p.exists():
        old = pd.read_csv(p, dtype=str, keep_default_na=False)
        row = pd.concat([old[old.search_key != key], row.astype(str)], ignore_index=True)
    row.to_csv(p, index=False)
    return p


def citation() -> str:
    """One line for reports: which manifests exist for this taluk."""
    d = C.DATA / "manifests" / C.AOI
    files = sorted(d.glob("manifest_*.csv")) if d.exists() else []
    if not files:
        return ("Scene manifests: none recorded yet for this taluk (they are written on the next imagery fetch; "
                "rasters built earlier came from live catalogue searches).")
    parts = []
    for f in files:
        m = pd.read_csv(f, dtype=str, keep_default_na=False)
        parts.append(f"`{f.name}` ({m.item_id.replace('', pd.NA).nunique()} items, {m.search_key.nunique()} searches)")
    rel = d.relative_to(C.ROOT.parent) if d.is_relative_to(C.ROOT.parent) else d
    return f"Scene manifests ({rel}/): " + ", ".join(parts) + ". Replay exactly with `--use-manifest`."
