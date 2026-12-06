"""Sentinel-3 for the multi-sensor extension: SYN surface reflectance and OLCI land products (~300 m) and
SLSTR land surface temperature (~1 km), streamed from Planetary Computer and binned to a fixed UTM grid.

Scale honesty: a 300 m cell spans many gardens and a 1 km LST cell spans a whole valley. These products are
covariates and a comparison against Sentinel-2, never garden-level maps.

Reading (names verified in docs/references/s3_product_inspection.md):

* the swath window covering the taluk is located from the small tie-point geolocation (SYN ``tiepoints-olci``,
  LFR ``tie-geo-coordinates``: every 64th column) or, for LST, the 1 km geodetic file;
* only that window of the full-resolution variables is read, through HTTP range requests (fsspec + h5netcdf);
  stored integers are converted with their ``_FillValue``, ``scale_factor`` and ``add_offset``;
* quality masks: SYN land, not cloud/ambiguous/margin/snow, no high retrieval error; LFR LQSF land, not invalid,
  cloud or snow, per-product failure bits; LST land, not summary cloud or snow, no exception, uncertainty
  <= S3_LST_MAX_UNCERTAINTY_K. LST day/night comes from the ``day`` confidence bit.

Seasonal composites are the median of every valid observation that falls in a grid cell, over the clearest
``S3_MAX_SCENES_PER_SEASON`` scenes (lowest item cloud cover); the scenes used are logged.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

# --- product definitions ---------------------------------------------------------------------------------
SYN_BANDS = {  # name -> (asset, variable); Oa13-15, Oa19, Oa20 and SLSTR S4 are not in the SYN product
    "Oa04": ("syn-oa04-reflectance", "SDR_Oa04"), "Oa06": ("syn-oa06-reflectance", "SDR_Oa06"),
    "Oa08": ("syn-oa08-reflectance", "SDR_Oa08"), "Oa11": ("syn-oa11-reflectance", "SDR_Oa11"),
    "Oa12": ("syn-oa12-reflectance", "SDR_Oa12"), "Oa16": ("syn-oa16-reflectance", "SDR_Oa16"),
    "Oa17": ("syn-oa17-reflectance", "SDR_Oa17"), "S5": ("syn-s5n-reflectance", "SDR_S5N"),
    "S6": ("syn-s6n-reflectance", "SDR_S6N"),
}
LFR_BANDS = {"OTCI": ("otci", "OTCI"), "GIFAPAR": ("gifapar", "GIFAPAR")}
LST_BANDS = {"LST": ("lst-in", "LST"), "LST_unc": ("lst-in", "LST_uncertainty"), "exception": ("lst-in", "exception")}

# flag bits (from the products' flag_masks)
SYN_CLOUD_ANY = 1 | 2 | 4 | 8            # CLOUD_flags: CLOUD, CLOUD_AMBIGUOUS, CLOUD_MARGIN, SNOW_ICE
SYN_LAND, SYN_CLOUD, SYN_HIGH_ERROR = 16, 1, 32768
LQSF_LAND = 4
LQSF_BAD = 1 | 8 | 16 | 8388608 | 16777216  # INVALID, CLOUD, SNOW_ICE, CLOUD_AMBIGUOUS, CLOUD_MARGIN
LQSF_FAIL = {"GIFAPAR": 4096, "OTCI": 8192}
LST_LAND, LST_DAY, LST_SNOW, LST_CLOUD = 8, 1024, 8192, 16384


@dataclass(frozen=True)
class Product:
    key: str
    collection: str
    geo: tuple[str, str, str]                     # asset, lat variable, lon variable
    tie: tuple[str, str, str] | None              # asset, lat, lon (None: use the full geolocation)
    bands: dict = field(default_factory=dict)
    flags: tuple[str, tuple[str, ...]] = ("", ())
    res: int = 300


PRODUCTS = {
    "syn": Product("syn", C.S3_SYN_COLLECTION, ("geolocation", "lat", "lon"),
                   ("tiepoints-olci", "OLC_TP_lat", "OLC_TP_lon"), SYN_BANDS,
                   ("syn-flags", ("CLOUD_flags", "SYN_flags")), C.S3_GRID_RES["syn"]),
    "lfr": Product("lfr", C.S3_LFR_COLLECTION, ("geo-coordinates", "latitude", "longitude"),
                   ("tie-geo-coordinates", "latitude", "longitude"), LFR_BANDS, ("lqsf", ("LQSF",)),
                   C.S3_GRID_RES["lfr"]),
    "lst": Product("lst", C.S3_LST_COLLECTION, ("slstr-geodetic-in", "latitude_in", "longitude_in"), None,
                   LST_BANDS, ("slstr-flags-in", ("confidence_in",)), C.S3_GRID_RES["lst"]),
}
TIE_COLUMN_STEP = 64


# --- NetCDF access -----------------------------------------------------------------------------------------
def signed(href: str, collection: str) -> str:
    from .imagery import _collection_token
    return f"{href}?{_collection_token(collection)}"


def _open(url: str):
    """Seekable remote file with range requests; every HTTP request times out (a stalled read must not hang)."""
    import aiohttp
    import fsspec
    import h5netcdf
    fh = fsspec.open(url, "rb", block_size=2 ** 20, cache_type="bytes",
                     client_kwargs={"timeout": aiohttp.ClientTimeout(total=300, sock_connect=30, sock_read=90)}).open()
    return fh, h5netcdf.File(fh, "r")


_FAILED = "__s3_read_failed__"  # marks a scene whose first read failed (None = read, nothing usable); picklable


def _failed(sc) -> bool:
    return isinstance(sc, str) and sc == _FAILED   # compared by value: results come back from worker processes


def _read_scene_job(job):
    """One scene read with retries, in a worker process (module level so it pickles): (item, product key, bbox,
    with_bands) -> the scene, or _FAILED."""
    it, key, bbox, with_bands = job
    try:
        return _retry(lambda: read_scene(it, PRODUCTS[key], bbox, with_bands=with_bands), print, what=it.id)
    except Exception as exc:  # noqa: BLE001 - one unreadable scene must not lose the season
        print(f"  {key} {it.id}: unreadable for now ({exc!s:.80})", flush=True)
        return _FAILED
RETRY_WAITS = (30, 90, 240, 480)  # s; blob reads fail in bursts that can last several minutes


def _retry(fn, log=print, what: str = "", waits=RETRY_WAITS):
    """Retry a remote read with growing waits, then raise."""
    import time
    for k in range(len(waits) + 1):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            if k == len(waits):
                raise
            from .imagery import forget_token
            forget_token()  # an expired SAS token shows up as 403 (or as "not found" from fsspec)
            log(f"  retry {k + 1}/{len(waits)} {what}: {exc!s:.90}")
            time.sleep(waits[k])


def decode(var, raw: np.ndarray) -> np.ndarray:
    """Stored integers -> physical values (fill -> NaN, then scale and offset)."""
    a = np.asarray(raw).astype("float64")
    fill = var.attrs.get("_FillValue")
    if fill is not None:
        a[np.asarray(raw) == fill] = np.nan
    return a * float(var.attrs.get("scale_factor", 1.0)) + float(var.attrs.get("add_offset", 0.0))


def read_vars(url: str, names, window=None, decode_values: bool = True) -> dict[str, np.ndarray]:
    fh, nc = _open(url)
    try:
        out = {}
        for n in names:
            v = nc.variables[n]
            raw = v[window] if window is not None else v[...]
            out[n] = decode(v, raw) if decode_values else np.asarray(raw)
        return out
    finally:
        nc.close()
        fh.close()


# --- locating the taluk in the swath ---------------------------------------------------------------------
def window_from_latlon(lat: np.ndarray, lon: np.ndarray, bbox, col_step: int = 1, margin: int = 4,
                       shape: tuple[int, int] | None = None):
    """(row slice, col slice) of the full-resolution grid covering ``bbox`` (lon/lat), or None if outside.

    ``lat``/``lon`` may be a column-subsampled tie grid (``col_step``); ``margin`` is in full-resolution pixels
    (tie columns are padded by one extra step)."""
    w, s, e, n = bbox
    inside = (lon >= w) & (lon <= e) & (lat >= s) & (lat <= n)
    if not inside.any():
        return None
    r, c = np.nonzero(inside)
    r0, r1 = r.min() - margin, r.max() + margin + 1
    c0, c1 = c.min() * col_step - margin - (col_step if col_step > 1 else 0), \
        c.max() * col_step + margin + 1 + (col_step if col_step > 1 else 0)
    if shape is not None:
        r0, c0 = max(0, r0), max(0, c0)
        r1, c1 = min(shape[0], r1), min(shape[1], c1)
    else:
        r0, c0 = max(0, r0), max(0, c0)
    return slice(int(r0), int(r1)), slice(int(c0), int(c1))


def locate(item, product: Product, bbox):
    """Window of ``item`` covering ``bbox`` from its tie points (or full LST geolocation)."""
    if product.tie is None:
        a, la, lo = product.geo
        g = read_vars(signed(item.assets[a].href, product.collection), [la, lo])
        return window_from_latlon(g[la], g[lo], bbox, shape=g[la].shape)
    a, la, lo = product.tie
    g = read_vars(signed(item.assets[a].href, product.collection), [la, lo])
    lat, lon = g[la], g[lo]
    if lat.ndim == 1:  # SYN stores the tie grid flat (columns every 64 pixels); the order is detected
        ncol = _flat_tie_columns(item, product, lat.size)
        return flat_tie_window(lat, lon, ncol, bbox)
    return window_from_latlon(lat, lon, bbox, col_step=TIE_COLUMN_STEP)


def flat_tie_window(lat: np.ndarray, lon: np.ndarray, ncol: int, bbox, margin: int = 4):
    """Window from a flat tie grid whose storage order (row- or column-major) is not documented.

    The right layout is a smooth geolocation surface along both axes (second differences near zero); the
    wrong one jumps periodically where the flattening wraps from one column (or row) to the next."""
    def roughness(la, lo):
        r = 0.0
        for a in (la, lo):
            for ax in (0, 1):
                if a.shape[ax] > 2:
                    r += float(np.nanmean(np.abs(np.diff(a, n=2, axis=ax))))
        return r

    layouts = [(lat.reshape(-1, ncol, order=o), lon.reshape(-1, ncol, order=o)) for o in ("C", "F")]
    la, lo = min(layouts, key=lambda g: roughness(*g))
    return window_from_latlon(la, lo, bbox, col_step=TIE_COLUMN_STEP, margin=margin)


def _flat_tie_columns(item, product: Product, n: int) -> int:
    """Tie columns of a flat tie grid: n / rows, rows read from the full geolocation's header (no data read)."""
    fh, nc = _open(signed(item.assets[product.geo[0]].href, product.collection))
    try:
        rows = nc.variables[product.geo[1]].shape[0]
    finally:
        nc.close()
        fh.close()
    for r in (rows, rows - 1, rows + 1):  # the OLCI tie grid may have one row less than the SYN grid
        if r > 0 and n % r == 0:
            return n // r
    raise ValueError(f"cannot shape {n} tie points for {rows} rows")


# --- one scene ---------------------------------------------------------------------------------------------
def valid_mask(product: str, flags: dict[str, np.ndarray], band: str | None = None,
               values: dict | None = None) -> np.ndarray:
    """Quality mask for one product (see the module docstring)."""
    if product == "syn":
        cf, sf = flags["CLOUD_flags"].astype(int), flags["SYN_flags"].astype(int)
        return ((sf & SYN_LAND) > 0) & ((sf & SYN_CLOUD) == 0) & ((sf & SYN_HIGH_ERROR) == 0) & \
            ((cf & SYN_CLOUD_ANY) == 0)
    if product == "lfr":
        q = flags["LQSF"].astype(np.int64)
        ok = ((q & LQSF_LAND) > 0) & ((q & LQSF_BAD) == 0)
        return ok & ((q & LQSF_FAIL[band]) == 0) if band else ok
    if product == "lst":
        cfd = flags["confidence_in"].astype(int)
        ok = ((cfd & LST_LAND) > 0) & ((cfd & LST_CLOUD) == 0) & ((cfd & LST_SNOW) == 0)
        if values is not None:
            ok &= np.nan_to_num(values["exception"], nan=1) == 0
            ok &= np.nan_to_num(values["LST_unc"], nan=99) <= C.S3_LST_MAX_UNCERTAINTY_K
        return ok
    raise ValueError(product)


def is_day(flags: dict[str, np.ndarray]) -> np.ndarray:
    return (flags["confidence_in"].astype(int) & LST_DAY) > 0


def read_scene(item, product: Product, bbox, with_bands: bool = True) -> dict | None:
    """Lat/lon, physical band values and flag arrays of the window covering ``bbox`` (None if not covered).

    ``with_bands=False`` reads geolocation and flags only (enough to count valid observations)."""
    win = locate(item, product, bbox)
    if win is None or win[0].stop <= win[0].start or win[1].stop <= win[1].start:
        return None
    a, la, lo = product.geo
    g = read_vars(signed(item.assets[a].href, product.collection), [la, lo], win)
    by_asset: dict[str, list] = {}
    for name, (asset, var) in product.bands.items():
        by_asset.setdefault(asset, []).append((name, var))
    values = {}
    for asset, pairs in (by_asset.items() if with_bands else ()):
        if asset not in item.assets:
            continue
        got = read_vars(signed(item.assets[asset].href, product.collection), [v for _, v in pairs], win,
                        decode_values=True)
        for name, var in pairs:
            values[name] = got[var]
    if with_bands and "exception" in values:  # a flag word, not a measurement: re-read undecoded
        values["exception"] = read_vars(signed(item.assets["lst-in"].href, product.collection), ["exception"],
                                        win, decode_values=False)["exception"].astype(float)
    fa, fnames = product.flags
    flags = read_vars(signed(item.assets[fa].href, product.collection), list(fnames), win, decode_values=False)
    return {"lat": g[la], "lon": g[lo], "values": values, "flags": flags, "item": item.id,
            "datetime": pd.Timestamp(item.datetime).tz_localize(None) if item.datetime.tzinfo else item.datetime,
            "platform": str(item.properties.get("platform", "")).upper(),
            "orbit_state": item.properties.get("sat:orbit_state", ""),
            "cloud": item.properties.get("eo:cloud_cover")}


# --- binning -----------------------------------------------------------------------------------------------
def make_grid(bounds_utm, res: float) -> dict:
    """North-up grid in UTM 43N covering ``bounds_utm`` (minx, miny, maxx, maxy) with ``res`` m cells."""
    from rasterio.transform import from_origin
    minx, miny, maxx, maxy = bounds_utm
    x0, y1 = np.floor(minx / res) * res, np.ceil(maxy / res) * res
    w, h = int(np.ceil((maxx - x0) / res)), int(np.ceil((y1 - miny) / res))
    return {"transform": from_origin(x0, y1, res, res), "crs": C.UTM, "shape": (h, w), "res": res}


def lonlat_to_cells(lon, lat, grid: dict):
    """Flat cell index (or -1 outside) of every swath pixel."""
    from pyproj import Transformer
    x, y = Transformer.from_crs(C.WGS84, C.UTM, always_xy=True).transform(np.ravel(lon), np.ravel(lat))
    t, (h, w) = grid["transform"], grid["shape"]
    c = np.floor((np.asarray(x) - t.c) / t.a).astype(np.int64)
    r = np.floor((np.asarray(y) - t.f) / t.e).astype(np.int64)
    ok = (r >= 0) & (r < h) & (c >= 0) & (c < w) & np.isfinite(x) & np.isfinite(y)
    return np.where(ok, r * w + c, -1)


def bin_median(cells: np.ndarray, values: np.ndarray, grid: dict) -> tuple[np.ndarray, np.ndarray]:
    """Median and count of valid observations per grid cell (cells < 0 or NaN values are ignored)."""
    h, w = grid["shape"]
    ok = (cells >= 0) & np.isfinite(values)
    med = np.full(h * w, np.nan)
    cnt = np.zeros(h * w, dtype="int32")
    if ok.any():
        s = pd.Series(values[ok]).groupby(cells[ok])
        m = s.median()
        med[m.index.values] = m.values
        n = s.size()
        cnt[n.index.values] = n.values
    return med.reshape(h, w), cnt.reshape(h, w)


def bin_max(cells: np.ndarray, values: np.ndarray, grid: dict) -> np.ndarray:
    """Maximum of valid observations per grid cell (NaN where none)."""
    h, w = grid["shape"]
    ok = (cells >= 0) & np.isfinite(values)
    out = np.full(h * w, np.nan)
    if ok.any():
        m = pd.Series(values[ok]).groupby(cells[ok]).max()
        out[m.index.values] = m.values
    return out.reshape(h, w)


def swath_to_points(lon, lat, values, valid, points_xy: np.ndarray, radius_m: float = 1000.0) -> np.ndarray:
    """Mean of the valid swath pixels within ``radius_m`` of each point (UTM x, y); NaN where none."""
    from pyproj import Transformer
    from scipy.spatial import cKDTree
    x, y = Transformer.from_crs(C.WGS84, C.UTM, always_xy=True).transform(np.ravel(lon), np.ravel(lat))
    v = np.ravel(values)
    ok = np.ravel(valid) & np.isfinite(v) & np.isfinite(x) & np.isfinite(y)
    out = np.full(len(points_xy), np.nan)
    if not ok.any():
        return out
    tree = cKDTree(np.c_[np.asarray(x)[ok], np.asarray(y)[ok]])
    for i, nb in enumerate(tree.query_ball_point(points_xy, r=radius_m)):
        if nb:
            out[i] = float(np.mean(v[ok][nb]))
    return out


# --- searching and seasonal composites -----------------------------------------------------------------
def search(product: Product, bbox, start: str, end: str, max_items: int = 300):
    import pystac_client

    from .manifest import tracked_search

    def run():
        cat = pystac_client.Client.open(C.STAC_URL)
        return cat.search(collections=[product.collection], bbox=bbox, datetime=f"{start}/{end}",
                          max_items=max_items).items()
    return tracked_search(product.collection, run, bbox=list(bbox), datetime=f"{start}/{end}", max_items=max_items)


def choose(items, cap: int = C.S3_MAX_SCENES_PER_SEASON, overpass: str | None = None):
    """The ``cap`` clearest items (lowest eo:cloud_cover); for LST, one overpass (day = descending)."""
    if overpass:
        want = "descending" if overpass == "day" else "ascending"
        items = [it for it in items if str(it.properties.get("sat:orbit_state", "")).lower() == want]
    return sorted(items, key=lambda it: it.properties.get("eo:cloud_cover", 100.0))[:cap]


def composite_path(key: str, year: int, season: str, suffix: str = "") -> Path:
    return C.IMAGERY / f"s3_{key}_{year}_{season}{suffix}.tif"


def write_grid(path: Path, layers: dict[str, np.ndarray], grid: dict, tags: dict) -> Path:
    import rasterio
    h, w = grid["shape"]
    tmp = path.with_name(path.stem + ".part" + path.suffix)   # an interrupted write never looks finished
    with rasterio.open(tmp, "w", driver="GTiff", height=h, width=w, count=len(layers), dtype="float32",
                       crs=grid["crs"], transform=grid["transform"], nodata=np.nan, compress="deflate") as dst:
        for i, (k, v) in enumerate(layers.items(), start=1):
            dst.write(np.asarray(v, dtype="float32"), i)
            dst.set_band_description(i, k)
        dst.update_tags(**{k: str(v) for k, v in tags.items()})
    tmp.replace(path)
    return path


def build_composite(key: str, year: int, season: str, bounds_utm, bbox_lonlat, log=print,
                    counts_only: bool = False, cap: int = C.S3_MAX_SCENES_PER_SEASON) -> tuple[Path | None, list[dict]]:
    """Seasonal median composite of one product (cached). Returns (path or None, scenes used)."""
    from .s1 import season_range
    product = PRODUCTS[key]
    suffix = "_count" if counts_only else ""
    out = composite_path(key, year, season, suffix)
    if out.exists():
        return out, []
    start, end = season_range(year, season)
    items = choose(search(product, bbox_lonlat, start, end), cap=cap,
                   overpass=C.S3_LST_OVERPASS if key == "lst" else None)
    if not items:
        log(f"  WARNING: no {key.upper()} scenes for {start}..{end}")
        return None, []
    grid = make_grid(bounds_utm, product.res)
    cells_all, vals_all, used = [], {b: [] for b in product.bands}, []
    scenes, failed = {}, []
    # scenes are independent reads, in separate processes (h5py lets one thread at a time into HDF5);
    # they are combined in item order below, so the composite does not depend on the number of workers
    from .ancillary import process_map
    jobs = [(it, key, bbox_lonlat, not counts_only) for it in items]
    for it, sc in zip(items, process_map(_read_scene_job, jobs, timeout=C.S3_SCENE_TIMEOUT, on_timeout=_FAILED, log=log)):
        if _failed(sc):
            failed.append(it)
        else:
            scenes[it.id] = sc
    # second pass, after the other scenes (outages are usually over by then), one at a time and still time-limited
    retry_jobs = [(it, key, bbox_lonlat, not counts_only) for it in failed]
    for it, sc in zip(failed, process_map(_read_scene_job, retry_jobs, workers=1, timeout=C.S3_SCENE_TIMEOUT,
                                          on_timeout=_FAILED, log=log)):
        if _failed(sc):
            log(f"  {key} {it.id}: unreadable, skipped")
        else:
            scenes[it.id] = sc
    for it in items:
        if it.id not in scenes:
            continue
        sc = scenes[it.id]
        if sc is None:
            continue
        cells = lonlat_to_cells(sc["lon"], sc["lat"], grid)
        n_valid = 0
        if counts_only:  # flags only: one pseudo-band of valid observations
            ok = valid_mask(key, sc["flags"], None, None)
            v = np.where(ok, 1.0, np.nan).ravel()
            vals_all.setdefault("valid", []).append(v)
            n_valid = int(np.isfinite(v[cells >= 0]).sum())
        for b in (product.bands if not counts_only else ()):
            if b in ("LST_unc", "exception") or b not in sc["values"]:
                continue
            ok = valid_mask(key, sc["flags"], b if key == "lfr" else None, sc["values"])
            if key == "lst":
                ok &= is_day(sc["flags"]) if C.S3_LST_OVERPASS == "day" else ~is_day(sc["flags"])
            v = np.where(ok, sc["values"][b], np.nan).ravel()
            vals_all[b].append(v)
            n_valid = max(n_valid, int(np.isfinite(v[cells >= 0]).sum()))
        cells_all.append(cells)
        used.append({"product": key, "year": year, "season": season, "item": sc["item"],
                     "datetime": sc["datetime"], "platform": sc["platform"], "orbit_state": sc["orbit_state"],
                     "cloud_cover": sc["cloud"], "valid_obs_in_grid": n_valid})
    if not cells_all:
        return None, used
    cells = np.concatenate(cells_all)
    layers, count = {}, None
    for b, parts in vals_all.items():
        if not parts:
            continue
        vals = np.concatenate(parts)
        med, cnt = bin_median(cells, vals, grid)
        count = cnt if count is None else np.maximum(count, cnt)
        if not counts_only:
            layers[b] = med - 273.15 if b == "LST" else med   # LST in degrees Celsius
            if b == "LST":
                layers["LST_max"] = bin_max(cells, vals, grid) - 273.15
    layers["n_valid_obs"] = (count if count is not None else np.zeros(grid["shape"])).astype("float32")
    tags = {"product": product.collection, "season": f"{start}..{end}", "n_scenes": len(used),
            "resolution_m": product.res, "composite": "median of valid observations per cell",
            "scale_note": C.SCALE_NOTE, "lst_units": "degC" if key == "lst" else "",
            "overpass": C.S3_LST_OVERPASS if key == "lst" else "descending (~10:00 local)"}
    write_grid(out, layers, grid, tags)
    log(f"  S3 {key} {year} {season}: {len(used)} scenes, max {int(np.nanmax(layers['n_valid_obs']))} obs/cell")
    return out, used


def log_scenes(rows: list[dict]) -> Path | None:
    if not rows:
        return None
    tables = C.S3_OUT / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    path = tables / "s3_scenes_used.csv"
    new = pd.DataFrame(rows)
    if path.exists():
        new = pd.concat([pd.read_csv(path), new], ignore_index=True).drop_duplicates(["product", "item", "season",
                                                                                     "year"])
    new.to_csv(path, index=False)
    return path


# --- LST at points, monthly -------------------------------------------------------------------------------
def lst_point_table_path() -> Path:
    return C.IMAGERY / "s3_lst_points_monthly.csv"


def lst_point_monthly(points: pd.DataFrame, years=C.YEARS, per_month: int = 4, log=print) -> pd.DataFrame:
    """Daytime LST at the GEE points: per month the mean and max over the ``per_month`` clearest day scenes of
    the per-scene mean of valid 1 km pixels within 1 km of each point (cached, resumable month by month)."""
    import geopandas as gpd
    product = PRODUCTS["lst"]
    path = lst_point_table_path()
    done = pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame()
    have = set(done["date"].dt.strftime("%Y-%m")) if len(done) else set()
    pts = points.drop_duplicates("point_id")
    g = gpd.GeoDataFrame(pts[["point_id"]], geometry=gpd.points_from_xy(pts.lon, pts.lat), crs=C.WGS84).to_crs(C.UTM)
    xy = np.c_[g.geometry.x.values, g.geometry.y.values]
    pad = 0.03
    bbox = [pts.lon.min() - pad, pts.lat.min() - pad, pts.lon.max() + pad, pts.lat.max() + pad]
    frames = [done] if len(done) else []
    for month in pd.date_range(f"{min(years)}-01-01", min(f"{max(years)}-12-01", f"{C.LAST_MONTH}-01"), freq="MS"):
        key = month.strftime("%Y-%m")
        if key in have:
            continue
        end = (month + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
        items = choose(search(product, bbox, month.strftime("%Y-%m-%d"), end), cap=per_month, overpass="day")
        per_scene = []

        from .ancillary import process_map   # separate processes: h5py serialises threads; in item order
        for sc in process_map(_read_scene_job, [(it, "lst", bbox, True) for it in items],
                              timeout=C.S3_SCENE_TIMEOUT, on_timeout=_FAILED, log=log):
            if sc is None or _failed(sc):
                continue
            ok = valid_mask("lst", sc["flags"], None, sc["values"]) & is_day(sc["flags"])
            per_scene.append(swath_to_points(sc["lon"], sc["lat"], sc["values"]["LST"] - 273.15, ok, xy))
        arr = np.vstack(per_scene) if per_scene else np.full((1, len(xy)), np.nan)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            rows = pd.DataFrame({"point_id": g.point_id.values, "date": month,
                                 "lst_day_mean_c": np.nanmean(arr, axis=0), "lst_day_max_c": np.nanmax(arr, axis=0),
                                 "lst_day_n_obs": np.isfinite(arr).sum(axis=0) if per_scene else 0})
        frames.append(rows)
        log(f"  LST points {key}: {len(per_scene)} day scenes")
        pd.concat(frames, ignore_index=True).sort_values(["date", "point_id"]).to_csv(path, index=False,
                                                                                     float_format="%.3f")
    return pd.read_csv(path, parse_dates=["date"]) if path.exists() else pd.DataFrame()


# --- orchestration -----------------------------------------------------------------------------------------
SEASONS_BUILT = {"syn": [(y, "dry") for y in C.YEARS] + [(2024, "post")],
                 "lfr": [(y, "dry") for y in C.YEARS] + [(2024, "post")],
                 "lst": [(y, "dry") for y in C.YEARS] + [(2024, "post")]}
MONSOON_COUNTS = [(y, "monsoon") for y in C.YEARS]  # SYN: valid-observation counts only, no composite


def study_bounds() -> tuple[float, float, float, float]:
    """Extent of the taluk's Sentinel-2 maps (landcover_final.tif), so S3 maps share it."""
    import rasterio
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        b = src.bounds
    return (b.left, b.bottom, b.right, b.top)


def run_s3(points: pd.DataFrame | None = None, log=print) -> dict:
    """Every Sentinel-3 composite, the SYN indices, monsoon counts and (with points) the LST point table."""
    from .imagery import _utm_to_lonlat_bbox
    from .s3indices import band_mapping_table, unavailable_table, write_indices
    bounds = study_bounds()
    bbox = _utm_to_lonlat_bbox(bounds)
    built, scenes = {}, []
    skipped = [k for k in SEASONS_BUILT if k not in C.S3_PRODUCTS]
    if skipped:
        log(f"  S3: {', '.join(k.upper() for k in skipped)} not built for {C.TALUK_NAME} (aois.yaml s3_products)")
    for key, seasons in SEASONS_BUILT.items():
        if key not in C.S3_PRODUCTS:
            continue
        for y, s in seasons:
            p, used = build_composite(key, y, s, bounds, bbox, log)
            scenes += used
            built[(key, y, s)] = p
            if key == "syn" and p is not None:
                write_indices(p, y, s)
    for y, s in MONSOON_COUNTS:
        p, used = build_composite("syn", y, s, bounds, bbox, log, counts_only=True)
        scenes += used
        built[("syn_count", y, s)] = p
    log_scenes(scenes)
    tables = C.S3_OUT / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    band_mapping_table().to_csv(tables / "s3_band_mapping.csv", index=False)
    unavailable_table().to_csv(tables / "s3_index_availability.csv", index=False)
    lst_pts = lst_point_monthly(points, log=log) if points is not None and "lst" in C.S3_PRODUCTS else None
    return {"composites": built, "lst_points": lst_pts}
