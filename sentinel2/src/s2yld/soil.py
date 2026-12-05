"""SoilGrids 250 m texture and bulk density for the drainage covariates (Improvements, Phase C).

ISRIC SoilGrids 2.0 (CC BY 4.0) via its WCS: clay and sand (g/kg) and bulk density (cg/cm3) at 0-5, 5-15 and
15-30 cm, each fetched once for the AOI box and cached as GeoTIFF. Layers on the 10 m grid (bilinear, documented as
250 m cells):

- soil_clay_0_30, soil_sand_0_30: thickness-weighted 0-30 cm means, in %;
- soil_bdod_0_30: bulk density, g/cm3;
- soil_drainage_proxy: sand % minus clay % (higher = coarser, freer-draining soil). A heuristic, not a measured
  drainage class.

If the service is unreachable the layers are skipped with one log line and nothing else changes.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np

from . import config as C

WCS = "https://maps.isric.org/mapserv?map=/map/{prop}.map"
PROPERTIES = {"clay": 0.1, "sand": 0.1, "bdod": 0.01}       # stored integers -> %, %, g/cm3
DEPTHS = {"0-5cm": 5, "5-15cm": 10, "15-30cm": 15}           # thickness weights (cm)
SOURCE = "ISRIC SoilGrids 2.0, 250 m (CC BY 4.0)"


def coverage_url(prop: str, depth: str, bbox_lonlat) -> str:
    w, s, e, n = bbox_lonlat
    crs = "http://www.opengis.net/def/crs/EPSG/0/4326"
    return (WCS.format(prop=prop) + "&SERVICE=WCS&VERSION=2.0.1&REQUEST=GetCoverage"
            f"&COVERAGEID={prop}_{depth}_mean&FORMAT=image/tiff&SUBSET=long({w},{e})&SUBSET=lat({s},{n})"
            f"&SUBSETTINGCRS={crs}&OUTPUTCRS={crs}")


def fetch(prop: str, depth: str, bbox_lonlat, cache_dir: Path, retries: int = 3) -> Path | None:
    import time

    import requests
    out = cache_dir / f"{prop}_{depth}.tif"
    if out.exists():
        return out
    for attempt in range(retries):
        try:
            r = requests.get(coverage_url(prop, depth, bbox_lonlat), timeout=120)
            if r.status_code == 200 and r.content[:4] in (b"II*\x00", b"MM\x00*"):
                cache_dir.mkdir(parents=True, exist_ok=True)
                out.write_bytes(r.content)
                from .manifest import record_request
                record_request("soilgrids", f"{prop}_{depth}_mean", coverage_url(prop, depth, bbox_lonlat))
                return out
            print(f"  SoilGrids {prop} {depth}: HTTP {r.status_code}", flush=True)
        except requests.RequestException as exc:
            print(f"  SoilGrids {prop} {depth}: {exc!s:.80}", flush=True)
        time.sleep(10 * (attempt + 1))
    return None


def weighted_depth_mean(layers: dict[str, np.ndarray]) -> np.ndarray:
    """Thickness-weighted mean over the depth intervals present (NaN where all are missing)."""
    num = np.zeros_like(next(iter(layers.values())), dtype="float64")
    den = np.zeros_like(num)
    for depth, arr in layers.items():
        w = DEPTHS[depth]
        ok = np.isfinite(arr)
        num[ok] += w * arr[ok]
        den[ok] += w
    with np.errstate(all="ignore"):
        return np.where(den > 0, num / den, np.nan)


def build_soil(grid: dict, bbox_lonlat, out: Path | None = None, cache_dir: Path | None = None,
               fetcher=fetch, log=print) -> Path | None:
    """anc_soil.tif on ``grid``; None (with a log line) when SoilGrids cannot be reached."""
    import rasterio
    from rasterio.warp import Resampling, reproject

    from .ancillary import write_layers
    out = out or C.IMAGERY / "anc_soil.tif"
    if out.exists():
        return out
    cache_dir = cache_dir or C.IMAGERY / "soilgrids"
    pad = 0.01  # degrees, so bilinear resampling has neighbours at the edge
    w, s, e, n = bbox_lonlat
    box = (w - pad, s - pad, e + pad, n + pad)
    props = {}
    for prop, scale in PROPERTIES.items():
        depth_layers = {}
        for depth in DEPTHS:
            p = fetcher(prop, depth, box, cache_dir)
            if p is None:
                log("  SoilGrids unreachable: soil covariates skipped")
                return None
            with rasterio.open(p) as src:
                raw = src.read(1).astype("float64")
                nodata = src.nodata
                dst = np.full(grid["shape"], np.nan)
                src_arr = np.where((raw <= 0) | (raw == nodata if nodata is not None else False), np.nan, raw * scale)
                reproject(src_arr, dst, src_transform=src.transform, src_crs=src.crs, dst_transform=grid["transform"],
                          dst_crs=grid["crs"], resampling=Resampling.bilinear, src_nodata=np.nan, dst_nodata=np.nan)
            depth_layers[depth] = dst
        props[prop] = weighted_depth_mean(depth_layers)
    layers = {"soil_clay_0_30": props["clay"], "soil_sand_0_30": props["sand"], "soil_bdod_0_30": props["bdod"],
              "soil_drainage_proxy": props["sand"] - props["clay"]}
    write_layers({k: v.astype("float32") for k, v in layers.items()}, grid, out,
                 {"source": SOURCE, "resolution_m": 250, "depths": "0-5, 5-15, 15-30 cm (thickness-weighted)",
                  "units": "clay/sand %, bdod g/cm3, drainage proxy = sand% - clay%",
                  "resampling": "bilinear to the 10 m grid; cells are 250 m"})
    log(f"  soil: {', '.join(layers)} -> {out.name}")
    return out
