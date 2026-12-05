"""The QField project builder (sentinel2/scripts/qfield_project.py) inside QGIS: form widgets and relative paths."""
import importlib.util
import sqlite3
from pathlib import Path

import pytest

qgis_core = pytest.importorskip("qgis.core")
REPO = Path(__file__).resolve().parents[2]


def _gpkg(path: Path):
    from qgis.core import QgsField, QgsFields, QgsVectorFileWriter, QgsWkbTypes, QgsCoordinateReferenceSystem, \
        QgsCoordinateTransformContext, QgsFeature, QgsGeometry, QgsPointXY
    try:
        from qgis.PyQt.QtCore import QMetaType
        T = {"s": QMetaType.Type.QString, "i": QMetaType.Type.Int, "d": QMetaType.Type.Double}
    except ImportError:  # QGIS 3 / Qt5
        from qgis.PyQt.QtCore import QVariant
        T = {"s": QVariant.String, "i": QVariant.Int, "d": QVariant.Double}
    fields = QgsFields()
    for n, t in (("point_id", "s"), ("plan", "s"), ("lon", "d"), ("lat", "d"), ("visit_date", "s"),
                 ("yld_severity", "i"), ("garden_area_ha", "d"), ("drainage", "s"), ("surveyor", "s"),
                 ("photo_ref", "s"), ("notes", "s")):
        fields.append(QgsField(n, T[t]))
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName, opts.layerName = "GPKG", "field_plan"
    w = QgsVectorFileWriter.create(str(path), fields, QgsWkbTypes.Point, QgsCoordinateReferenceSystem("EPSG:4326"),
                                   QgsCoordinateTransformContext(), opts)
    f = QgsFeature(fields)
    f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(75.2, 13.4)))
    f.setAttributes(["P1", "stratified", 75.2, 13.4, None, None, None, None, None, None, None])
    w.addFeature(f)
    del w


def test_project_has_the_form_and_relative_paths(tmp_path):
    spec = importlib.util.spec_from_file_location("qfield_project", REPO / "sentinel2" / "scripts" / "qfield_project.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    gpkg, qgs = tmp_path / "f.gpkg", tmp_path / "f.qgs"
    _gpkg(gpkg)
    from qgis.core import QgsProject
    mod.configure_form  # noqa: B018  (exists)
    p = QgsProject.instance()
    p.clear()
    from qgis.core import QgsVectorLayer
    pl = QgsVectorLayer(f"{gpkg}|layername=field_plan", "Field visits (edit)", "ogr")
    assert pl.isValid()
    mod.configure_form(pl)
    mod.style_points(pl)
    p.addMapLayer(pl)
    p.writeEntryBool("Paths", "/Absolute", False)
    assert p.write(str(qgs))
    p.clear()
    assert p.read(str(qgs))
    lay = [l for l in p.mapLayers().values() if l.name() == "Field visits (edit)"][0]
    idx = lay.fields().indexOf
    assert lay.editorWidgetSetup(idx("yld_severity")).type() == "ValueMap"
    assert lay.editorWidgetSetup(idx("photo_ref")).type() == "ExternalResource"
    assert lay.editFormConfig().readOnly(idx("point_id"))
    assert "./f.gpkg" in qgs.read_text()
    p.clear()
