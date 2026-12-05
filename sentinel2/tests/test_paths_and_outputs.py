"""Output paths, write guards and smoke renders of the multi-sensor extension (synthetic data, offline)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from s2yld import config as C  # noqa: E402

UTM = C.UTM


@pytest.fixture
def outputs(tmp_path, monkeypatch):
    """Every output root redirected to tmp_path; the published sentinel2 folders exist and must stay untouched."""
    out = tmp_path / "outputs"
    monkeypatch.setattr(C, "OUTPUTS", out)
    monkeypatch.setattr(C, "OUT", out / "sentinel2")
    for aoi in C.AOIS:
        (out / "sentinel2" / aoi / "tables").mkdir(parents=True)
    yield out
    monkeypatch.undo()          # restore OUTPUTS first, so the rebinding below uses the real folders
    C.set_aoi("sringeri")


def _synthetic_L():
    import geopandas as gpd
    from shapely.geometry import box
    state = gpd.GeoDataFrame({"name": ["Karnataka"]}, geometry=[box(400000, 1300000, 700000, 1600000)], crs=UTM)
    districts = gpd.GeoDataFrame({"name": ["Chikmagalur", "Other"]},
                                 geometry=[box(500000, 1450000, 560000, 1520000),
                                           box(560000, 1450000, 620000, 1520000)], crs=UTM)
    taluks = gpd.GeoDataFrame({"name": ["Sringeri", "Koppa"], "district": ["Chikmagalur"] * 2},
                              geometry=[box(510000, 1465000, 530000, 1490000),
                                        box(530000, 1465000, 550000, 1490000)], crs=UTM)
    return {"state": state, "districts": districts, "district": districts.iloc[[0]], "taluks": taluks,
            "taluk": taluks.iloc[[0]]}


def _raster(path: Path, layers: dict, res: float, x0=505000.0, y1=1495000.0):
    import rasterio
    from rasterio.transform import from_origin
    a0 = next(iter(layers.values()))
    with rasterio.open(path, "w", driver="GTiff", height=a0.shape[0], width=a0.shape[1], count=len(layers),
                       dtype="float32", crs=UTM, transform=from_origin(x0, y1, res, res), nodata=np.nan) as dst:
        for i, (k, v) in enumerate(layers.items(), start=1):
            dst.write(v.astype("float32"), i)
            dst.set_band_description(i, k)


def test_set_aoi_binds_every_new_output_path(outputs):
    for aoi in C.AOIS:
        C.set_aoi(aoi)
        for attr, stage in (("S1_OUT", "sentinel1"), ("S3_OUT", "sentinel3"), ("EXP_OUT", "experiments"),
                            ("CMP_OUT", "comparison"), ("COMBINED_OUT", "combined")):
            assert getattr(C, attr) == outputs / stage / aoi, attr
        assert C.variant_dir("s1", "maps") == outputs / "experiments" / aoi / "s1" / "maps"
        assert C.combined_variant_dir("dry+monsoon", "era5") == outputs / "combined" / aoi / "variants" / "dry_monsoon_era5"
    with pytest.raises(ValueError):
        C.variant_dir("s9")
    with pytest.raises(ValueError):
        C.combined_variant_dir("wet", "forecast")
    assert not any((outputs / s).exists() for s in ("sentinel1", "sentinel3", "experiments", "comparison"))


def test_sulya_yld_steps_skip_cleanly_without_empty_folders(outputs):
    from s2yld import experiments as E
    C.set_aoi("sulya")
    logs = []
    res = E.run(None, parts=("yld", "regression", "fusion"), log=logs.append)
    assert "yld" not in res and any("Sringeri-only" in m for m in logs)
    assert not (outputs / "experiments").exists()


def test_fusion_variants_cannot_write_into_the_published_folder(tmp_path, monkeypatch):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "rainfall" / "src"))
    from s2yld import combined
    pub = tmp_path / "combined" / "sringeri"
    monkeypatch.setattr(combined, "DEFAULT_OUTPUT", pub)
    with pytest.raises(ValueError, match="published flat folder"):
        combined.train(output=pub, window="dry+monsoon")


def test_reports_and_maps_write_only_their_own_folders(outputs, tmp_path, monkeypatch):
    """A Sentinel-1 map, a Sentinel-3 map, a comparison figure, an experiment figure and the reports render from
    tiny synthetic inputs; nothing is written under outputs/sentinel2/<taluk>/."""
    from s2yld import maps as M
    from s2yld import msfigures, msmaps, msreport, style
    style.apply()
    C.set_aoi("sringeri")
    img = tmp_path / "imagery"
    img.mkdir()
    monkeypatch.setattr(C, "IMAGERY", img)
    rng = np.random.default_rng(0)
    for y in C.YEARS:  # 20 m seasonal radar over the synthetic taluk
        vh = -14 + rng.normal(0, 1, (175, 250))
        lin_vh, lin_vv = 10 ** (vh / 10), 10 ** ((vh + 6) / 10)
        for s in ("dry", "monsoon"):
            _raster(img / f"anc_s1_{y}_{s}.tif", {"s1_vv_db": vh + 6, "s1_vh_db": vh, "s1_vh_vv_db": vh * 0 - 6,
                                                   "s1_rvi": 4 * lin_vh / (lin_vv + lin_vh)}, 200)
        bands = {b: rng.uniform(0.02, 0.4, (12, 17)) for b in ("Oa04", "Oa06", "Oa08", "Oa11", "Oa12", "Oa16",
                                                                "Oa17", "S5", "S6")}
        _raster(img / f"s3_syn_{y}_dry.tif", {**bands, "n_valid_obs": np.full((12, 17), 5.0)}, 3000)
    L = _synthetic_L()
    extent = (505000, 1460000, 555000, 1495000)
    M.set_extent_aspect(extent)
    s1_maps = msmaps.s1_maps(L, extent, C.S1_OUT / "maps")
    assert any(p.name == "s1_map_01_fcc_dry_3yr.png" and p.stat().st_size > 10_000 for p in s1_maps)
    s3_maps = msmaps.s3_maps(L, extent, C.S3_OUT / "maps")
    assert any(p.name == "s3_map_02_fcc_3yr.png" and p.stat().st_size > 10_000 for p in s3_maps)
    (C.CMP_OUT / "tables").mkdir(parents=True)
    pd.DataFrame({"sensor": ["S2", "S1 (seasonal composite)", "S3 SYN/LFR", "S3 LST"], "resolution_m": [10, 20, 300, 1000],
                  "pure_cell_share": [1.0, 0.8, 0.2, 0.05]}).to_csv(C.CMP_OUT / "tables" / "m2_spatial_fitness.csv",
                                                                     index=False)
    figs = msfigures.comparison_figures(C.CMP_OUT / "figures")
    assert any(p.name == "cmp_pure_pixel_share.png" and p.stat().st_size > 10_000 for p in figs)
    for v in ("baseline", "s1"):
        t = C.variant_dir(v, "tables")
        t.mkdir(parents=True)
        pd.DataFrame({"model": ["RandomForest"], "Kappa_mean": [0.2], "Kappa_std": [0.05], "F1_macro_mean": [0.6],
                      "F1_macro_std": [0.02], "Recall_atrisk_mean": [0.6], "Recall_atrisk_std": [0.05],
                      "ROC_AUC_mean": [0.65], "ROC_AUC_std": [0.02]}).to_csv(t / "classification_metrics.csv",
                                                                              index=False)
        oof = pd.DataFrame({"model": "RandomForest", "repeat": 0, "point_id": [f"P{i}" for i in range(20)],
                            "y_true": [0, 1] * 10, "y_pred": [0, 1] * 10, "prob_atrisk": rng.random(20)})
        oof.to_csv(t / "classification_oof_predictions.csv", index=False)
    efigs = msfigures.experiment_figures("s1")
    assert any(p.name == "clf_metric_comparison_ablation.png" for p in efigs)
    for f in (msreport.sentinel1_report, msreport.sentinel3_report, msreport.comparison_taluk_report,
              lambda: msreport.variant_report("s1"), msreport.experiments_taluk_report):
        p = f()
        assert p is not None and p.exists() and p.read_text().startswith("# ")
    idx = msreport.write_indices()
    assert {p.parent.name for p in idx} == {"sentinel1", "sentinel3", "experiments", "comparison"}
    assert "Bias disclosure" in (outputs / "comparison" / "report.md").read_text()
    published = [p for p in (outputs / "sentinel2").rglob("*") if p.is_file()]
    assert published == []                                    # nothing written into the published folders


def test_feature_maps_render_into_their_own_folder(outputs, tmp_path, monkeypatch):
    """Improvements C-E: maps 15, 16, 18 and 19 render from synthetic rasters into outputs/features/<taluk>/."""
    from s2yld import featreport as F
    from s2yld import maps as M
    from s2yld import style
    from s2yld.plantation import CLASS_IDS
    style.apply()
    C.set_aoi("sulya")
    img = tmp_path / "imagery"
    img.mkdir()
    monkeypatch.setattr(C, "IMAGERY", img)
    monkeypatch.setattr(C, "BOUNDARY_DIR", tmp_path / "boundaries")
    rng = np.random.default_rng(1)
    shape = (700, 1000)                                   # 50 m cells over the synthetic extent
    yy, xx = np.mgrid[0:shape[0], 0:shape[1]]
    twi = 6 + 3 * np.exp(-((xx - 500) / 60.0) ** 2) + rng.normal(0, 0.3, shape)
    line = (np.abs(xx - 500) < 2).astype(float)
    _raster(img / "anc_hydro.tif", {"twi": twi, "flow_acc_log": twi / 2, "hand": np.abs(xx - 500) * 0.5,
                                    "drainage_line": line, "dist_drainage_m": np.abs(xx - 500) * 50.0,
                                    "dist_stream_m": np.abs(xx - 300) * 50.0}, 50)
    lc = np.where(yy < 400, CLASS_IDS["Arecanut"], 0).astype(float)
    _raster(img / "landcover_final.tif", {"class": lc}, 50)
    nd0 = 0.4 + rng.normal(0, 0.01, shape)
    nd1 = nd0.copy()
    nd1[100:200, 200:400] -= 0.1                            # a declining cluster
    _raster(img / f"s2_{C.BASELINE_YEAR}_dry_NDRE.tif", {"NDRE": nd0}, 50)
    _raster(img / f"s2_{C.FINAL_YEAR}_dry_NDRE.tif", {"NDRE": nd1}, 50)
    _raster(img / "ts_features.tif", {"ts_ndre_theilsen": rng.normal(0, 0.02, (175, 250))}, 200)
    L = _synthetic_L()
    extent = (505000, 1460000, 555000, 1495000)
    M.set_extent_aspect(extent)
    paths = F.hydro_maps(L, extent)
    hs = F.hotspots(None)
    paths += [F.hotspot_map(L, extent, hs), F.trend_map(L, extent)]
    names = {p.name for p in paths if p is not None}
    assert {"map_15_twi.png", "map_16_dist_stream.png", "map_18_dndre_hotspots.png",
            "map_19_ndre_trend_arecanut.png"} <= names
    assert all(p.parent == outputs / "features" / "sulya" / "maps" for p in paths)
    s = hs["summary"].set_index("level")
    assert s.loc["arecanut grid 100 m", "n_decline_cluster"] > 0
    assert not any((outputs / "sentinel2" / "sulya").rglob("*.png"))
