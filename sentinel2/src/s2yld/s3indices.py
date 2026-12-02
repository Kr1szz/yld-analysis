"""Sentinel-2 band equivalents and indices on Sentinel-3 SYN surface reflectance (~300 m).

Each Sentinel-2 band is mapped to the nearest OLCI/SLSTR band by centre wavelength. Centres and widths come
from the Sentinel-2 (S2A) and Sentinel-3 OLCI/SLSTR band specifications; the SYN product carries only the
bands listed in :data:`s2yld.s3.SYN_BANDS` (no Oa13-15, Oa19, Oa20, no SLSTR S4), which is why B6 (740 nm)
maps to Oa12 (754 nm). Indices are computed with the same functions as for Sentinel-2
(:func:`s2yld.indices.raster_indices`), so the formulas are identical and only the band centres differ.
The native OLCI Terrestrial Chlorophyll Index (OTCI, from the LFR product) is kept as a separate layer.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

# Sentinel-2 band -> (S3 band, S2 centre nm, S2 width nm, S3 centre nm, S3 width nm, note)
BAND_MAP = {
    "B02": ("Oa04", 492.4, 66, 490.0, 10, ""),
    "B03": ("Oa06", 559.8, 36, 560.0, 10, ""),
    "B04": ("Oa08", 664.6, 31, 665.0, 10, ""),
    "B05": ("Oa11", 704.1, 15, 708.75, 10, ""),
    "B06": ("Oa12", 740.5, 15, 753.75, 7.5, "Oa13-Oa15 are not in the SYN product; nearest available band"),
    "B07": ("Oa16", 782.8, 20, 778.75, 15, ""),
    "B08": ("Oa17", 832.8, 106, 865.0, 20, "S2 B8 is broad; Oa17 is narrow and sits at the B8A position"),
    "B8A": ("Oa17", 864.7, 21, 865.0, 20, "shared with B08"),
    "B11": ("S5", 1613.7, 91, 1613.4, 60, "SLSTR nadir, resampled by SYN to the OLCI grid"),
    "B12": ("S6", 2202.4, 175, 2255.7, 50, "SLSTR nadir, resampled by SYN to the OLCI grid"),
}
# Indices that cannot be formed exactly the Sentinel-2 way and why (all 15 can be formed approximately)
APPROXIMATIONS = {
    "MTCI": "uses Oa12 (754 nm) for B6 (740 nm); the native OLCI equivalent is OTCI (Oa10/Oa11/Oa12), kept separately",
    "IRECI": "uses Oa12 for B6",
    "PSRI": "uses Oa12 for B6",
    "NDMI": "SWIR from SLSTR S5 (1613 nm): different sensor, resampled to the OLCI grid",
    "MSI": "SWIR from SLSTR S5", "NDBI": "SWIR from SLSTR S5", "BSI": "SWIR from SLSTR S5",
}
MAP_INDICES = ("NDVI", "NDRE", "NDMI", "GNDVI", "CIre", "MTCI", "IRECI", "MSI")


def band_mapping_table() -> pd.DataFrame:
    rows = [{"s2_band": b, "s3_band": s3b, "s2_centre_nm": c2, "s2_width_nm": w2, "s3_centre_nm": c3,
             "s3_width_nm": w3, "centre_offset_nm": round(c3 - c2, 2), "note": note}
            for b, (s3b, c2, w2, c3, w3, note) in BAND_MAP.items()]
    return pd.DataFrame(rows)


def s2_like(bands: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """SYN bands renamed to their Sentinel-2 equivalents (B02..B12)."""
    return {b: bands[s3b] for b, (s3b, *_) in BAND_MAP.items() if s3b in bands}


def compute(bands: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    """All 15 Sentinel-2 indices from SYN reflectance (same formulas as indices.raster_indices)."""
    from .indices import raster_indices
    return {k: np.asarray(v, dtype="float64") for k, v in raster_indices(s2_like(bands)).items()}


def index_path(year: int, season: str, ix: str) -> Path:
    return C.IMAGERY / f"s3_{year}_{season}_{ix}.tif"


def write_indices(syn_path: Path, year: int, season: str, names=MAP_INDICES) -> list[Path]:
    """s3_{year}_{season}_{IX}.tif for the main indices of one SYN composite."""
    import rasterio

    from .s3 import write_grid
    with rasterio.open(syn_path) as src:
        bands = {d: src.read(i + 1).astype("float64") for i, d in enumerate(src.descriptions)}
        grid = {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width)}
    ix = compute(bands)
    out = []
    for n in names:
        p = index_path(year, season, n)
        write_grid(p, {n: ix[n]}, grid, {"source": syn_path.name, "formula": "s2yld.indices (S2 band equivalents)",
                                         "approximation": APPROXIMATIONS.get(n, ""), "scale_note": C.SCALE_NOTE})
        out.append(p)
    return out


def unavailable_table() -> pd.DataFrame:
    """Every S2 index with its status on SYN (formed exactly, or approximately and why)."""
    from .indices import raster_indices
    dummy = {b: np.ones(1) for b in ("B02", "B03", "B04", "B05", "B06", "B07", "B08", "B11")}
    return pd.DataFrame([{"index": k, "status": "approximate" if k in APPROXIMATIONS else "formed",
                          "reason": APPROXIMATIONS.get(k, "all bands have a close SYN equivalent")}
                         for k in raster_indices(dummy)])
