"""Administrative boundaries: state, districts and taluks around the study area.

Source: geoBoundaries gbOpen India (ADM1 states, ADM2 districts, ADM3 sub-districts/taluks),
derived from Pathways Data / lgdirectory.gov.in. Files are downloaded once to
data/boundaries/source/ and the clipped layers are cached in admin_boundaries.gpkg.
A KGIS (or any) taluk file can replace the taluk layer via ``taluk_file``.
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

from . import config as C

LAYERS = ("state", "districts", "taluks", "taluk", "district")


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z]", "", s.lower())


def _matches(name: str, aliases) -> bool:
    n = _norm(name)
    return any(_norm(a) == n for a in aliases)


def download_geoboundaries(level: str, dest_dir: Path = C.BOUNDARY_SOURCE_DIR) -> Path:
    dest_dir.mkdir(parents=True, exist_ok=True)
    fname = f"geoBoundaries-IND-{level}.geojson"
    dest = dest_dir / fname
    if dest.exists() and dest.stat().st_size > 10_000:
        return dest
    url = f"{C.GEOBOUNDARIES_BASE}/{level}/{fname}"
    with requests.get(url, stream=True, timeout=600) as r:
        r.raise_for_status()
        tmp = dest.with_suffix(".part")
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    head = tmp.read_bytes()[:200]
    if b"FeatureCollection" not in head:
        tmp.unlink()
        raise RuntimeError(f"Download of {url} did not return GeoJSON (got {head[:80]!r})")
    tmp.rename(dest)
    return dest


def _read(level: str, bbox=None) -> gpd.GeoDataFrame:
    g = gpd.read_file(download_geoboundaries(level), bbox=bbox)
    return g.rename(columns={"shapeName": "name"})[["name", "geometry"]].to_crs(C.WGS84)


def build_boundaries(taluk_file: Path | None = None, out: Path | None = None) -> dict[str, gpd.GeoDataFrame]:
    out = out or C.BOUNDARIES_GPKG
    states = _read("ADM1")
    state = states[states["name"].map(lambda n: _matches(n, (C.STATE_NAME,)))]
    if state.empty:
        raise RuntimeError(f"State {C.STATE_NAME!r} not found in geoBoundaries ADM1")
    state = state.dissolve().reset_index(drop=True)[["geometry"]].assign(name=C.STATE_NAME)

    sb = tuple(state.total_bounds)
    districts = _read("ADM2", bbox=sb)
    reps = districts.geometry.representative_point()
    districts = districts[reps.within(state.geometry.iloc[0])].reset_index(drop=True)
    district = districts[districts["name"].map(lambda n: _matches(n, C.DISTRICT_ALIASES))]
    if district.empty:
        raise RuntimeError(f"District {C.DISTRICT_NAME!r} not found; names: {sorted(districts.name)}")

    if taluk_file:
        taluks = gpd.read_file(taluk_file).to_crs(C.WGS84)
        name_col = next((c for c in taluks.columns if c.lower() in
                         ("name", "taluk", "taluk_name", "tname", "kgistalukn", "sub_dist", "subdistrict")), None)
        if name_col is None:
            raise RuntimeError(f"Could not find a taluk name column in {taluk_file}: {list(taluks.columns)}")
        taluks = taluks.rename(columns={name_col: "name"})[["name", "geometry"]]
    else:
        taluks = _read("ADM3", bbox=sb)
    reps = taluks.geometry.representative_point()
    taluks = taluks[reps.within(state.geometry.iloc[0])].reset_index(drop=True)
    # Assign each taluk to its district by representative point.
    joined = gpd.sjoin(gpd.GeoDataFrame(geometry=taluks.geometry.representative_point(), crs=C.WGS84),
                       districts.rename(columns={"name": "district"}), how="left", predicate="within")
    taluks["district"] = joined["district"].groupby(level=0).first().reindex(taluks.index).values
    taluk = taluks[taluks["name"].map(lambda n: _matches(n, C.TALUK_ALIASES))]
    if taluk.empty:
        raise RuntimeError(
            f"Taluk {C.TALUK_NAME!r} not found. Put a KGIS taluk shapefile in data/boundaries/ and pass "
            "--boundaries-file <path>.")

    layers = {
        "state": state,
        "districts": districts,
        "district": district.reset_index(drop=True),
        "taluks": taluks,
        "taluk": taluk.reset_index(drop=True),
    }
    if out.exists():
        out.unlink()
    for name, g in layers.items():
        g.to_file(out, layer=name, driver="GPKG")
    return layers


def load_boundaries(path: Path | None = None, taluk_file: Path | None = None) -> dict[str, gpd.GeoDataFrame]:
    path = path or C.BOUNDARIES_GPKG
    if taluk_file or not Path(path).exists():
        return build_boundaries(taluk_file=taluk_file, out=path)
    return {name: gpd.read_file(path, layer=name) for name in LAYERS}


def points_inside_taluk(points: pd.DataFrame, taluk: gpd.GeoDataFrame, buffer_m: float = 250) -> pd.DataFrame:
    """Report which sample points fall inside the (buffered) taluk polygon."""
    pts = points.drop_duplicates("point_id")[["point_id", "lon", "lat"]]
    g = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84).to_crs(C.UTM)
    poly = taluk.to_crs(C.UTM).union_all()
    g["inside"] = g.within(poly)
    g["inside_buffered"] = g.within(poly.buffer(buffer_m))
    g["dist_to_border_m"] = g.geometry.distance(poly.boundary).round(1)
    return pd.DataFrame(g.drop(columns="geometry"))
