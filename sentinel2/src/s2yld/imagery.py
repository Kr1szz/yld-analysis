"""Sentinel-2 L2A composites from Microsoft Planetary Computer, FCCs and index rasters.

Pipeline per year: STAC search (dry season, low cloud) -> sign once (token cached; the
SAS endpoint rate-limits) -> odc-stac load at 10 m in UTM 43N -> SCL cloud/shadow mask ->
remove BOA_ADD_OFFSET (-1000 DN for processing baseline >= 04.00) -> scale to reflectance ->
temporal median. Saved as int16 (reflectance x 10000) GeoTIFFs.
"""
from __future__ import annotations

import os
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

# Remote COG reads: without a timeout a stalled HTTPS connection blocks a worker forever.
for _k, _v in {"GDAL_HTTP_TIMEOUT": "60", "GDAL_HTTP_CONNECTTIMEOUT": "20", "GDAL_HTTP_MAX_RETRY": "5",
               "GDAL_HTTP_RETRY_DELAY": "3", "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
               "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif,.tiff"}.items():
    os.environ.setdefault(_k, _v)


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
            js = r.json()
            expiry = now + 40 * 60
            try:  # trust the expiry the API reports when it is sooner than our 40 minutes
                expiry = min(expiry, pd.Timestamp(js["msft:expiry"]).timestamp())
            except (KeyError, ValueError, TypeError):
                pass
            _TOKEN[collection] = (js["token"], expiry)
            return _TOKEN[collection][0]
        wait = min(30 * (attempt + 1), 180)
        print(f"  SAS token HTTP {r.status_code}; retry in {wait}s", flush=True)
        time.sleep(wait)
    raise RuntimeError("Could not obtain a Planetary Computer SAS token (rate limited)")


def forget_token(collection: str | None = None) -> None:
    """Drop cached SAS tokens (after an authentication error) so the next request fetches a fresh one."""
    if collection is None:
        _TOKEN.clear()
    else:
        _TOKEN.pop(collection, None)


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


def buffer_day(tile_cloud_covers) -> bool:
    """Monsoon recovery buffers a date's SCL mask only when every tile of that date is at or above the standard
    ``MONTHLY_MAX_CLOUD`` limit. A date the standard rule keeps (any tile below it) is never masked further, so
    recovery only ever adds observations."""
    cc = [float(c) for c in tile_cloud_covers]
    return bool(cc) and min(cc) >= MONTHLY_MAX_CLOUD


def search_items(bbox_lonlat, start: str, end: str, max_cloud: float = C.S2_MAX_CLOUD, max_items: int = 12):
    import pystac_client
    from .manifest import tracked_search

    def run():
        cat = pystac_client.Client.open(C.STAC_URL)
        return cat.search(collections=[C.S2_COLLECTION], bbox=bbox_lonlat, datetime=f"{start}/{end}",
                          query={"eo:cloud_cover": {"lt": max_cloud}}, limit=100, max_items=500).items()
    items = dedupe_items(tracked_search(C.S2_COLLECTION, run, bbox=list(bbox_lonlat), datetime=f"{start}/{end}",
                                        query={"eo:cloud_cover": {"lt": max_cloud}}, max_items=500))
    if not items:
        return []
    # Keep the clearest acquisition dates (both MGRS tiles of a date are kept together).
    by_day = pd.DataFrame({"day": [it.datetime.date() for it in items],
                           "cc": [it.properties["eo:cloud_cover"] for it in items]})
    best_days = set(by_day.groupby("day")["cc"].mean().nsmallest(max_items).index)
    chosen = [it for it in items if it.datetime.date() in best_days]
    return chosen


def newest_baseline_per_day(items) -> list:
    """Drop the tiles of a day whose processing baseline is older than that day's newest."""
    bp = lambda it: float(it.properties.get("s2:processing_baseline", "0"))   # noqa: E731
    best = {}
    for it in items:
        best[it.datetime.date()] = max(best.get(it.datetime.date(), 0.0), bp(it))
    return [it for it in items if bp(it) == best[it.datetime.date()]]


COMPOSITE_RETRIES = 4
MAX_DROPPED_SHARE = 0.25   # a composite may lose at most a quarter of its dates to unreadable scenes


def build_composite(year: int, bounds_utm, months=C.DRY_MONTHS, out_dir: Path | None = None,
                    max_dates: int = 12, resolution: int = C.S2_RESOLUTION, tag: str = "dry") -> Path:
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
    if any(b < 4.0 for b in baselines) and any(b >= 4.0 for b in baselines):
        items = newest_baseline_per_day(items)      # so one offset is right for every tile of a fused day
    days = sorted({it.datetime.date() for it in items})
    cache = out.parent / "_daycache" / f"{out.stem}_{resolution}m"   # never mix grids
    got = {day: _cached_day(day, [it for it in items if it.datetime.date() == day], bounds_utm, resolution, cache,
                            year) for day in days}
    dropped = [f"{d:%Y-%m-%d}" for d, pth in got.items() if pth is None]
    if len(dropped) > len(days) * MAX_DROPPED_SHARE:     # more than a stray bad scene: a network outage, retry later
        raise RuntimeError(f"Sentinel-2 {year}: {len(dropped)} of {len(days)} dates unreadable ({', '.join(dropped)})")
    if dropped:
        print(f"  {year}: composite without {', '.join(dropped)} (unreadable after {COMPOSITE_RETRIES} tries)",
              flush=True)
    paths = [pth for pth in got.values() if pth is not None]
    comp = _median_of_days(paths)
    meta = {"year": year, "months": ",".join(map(str, months)), "n_dates": str(len(paths)),
            "processing_baselines": ",".join(map(str, baselines)),
            "resolution_m": str(resolution), "max_dates": str(max_dates),
            "source": "Sentinel-2 L2A, Microsoft Planetary Computer"}
    if dropped:
        meta["dropped_unreadable_dates"] = ",".join(dropped)
    _write_stack(comp, out, meta=meta)
    for f in paths:                    # the composite is complete: its day files are no longer needed
        f.unlink(missing_ok=True)
    return out


def _load_day(items, bounds_utm, resolution: int) -> xr.Dataset:
    """One acquisition day (its tiles fused, as groupby solar_day does for the whole season), raw DN + SCL."""
    from odc.stac import load as odc_load
    return odc_load(items, bands=C.S2_BANDS + ["SCL"], crs=C.UTM, resolution=resolution,
                    x=(bounds_utm[0], bounds_utm[2]), y=(bounds_utm[1], bounds_utm[3]),
                    groupby="solar_day", chunks={"x": 1024, "y": 1024},
                    resampling={"SCL": "nearest", "*": "bilinear"}).isel(time=0).compute()


def _cached_day(day, raw_items, bounds_utm, resolution: int, cache: Path, year: int) -> Path | None:
    """The SCL-masked DN of one acquisition day, cached on disk (uint16, 0 = no data / masked), with the day's
    processing baseline in its tags. A failed read is retried for that day only; days already cached are never
    downloaded again, also after a restart. None when the day is still unreadable after the retries (e.g. a scene
    whose tiles keep arriving truncated); the caller decides whether the composite can do without it."""
    path = cache / f"{day:%Y%m%d}.tif"
    if path.exists():
        return path
    baseline = max(float(it.properties.get("s2:processing_baseline", "0")) for it in raw_items)
    for attempt in range(COMPOSITE_RETRIES):
        try:
            ds = _load_day(_sign_items(raw_items), bounds_utm, resolution)   # freshly signed each attempt
            if not any(np.any(ds[b].values > 0) for b in C.S2_BANDS):
                raise RuntimeError(f"Sentinel-2 read for {day} came back empty")   # a read failure, not cloud
            break
        except Exception as exc:       # truncated tile reads, warp failures, expired tokens: retried, never masked
            if attempt == COMPOSITE_RETRIES - 1:
                print(f"  {year}: {day} still unreadable ({type(exc).__name__}: {str(exc)[:70]})", flush=True)
                return None
            wait = 60 * 2 ** attempt
            print(f"  {year}: {day} read failed ({type(exc).__name__}: {str(exc)[:70]}); retry {attempt + 1} in "
                  f"{wait}s", flush=True)
            forget_token()
            time.sleep(wait)
    valid = ~np.isin(ds["SCL"].values, list(C.SCL_MASK_CLASSES))
    data = np.stack([np.where(valid, ds[b].values, 0) for b in C.S2_BANDS]).astype("uint16")
    xs, ys = ds.x.values, ds.y.values
    res = float(xs[1] - xs[0])
    profile = dict(driver="GTiff", height=data.shape[1], width=data.shape[2], count=data.shape[0], dtype="uint16",
                   crs=C.UTM, transform=rasterio.transform.from_origin(xs[0] - res / 2, ys[0] + res / 2, res, res),
                   nodata=0, compress="deflate", predictor=2, tiled=True, blockxsize=512, blockysize=512)
    cache.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part.tif")
    with rasterio.open(tmp, "w", **profile) as dst:
        dst.write(data)
        dst.update_tags(processing_baseline=str(baseline), day=f"{day}")
    tmp.replace(path)                  # a file under the final name is always complete
    print(f"  {year}: {day} cached ({len(raw_items)} tiles)", flush=True)
    return path


def _median_of_days(paths: list[Path], block_rows: int = 512) -> xr.Dataset:
    """Per-band median reflectance over the cached days, each day converted with its own BOA offset (so a season
    that straddles baseline 04.00 is handled), read in row blocks to bound memory."""
    import warnings

    from rasterio.windows import Window
    srcs = [rasterio.open(p) for p in paths]
    try:
        h, w, t = srcs[0].height, srcs[0].width, srcs[0].transform
        offs = [C.BOA_OFFSET if float(s.tags().get("processing_baseline", "0")) >= 4.0 else 0 for s in srcs]
        comp = {}
        for i, b in enumerate(C.S2_BANDS, start=1):
            out = np.empty((h, w), "float32")
            for r0 in range(0, h, block_rows):
                win = Window(0, r0, w, min(block_rows, h - r0))
                stack = np.stack([np.where(dn > 0, (dn.astype("float32") - off) / C.QUANTIFICATION, np.nan)
                                  for s, off in zip(srcs, offs) for dn in [s.read(i, window=win)]])
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore", RuntimeWarning)     # all-NaN pixels stay NaN
                    out[r0:r0 + win.height] = np.nanmedian(stack, axis=0)
            comp[b] = out
        xs = t.c + (np.arange(w) + 0.5) * t.a
        ys = t.f + (np.arange(h) + 0.5) * t.e
        return xr.Dataset({b: (("y", "x"), a) for b, a in comp.items()}, coords={"x": xs, "y": ys})
    finally:
        for s in srcs:
            s.close()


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
    post_year = C.PLANTATION_YEAR - 1
    if C.PLANTATION_YEAR in years:     # the plantation inputs first: the plantation map needs only these
        build_composite(C.PLANTATION_YEAR, bounds)
        build_composite(post_year, bounds, months=C.POST_MONSOON_MONTHS, tag="post")
    for y in years:
        full = y in C.FULL_YEARS
        p = build_composite(y, bounds, max_dates=12 if full else C.BACKFILL_MAX_DATES,
                            resolution=C.S2_RESOLUTION if full else C.BACKFILL_RESOLUTION)
        idx = write_index_rasters(p)
        if points is not None and len(points):
            checks.append(compare_with_points(p, points, y))
        results[y] = {"stack": p, **idx}
    post = build_composite(post_year, bounds, months=C.POST_MONSOON_MONTHS, tag="post")
    cmp = pd.concat(checks, ignore_index=True) if checks else pd.DataFrame()
    if len(cmp):
        cmp.to_csv(C.TABLES / "raster_vs_points.csv", index=False)
    return {"composites": results, "post_monsoon": post, "calibration": cmp, "bounds_utm": bounds}


# ----------------------------------------------------------------------------- monthly composites (animations)
MONTHLY_BANDS = ["B03", "B04", "B05", "B08"]
MONTHLY_MAX_CLOUD = 80        # scene-level filter; pixels are masked with SCL, so cloudy months still contribute
MONTHLY_MIN_VALID = 0.05      # below this clear fraction (inside the taluk) a month counts as "no clear data"
MONTHLY_RESOLUTION = 40       # m; an animation frame shows ~50 m per pixel, and 40 m reads 4x less than 20 m
MONTHLY_MAX_DATES = 4


def monthly_paths(year: int, month: int, out_dir: Path | None = None) -> dict[str, Path]:
    d = (out_dir or C.IMAGERY / "monthly")
    stem = f"s2_{year}_{month:02d}"
    return {"NDVI": d / f"{stem}_NDVI.tif", "NDRE": d / f"{stem}_NDRE.tif", "FCC": d / f"{stem}_fcc.tif",
            "empty": d / f"{stem}_empty.json"}


def build_monthly_indices(year: int, month: int, bounds_utm, inside_mask_fn=None, out_dir: Path | None = None,
                          resolution: int = MONTHLY_RESOLUTION, max_dates: int = MONTHLY_MAX_DATES,
                          max_cloud: float = MONTHLY_MAX_CLOUD, buffer_px: int = 0) -> dict:
    """Cloud-masked median composite of one calendar month: NDVI, NDRE and a NIR/Red/Green FCC stack.

    Writes ``s2_<year>_<MM>_{NDVI,NDRE}.tif`` (float32) and ``s2_<year>_<MM>_fcc.tif`` (int16 reflectance x 1e4,
    bands B08/B04/B03). Months without scenes, or with less than ``MONTHLY_MIN_VALID`` clear pixels inside the
    taluk (``inside_mask_fn(meta) -> bool array``), are recorded as ``s2_<year>_<MM>_empty.json`` instead.
    Existing outputs are reused, so an interrupted run resumes.

    Monsoon recovery (``monsoon.recover_monthly``) passes ``max_cloud`` > 100 (every acquisition), more dates and
    ``buffer_px`` > 0: on scenes above the standard ``MONTHLY_MAX_CLOUD`` limit, pixels within ``buffer_px`` of a
    masked SCL pixel are dropped as well (hazy cloud edges). The defaults build the published composites.
    """
    import json

    from odc.stac import load as odc_load

    from .indices import ndre, ndvi

    p = monthly_paths(year, month, out_dir)
    if p["empty"].exists():
        return {"year": year, "month": month, "empty": True, **json.loads(p["empty"].read_text())}
    if p["NDVI"].exists() and p["NDRE"].exists() and p["FCC"].exists():
        with rasterio.open(p["NDVI"]) as src:
            tags, res = src.tags(), src.res[0]
        if abs(res - resolution) < 1e-6:  # a cache built at another resolution is rebuilt (grids must match)
            return {"year": year, "month": month, "empty": False, "n_dates": int(tags.get("n_dates", 0)),
                    "valid_fraction": float(tags.get("valid_fraction", "nan")), "paths": p}
    p["NDVI"].parent.mkdir(parents=True, exist_ok=True)
    start = f"{year}-{month:02d}-01"
    end = (pd.Timestamp(start) + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")

    def empty(reason: str, **extra) -> dict:
        info = {"reason": reason, **extra}
        p["empty"].write_text(json.dumps(info))
        return {"year": year, "month": month, "empty": True, **info}

    items = search_items(_utm_to_lonlat_bbox(bounds_utm), start, end, max_cloud=max_cloud, max_items=max_dates)
    if not items:
        return empty("no Sentinel-2 scenes below the scene cloud limit", n_dates=0, valid_fraction=0.0)
    baselines = sorted({float(it.properties.get("s2:processing_baseline", "0")) for it in items})
    mixed = any(b < 4.0 for b in baselines) and any(b >= 4.0 for b in baselines)
    day_base = {}
    if mixed:
        # Pre-2022 archive months mix original (< 04.00, no offset) and reprocessed (>= 04.00, +1000 DN) items.
        # Each date keeps its newest-baseline tiles only and gets its own offset; single-baseline months (all
        # published composites) take the unchanged path below.
        bp = lambda it: float(it.properties.get("s2:processing_baseline", "0"))   # noqa: E731
        for it in items:
            day_base[it.datetime.date()] = max(day_base.get(it.datetime.date(), 0.0), bp(it))
        items = [it for it in items if bp(it) == day_base[it.datetime.date()]]

    def refl(ds, b):
        if not mixed:
            return dn_to_reflectance(ds[b], min(baselines))
        days = pd.to_datetime(ds.time.values).date
        off = xr.DataArray([C.BOA_OFFSET if day_base.get(d, 0.0) >= 4.0 else 0 for d in days], dims="time",
                           coords={"time": ds.time})
        dn = ds[b].astype("float32")
        return ((dn - off) / C.QUANTIFICATION).where(dn > 0)
    n_dates = len({it.datetime.date() for it in items})
    def load(its):
        return odc_load(_sign_items(its), bands=MONTHLY_BANDS + ["SCL"], crs=C.UTM, resolution=resolution,
                        x=(bounds_utm[0], bounds_utm[2]), y=(bounds_utm[1], bounds_utm[3]), groupby="solar_day",
                        chunks={"x": 1024, "y": 1024}, resampling={"SCL": "nearest", "*": "bilinear"})

    # read errors raise and the month is retried: an unreadable scene must never look like cloud
    if buffer_px <= 0:   # the standard rule (published composites): one fused slice per acquisition day
        ds = load(items)
        valid = ~ds["SCL"].isin(list(C.SCL_MASK_CLASSES))
        comp = xr.Dataset({b: refl(ds, b).where(valid).median("time", skipna=True)
                           for b in MONTHLY_BANDS}).compute()
    else:
        # Monsoon recovery: every MGRS tile is its own slice. Fusing a clear tile with a cloudy one of the same
        # day lets the cloudy tile win where they overlap; per tile, every clear observation reaches the median.
        # The SCL mask of a tile-day above MONTHLY_MAX_CLOUD is grown by ``buffer_px`` against cloud/shadow edges;
        # a tile the standard rule keeps is never masked further.
        from scipy.ndimage import binary_dilation
        slices = []
        for tile in sorted({it.properties.get("s2:mgrs_tile", "") for it in items}):
            its = [it for it in items if it.properties.get("s2:mgrs_tile", "") == tile]
            cc = {it.datetime.date(): it.properties.get("eo:cloud_cover", 0) for it in its}
            ds = load(its)
            bad = np.isin(ds["SCL"].values, list(C.SCL_MASK_CLASSES))
            for t, day in enumerate(pd.to_datetime(ds.time.values).date):
                if buffer_day([cc.get(day, 0)]):
                    bad[t] = binary_dilation(bad[t], iterations=buffer_px)
            valid = xr.DataArray(~bad, coords=ds["SCL"].coords, dims=ds["SCL"].dims)
            slices.append(xr.Dataset({b: refl(ds, b).where(valid) for b in MONTHLY_BANDS}))
        comp = xr.concat(slices, dim="time").median("time", skipna=True).compute()
    xs, ys = comp.x.values, comp.y.values
    res = float(xs[1] - xs[0])
    transform = rasterio.transform.from_origin(xs[0] - res / 2, ys[0] + res / 2, res, res)
    meta = {"transform": transform, "crs": C.UTM, "shape": (len(ys), len(xs))}
    finite = np.isfinite(comp["B08"].values) & np.isfinite(comp["B04"].values)
    inside = inside_mask_fn(meta) if inside_mask_fn else np.ones(meta["shape"], bool)
    vf = float(finite[inside].mean()) if inside.any() else 0.0
    if vf < MONTHLY_MIN_VALID:
        return empty(f"clear fraction {vf:.3f} below {MONTHLY_MIN_VALID}", n_dates=n_dates, valid_fraction=vf)
    tags = {"year": str(year), "month": str(month), "n_dates": str(n_dates), "valid_fraction": f"{vf:.4f}",
            "processing_baselines": ",".join(map(str, baselines)),
            **({"baseline_handling": "mixed month: newest baseline per date, BOA offset per date"} if mixed else {}),
            "source": "Sentinel-2 L2A, Microsoft Planetary Computer; SCL-masked monthly median",
            **({"scene_rule": f"all scenes up to {min(max_cloud, 100):.0f} % cloud, {buffer_px} px SCL buffer above "
                              f"{MONTHLY_MAX_CLOUD} %"} if buffer_px or max_cloud != MONTHLY_MAX_CLOUD else {})}
    b3, b4, b5, b8 = (comp[b].values.astype("float32") for b in MONTHLY_BANDS)
    for name, arr in (("NDVI", ndvi(b8, b4)), ("NDRE", ndre(b8, b5))):
        _write_single(np.asarray(arr, dtype="float32"), meta, p[name], name)
        with rasterio.open(p[name], "r+") as dst:
            dst.update_tags(**tags)
    fcc = np.stack([b8, b4, b3])
    data = np.where(np.isfinite(fcc), np.round(fcc * C.QUANTIFICATION), NODATA).astype("int16")
    with rasterio.open(p["FCC"], "w", driver="GTiff", height=data.shape[1], width=data.shape[2], count=3,
                       dtype="int16", crs=C.UTM, transform=transform, nodata=NODATA, compress="deflate",
                       predictor=2, tiled=True, blockxsize=512, blockysize=512) as dst:
        dst.write(data)
        for i, b in enumerate(("B08", "B04", "B03"), start=1):
            dst.set_band_description(i, b)
        dst.update_tags(**tags, scale="reflectance = value / 10000")
    return {"year": year, "month": month, "empty": False, "n_dates": n_dates, "valid_fraction": vf, "paths": p}
