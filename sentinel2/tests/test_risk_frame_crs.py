"""The taluk mask must cover the composite grid even when the boundaries arrive in lon/lat (offline)."""
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from shapely.geometry import box

from s2yld import maps as M


def _stack(tmp_path, year):
    names = ["B02", "B03", "B04", "B05", "B08", "B11"]
    vals = {"B02": 300, "B03": 600, "B04": 300, "B05": 1500, "B08": 4000, "B11": 1800}
    t = rasterio.transform.from_origin(600_000, 1_480_000, 10, 10)
    p = tmp_path / f"s2_{year}_dry.tif"
    with rasterio.open(p, "w", driver="GTiff", height=8, width=8, count=6, dtype="uint16", crs="EPSG:32643",
                       transform=t) as dst:
        for i, n in enumerate(names, start=1):
            dst.write(np.full((8, 8), vals[n], "uint16"), i)
            dst.set_band_description(i, n)
    return p


def test_lonlat_boundaries_give_the_same_mask_as_utm(tmp_path):
    stacks = {2023: _stack(tmp_path, 2023), 2024: _stack(tmp_path, 2024)}
    taluk_utm = gpd.GeoDataFrame({"name": ["T"]}, geometry=[box(599_900, 1_479_800, 600_200, 1_480_100)],
                                 crs="EPSG:32643")
    wx = {y: pd.DataFrame({"Temp_Mean_C": [25.0]}) for y in stacks}
    pts = np.array([[600_040.0, 1_479_960.0]])
    out = {}
    for name, L in (("utm", {"taluk": taluk_utm}), ("lonlat", {"taluk": taluk_utm.to_crs(4326)})):
        X, valid, meta, inside = M.raster_feature_frame(stacks, wx, pts, L, factor=2)
        out[name] = inside
    assert out["utm"].sum() == 16 and np.array_equal(out["utm"], out["lonlat"])
