"""Test helpers: paths, and a synthetic repository with every output the plugin looks for."""
from __future__ import annotations

from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[1] / "yld_toolkit"
REPO = PLUGIN.parents[1]

ACREAGE = ("map,class,area_ha,pct_of_taluk\n"
           "Final (RF + terrain),Arecanut,12910,29.1\n"
           "Final (RF + terrain),Forest & other tree crops,20000,45.0\n"
           "Final (RF + terrain),Other vegetation,10000,22.5\n"
           "Final (RF + terrain),Non-vegetation,1500,3.4\n"
           "Final (RF + terrain),No data,1,0.0\n"
           "RandomForest (unconstrained),Arecanut,21000,47.3\n")


def tiff_header(path: Path, bands: int) -> None:
    """A minimal little-endian TIFF header whose only tag is SamplesPerPixel (enough for band-count checks)."""
    import struct
    ifd = struct.pack("<H", 1) + struct.pack("<HHII", 277, 3, 1, bands) + struct.pack("<I", 0)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"II" + struct.pack("<H", 42) + struct.pack("<I", 8) + ifd)


def make_repo(root: Path, *, aoi: str = "sringeri", dry_years=(2022, 2024), post_years=(2024,),
              s1_years=(2025,), monthly=((2024, 12), (2025, 1)), combined: bool = True,
              monitor_months=("2025-11", "2025-12")) -> Path:
    """Empty files at every path discover_layers looks for (years deliberately not the hard-coded 2023-2025)."""
    def touch(rel: str, text: str = "") -> None:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    touch("pipeline/run_pipeline.py")
    (root / "rainfall").mkdir(exist_ok=True)
    s2, img = "sentinel2/data", f"sentinel2/data/imagery/{aoi}"
    touch(f"{s2}/boundaries/admin_boundaries_{aoi}.gpkg")
    touch(f"{s2}/boundaries/osm_{aoi}.gpkg")
    for name in ("arecanut_confidence_RF", "landcover_final", "p_arecanut_RandomForest", "anc_dem", "anc_worldcover",
                 *(f"landcover_{m}" for m in ("RandomForest", "SVM", "AdaBoost")),
                 *(f"risk_probability_{m}" for m in ("RandomForest", "SVM", "AdaBoost"))):
        touch(f"{img}/{name}.tif")
    for y in dry_years:
        touch(f"{img}/s2_{y}_dry.tif")
        for ix in ("NDVI", "NDRE", "NDMI"):
            touch(f"{img}/s2_{y}_dry_{ix}.tif")
    for y in post_years:
        touch(f"{img}/s2_{y}_post.tif")
    for y in s1_years:
        touch(f"{img}/anc_s1_{y}_dry.tif")
    for y in dry_years:  # multi-sensor layers: 4-band seasonal radar, Sentinel-3 composites, variants
        for season in ("dry", "monsoon"):
            if season == "dry" and y in s1_years:
                continue  # that file is the 3-band plantation radar layer
            tiff_header(root / img / f"anc_s1_{y}_{season}.tif", 4)
        for prod in ("syn", "lfr", "lst"):
            touch(f"{img}/s3_{prod}_{y}_dry.tif")
    for v in ("s1", "s2_only"):
        touch(f"{img}/landcover_final_{v}.tif")
        touch(f"{img}/risk_probability_RandomForest_{v}.tif")
    for y, m in monthly:
        for kind in ("NDVI", "NDRE", "decline", "fcc"):
            touch(f"{img}/monthly/s2_{y}_{m:02d}_{kind}.tif")
    for name in ("risk_sd_models", "anc_hydro", "anc_soil"):        # Improvements round layers
        touch(f"{img}/{name}.tif")
    touch(f"outputs/features/{aoi}/tables/hotspots_grid_100m.csv", "row,col,x,y,hotspot\n")
    touch(f"outputs/features/{aoi}/tables/hotspots_points.csv", "point_id,lon,lat,hotspot\n")
    touch(f"outputs/fieldwork/{aoi}/field_plan.csv", "point_id,lon,lat,yld_severity\n")
    touch(f"outputs/fieldwork/{aoi}/next_visits.csv", "point_id,lon,lat,yld_severity\n")
    touch(f"outputs/gardens/{aoi}/gardens.gpkg")
    for month in monitor_months:
        touch(f"outputs/monitoring/{aoi}/{month}/tables/unit_status.csv", "unit_id,lon,lat,pct_persistent\n")
        touch(f"outputs/monitoring/{aoi}/{month}/tables/top_gardens.csv", "rank,unit_id,lon,lat\n")
    touch(f"outputs/monitoring/{aoi}/notes/tables/unit_status.csv")   # not a month folder: ignored
    out = f"outputs/sentinel2/{aoi}"
    touch(f"{out}/tables/labels.csv", "point_id,lon,lat,class\n")
    touch(f"{out}/labelling/reference_points.csv", "id,lon,lat,label,notes\n")
    touch(f"{out}/tables/plantation_acreage.csv", ACREAGE)
    touch(f"{out}/tables/monthly_rainfall_complete.csv", "date,era5_mm\n")
    touch("outputs/rainfall/analysis/rainfall_monthly_integration.csv", "date,location,rainfall\n")
    if combined:
        c = f"outputs/combined/{aoi}"
        touch(f"{c}/tables/final_fit_predictions.csv", "point_id,lon,lat,RandomForest_prob_atrisk\n")
        touch(f"{c}/tables/classification_comparison.csv", "model\n")
        touch(f"{c}/experiments/tables/delta_summary.csv", "model\n")
        touch(f"{c}/models/combined_model.joblib")
    return root
