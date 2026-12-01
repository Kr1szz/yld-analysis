"""Major roads and places from OpenStreetMap (Overpass API), for atlas-style FCC panels.

Data (c) OpenStreetMap contributors, ODbL. Cached per AOI as a GeoPackage; if Overpass is
unreachable the maps render without these layers.
"""
from __future__ import annotations

import time
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests
from shapely.geometry import LineString, Point

from . import config as C

ENDPOINTS = ["https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter"]
HEADERS = {"User-Agent": "s2yld-sentinel2-mapping/1.0 (research)"}
ROAD_CLASSES = "trunk|primary|secondary|tertiary"


def query(bbox_lonlat) -> str:
    w, s, e, n = bbox_lonlat
    b = f"{s},{w},{n},{e}"
    return (f'[out:json][timeout:120];(way["highway"~"^({ROAD_CLASSES})$"]({b});'
            f'node["place"~"^(town|village|suburb)$"]({b}););out geom;')


def parse(js: dict) -> tuple[gpd.GeoDataFrame, gpd.GeoDataFrame]:
    roads, places = [], []
    for el in js.get("elements", []):
        tags = el.get("tags", {})
        if el["type"] == "way" and "geometry" in el and len(el["geometry"]) >= 2:
            roads.append({"highway": tags.get("highway"), "name": tags.get("name", ""),
                          "geometry": LineString([(p["lon"], p["lat"]) for p in el["geometry"]])})
        elif el["type"] == "node" and "place" in tags:
            pop = pd.to_numeric(tags.get("population"), errors="coerce")
            places.append({"place": tags["place"], "name": tags.get("name:en") or tags.get("name", ""),
                           "population": pop, "geometry": Point(el["lon"], el["lat"])})
    r = gpd.GeoDataFrame(roads, geometry="geometry", crs=C.WGS84) if roads else \
        gpd.GeoDataFrame({"highway": [], "name": []}, geometry=[], crs=C.WGS84)
    p = gpd.GeoDataFrame(places, geometry="geometry", crs=C.WGS84) if places else \
        gpd.GeoDataFrame({"place": [], "name": [], "population": []}, geometry=[], crs=C.WGS84)
    return r, p


def fetch(bbox_lonlat, retries: int = 3) -> dict | None:
    q = query(bbox_lonlat)
    for attempt in range(retries):
        for url in ENDPOINTS:
            try:
                r = requests.post(url, data={"data": q}, headers=HEADERS, timeout=180)
                if r.status_code == 200:
                    return r.json()
                print(f"  Overpass {url} HTTP {r.status_code}", flush=True)
            except requests.RequestException as exc:
                print(f"  Overpass {url} failed: {exc!s:.80}", flush=True)
        time.sleep(20 * (attempt + 1))
    return None


def load_osm(bbox_lonlat, path: Path | None = None) -> tuple[gpd.GeoDataFrame | None, gpd.GeoDataFrame | None]:
    path = path or (C.BOUNDARY_DIR / f"osm_{C.AOI}.gpkg")
    if path.exists():
        return gpd.read_file(path, layer="roads"), gpd.read_file(path, layer="places")
    js = fetch(bbox_lonlat)
    if js is None:
        print("  OpenStreetMap unavailable: maps will omit roads and places", flush=True)
        return None, None
    roads, places = parse(js)
    roads.to_file(path, layer="roads", driver="GPKG")
    places.to_file(path, layer="places", driver="GPKG")
    return roads, places


def pick_labels(places_utm: gpd.GeoDataFrame, area_utm, n_max: int = 10, min_sep_m: float = 3000) -> gpd.GeoDataFrame:
    """Towns first, then villages by population, greedily keeping labels >= min_sep_m apart."""
    if places_utm is None or places_utm.empty:
        return places_utm
    p = places_utm[places_utm.within(area_utm) & (places_utm["name"].str.len() > 0)].copy()
    p["rank"] = p["place"].map({"town": 0, "suburb": 1, "village": 2}).fillna(3)
    p = p.sort_values(["rank", "population"], ascending=[True, False], na_position="last")
    keep = []
    for idx, r in p.iterrows():
        if all(r.geometry.distance(p.loc[k].geometry) >= min_sep_m for k in keep):
            keep.append(idx)
        if len(keep) >= n_max:
            break
    return p.loc[keep]
