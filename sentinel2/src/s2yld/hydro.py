"""Drainage and waterlogging covariates from the Copernicus DEM (Improvements, Phase C).

Hydrology runs at the DEM's native ~30 m: the 10 m resampled elevation in ``anc_dem.tif`` is averaged over 3 x 3
blocks, then

- depressions are filled with priority-flood + epsilon (Barnes et al. 2014), so every cell drains to the grid edge;
- D8 flow directions follow the steepest drop on the filled surface (diagonals divided by sqrt 2);
- flow accumulation counts the upstream cells (each cell visited from high to low filled elevation);
- TWI = ln(a / tan beta), with a = upstream area per unit contour width (m) and tan beta floored at
  ``SLOPE_FLOOR`` (flat cells would otherwise give infinite wetness);
- HAND = height above the nearest drainage cell reached along the D8 path (drainage = upstream area at least
  ``STREAM_AREA_M2``).

Results are repeated back to the 10 m grid (no smoothing) and documented as 30 m. pysheds/richdem have no wheels for
this interpreter, so the algorithms are written out here and tested on synthetic surfaces.
"""
from __future__ import annotations

import heapq
from pathlib import Path

import numpy as np

from . import config as C

SLOPE_FLOOR = 0.001          # tan(beta) floor for TWI
STREAM_AREA_M2 = 0.5e6       # 0.5 km2 upstream area starts a drainage line (HAND reference)
EPS = 1e-5                   # metres added per step when filling flats, so flats drain
BLOCK = 3                    # 10 m -> 30 m
# D8 neighbours: (drow, dcol); index = direction code 0..7
D8 = [(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]


def block_mean(a: np.ndarray, k: int = BLOCK) -> np.ndarray:
    """Mean over k x k blocks (the array is cropped to a multiple of k; NaN-aware)."""
    r, c = (a.shape[0] // k) * k, (a.shape[1] // k) * k
    v = a[:r, :c].reshape(r // k, k, c // k, k)
    with np.errstate(all="ignore"):
        return np.nanmean(v, axis=(1, 3))


def block_repeat(a: np.ndarray, shape: tuple[int, int], k: int = BLOCK) -> np.ndarray:
    """Repeat coarse cells back to the fine grid; rows/columns beyond the cropped extent stay NaN."""
    out = np.full(shape, np.nan, dtype="float32")
    up = np.repeat(np.repeat(a, k, axis=0), k, axis=1)
    out[:up.shape[0], :up.shape[1]] = up
    return out


def fill_depressions(z: np.ndarray, eps: float = EPS) -> np.ndarray:
    """Priority-flood + epsilon: every valid cell gets a strictly lower path to the edge (or to a NaN cell)."""
    rows, cols = z.shape
    filled = np.array(z, dtype="float64")
    valid = np.isfinite(filled)
    closed = ~valid
    from scipy import ndimage
    interior = ndimage.binary_erosion(valid, structure=np.ones((3, 3), bool), border_value=False)
    seeds = valid & ~interior          # on the grid edge or next to missing data
    heap = [(filled[r, c], r, c) for r, c in zip(*np.nonzero(seeds))]
    heapq.heapify(heap)
    closed[seeds] = True
    while heap:
        h, r, c = heapq.heappop(heap)
        for dr, dc in D8:
            rr, cc = r + dr, c + dc
            if 0 <= rr < rows and 0 <= cc < cols and not closed[rr, cc]:
                closed[rr, cc] = True
                if filled[rr, cc] <= h:
                    filled[rr, cc] = h + eps
                heapq.heappush(heap, (filled[rr, cc], rr, cc))
    return filled


def d8_receivers(filled: np.ndarray) -> np.ndarray:
    """Flat index of each cell's D8 receiver (steepest descent); -1 where the flow leaves the grid or data."""
    rows, cols = filled.shape
    pad = np.pad(filled, 1, constant_values=np.inf)
    pad[~np.isfinite(pad)] = np.inf
    best = np.zeros(filled.shape)
    code = np.full(filled.shape, -1)
    for k, (dr, dc) in enumerate(D8):
        nb = pad[1 + dr:1 + dr + rows, 1 + dc:1 + dc + cols]
        drop = (filled - nb) / (np.sqrt(2) if dr and dc else 1.0)
        better = np.isfinite(drop) & (drop > best)
        best[better], code[better] = drop[better], k
    rr, cc = np.indices(filled.shape)
    dr = np.array([d[0] for d in D8] + [0])[code]
    dc = np.array([d[1] for d in D8] + [0])[code]
    tr, tc = rr + dr, cc + dc
    inside = (code >= 0) & (tr >= 0) & (tr < rows) & (tc >= 0) & (tc < cols)
    rec = np.where(inside, tr * cols + tc, -1)
    rec[~np.isfinite(filled)] = -1
    return rec.ravel()


def flow_accumulation(filled: np.ndarray, receivers: np.ndarray) -> np.ndarray:
    """Number of cells draining through each cell (itself included)."""
    f = filled.ravel()
    acc = np.where(np.isfinite(f), 1.0, 0.0)
    order = np.argsort(-np.where(np.isfinite(f), f, -np.inf), kind="stable")  # high to low
    rec = receivers
    for i in order:
        j = rec[i]
        if j >= 0:
            acc[j] += acc[i]
    acc[~np.isfinite(f)] = np.nan
    return acc.reshape(filled.shape)


def slope_tan(z: np.ndarray, cell: float) -> np.ndarray:
    gy, gx = np.gradient(z, cell)
    return np.hypot(gx, gy)


def twi(acc: np.ndarray, tanb: np.ndarray, cell: float, floor: float = SLOPE_FLOOR) -> np.ndarray:
    """ln(a / tan beta), a = upstream area per unit contour width = acc * cell (m)."""
    a = acc * cell
    with np.errstate(all="ignore"):
        return np.log(a / np.maximum(tanb, floor))


def hand(z: np.ndarray, filled: np.ndarray, receivers: np.ndarray, stream: np.ndarray) -> np.ndarray:
    """Height above the first drainage cell (or grid outlet) reached along the D8 path; >= 0."""
    f = filled.ravel()
    zz = z.ravel().astype("float64")
    s = stream.ravel()
    ref = np.full(f.shape, np.nan)
    order = np.argsort(np.where(np.isfinite(f), f, np.inf), kind="stable")  # low to high: receivers first
    for i in order:
        if not np.isfinite(f[i]):
            continue
        j = receivers[i]
        ref[i] = zz[i] if (s[i] or j < 0) else ref[j]
    out = zz - ref
    return np.maximum(out, 0).reshape(z.shape)


def hydro_layers(elev10: np.ndarray, cell10: float = 10.0, k: int = BLOCK,
                 stream_area_m2: float = STREAM_AREA_M2) -> dict[str, np.ndarray]:
    """TWI, log10 upstream area (m2) and HAND on the 10 m grid, computed at k * cell10 metres."""
    z = block_mean(elev10, k)
    cell = cell10 * k
    filled = fill_depressions(z)
    rec = d8_receivers(filled)
    acc = flow_accumulation(filled, rec)
    stream = acc * cell * cell >= stream_area_m2
    layers = {"twi": twi(acc, slope_tan(z, cell), cell),
              "flow_acc_log": np.log10(acc * cell * cell),
              "hand": hand(z, filled, rec, stream),
              "drainage_line": stream.astype("float32")}
    return {n: block_repeat(v.astype("float32"), elev10.shape, k) for n, v in layers.items()}


def distance_to(mask: np.ndarray, cell: float) -> np.ndarray:
    """Euclidean distance (m) from every cell to the nearest True cell; inf when there is none."""
    from scipy import ndimage
    if not mask.any():
        return np.full(mask.shape, np.inf, dtype="float32")
    return (ndimage.distance_transform_edt(~mask) * cell).astype("float32")


def build_hydro(dem_path: Path | None = None, out: Path | None = None, streams=None, log=print) -> Path:
    """anc_hydro.tif: twi, flow_acc_log, hand, drainage_line, dist_drainage_m and (with OSM waterways)
    dist_stream_m."""
    import rasterio
    from rasterio.features import rasterize

    from .ancillary import write_layers
    dem_path = dem_path or C.IMAGERY / "anc_dem.tif"
    out = out or C.IMAGERY / "anc_hydro.tif"
    if out.exists():
        return out
    with rasterio.open(dem_path) as src:
        elev = src.read(1).astype("float32")
        grid = {"crs": src.crs, "transform": src.transform, "shape": (src.height, src.width)}
    cell = abs(grid["transform"].a)
    layers = hydro_layers(elev, cell)
    tags = {"source": "Copernicus DEM GLO-30 via anc_dem.tif", "resolution_m": cell * BLOCK,
            "method": "priority-flood fill, D8, TWI=ln(a/tan b), HAND along D8 to drainage lines",
            "slope_floor": SLOPE_FLOOR, "stream_area_m2": STREAM_AREA_M2}
    # DEM drainage lines reach every valley; OSM waterways are sparse here (mapped rivers, few streams)
    layers["dist_drainage_m"] = distance_to(layers["drainage_line"] > 0.5, cell)
    if streams is not None and len(streams):
        lines = streams.to_crs(grid["crs"])
        mask = rasterize(((g, 1) for g in lines.geometry), out_shape=grid["shape"], transform=grid["transform"],
                         all_touched=True, dtype="uint8").astype(bool)
        layers["dist_stream_m"] = distance_to(mask, cell)
        tags["streams"] = f"OpenStreetMap waterways ({len(lines)} lines), rasterised at {cell:g} m"
    else:
        log("  hydro: no OSM waterways; dist_stream_m not written")
    write_layers(layers, grid, out, tags)
    log(f"  hydro: {', '.join(layers)} -> {out.name}")
    return out
