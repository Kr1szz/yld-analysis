"""The plugin inside a real QGIS (run in the qgis/qgis Docker image; skipped where QGIS is not installed).

    qgis_plugin/scripts/qgis_docker_test.sh            # local
    .github/workflows/tests.yml, job "qgis-real"       # CI

Fixtures are tiny real GeoTIFFs, GeoPackages and CSVs written with GDAL/OGR into a synthetic repository, so
every layer the plugin can load is opened, styled and placed in the layer tree by QGIS itself.
"""
from __future__ import annotations

import os
import sys
import textwrap
from pathlib import Path

import pytest

qgis_core = pytest.importorskip("qgis.core", reason="QGIS is not installed (run in the qgis/qgis image)")
from osgeo import gdal, ogr, osr  # noqa: E402  (ships with QGIS)

from helpers import make_repo  # noqa: E402

_PREFIX = os.environ.get("QGIS_PREFIX_PATH", "/usr")
sys.path.extend(p for p in (f"{_PREFIX}/share/qgis/python/plugins", "/usr/share/qgis/python/plugins",
                            "/usr/lib/qgis/python/plugins") if os.path.isdir(p) and p not in sys.path)

from qgis.core import (QgsApplication, QgsMultiBandColorRenderer, QgsPalettedRasterRenderer,  # noqa: E402
                       QgsProcessingException, QgsProject, QgsSingleBandGrayRenderer,
                       QgsSingleBandPseudoColorRenderer)

UTM = 32643
X0, Y0 = 560000.0, 1490000.0


@pytest.fixture(scope="session")
def qgis_app():
    app = QgsApplication.instance()
    if app is None:
        QgsApplication.setPrefixPath(_PREFIX, True)
        app = QgsApplication([], False)
        app.initQgis()
    from processing.core.Processing import Processing
    Processing.initialize()
    from yld_toolkit.provider import YLDProvider
    provider = YLDProvider()
    QgsApplication.processingRegistry().addProvider(provider)
    yield app
    QgsApplication.processingRegistry().removeProvider(provider)


# ----------------------------------------------------------------------------- fixture data
def _raster(path: Path, bands: int = 1, dtype=gdal.GDT_Float32, fill=None, size: int = 12):
    import numpy as np
    path.unlink(missing_ok=True)          # replace make_repo's placeholder
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(str(path), size, size, bands, dtype)
    ds.SetGeoTransform((X0, 40, 0, Y0 + size * 40, 0, -40))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(UTM)
    ds.SetProjection(srs.ExportToWkt())
    rng = np.random.default_rng(bands)
    for b in range(1, bands + 1):
        if fill is not None:
            arr = np.resize(np.array(fill), (size, size))
        else:
            arr = rng.random((size, size)) * (3000 if dtype == gdal.GDT_Int16 else 1)
        ds.GetRasterBand(b).WriteArray(arr)
    ds = None


def _gpkg(path: Path, layers: dict):
    """layers: name -> (ogr geometry type, [(wkt, name), ...])."""
    path.unlink(missing_ok=True)          # make_repo leaves an empty placeholder
    drv = ogr.GetDriverByName("GPKG")
    ds = drv.CreateDataSource(str(path))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(4326)
    srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    for name, (gtype, feats) in layers.items():
        lyr = ds.CreateLayer(name, srs, gtype)
        lyr.CreateField(ogr.FieldDefn("name", ogr.OFTString))
        for wkt, label in feats:
            f = ogr.Feature(lyr.GetLayerDefn())
            f.SetField("name", label)
            f.SetGeometry(ogr.CreateGeometryFromWkt(wkt))
            lyr.CreateFeature(f)
    ds = None


POLY = "POLYGON((75.2 13.35,75.35 13.35,75.35 13.5,75.2 13.5,75.2 13.35))"


@pytest.fixture
def real_repo(tmp_path):
    root = make_repo(tmp_path / "repo", dry_years=(2023, 2025))
    img = root / "sentinel2/data/imagery/sringeri"
    for f in img.rglob("*.tif"):
        n = f.name
        if n.startswith("s2_") and (n.endswith("_dry.tif") or n.endswith("_post.tif")):
            _raster(f, 10, gdal.GDT_Int16)
        elif n == "anc_dem.tif":
            _raster(f, 4)
        elif n.startswith("anc_s1"):
            _raster(f, 3 if n == "anc_s1_2025_dry.tif" else 4)   # seasonal composites carry RVI as band 4
        elif n.startswith("s3_syn"):
            _raster(f, 10)
        elif n in ("anc_hydro.tif", "anc_soil.tif"):
            _raster(f, 6 if n == "anc_hydro.tif" else 4)
        elif n.startswith(("landcover", "arecanut_confidence", "anc_worldcover")) or n.endswith("_decline.tif"):
            _raster(f, 1, gdal.GDT_Byte, fill=[1, 2, 3, 4] if "worldcover" not in n else [10, 20, 80])
        else:
            _raster(f)
    bnd = root / "sentinel2/data/boundaries"
    _gpkg(bnd / "admin_boundaries_sringeri.gpkg", {
        "taluk": (ogr.wkbPolygon, [(POLY, "Sringeri")]), "taluks": (ogr.wkbPolygon, [(POLY, "Sringeri")]),
        "district": (ogr.wkbPolygon, [(POLY, "Chikkamagaluru")])})
    _gpkg(bnd / "osm_sringeri.gpkg", {
        "roads": (ogr.wkbLineString, [("LINESTRING(75.2 13.4,75.3 13.45)", "road")]),
        "places": (ogr.wkbPoint, [("POINT(75.25 13.42)", "Sringeri")])})
    out = root / "outputs/sentinel2/sringeri"
    (out / "tables/labels.csv").write_text("point_id,lon,lat,class\nP1,75.25,13.4,Healthy\nP2,75.3,13.45,"
                                           "Suspected YLD\nP3,75.28,13.41,Renamed class\n")
    (out / "labelling/reference_points.csv").write_text("id,lon,lat,label,notes\nSRI001,75.25,13.4,,\n"
                                                        "SRI002,75.3,13.45,,\n")
    feat = root / "outputs/features/sringeri/tables"
    (feat / "hotspots_grid_100m.csv").write_text("row,col,x,y,hotspot\n1,1,520000,1480000,hot\n"
                                                  "1,2,520100,1480000,cold\n1,3,520200,1480000,not significant\n")
    (feat / "hotspots_points.csv").write_text("point_id,lon,lat,hotspot\nP1,75.25,13.4,hot\n")
    field = root / "outputs/fieldwork/sringeri"
    for f, pid in (("field_plan.csv", "SRIF001"), ("next_visits.csv", "SRIN001")):
        (field / f).write_text(f"point_id,lon,lat,yld_severity\n{pid},75.25,13.4,\n")
    (field / "field_labels.csv").write_text("point_id,lon,lat,yld_severity\nSRIF001,75.25,13.4,3\n")
    for month in ("2025-11", "2025-12"):
        t = root / f"outputs/monitoring/sringeri/{month}/tables"
        (t / "unit_status.csv").write_text("unit_id,lon,lat,pct_persistent\n1,75.25,13.4,12.5\n2,75.3,13.45,0\n")
        (t / "top_gardens.csv").write_text("rank,unit_id,lon,lat\n1,1,75.25,13.4\n")
    g = root / "outputs/gardens/sringeri/gardens.gpkg"
    g.unlink()
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(str(g))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(32643)
    lyr = ds.CreateLayer("gardens", srs, ogr.wkbMultiPolygon)
    lyr.CreateField(ogr.FieldDefn("priority_band", ogr.OFTString))
    for i, band in enumerate(("Top 10%", "Remaining 75%")):
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetField("priority_band", band)
        x = 520000 + 200 * i
        f.SetGeometry(ogr.CreateGeometryFromWkt(
            f"MULTIPOLYGON((({x} 1480000,{x + 100} 1480000,{x + 100} 1480100,{x} 1480100,{x} 1480000)))"))
        lyr.CreateFeature(f)
    ds = None
    comb = root / "outputs/combined/sringeri/tables"
    (comb / "final_fit_predictions.csv").write_text("point_id,lon,lat,RandomForest_prob_atrisk\nP1,75.25,13.4,0.1\n"
                                                    "P2,75.3,13.45,0.9\n")
    (root / "outputs/rainfall/analysis/rainfall_monthly_integration.csv").write_text(
        "date,location,rainfall\n2024-01-01,Sringeri,10\n2024-01-01,Sulya,20\n2024-02-01,Sringeri,5\n")
    return root


# ----------------------------------------------------------------------------- tests
def test_compat_enums_resolve(qgis_app):
    from yld_toolkit import compat
    for name in ("FOLDER", "FILE", "INTEGER", "NO_THREADING", "INTERPOLATED", "STATS_MIN", "STATS_MAX",
                 "FIXED_TEMPORAL_RANGE", "VECTOR_FIXED_TEMPORAL_RANGE"):
        assert getattr(compat, name) is not None, name
    assert compat.QAction is not None


def test_provider_lists_all_algorithms(qgis_app):
    reg = QgsApplication.processingRegistry()
    ids = {a.id() for a in reg.providerById("yld").algorithms()}
    assert ids == {"yld:run_pipeline", "yld:load_outputs", "yld:predict_combined", "yld:labelling_layer"}
    alg = reg.algorithmById("yld:run_pipeline")
    stage = next(p for p in alg.parameterDefinitions() if p.name() == "STAGE")
    from yld_toolkit import core
    assert stage.options() == core.STAGES


RENDERERS = {"landcover": QgsPalettedRasterRenderer, "confidence": QgsPalettedRasterRenderer,
             "decline": QgsPalettedRasterRenderer, "worldcover": QgsPalettedRasterRenderer,
             "risk": QgsSingleBandPseudoColorRenderer, "areca_prob": QgsSingleBandPseudoColorRenderer,
             "index_ndvi": QgsSingleBandPseudoColorRenderer, "index_ndre": QgsSingleBandPseudoColorRenderer,
             "index_ndmi": QgsSingleBandPseudoColorRenderer, "dem": QgsSingleBandPseudoColorRenderer,
             "slope": QgsSingleBandPseudoColorRenderer, "gray": QgsSingleBandGrayRenderer,
             "fcc": QgsMultiBandColorRenderer, "s1_fcc": QgsMultiBandColorRenderer,
             "s3_fcc": QgsMultiBandColorRenderer, "s1_db": QgsSingleBandGrayRenderer,
             "rvi": QgsSingleBandPseudoColorRenderer, "otci": QgsSingleBandPseudoColorRenderer,
             "lst": QgsSingleBandPseudoColorRenderer, "uncertainty": QgsSingleBandPseudoColorRenderer,
             "twi": QgsSingleBandPseudoColorRenderer, "hand": QgsSingleBandPseudoColorRenderer,
             "dist_stream": QgsSingleBandPseudoColorRenderer, "soil_clay": QgsSingleBandPseudoColorRenderer}
VECTOR_RENDERERS = {"yld_points": "categorizedSymbol", "combined_points": "graduatedSymbol", "taluk": "singleSymbol",
                    "taluks": "singleSymbol", "district": "singleSymbol", "roads": "singleSymbol",
                    "places": "singleSymbol", "reference": "singleSymbol", "hotspots": "categorizedSymbol",
                    "gardens": "categorizedSymbol", "field_plan": "singleSymbol", "next_visits": "singleSymbol",
                    "field_labels": "categorizedSymbol", "monitor": "graduatedSymbol", "monitor_top": "singleSymbol"}


def test_improvement_layers_open_where_they_should(qgis_app, real_repo):
    from yld_toolkit import core, styles
    specs = {s.name: s for s in core.discover_layers(real_repo, "sringeri")}
    grid = styles.open_layer(specs["dNDRE hot / cold spots (Gi*, 100 m cells, FDR)"])
    assert grid.crs().authid() == core.UTM_EPSG and grid.featureCount() == 2   # 'not significant' filtered out
    assert abs(grid.extent().xMinimum() - 520000) < 1
    styles.apply_style(grid, specs["dNDRE hot / cold spots (Gi*, 100 m cells, FDR)"])
    assert [c.value() for c in grid.renderer().categories()] == [v for v, _, _ in core.HOTSPOT_CLASSES]
    lab = styles.open_layer(specs["Field labels (visited)"])
    styles.apply_style(lab, specs["Field labels (visited)"])
    assert [c.value() for c in lab.renderer().categories()] == [0, 1, 2, 3, 4]
    assert next(lab.getFeatures())["yld_severity"] == 3      # typed as a number, so it matches a category


def test_every_layer_opens_and_gets_its_style(qgis_app, real_repo):
    from yld_toolkit import core, styles
    specs = core.discover_layers(real_repo, "sringeri", include_monthly=True)
    assert len(specs) >= 35
    for spec in specs:
        layer = styles.open_layer(spec)
        assert layer is not None, spec.name
        styles.apply_style(layer, spec)
        if spec.style in RENDERERS:
            assert isinstance(layer.renderer(), RENDERERS[spec.style]), spec.name
        elif spec.style in VECTOR_RENDERERS:
            assert layer.renderer().type() == VECTOR_RENDERERS[spec.style], spec.name
        if spec.temporal:
            assert layer.temporalProperties().isActive(), spec.name
    pal = styles.open_layer(next(s for s in specs if s.style == "confidence"))
    styles.apply_style(pal, next(s for s in specs if s.style == "confidence"))
    assert [c.color.name() for c in pal.renderer().classes()] == [c for _, _, c in core.CONFIDENCE_CLASSES]
    pts = next(s for s in specs if s.style == "yld_points")
    lyr = styles.open_layer(pts)
    styles.apply_style(lyr, pts)
    cats = lyr.renderer().categories()
    assert len(cats) == len(core.YLD_CLASSES) + 1 and cats[-1].label() == "Other"   # fallback category


def test_rainfall_table_is_filtered_per_taluk(qgis_app, real_repo):
    from yld_toolkit import core, styles
    spec = next(s for s in core.discover_layers(real_repo, "sringeri")
                if s.subset and s.name.startswith("Monthly rainfall"))
    layer = styles.open_layer(spec)
    assert layer.featureCount() == 2 and {f["location"] for f in layer.getFeatures()} == {"Sringeri"}


def test_load_outputs_builds_the_layer_tree(qgis_app, real_repo):
    import processing
    from yld_toolkit import core
    project = QgsProject.instance()
    project.clear()
    res = processing.run("yld:load_outputs", {"REPO": str(real_repo), "AOI": 0, "EXTRAS": True, "MONTHLY": True,
                                              "REPLACE": True})
    specs = core.discover_layers(real_repo, "sringeri", include_monthly=True)
    assert res["LOADED"] == len(specs) == len(project.mapLayers())
    top = project.layerTreeRoot().findGroup("YLD - Sringeri")
    groups = [g.name() for g in top.children()]
    assert groups == [g for g in core.GROUPS if any(s.group == g for s in specs)]
    for name in core.MONTHLY_GROUPS:
        assert not top.findGroup(name).itemVisibilityChecked()
    # loading again with REPLACE does not duplicate the group or the layers
    processing.run("yld:load_outputs", {"REPO": str(real_repo), "AOI": 0, "EXTRAS": True, "MONTHLY": True,
                                        "REPLACE": True})
    assert len(project.mapLayers()) == len(specs)
    assert [c.name() for c in project.layerTreeRoot().children()].count("YLD - Sringeri") == 1
    project.clear()


def test_labelling_layer_is_editable_with_a_class_drop_down(qgis_app, real_repo):
    import processing
    from yld_toolkit import core
    QgsProject.instance().clear()
    res = processing.run("yld:labelling_layer", {"REPO": str(real_repo), "AOI": 0})
    gpkg = Path(res["GPKG"])
    assert gpkg == core.reference_gpkg(real_repo, "sringeri") and gpkg.exists()
    layer = next(iter(QgsProject.instance().mapLayers().values()))
    idx = layer.fields().indexOf("label")
    assert layer.fields().field(idx).typeName().lower() in ("string", "text", "varchar")
    setup = layer.editorWidgetSetup(idx)
    assert setup.type() == "ValueMap"
    assert [list(d)[0] for d in setup.config()["map"]] == core.REFERENCE_LABELS
    assert layer.featureCount() == 2
    # a second run keeps the existing file (labels are never overwritten)
    mtime = gpkg.stat().st_mtime
    processing.run("yld:labelling_layer", {"REPO": str(real_repo), "AOI": 0})
    assert gpkg.stat().st_mtime == mtime
    # discovery now offers the editable GeoPackage instead of the CSV
    assert any(s.editable for s in core.discover_layers(real_repo, "sringeri"))
    QgsProject.instance().clear()


def _fake_runner(repo: Path, code: int):
    (repo / "pipeline/run_pipeline.py").write_text(textwrap.dedent(f"""
        import sys
        print("args", " ".join(sys.argv[1:]))
        print("ünïcode ok")
        sys.exit({code})
    """))


def test_run_pipeline_streams_and_reports_exit_codes(qgis_app, real_repo):
    import processing
    from qgis.core import QgsProcessingFeedback
    _fake_runner(real_repo, 0)
    lines = []

    class Feedback(QgsProcessingFeedback):
        def pushConsoleInfo(self, info):
            lines.append(info)

    res = processing.run("yld:run_pipeline", {"REPO": str(real_repo), "STAGE": 3, "AOI": 1, "STEPS": "train",
                                              "RAINFALL_FEATURES": True, "REPEATS": 2, "EXPERIMENTS": True,
                                              "PYTHON": sys.executable}, feedback=Feedback())
    assert res["EXIT_CODE"] == 0
    assert any("--stage combined" in ln and "--combined-repeats 2" in ln and "--experiments" in ln for ln in lines)
    assert "ünïcode ok" in lines
    _fake_runner(real_repo, 2)
    with pytest.raises(QgsProcessingException, match="code 2"):
        processing.run("yld:run_pipeline", {"REPO": str(real_repo), "STAGE": 1, "PYTHON": sys.executable})


def test_predict_combined_requires_the_bundle(qgis_app, real_repo, tmp_path):
    import processing
    (real_repo / "outputs/combined/sringeri/models/combined_model.joblib").unlink()
    pts = tmp_path / "pts.csv"
    pts.write_text("point_id\n")
    with pytest.raises(QgsProcessingException, match="Combined model not found"):
        processing.run("yld:predict_combined", {"REPO": str(real_repo), "POINTS": str(pts),
                                                "OUTPUT": str(tmp_path / "o.csv"), "LOAD": False})


def test_plugin_class_loads_and_unloads_with_a_mocked_iface(qgis_app):
    mocked = pytest.importorskip("qgis.testing.mocked")
    import yld_toolkit
    plugin = yld_toolkit.classFactory(mocked.get_iface())
    plugin.initGui()
    plugin.initProcessing()                       # second call must not register twice
    assert len(plugin.actions) == 4
    plugin.unload()
    assert plugin.actions == [] and plugin.provider is None
    reg = QgsApplication.processingRegistry()
    if reg.providerById("yld") is None:   # removal is by id, so restore the session provider for later tests
        from yld_toolkit.provider import YLDProvider
        reg.addProvider(YLDProvider())
