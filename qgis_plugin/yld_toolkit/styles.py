"""Open and style the pipeline layers in QGIS (palettes match the pipeline's PNG maps)."""
from __future__ import annotations

from qgis.core import (QgsCategorizedSymbolRenderer, QgsColorRampShader, QgsContrastEnhancement,
                       QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsMultiBandColorRenderer,
                       QgsPalettedRasterRenderer, QgsPalLayerSettings, QgsRasterBandStats, QgsRasterLayer,
                       QgsRasterShader, QgsRectangle, QgsRendererCategory, QgsSingleBandGrayRenderer,
                       QgsSingleBandPseudoColorRenderer, QgsTextBufferSettings, QgsTextFormat, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling)
from qgis.PyQt.QtGui import QColor, QFont

from . import core

# value ranges for continuous rasters (None = 2-98 % cumulative cut of the data)
INDEX_RANGES = {"index_ndvi": (0.2, 0.9), "index_ndre": (0.1, 0.6), "index_ndmi": (-0.1, 0.5)}


def open_layer(spec: core.LayerSpec):
    """Create (but do not add) the QGIS layer for a LayerSpec; returns None if it is invalid."""
    if spec.kind == "raster":
        layer = QgsRasterLayer(str(spec.path), spec.name, "gdal")
    elif spec.kind == "vector":
        uri = str(spec.path) + (f"|layername={spec.sublayer}" if spec.sublayer else "")
        layer = QgsVectorLayer(uri, spec.name, "ogr")
    elif spec.kind == "points_csv":
        layer = QgsVectorLayer(core.csv_points_uri(spec.path), spec.name, "delimitedtext")
    elif spec.kind == "table_csv":
        layer = QgsVectorLayer(core.csv_table_uri(spec.path), spec.name, "delimitedtext")
    else:
        raise ValueError(f"unknown layer kind {spec.kind!r}")
    return layer if layer.isValid() else None


def apply_style(layer, spec: core.LayerSpec) -> None:
    fn = _STYLES.get(spec.style)
    if fn is not None:
        fn(layer, spec)
        layer.triggerRepaint()


# ------------------------------------------------------------------ rasters
def _paletted(classes):
    def style(layer, spec):
        cls = [QgsPalettedRasterRenderer.Class(v, QColor(c), label) for v, label, c in classes]
        layer.setRenderer(QgsPalettedRasterRenderer(layer.dataProvider(), spec.band, cls))
    return style


def _cut(layer, band, lo=0.02, hi=0.98):
    try:
        vmin, vmax = layer.dataProvider().cumulativeCut(band, lo, hi, QgsRectangle(), 250000)
    except Exception:  # noqa: BLE001 - fall back to full statistics
        stats = layer.dataProvider().bandStatistics(band, QgsRasterBandStats.Min | QgsRasterBandStats.Max)
        vmin, vmax = stats.minimumValue, stats.maximumValue
    return vmin, vmax


def _pseudocolor(colors, vrange=None):
    def style(layer, spec):
        vmin, vmax = vrange or INDEX_RANGES.get(spec.style) or _cut(layer, spec.band)
        n = len(colors) - 1
        items = [QgsColorRampShader.ColorRampItem(vmin + (vmax - vmin) * i / n, QColor(c),
                                                  f"{vmin + (vmax - vmin) * i / n:.2f}") for i, c in enumerate(colors)]
        ramp = QgsColorRampShader(vmin, vmax)
        ramp.setColorRampType(QgsColorRampShader.Interpolated)
        ramp.setColorRampItemList(items)
        shader = QgsRasterShader()
        shader.setRasterShaderFunction(ramp)
        layer.setRenderer(QgsSingleBandPseudoColorRenderer(layer.dataProvider(), spec.band, shader))
    return style


def _gray(layer, spec):
    renderer = QgsSingleBandGrayRenderer(layer.dataProvider(), spec.band)
    vmin, vmax = _cut(layer, spec.band)
    ce = QgsContrastEnhancement(layer.dataProvider().dataType(spec.band))
    ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
    ce.setMinimumValue(vmin)
    ce.setMaximumValue(vmax)
    renderer.setContrastEnhancement(ce)
    layer.setRenderer(renderer)


def _fcc(layer, spec):
    """Standard false colour composite: R = B08 (NIR), G = B04 (red), B = B03 (green)."""
    bands = [core.S2_BAND_INDEX["B08"], core.S2_BAND_INDEX["B04"], core.S2_BAND_INDEX["B03"]]
    renderer = QgsMultiBandColorRenderer(layer.dataProvider(), *bands)
    setters = (renderer.setRedContrastEnhancement, renderer.setGreenContrastEnhancement,
               renderer.setBlueContrastEnhancement)
    for band, setter in zip(bands, setters):
        vmin, vmax = _cut(layer, band)
        ce = QgsContrastEnhancement(layer.dataProvider().dataType(band))
        ce.setContrastEnhancementAlgorithm(QgsContrastEnhancement.StretchToMinimumMaximum)
        ce.setMinimumValue(vmin)
        ce.setMaximumValue(vmax)
        setter(ce)
    layer.setRenderer(renderer)


# ------------------------------------------------------------------ vectors
def _outline(color, width, dashed=False):
    def style(layer, spec):
        sym = QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": color, "outline_width": str(width),
                                          "outline_style": "dash" if dashed else "solid"})
        layer.renderer().setSymbol(sym)
    return style


def _roads(layer, spec):
    layer.renderer().setSymbol(QgsLineSymbol.createSimple({"color": "#7a7a7a", "width": "0.35"}))


def _labels(layer, field, size=9):
    settings = QgsPalLayerSettings()
    settings.fieldName = field
    fmt = QgsTextFormat()
    fmt.setFont(QFont("Sans Serif"))
    fmt.setSize(size)
    buf = QgsTextBufferSettings()
    buf.setEnabled(True)
    buf.setSize(0.8)
    buf.setColor(QColor("white"))
    fmt.setBuffer(buf)
    settings.setFormat(fmt)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)


def _places(layer, spec):
    layer.renderer().setSymbol(QgsMarkerSymbol.createSimple({"name": "circle", "color": "#111111", "size": "1.6"}))
    if layer.fields().indexOf("name") >= 0:
        _labels(layer, "name")


def _taluks(layer, spec):
    _outline("#6f6e69", 0.35)(layer, spec)
    if layer.fields().indexOf("name") >= 0:
        _labels(layer, "name", 8)


def _yld_points(layer, spec):
    cats = []
    for value, color in core.YLD_CLASSES:
        sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": color, "outline_color": "white", "size": "2.6"})
        cats.append(QgsRendererCategory(value, sym, value))
    layer.setRenderer(QgsCategorizedSymbolRenderer("class", cats))


def _reference(layer, spec):
    layer.renderer().setSymbol(QgsMarkerSymbol.createSimple({"name": "cross2", "color": "#d40000", "size": "2.4"}))


_STYLES = {
    "landcover": _paletted(core.LANDCOVER_CLASSES),
    "confidence": _paletted(core.CONFIDENCE_CLASSES),
    "worldcover": _paletted(core.WORLDCOVER_CLASSES),
    "risk": _pseudocolor(core.RISK_RAMP, (0.0, 1.0)),
    "areca_prob": _pseudocolor(core.ARECA_RAMP, (0.0, 1.0)),
    "index_ndvi": _pseudocolor(core.INDEX_RAMP),
    "index_ndre": _pseudocolor(core.INDEX_RAMP),
    "index_ndmi": _pseudocolor(core.INDEX_RAMP),
    "dem": _pseudocolor(["#1a9850", "#a6d96a", "#fee08b", "#d9a066", "#8c5a3c", "#f5f5f5"]),
    "slope": _pseudocolor(["#ffffcc", "#fd8d3c", "#800026"], (0.0, 40.0)),
    "gray": _gray,
    "fcc": _fcc,
    "taluk": _outline("#111111", 0.9),
    "taluks": _taluks,
    "district": _outline("#444444", 0.6, dashed=True),
    "roads": _roads,
    "places": _places,
    "yld_points": _yld_points,
    "reference": _reference,
}
