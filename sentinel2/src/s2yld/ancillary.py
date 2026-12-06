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

    from .manifest import tracked_search
    kw = {"collections": [collection], "bbox": bbox, "limit": 100, "max_items": max_items}
    if datetime:
        kw["datetime"] = datetime
    if query:
        kw["query"] = query

    def run():
        return pystac_client.Client.open(C.STAC_URL).search(**kw).items()
    return tracked_search(collection, run, bbox=list(bbox), datetime=datetime, query=query, max_items=max_items)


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
    tmp = path.with_name(path.stem + ".part" + path.suffix)   # an interrupted write never looks finished
    with rasterio.open(tmp, "w", **profile) as dst:
        dst.write(arr)
        for i, n in enumerate(names, 1):
            dst.set_band_description(i, n)
        if tags:
            dst.update_tags(**{k: str(v) for k, v in tags.items()})
    tmp.replace(path)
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
def build_s1(grid: dict, out: Path, year: int = C.PLANTATION_YEAR, months=C.DRY_MONTHS, *,
             orbit_state: str | None = None, with_rvi: bool = False, tag: str | None = None) -> Path | None:
    """Median Sentinel-1 RTC backscatter (linear median, then dB) on ``grid``.

    The default call reproduces the plantation layer ``anc_s1_<PLANTATION_YEAR>_dry.tif`` exactly (10 m, bands
    s1_vv_db, s1_vh_db, s1_vh_vv_db, no orbit filter; the taluks only have descending passes anyway). The
    multi-sensor extension passes ``orbit_state`` (filter on ``sat:orbit_state``), ``with_rvi`` (adds
    s1_rvi = 4 VH / (VV + VH) from the linear medians) and a season ``tag``, and may pass a coarser grid; it
    also records platforms, orbit state and the date range in the tags. Returns None (with a warning) when the
    period has no scenes.
    """
    if out.exists():
        return out
    bbox = _utm_to_lonlat_bbox(grid["bounds"])
    start = f"{year}-{min(months):02d}-01"
    end = (pd.Timestamp(f"{year}-{max(months):02d}-01") + pd.offsets.MonthEnd(0)).strftime("%Y-%m-%d")
    items = _search(C.S1_COLLECTION, bbox, datetime=f"{start}/{end}",
                    query={"sar:instrument_mode": {"eq": "IW"}})
    if orbit_state:
        items = [it for it in items if str(it.properties.get("sat:orbit_state", "")).lower() == orbit_state]
    single_pol = [it.id for it in items if not {"vv", "vh"} <= set(it.assets)]
    if single_pol:                     # VV-only acquisitions (if any): the layers need both polarisations
        print(f"  {start}..{end}: {len(single_pol)} single-polarisation scene(s) without VH skipped", flush=True)
        items = [it for it in items if {"vv", "vh"} <= set(it.assets)]
    if not items:
        print(f"  WARNING: no Sentinel-1 RTC items for {start}..{end}"
              f"{f' ({orbit_state})' if orbit_state else ''}; skipping radar layers", flush=True)
        return None
    platforms = sorted({str(it.properties.get("platform", "unknown")).upper() for it in items})
    dates = sorted(it.datetime.date() for it in items)
    res = abs(grid["transform"].a)
    extended = bool(orbit_state or with_rvi or tag)
    # one acquisition day at a time, cached on disk: a failed read repeats only that day, a restart reuses the
    # finished ones. A day still unreadable after the network retries is dropped and recorded (never no-data).
    cache = out.parent / "_daycache" / out.stem
    paths, dropped = [], []
    days = sorted(set(dates))
    # days are independent downloads: read several at once, then use them in date order (same result)
    read = parallel_map(lambda d: _s1_cached_day(d, [it for it in items if it.datetime.date() == d],
                                                 grid, res, cache), days)
    for day, p in zip(days, read):
        if p is None:
            dropped.append(str(day))
        elif extended and _s1_share(p) < 0.5:      # mostly empty (truncated tiles read as zeros): drop, record
            dropped.append(str(day))
        else:
            paths.append(p)
    if not paths:
        raise RuntimeError(f"every Sentinel-1 scene for {out.name} failed to read")
    lin_vv, lin_vh, t_lin = _s1_median(paths)
    layers, linear = {}, {}
    for band, lin in (("vv", lin_vv), ("vh", lin_vh)):
        linear[band] = _to_grid(lin, t_lin, grid["crs"], grid, Resampling.bilinear) if with_rvi else None
        with np.errstate(divide="ignore", invalid="ignore"):
            layers[f"s1_{band}_db"] = _to_grid(10 * np.log10(lin), t_lin, grid["crs"], grid, Resampling.bilinear)
    layers["s1_vh_vv_db"] = layers["s1_vh_db"] - layers["s1_vv_db"]
    if extended and np.isfinite(layers["s1_vh_db"]).mean() < 0.5:
        raise RuntimeError(f"Sentinel-1 composite {out.name} is mostly empty (failed reads); not written")
    tags = {"source": "Sentinel-1 RTC (Planetary Computer)", "season": f"{start}..{end}", "n_scenes": len(items)}
    if with_rvi:
        vv, vh = linear["vv"], linear["vh"]
        with np.errstate(divide="ignore", invalid="ignore"):
            layers["s1_rvi"] = np.where((vv > 0) & (vh > 0), 4 * vh / (vv + vh), np.nan).astype("float32")
    if dropped:
        tags["dropped_unreadable_dates"] = ",".join(dropped)
    if extended:
        tags["n_scenes"] = len(paths)
        tags.update(dropped_unreadable_dates=",".join(dropped) or "none",
                    skipped_single_pol=",".join(single_pol) or "none")
        tags.update(platforms=",".join(platforms), orbit_state=orbit_state or "any", season_tag=tag or "",
                    date_range=f"{dates[0]}..{dates[-1]}", resolution_m=res,
                    averaging="median of linear power, then 10*log10; RVI from linear medians")
    written = write_layers(layers, grid, out, tags)
    for f in paths:                    # the layer is complete: its day files are no longer needed
        f.unlink(missing_ok=True)
    return written


def parallel_map(fn, items, workers: int | None = None) -> list:
    """``[fn(x) for x in items]`` with up to ``workers`` (default ``C.READ_WORKERS``) running at once, for
    network-bound reads. Results come back in input order; the first exception is raised."""
    from concurrent.futures import ThreadPoolExecutor
    items = list(items)
    workers = C.READ_WORKERS if workers is None else workers
    if workers <= 1 or len(items) <= 1:
        return [fn(x) for x in items]
    with ThreadPoolExecutor(max_workers=min(workers, len(items))) as ex:
        return list(ex.map(fn, items))


def process_map(fn, items, workers: int | None = None, timeout: float | None = None,
                on_timeout=None, log=print) -> list:
    """``[fn(x) for x in items]`` in up to ``workers`` separate processes (default ``C.READ_WORKERS``), for reads
    that hold a global lock (h5py serialises every HDF5 call, so threads do not overlap). ``fn`` must be a
    module-level function and its arguments and results picklable. Results come back in input order.

    With ``timeout`` (seconds), every item runs in its own process, even with one worker, and an item still
    running after ``timeout`` is killed and gets ``on_timeout`` as its result, as does an item that raises or whose
    process dies without a result (logged, not raised). A read stuck inside HDF5 or a socket cannot be interrupted from Python, so killing
    the process is the only way to stop it holding up the rest."""
    items = list(items)
    workers = C.READ_WORKERS if workers is None else workers
    if timeout is not None and items:
        return _process_map_timed(fn, items, max(1, workers), timeout, on_timeout, log)
    from concurrent.futures import ProcessPoolExecutor
    if workers <= 1 or len(items) <= 1:
        return [fn(x) for x in items]
    with ProcessPoolExecutor(max_workers=min(workers, len(items))) as ex:
        return list(ex.map(fn, items))


def _timed_child(fn, x, conn) -> None:
    try:
        conn.send((True, fn(x)))
    except BaseException as exc:  # noqa: BLE001 - reported to the parent, which decides
        try:
            conn.send((False, repr(exc)))
        except Exception:  # noqa: BLE001 - unpicklable or closed: the parent sees EOF
            pass
    finally:
        conn.close()


def _process_map_timed(fn, items: list, workers: int, timeout: float, on_timeout, log) -> list:
    """``process_map`` with a wall-clock limit per item: one process per item, at most ``workers`` at once."""
    import multiprocessing as mp
    import time
    from multiprocessing.connection import wait

    ctx = mp.get_context("forkserver")
    results: list = [on_timeout] * len(items)
    todo = list(range(len(items)))[::-1]
    running: dict = {}  # parent end of the pipe -> (index, process, start time)
    try:
        while todo or running:
            while todo and len(running) < workers:
                i = todo.pop()
                parent, child = ctx.Pipe(duplex=False)
                p = ctx.Process(target=_timed_child, args=(fn, items[i], child), daemon=True)
                p.start()
                child.close()
                running[parent] = (i, p, time.monotonic())
            for conn in wait(list(running), timeout=1.0):
                i, p, _ = running.pop(conn)
                try:
                    ok, value = conn.recv()
                except (EOFError, OSError):
                    ok, value = False, f"worker exited with code {p.exitcode} and no result"
                conn.close()
                p.join(5)
                if p.is_alive():
                    p.kill()
                    p.join()
                if ok:
                    results[i] = value
                else:
                    log(f"  item {i + 1}/{len(items)} failed in its worker: {value!s:.120}")
            now = time.monotonic()
            for conn, (i, p, t0) in list(running.items()):
                if now - t0 > timeout:
                    log(f"  item {i + 1}/{len(items)} still running after {timeout:.0f} s: worker killed")
                    p.kill()
                    p.join()
                    conn.close()
                    del running[conn]
    finally:
        for conn, (_, p, _) in running.items():
            p.kill()
            p.join()
            conn.close()
    return results


def _s1_cached_day(day, raw_items, grid: dict, res: float, cache: Path) -> Path | None:
    """Linear VV / VH of one acquisition day on the grid's bounds (float32, NaN = no data), cached; None when the
    day stays unreadable after the network retries."""
    from odc.stac import load as odc_load

    from .s1 import _with_retries
    path = cache / f"{day:%Y%m%d}.tif"
    if path.exists():
        return path
    b = grid["bounds"]

    def load():
        ds = odc_load(s1_data_roles(_sign_items(raw_items, C.S1_COLLECTION)), bands=["vv", "vh"],
                      crs=str(grid["crs"]), resolution=res, x=(b[0], b[2]), y=(b[1], b[3]), groupby="solar_day",
                      chunks={"x": 2048, "y": 2048}).isel(time=0).compute()
        if not np.any(ds["vh"].values > 0):
            raise RuntimeError(f"Sentinel-1 read for {day} came back empty")
        return ds
    try:
        ds = _with_retries(load)
    except Exception as exc:  # noqa: BLE001 - persistently unreadable: recorded by the caller
        print(f"  Sentinel-1 {day}: unreadable after retries, dropped ({exc!s:.80})", flush=True)
        return None
    data = np.stack([np.where(ds[k].values > 0, ds[k].values, np.nan) for k in ("vv", "vh")]).astype("float32")
    profile = dict(driver="GTiff", height=data.shape[1], width=data.shape[2], count=2, dtype="float32",
                   crs=str(grid["crs"]), transform=_transform_of(ds["vv"]), nodata=np.nan, compress="deflate",
                   tiled=True, blockxsize=512, blockysize=512)
    cache.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part.tif")
    with rasterio.open(tmp, "w", **profile) as dst:
        dst.write(data)
    tmp.replace(path)
    return path


def _s1_share(path: Path) -> float:
    with rasterio.open(path) as src:
        return float(np.isfinite(src.read(2)).mean())


def _s1_median(paths: list[Path], block_rows: int = 512):
    """Per-pixel median of the cached days (linear power), read in row blocks; returns (vv, vh, transform)."""
    import warnings

    from rasterio.windows import Window
    srcs = [rasterio.open(p) for p in paths]
    try:
        h, w, t = srcs[0].height, srcs[0].width, srcs[0].transform
        out = np.empty((2, h, w), "float32")
        for r0 in range(0, h, block_rows):
            win = Window(0, r0, w, min(block_rows, h - r0))
            stack = np.stack([s.read(window=win) for s in srcs])          # day, band, row, col
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                out[:, r0:r0 + win.height] = np.nanmedian(stack, axis=0)
        return out[0], out[1], t
    finally:
        for s in srcs:
            s.close()


def s1_data_roles(items, bands=("vv", "vh")) -> list:
    """Copies of Sentinel-1 items whose polarisation assets have the role 'data' only. Catalogue entries from
    2026 tag VH as ['data', 'overview'], and odc-stac skips 'overview' assets ('No such band/alias: vh')."""
    out = []
    for it in items:
        it = it.clone()
        for b in bands:
            if b in it.assets and it.assets[b].roles and "overview" in it.assets[b].roles:
                it.assets[b].roles = [r for r in it.assets[b].roles if r != "overview"] or ["data"]
        out.append(it)
    return out


def settlement_distance(worldcover: np.ndarray, res: float = 10.0) -> np.ndarray:
    """Distance (m) to the nearest WorldCover built-up or cropland pixel."""
    src = np.isin(worldcover, [C.WORLDCOVER["built"], C.WORLDCOVER["crop"]])
    if not src.any():
        return np.full(worldcover.shape, np.inf, dtype="float32")
    return (ndimage.distance_transform_edt(~src) * res).astype("float32")


def run_ancillary(stack_path: Path) -> dict[str, Path | None]:
    """DEM, WorldCover and the plantation-year Sentinel-1 layer. Each is fetched with the network retries (fresh
    SAS token each attempt); a retry re-reads the same scenes, so the layers are unchanged."""
    from .s1 import _with_retries
    grid = reference_grid(stack_path)
    d = C.IMAGERY
    return {"dem": _with_retries(lambda: build_dem(grid, d / "anc_dem.tif")),
            "worldcover": _with_retries(lambda: build_worldcover(grid, d / "anc_worldcover.tif")),
            "s1": _with_retries(lambda: build_s1(grid, d / f"anc_s1_{C.PLANTATION_YEAR}_dry.tif"))}
