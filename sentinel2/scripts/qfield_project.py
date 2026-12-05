"""Build the QField project for a field GeoPackage. Runs inside QGIS's Python (see s2yld/qfield.py):

    QGIS_PREFIX_PATH=/opt/qgis-git QT_QPA_PLATFORM=offscreen PYTHONPATH=/opt/qgis-git/share/qgis/python \\
        .venv-qgis/bin/python sentinel2/scripts/qfield_project.py <gpkg> <out.qgs> <taluk name>
"""
from __future__ import annotations

import sys
from pathlib import Path

SEVERITY = {0: "0 none", 1: "1 slight yellowing of the outer whorl", 2: "2 moderate", 3: "3 severe",
            4: "4 crown reduction / dead"}
DRAINAGE = ("good", "moderate", "poor")
BAND_COLORS = {"Top 10%": "#b2182b", "Next 15%": "#ef8a62", "Remaining 75%": "#d9d9d9", "not ranked": "#f0f0f0"}
BASEMAPS = {
    "OpenStreetMap": "type=xyz&url=https://tile.openstreetmap.org/{z}/{x}/{y}.png&zmax=19&zmin=0",
    "Esri World Imagery": "type=xyz&url=https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/"
                          "tile/{z}/{y}/{x}&zmax=19&zmin=0",
}


def configure_form(layer):
    from qgis.core import QgsDefaultValue, QgsEditorWidgetSetup, QgsFieldConstraints
    idx = layer.fields().indexOf
    layer.setEditorWidgetSetup(idx("yld_severity"), QgsEditorWidgetSetup(
        "ValueMap", {"map": [{label: str(v)} for v, label in SEVERITY.items()]}))
    layer.setEditorWidgetSetup(idx("drainage"), QgsEditorWidgetSetup(
        "ValueMap", {"map": [{d: d} for d in DRAINAGE]}))
    layer.setEditorWidgetSetup(idx("visit_date"), QgsEditorWidgetSetup(
        "DateTime", {"field_format": "yyyy-MM-dd", "display_format": "yyyy-MM-dd", "calendar_popup": True,
                     "allow_null": True}))
    layer.setDefaultValueDefinition(idx("visit_date"), QgsDefaultValue("format_date(now(), 'yyyy-MM-dd')", False))
    layer.setEditorWidgetSetup(idx("photo_ref"), QgsEditorWidgetSetup(
        "ExternalResource", {"DocumentViewer": 1, "RelativeStorage": 1, "StorageMode": 0, "DefaultRoot": "DCIM",
                             "FileWidget": True, "FileWidgetButton": True}))
    layer.setConstraintExpression(idx("yld_severity"),
                                  '"yld_severity" IS NULL OR ("yld_severity" >= 0 AND "yld_severity" <= 4)',
                                  "severity is 0-4")
    layer.setFieldConstraint(idx("yld_severity"), QgsFieldConstraints.ConstraintExpression)
    cfg = layer.editFormConfig()
    for f in ("point_id", "plan", "lon", "lat"):
        cfg.setReadOnly(idx(f), True)
    layer.setEditFormConfig(cfg)
    for f, alias in (("yld_severity", "YLD severity (0-4)"), ("garden_area_ha", "Garden area (ha)"),
                     ("photo_ref", "Photo"), ("visit_date", "Visit date")):
        layer.setFieldAlias(idx(f), alias)


def style_points(layer):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsMarkerSymbol, QgsRendererCategory
    cats = []
    for value, fill, label in (("to visit", "#ffffff", "To visit"), ("visited", "#2a78d6", "Visited")):
        sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": fill, "outline_color": "#000000",
                                            "size": "3.2", "outline_width": "0.5"})
        cats.append(QgsRendererCategory(value, sym, label))
    layer.setRenderer(QgsCategorizedSymbolRenderer(
        "CASE WHEN \"yld_severity\" IS NULL THEN 'to visit' ELSE 'visited' END", cats))


def style_gardens(layer):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory
    cats = [QgsRendererCategory(band, QgsFillSymbol.createSimple({"color": col, "outline_color": "#606060",
                                                                    "outline_width": "0.1"}), band)
            for band, col in BAND_COLORS.items()]
    layer.setRenderer(QgsCategorizedSymbolRenderer("priority_band", cats))
    layer.setOpacity(0.75)


def build(gpkg: Path, qgs: Path, taluk: str) -> Path:
    from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsProject, QgsRasterLayer, QgsVectorLayer
    app = QgsApplication([], False)
    app.initQgis()
    try:
        proj = QgsProject.instance()
        proj.clear()
        proj.setTitle(f"YLD field visits, {taluk}")
        proj.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
        for name, uri in reversed(list(BASEMAPS.items())):
            rl = QgsRasterLayer(uri, name, "wms")
            proj.addMapLayer(rl)
        gl = QgsVectorLayer(f"{gpkg}|layername=gardens", "Gardens by priority", "ogr")
        if gl.isValid():
            style_gardens(gl)
            proj.addMapLayer(gl)
        pl = QgsVectorLayer(f"{gpkg}|layername=field_plan", "Field visits (edit)", "ogr")
        if not pl.isValid():
            raise RuntimeError(f"field_plan layer not readable in {gpkg}")
        configure_form(pl)
        style_points(pl)
        proj.addMapLayer(pl)
        proj.writeEntryBool("Paths", "/Absolute", False)
        if not proj.write(str(qgs)):
            raise RuntimeError(f"could not write {qgs}")
        return qgs
    finally:
        app.exitQgis()


if __name__ == "__main__":
    print(build(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3] if len(sys.argv) > 3 else ""))
