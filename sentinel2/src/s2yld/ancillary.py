"""Ancillary layers on the Sentinel-2 10 m grid: Copernicus DEM terrain, ESA WorldCover, Sentinel-1 RTC.

The NRSC Coffee Plantation Atlas uses a DEM and ground truth as ancillary inputs (p. 27); the
project paper lists Sentinel-1 radar as a monsoon back-up. Everything is fetched from Microsoft
Planetary Computer, reprojected onto the exact grid of the reference composite, and cached.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
from rasterio.warp import Resampling, reproject
from scipy import ndimage

from . import config as C
from .imagery import _sign_items, _utm_to_lonlat_bbox

NODATA_F = np.nan


def reference_grid(stack_path: Path) -> dict:
    with rasterio.open(stack_path) as src:
        return {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width),
                "bounds": tuple(src.bounds)}


def _search(collection: str, bbox, datetime: str | None = None, query: dict | None = None, max_items: int = 200):
    import pystac_client
    cat = pystac_client.Client.open(C.STAC_URL)
    kw = {"collections": [collection], "bbox": bbox, "limit": 100, "max_items": max_items}
    if datetime:
        kw["datetime"] = datetime
    if query:
        kw["query"] = query
    return list(cat.search(**kw).items())


def _to_grid(arr, src_transform, src_crs, grid, resampling) -> np.ndarray:
    out = np.full(grid["shape"], np.nan, dtype="float32")
    reproject(arr.astype("float32"), out, src_transform=src_transform, src_crs=src_crs,
              dst_transform=grid["transform"], dst_crs=grid["crs"], resampling=resampling,
              src_nodata=np.nan, dst_nodata=np.nan)
    return out


def _load_mosaic(items, asset: str, grid: dict, resolution: float, crs: str, resampling: str = "bilinear",
                 groupby: str | None = None):
    """Load items with odc-stac on a UTM grid slightly larger than the target, then warp exactly."""
    from odc.stac import load as odc_load
    b = grid["bounds"]
    pad = 200
    ds = odc_load(items, bands=[asset], crs=crs, resolution=resolution,
                  x=(b[0] - pad, b[2] + pad), y=(b[1] - pad, b[3] + pad),
                  groupby=groupby, chunks={"x": 2048, "y": 2048}, resampling=resampling)
    return ds[asset]


def _transform_of(da):
    xs, ys = da.x.values, da.y.values
    res = float(xs[1] - xs[0])
    return rasterio.transform.from_origin(xs[0] - res / 2, ys[0] + abs(float(ys[1] - ys[0])) / 2, res,
                                          abs(float(ys[1] - ys[0])))


def write_layers(layers: dict[str, np.ndarray], grid: dict, path: Path, tags: dict | None = None) -> Path:
    names = list(layers)
    arr = np.stack([layers[n].astype("float32") for n in names])
    profile = dict(driver="GTiff", height=arr.shape[1], width=arr.shape[2], count=arr.shape[0], dtype="float32",
                   crs=grid["crs"], transform=grid["transform"], nodata=np.nan, compress="deflate", predictor=3,
                   tiled=True, blockxsize=512, blockysize=512)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr)
        for i, n in enumerate(names, 1):
            dst.set_band_description(i, n)
        if tags:
            dst.update_tags(**{k: str(v) for k, v in tags.items()})
    return path


def read_layers(path: Path) -> dict[str, np.ndarray]:
    with rasterio.open(path) as src:
        return {d: src.read(i).astype("float32") for i, d in enumerate(src.descriptions, 1)}


# ------------------------------------------------------------------ terrain
def terrain_derivatives(elev: np.ndarray, res: float = 10.0, window_m: float = C.RULES["relelev_window_m"]):
    """Slope (deg), relative elevation above the local minimum, and TPI (300 m)."""
    e = np.where(np.isfinite(elev), elev, np.nanmedian(elev))
    gy, gx = np.gradient(ndimage.uniform_filter(e, 3), res)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    win = max(3, int(round(window_m / res)) | 1)
    relelev = e - ndimage.minimum_filter(e, size=win)
    tpi = e - ndimage.uniform_filter(e, size=max(3, int(round(300 / res)) | 1))
    bad = ~np.isfinite(elev)
    for a in (slope, relelev, tpi):
        a[bad] = np.nan
    return slope.astype("float32"), relelev.astype("float32"), tpi.astype("float32")


def build_dem(grid: dict, out: Path) -> Path:
    if out.exists():
        return out
    bbox = _utm_to_lonlat_bbox(grid["bounds"])
    items = _sign_items(_search(C.DEM_COLLECTION, bbox), C.DEM_COLLECTION)
    da = _load_mosaic(items, "data", grid, 30, str(grid["crs"]), "bilinear").max("time").compute()
    elev = _to_grid(da.values, _transform_of(da), grid["crs"], grid, Resampling.bilinear)
    slope, relelev, tpi = terrain_derivatives(elev, abs(grid["transform"].a))
    return write_layers({"elevation": elev, "slope": slope, "relelev": relelev, "tpi": tpi}, grid, out,
                        {"source": "Copernicus DEM GLO-30 (Planetary Computer)"})


# ------------------------------------------------------------------ land cover
def build_worldcover(grid: dict, out: Path) -> Path:
    if out.exists():
        return out
    bbox = _utm_to_lonlat_bbox(grid["bounds"])
    items = _search(C.WORLDCOVER_COLLECTION, bbox, datetime="2021-01-01/2021-12-31")
    if not items:
        items = _search(C.WORLDCOVER_COLLECTION, bbox)
    items = _sign_items(items, C.WORLDCOVER_COLLECTION)
    da = _load_mosaic(items, "map", grid, 10, str(grid["crs"]), "nearest").max("time").compute()
    wc = _to_grid(da.values.astype("float32"), _transform_of(da), grid["crs"], grid, Resampling.nearest)
    wc[wc == 0] = np.nan
    return write_layers({"worldcover": wc}, grid, out,
                        {"source": "ESA WorldCover 10 m 2021 v200 (Planetary Computer)"})


# ------------------------------------------------------------------ radar
def build_s1(grid: dict, out: Path, year: int = C.PLANTATION_YEAR, months=C.DRY_MONTHS) -> Path | None:
    if out.exists():
        return out
    bbox = _utm_to_lonlat_bbox(grid["bounds"])
    start = f"{year}-{min(months):02d}-01"
    end = (pd.Timestamp(f"{year}-{max(months):02d}-01") + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
    items = _search(C.S1_COLLECTION, bbox, datetime=f"{start}/{end}",
                    query={"sar:instrument_mode": {"eq": "IW"}})
    if not items:
        print(f"  no Sentinel-1 RTC items for {start}..{end}; skipping radar layers", flush=True)
        return None
    items = _sign_items(items, C.S1_COLLECTION)
    from odc.stac import load as odc_load
    b = grid["bounds"]
    ds = odc_load(items, bands=["vv", "vh"], crs=str(grid["crs"]), resolution=10, x=(b[0], b[2]), y=(b[1], b[3]),
                  groupby="solar_day", chunks={"x": 2048, "y": 2048})
    layers = {}
    for band in ("vv", "vh"):
        lin = ds[band].where(ds[band] > 0).median("time").compute()
        layers[f"s1_{band}_db"] = _to_grid(10 * np.log10(lin.values), _transform_of(lin), grid["crs"], grid,
                                           Resampling.bilinear)
    layers["s1_vh_vv_db"] = layers["s1_vh_db"] - layers["s1_vv_db"]
    return write_layers(layers, grid, out, {"source": "Sentinel-1 RTC (Planetary Computer)",
                                            "season": f"{start}..{end}", "n_scenes": len(items)})


def settlement_distance(worldcover: np.ndarray, res: float = 10.0) -> np.ndarray:
    """Distance (m) to the nearest WorldCover built-up or cropland pixel."""
    src = np.isin(worldcover, [C.WORLDCOVER["built"], C.WORLDCOVER["crop"]])
    if not src.any():
        return np.full(worldcover.shape, np.inf, dtype="float32")
    return (ndimage.distance_transform_edt(~src) * res).astype("float32")


def run_ancillary(stack_path: Path) -> dict[str, Path | None]:
    grid = reference_grid(stack_path)
    d = C.IMAGERY
    return {"dem": build_dem(grid, d / "anc_dem.tif"),
            "worldcover": build_worldcover(grid, d / "anc_worldcover.tif"),
            "s1": build_s1(grid, d / f"anc_s1_{C.PLANTATION_YEAR}_dry.tif")}
