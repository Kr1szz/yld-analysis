"""OpenStreetMap waterways (rivers, streams, canals, drains) for the drainage covariates (Improvements, Phase C).

Data (c) OpenStreetMap contributors, ODbL. Cached per AOI in its own GeoPackage, separate from the roads/places
cache used by the maps. If Overpass is unreachable the distance-to-stream layer is skipped.
"""
from __future__ import annotations

import time
from pathlib import Path

import geopandas as gpd
import requests
from shapely.geometry import LineString

from . import config as C
from .osm import ENDPOINTS, HEADERS

CLASSES = "river|stream|canal|drain"


def query(bbox_lonlat) -> str:
    w, s, e, n = bbox_lonlat
    return f'[out:json][timeout:180];way["waterway"~"^({CLASSES})$"]({s},{w},{n},{e});out geom;'


def parse(js: dict) -> gpd.GeoDataFrame:
    rows = [{"waterway": el.get("tags", {}).get("waterway"), "name": el.get("tags", {}).get("name", ""),
             "geometry": LineString([(p["lon"], p["lat"]) for p in el["geometry"]])}
            for el in js.get("elements", []) if el.get("type") == "way" and len(el.get("geometry", [])) >= 2]
    if not rows:
        return gpd.GeoDataFrame({"waterway": [], "name": []}, geometry=[], crs=C.WGS84)
    return gpd.GeoDataFrame(rows, geometry="geometry", crs=C.WGS84)


def load(bbox_lonlat, path: Path | None = None, fetcher=None) -> gpd.GeoDataFrame | None:
    """Rivers, streams, canals and drains, cached per AOI in its own GeoPackage (roads/places stay untouched)."""
    path = path or (C.BOUNDARY_DIR / f"osm_waterways_{C.AOI}.gpkg")
    if path.exists():
        return gpd.read_file(path, layer="waterways")
    js = (fetcher or _post)(query(bbox_lonlat))
    if js is None:
        print("  OpenStreetMap unavailable: no waterways (distance to stream skipped)", flush=True)
        return None
    ways = parse(js)
    path.parent.mkdir(parents=True, exist_ok=True)
    ways.to_file(path, layer="waterways", driver="GPKG")
    return ways


def _post(q: str, retries: int = 3) -> dict | None:
    for attempt in range(retries):
        for url in ENDPOINTS:
            try:
                r = requests.post(url, data={"data": q}, headers=HEADERS, timeout=240)
                if r.status_code == 200:
                    return r.json()
                print(f"  Overpass {url} HTTP {r.status_code}", flush=True)
            except requests.RequestException as exc:
                print(f"  Overpass {url} failed: {exc!s:.80}", flush=True)
        time.sleep(20 * (attempt + 1))
    return None
