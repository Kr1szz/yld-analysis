"""Vegetation indices from Table I of the project paper.

Every function works on NumPy arrays, pandas Series and xarray DataArrays.
Band arguments are surface reflectance (0-1). The point dataset carries only
B2, B3, B4, B5, B8 and B11, so NDRE and NDMI use B8 in place of B8A, which
reproduces the GEE values in the PDF exactly. Rasters can use B8A instead.
"""
from __future__ import annotations

import numpy as np

EPS = 1e-9


def _nd(a, b):
    return (a - b) / (a + b + EPS)


def ndvi(b8, b4):
    return _nd(b8, b4)


def rvi(b8, b4):
    return b8 / (b4 + EPS)


def savi(b8, b4, L: float = 0.5):
    return (1 + L) * (b8 - b4) / (b8 + b4 + L)


def evi(b8, b4, b2):
    return 2.5 * (b8 - b4) / (b8 + 6 * b4 - 7.5 * b2 + 1)


def gndvi(b8, b3):
    return _nd(b8, b3)


def ndre(nir, b5):
    return _nd(nir, b5)


def cire(b7, b5):
    return b7 / (b5 + EPS) - 1


def mtci(b6, b5, b4):
    return (b6 - b5) / (b5 - b4 + EPS)


def ireci(b7, b4, b5, b6):
    return (b7 - b4) / (b5 / (b6 + EPS) + EPS)


def psri(b4, b2, b6):
    return (b4 - b2) / (b6 + EPS)


def ndmi(nir, b11):
    return _nd(nir, b11)


def msi(b11, b8):
    return b11 / (b8 + EPS)


def ndwi(b3, b8):
    return _nd(b3, b8)


def ndbi(b11, b8):
    return _nd(b11, b8)


def bsi(b11, b4, b8, b2):
    return ((b11 + b4) - (b8 + b2)) / ((b11 + b4) + (b8 + b2) + EPS)


# Indices computable from the six point bands (B2 B3 B4 B5 B8 B11).
POINT_INDICES = ["NDVI", "RVI", "SAVI", "EVI", "GNDVI", "NDRE", "NDMI", "MSI", "NDWI", "NDBI", "BSI"]
# Additional red-edge indices needing B6/B7 (raster only).
RASTER_ONLY_INDICES = ["CIre", "MTCI", "IRECI", "PSRI"]


def point_indices(df):
    """Add the 11 point-computable indices to a DataFrame with B2..B11 columns."""
    out = df.copy()
    b2, b3, b4, b5, b8, b11 = (out[c] for c in ("B2", "B3", "B4", "B5", "B8", "B11"))
    out["NDVI"] = ndvi(b8, b4)
    out["RVI"] = rvi(b8, b4)
    out["SAVI"] = savi(b8, b4)
    out["EVI"] = evi(b8, b4, b2)
    out["GNDVI"] = gndvi(b8, b3)
    out["NDRE"] = ndre(b8, b5)
    out["NDMI"] = ndmi(b8, b11)
    out["MSI"] = msi(b11, b8)
    out["NDWI"] = ndwi(b3, b8)
    out["NDBI"] = ndbi(b11, b8)
    out["BSI"] = bsi(b11, b4, b8, b2)
    return out


def raster_indices(ds):
    """Compute all 15 indices on an xarray Dataset with B02..B12 variables (reflectance).

    NDRE/NDMI use B08 so raster values are on the same scale as the point table.
    """
    b2, b3, b4, b5, b6, b7, b8 = (ds[k] for k in ("B02", "B03", "B04", "B05", "B06", "B07", "B08"))
    b11 = ds["B11"]
    return {
        "NDVI": ndvi(b8, b4), "RVI": rvi(b8, b4), "SAVI": savi(b8, b4), "EVI": evi(b8, b4, b2),
        "GNDVI": gndvi(b8, b3), "NDRE": ndre(b8, b5), "CIre": cire(b7, b5), "MTCI": mtci(b6, b5, b4),
        "IRECI": ireci(b7, b4, b5, b6), "PSRI": psri(b4, b2, b6), "NDMI": ndmi(b8, b11),
        "MSI": msi(b11, b8), "NDWI": ndwi(b3, b8), "NDBI": ndbi(b11, b8), "BSI": bsi(b11, b4, b8, b2),
    }
