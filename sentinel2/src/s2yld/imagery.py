"""Sentinel-2 L2A composites from Microsoft Planetary Computer, FCCs and index rasters.

Pipeline per year: STAC search (dry season, low cloud) -> sign once (token cached; the
SAS endpoint rate-limits) -> odc-stac load at 10 m in UTM 43N -> SCL cloud/shadow mask ->
remove BOA_ADD_OFFSET (-1000 DN for processing baseline >= 04.00) -> scale to reflectance ->
temporal median. Saved as int16 (reflectance x 10000) GeoTIFFs.
"""
from __future__ import annotations

import time
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
import xarray as xr

from . import config as C
from .indices import raster_indices

NODATA = -32768


def dn_to_reflectance(dn, baseline: float, offset: int = C.BOA_OFFSET, scale: float = C.QUANTIFICATION):
    """Convert L2A digital numbers to surface reflectance.

    Products with processing baseline >= 04.00 (Jan 2022 onward) store DN = 10000*rho + 1000.
    DN 0 is no-data and becomes NaN.
    """
    dn = np.asarray(dn, dtype="float32") if not isinstance(dn, xr.DataArray) else dn.astype("float32")
    off = offset if float(baseline) >= 4.0 else 0
    refl = (dn - off) / scale
    if isinstance(refl, xr.DataArray):
        return refl.where(dn > 0)
    return np.where(dn > 0, refl, np.nan)


def study_extent(boundaries: dict, points: pd.DataFrame | None, buffer_m: float = C.COMPOSITE_BUFFER_M):
    """Extent (UTM) covering the AOI taluk and every sample point (if any), plus a buffer."""
    taluk = boundaries["taluk"].to_crs(C.UTM)
    tb = taluk.total_bounds
    if points is None or len(points) == 0:
        return (tb[0] - buffer_m, tb[1] - buffer_m, tb[2] + buffer_m, tb[3] + buffer_m)
    pts = gpd.GeoDataFrame(geometry=gpd.points_from_xy(points.lon, points.lat), crs=C.WGS84).to_crs(C.UTM)
    pb = pts.total_bounds
    minx, miny = min(tb[0], pb[0]), min(tb[1], pb[1])
    maxx, maxy = max(tb[2], pb[2]), max(tb[3], pb[3])
    return (minx - buffer_m, miny - buffer_m, maxx + buffer_m, maxy + buffer_m)


def _utm_to_lonlat_bbox(bounds):
    from pyproj import Transformer
    t = Transformer.from_crs(C.UTM, C.WGS84, always_xy=True)
    xs, ys = t.transform([bounds[0], bounds[2], bounds[0], bounds[2]], [bounds[1], bounds[1], bounds[3], bounds[3]])
    return [min(xs), min(ys), max(xs), max(ys)]


_TOKEN: dict = {}


def _collection_token(collection: str = C.S2_COLLECTION, retries: int = 10) -> str:
    """One SAS token per collection, cached; backs off on HTTP 429."""
    import requests
    now = time.time()
    cached = _TOKEN.get(collection)
    if cached and cached[1] - now > 300:
        return cached[0]
    url = f"https://planetarycomputer.microsoft.com/api/sas/v1/token/{collection}"
    for attempt in range(retries):
        r = requests.get(url, timeout=60)
        if r.status_code == 200:
            _TOKEN[collection] = (r.json()["token"], now + 40 * 60)
            return _TOKEN[collection][0]
        wait = min(30 * (attempt + 1), 180)
        print(f"  SAS token HTTP {r.status_code}; retry in {wait}s", flush=True)
        time.sleep(wait)
    raise RuntimeError("Could not obtain a Planetary Computer SAS token (rate limited)")


def _sign_items(items, collection: str = C.S2_COLLECTION):
    token = _collection_token(collection)
    signed = []
    for it in items:
        it = it.clone()
        for a in it.assets.values():
            if a.href.startswith("https://") and "blob.core.windows.net" in a.href and "?" not in a.href:
                a.href = f"{a.href}?{token}"
        signed.append(it)
    return signed


def dedupe_items(items):
    """Keep one item per (MGRS tile, acquisition date): the newest processing baseline."""
    best = {}
    for it in items:
        key = (it.properties.get("s2:mgrs_tile"), it.datetime.date())
        pb = float(it.properties.get("s2:processing_baseline", "0"))
        if key not in best or pb > best[key][0]:
            best[key] = (pb, it)
    return [v[1] for v in best.values()]


def search_items(bbox_lonlat, start: str, end: str, max_cloud: float = C.S2_MAX_CLOUD, max_items: int = 12):
    import pystac_client
    cat = pystac_client.Client.open(C.STAC_URL)
    search = cat.search(collections=[C.S2_COLLECTION], bbox=bbox_lonlat, datetime=f"{start}/{end}",
                        query={"eo:cloud_cover": {"lt": max_cloud}}, limit=100, max_items=500)
    items = dedupe_items(list(search.items()))
    if not items:
        return []
    # Keep the clearest acquisition dates (both MGRS tiles of a date are kept together).
    by_day = pd.DataFrame({"day": [it.datetime.date() for it in items],
                           "cc": [it.properties["eo:cloud_cover"] for it in items]})
    best_days = set(by_day.groupby("day")["cc"].mean().nsmallest(max_items).index)
    chosen = [it for it in items if it.datetime.date() in best_days]
    return chosen


def build_composite(year: int, bounds_utm, months=C.DRY_MONTHS, out_dir: Path | None = None,
                    max_dates: int = 12, resolution: int = C.S2_RESOLUTION, tag: str = "dry") -> Path:
    from odc.stac import load as odc_load

    out_dir = out_dir or C.IMAGERY
    out = out_dir / f"s2_{year}_{tag}.tif"
    if out.exists():
        return out
    start = f"{year}-{min(months):02d}-01"
    end = (pd.Timestamp(f"{year}-{max(months):02d}-01") + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
    items = search_items(_utm_to_lonlat_bbox(bounds_utm), start, end, max_items=max_dates)
    if not items:
        raise RuntimeError(f"No Sentinel-2 scenes for {year} {start}..{end}")
    baselines = sorted({float(it.properties.get("s2:processing_baseline", "0")) for it in items})
    print(f"  {year}: {len(items)} items, {len({it.datetime.date() for it in items})} dates, baselines {baselines}")
    items = _sign_items(items)

    ds = odc_load(items, bands=C.S2_BANDS + ["SCL"], crs=C.UTM, resolution=resolution,
                  x=(bounds_utm[0], bounds_utm[2]), y=(bounds_utm[1], bounds_utm[3]),
                  groupby="solar_day", chunks={"x": 1024, "y": 1024}, resampling={"SCL": "nearest", "*": "bilinear"})
    valid = ~ds["SCL"].isin(list(C.SCL_MASK_CLASSES))
    base = min(baselines)
    if any(b < 4.0 for b in baselines) and any(b >= 4.0 for b in baselines):
        raise RuntimeError("Mixed processing baselines within one composite; split the date range.")
    comp = {}
    for b in C.S2_BANDS:
        refl = dn_to_reflectance(ds[b], base).where(valid)
        comp[b] = refl.median("time", skipna=True)
    comp = xr.Dataset(comp).compute()
    _write_stack(comp, out, meta={"year": year, "months": ",".join(map(str, months)),
                                  "n_dates": str(len({it.datetime.date() for it in items})),
                                  "processing_baselines": ",".join(map(str, baselines)),
                                  "source": "Sentinel-2 L2A, Microsoft Planetary Computer"})
    return out


def _write_stack(ds: xr.Dataset, path: Path, meta: dict):
    first = ds[C.S2_BANDS[0]]
    xs, ys = first.x.values, first.y.values
    res = float(xs[1] - xs[0])
    transform = rasterio.transform.from_origin(xs[0] - res / 2, ys[0] + res / 2, res, res)
    arr = np.stack([ds[b].values for b in C.S2_BANDS])
    data = np.where(np.isfinite(arr), np.round(arr * C.QUANTIFICATION), NODATA).astype("int16")
    profile = dict(driver="GTiff", height=data.shape[1], width=data.shape[2], count=data.shape[0],
                   dtype="int16", crs=C.UTM, transform=transform, nodata=NODATA,
                   compress="deflate", predictor=2, tiled=True, blockxsize=512, blockysize=512)
    path.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(data)
        for i, b in enumerate(C.S2_BANDS, start=1):
            dst.set_band_description(i, b)
        dst.update_tags(**meta, scale="reflectance = value / 10000")


def read_stack(path: Path) -> tuple[xr.Dataset, dict]:
    """Read a composite back as reflectance (float32, NaN for no-data)."""
    with rasterio.open(path) as src:
        arr = src.read().astype("float32")
        arr[arr == NODATA] = np.nan
        arr /= C.QUANTIFICATION
        names = list(src.descriptions)
        h, w = src.height, src.width
        t = src.transform
        meta = {"transform": t, "crs": src.crs, "bounds": src.bounds, "tags": src.tags(), "shape": (h, w)}
    xs = t.c + t.a * (np.arange(w) + 0.5)
    ys = t.f + t.e * (np.arange(h) + 0.5)
    ds = xr.Dataset({n: (("y", "x"), arr[i]) for i, n in enumerate(names)}, coords={"x": xs, "y": ys})
    return ds, meta


def write_index_rasters(stack_path: Path, names=("NDVI", "NDRE", "NDMI")) -> dict[str, Path]:
    ds, meta = read_stack(stack_path)
    idx = raster_indices(ds)
    out = {}
    for n in names:
        p = stack_path.with_name(stack_path.stem + f"_{n}.tif")
        _write_single(np.asarray(idx[n].values, dtype="float32"), meta, p, n)
        out[n] = p
    return out


def _write_single(arr, meta, path: Path, name: str):
    profile = dict(driver="GTiff", height=arr.shape[0], width=arr.shape[1], count=1, dtype="float32",
                   crs=meta["crs"], transform=meta["transform"], nodata=np.nan, compress="deflate",
                   tiled=True, blockxsize=512, blockysize=512)
    with rasterio.open(path, "w", **profile) as dst:
        dst.write(arr.astype("float32"), 1)
        dst.set_band_description(1, name)


def sample_at_points(stack_path: Path, points: pd.DataFrame) -> pd.DataFrame:
    pts = points.drop_duplicates("point_id")[["point_id", "lon", "lat"]].reset_index(drop=True)
    g = gpd.GeoDataFrame(pts, geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84).to_crs(C.UTM)
    with rasterio.open(stack_path) as src:
        vals = np.array(list(src.sample(zip(g.geometry.x, g.geometry.y)))).astype("float32")
        names = list(src.descriptions)
    vals[vals == NODATA] = np.nan
    vals /= C.QUANTIFICATION
    return pd.concat([pts, pd.DataFrame(vals, columns=names)], axis=1)


def compare_with_points(stack_path: Path, points: pd.DataFrame, year: int, months=C.DRY_MONTHS) -> pd.DataFrame:
    """Raster-vs-GEE calibration check: same points, same season, median of the point table."""
    sampled = sample_at_points(stack_path, points)
    sampled = sampled.rename(columns={c: f"r_{c}" for c in sampled.columns if c not in ("point_id", "lon", "lat")})
    sel = points[(points.year == year) & points.month.isin(months)]
    ref = sel.groupby("point_id")[C.POINT_BANDS].median()
    rows = []
    for pb, rb in zip(C.POINT_BANDS, ["r_B02", "r_B03", "r_B04", "r_B05", "r_B08", "r_B11"]):
        m = sampled.set_index("point_id")[[rb]].join(ref[[pb]], how="inner").dropna()
        if len(m) < 3:
            continue
        rows.append({"year": year, "band": pb, "n": len(m), "pearson_r": float(m[rb].corr(m[pb])),
                     "bias_raster_minus_gee": float((m[rb] - m[pb]).mean()),
                     "mae": float((m[rb] - m[pb]).abs().mean()),
                     "gee_mean": float(m[pb].mean()), "raster_mean": float(m[rb].mean())})
    return pd.DataFrame(rows)


def percentile_stretch(rgb: np.ndarray, lo: float = 2, hi: float = 98, mask: np.ndarray | None = None,
                       gamma: float = 1.0) -> np.ndarray:
    """Per-channel lo-hi percentile stretch to 0-1 (then gamma); NaN pixels become transparent.

    ``mask`` limits the pixels used to compute the percentiles (e.g. inside the taluk).
    """
    out = np.zeros(rgb.shape[:2] + (4,), dtype="float32")
    valid = np.all(np.isfinite(rgb), axis=-1)
    use = valid & mask if mask is not None else valid
    for i in range(3):
        ch = rgb[..., i]
        a, b = np.nanpercentile(ch[use], [lo, hi]) if use.any() else (0, 1)
        v = np.nan_to_num(np.clip((ch - a) / (b - a + 1e-9), 0, 1), nan=0.0)
        out[..., i] = v ** gamma if gamma != 1.0 else v
    out[..., 3] = valid.astype("float32")
    return out


COMPOSITES = {
    "FCC": ("B08", "B04", "B03"),        # standard false colour: vegetation in red
    "TrueColour": ("B04", "B03", "B02"),
    "SWIR_FCC": ("B11", "B08", "B04"),   # moisture-sensitive false colour
}


def rgb_array(ds: xr.Dataset, kind: str) -> np.ndarray:
    r, g, b = COMPOSITES[kind]
    return np.dstack([ds[r].values, ds[g].values, ds[b].values])


def run_imagery(boundaries: dict, points: pd.DataFrame | None, years=C.YEARS) -> dict:
    """Dry-season composites for every year, plus the post-monsoon composite used for
    plantation phenology (Oct-Dec of the year before C.PLANTATION_YEAR)."""
    C.ensure_dirs()
    bounds = study_extent(boundaries, points)
    results, checks = {}, []
    for y in years:
        p = build_composite(y, bounds)
        idx = write_index_rasters(p)
        if points is not None and len(points):
            checks.append(compare_with_points(p, points, y))
        results[y] = {"stack": p, **idx}
    post_year = C.PLANTATION_YEAR - 1
    post = build_composite(post_year, bounds, months=C.POST_MONSOON_MONTHS, tag="post")
    cmp = pd.concat(checks, ignore_index=True) if checks else pd.DataFrame()
    if len(cmp):
        cmp.to_csv(C.TABLES / "raster_vs_points.csv", index=False)
    return {"composites": results, "post_monsoon": post, "calibration": cmp, "bounds_utm": bounds}
