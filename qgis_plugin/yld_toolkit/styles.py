"""Open and style the pipeline layers in QGIS (palettes match the pipeline's PNG maps)."""
from __future__ import annotations

import math

from qgis.core import (QgsCategorizedSymbolRenderer, QgsColorRampShader, QgsContrastEnhancement, QgsDateTimeRange,
                       QgsEditorWidgetSetup, QgsFillSymbol, QgsGradientColorRamp, QgsGraduatedSymbolRenderer,
                       QgsLineSymbol, QgsMarkerSymbol, QgsMultiBandColorRenderer, QgsPalettedRasterRenderer,
                       QgsPalLayerSettings, QgsRasterLayer, QgsRasterShader, QgsRectangle, QgsRendererCategory,
                       QgsRendererRange, QgsSingleBandGrayRenderer, QgsSingleBandPseudoColorRenderer,
                       QgsSingleSymbolRenderer, QgsTextBufferSettings, QgsTextFormat, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling)
from qgis.PyQt.QtCore import QDate, QDateTime, QTime
from qgis.PyQt.QtGui import QColor, QFont

from . import compat, core

# value ranges for continuous rasters (others use a 2-98 % cumulative cut of the data)
INDEX_RANGES = {f"index_{ix.lower()}": rng for ix, (_, rng) in core.INDEX_STYLES.items()}


def open_layer(spec: core.LayerSpec):
    """Create (but do not add) the QGIS layer for a LayerSpec; returns None if it is invalid."""
    if spec.kind == "raster":
        layer = QgsRasterLayer(str(spec.path), spec.name, "gdal")
    elif spec.kind == "vector":
        uri = str(spec.path) + (f"|layername={spec.sublayer}" if spec.sublayer else "")
        layer = QgsVectorLayer(uri, spec.name, "ogr")
    elif spec.kind == "points_csv":
        x, y, crs = spec.xy
        layer = QgsVectorLayer(core.csv_points_uri(spec.path, x, y, crs), spec.name, "delimitedtext")
    elif spec.kind == "table_csv":
        layer = QgsVectorLayer(core.csv_table_uri(spec.path), spec.name, "delimitedtext")
    else:
        raise ValueError(f"unknown layer kind {spec.kind!r}")
    if not layer.isValid():
        return None
    if spec.subset and not layer.setSubsetString(spec.subset):
        return None
    return layer


def apply_style(layer, spec: core.LayerSpec) -> None:
    fn = _STYLES.get(spec.style)
    if fn is not None:
        fn(layer, spec)
    if spec.temporal:
        apply_temporal(layer, *spec.temporal)
    if spec.editable and spec.sublayer == "reference_points":
        set_label_value_map(layer)
    layer.triggerRepaint()


def apply_temporal(layer, start_iso: str, end_iso: str) -> None:
    """Show the layer only for [start, end) in the Temporal Controller (monthly rasters)."""
    props = layer.temporalProperties()
    props.setMode(compat.VECTOR_FIXED_TEMPORAL_RANGE if isinstance(layer, QgsVectorLayer)
                  else compat.FIXED_TEMPORAL_RANGE)
    props.setFixedTemporalRange(QgsDateTimeRange(_qdt(start_iso), _qdt(end_iso), True, False))
    props.setIsActive(True)


def _qdt(iso: str):
    y, m, d = (int(v) for v in iso[:10].split("-"))
    return QDateTime(QDate(y, m, d), QTime(0, 0))


def set_label_value_map(layer) -> None:
    """Drop-down of the four reference classes on the 'label' field (what labelkit.read_reference accepts)."""
    idx = layer.fields().indexOf("label")
    if idx < 0:
        return
    layer.setEditorWidgetSetup(idx, QgsEditorWidgetSetup(
        "ValueMap", {"map": [{name: name} for name in core.REFERENCE_LABELS]}))


# ------------------------------------------------------------------ rasters
def _paletted(classes):
    def style(layer, spec):
        cls = [QgsPalettedRasterRenderer.Class(v, QColor(c), label) for v, label, c in classes]
        layer.setRenderer(QgsPalettedRasterRenderer(layer.dataProvider(), spec.band, cls))
    return style


def _cut(layer, band, lo=0.02, hi=0.98):
    """2-98 % cumulative cut, falling back to min/max; (0, 1) if the band has no valid data at all."""
    vmin = vmax = float("nan")
    try:
        vmin, vmax = layer.dataProvider().cumulativeCut(band, lo, hi, QgsRectangle(), 250000)
    except Exception:  # noqa: BLE001 - provider without histogram support
        pass
    if not (math.isfinite(vmin) and math.isfinite(vmax)) or vmin >= vmax:
        stats = layer.dataProvider().bandStatistics(band, compat.STATS_MIN | compat.STATS_MAX)
        vmin, vmax = stats.minimumValue, stats.maximumValue
    if not (math.isfinite(vmin) and math.isfinite(vmax)) or vmin >= vmax:
        return 0.0, 1.0
    return vmin, vmax


def _pseudocolor(colors, vrange=None):
    def style(layer, spec):
        vmin, vmax = vrange or INDEX_RANGES.get(spec.style) or _cut(layer, spec.band)
        n = len(colors) - 1
        items = [QgsColorRampShader.ColorRampItem(vmin + (vmax - vmin) * i / n, QColor(c),
                                                  f"{vmin + (vmax - vmin) * i / n:.2f}") for i, c in enumerate(colors)]
        ramp = QgsColorRampShader(vmin, vmax)
        ramp.setColorRampType(compat.INTERPOLATED)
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
    """Three-band composite with a 2-98 % stretch per band. Default: the Sentinel-2 false colour composite
    R = B08 (NIR), G = B04 (red), B = B03 (green); ``spec.rgb`` selects other bands (SAR or Sentinel-3 FCC)."""
    bands = list(spec.rgb) if spec.rgb else [core.S2_BAND_INDEX["B08"], core.S2_BAND_INDEX["B04"],
                                             core.S2_BAND_INDEX["B03"]]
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
# Each style sets a fresh renderer instead of editing layer.renderer(), which is not always single-symbol.
def _single(layer, symbol):
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))


def _outline(color, width, dashed=False):
    def style(layer, spec):
        _single(layer, QgsFillSymbol.createSimple({"color": "0,0,0,0", "outline_color": color,
                                                   "outline_width": str(width),
                                                   "outline_style": "dash" if dashed else "solid"}))
    return style


def _roads(layer, spec):
    _single(layer, QgsLineSymbol.createSimple({"color": "#7a7a7a", "width": "0.35"}))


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
    _single(layer, QgsMarkerSymbol.createSimple({"name": "circle", "color": "#111111", "size": "1.6"}))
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
    # anything else (a renamed class, an empty cell) stays visible as a grey "other" point
    cats.append(QgsRendererCategory(None, QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "#cccccc", "outline_color": "white", "size": "2.0"}), "Other"))
    layer.setRenderer(QgsCategorizedSymbolRenderer("class", cats))


def _reference(layer, spec):
    _single(layer, QgsMarkerSymbol.createSimple({"name": "cross2", "color": "#d40000", "size": "2.4"}))


def _combined_points(layer, spec):
    """Fused-model points graded by Random Forest P(At-risk) on the risk ramp (five equal 0.2 bins)."""
    field = "RandomForest_prob_atrisk"
    if layer.fields().indexOf(field) < 0:
        return
    ranges = []
    for i, color in enumerate(core.RISK_RAMP):
        lo, hi = i / len(core.RISK_RAMP), (i + 1) / len(core.RISK_RAMP)
        sym = QgsMarkerSymbol.createSimple({"name": "circle", "color": color, "outline_color": "#333333",
                                            "size": "2.8"})
        ranges.append(QgsRendererRange(lo, hi, sym, f"{lo:.1f} - {hi:.1f}"))
    renderer = QgsGraduatedSymbolRenderer(field, ranges)
    renderer.setSourceColorRamp(QgsGradientColorRamp(QColor(core.RISK_RAMP[0]), QColor(core.RISK_RAMP[-1])))
    layer.setRenderer(renderer)


def _categorized(field, classes, shape="circle", size="2.4", outline="#333333"):
    """classes: (value, colour, label). A field the layer lacks leaves QGIS's default renderer."""
    def style(layer, spec):
        if layer.fields().indexOf(field) < 0:
            return
        cats = [QgsRendererCategory(v, QgsMarkerSymbol.createSimple(
            {"name": shape, "color": c, "outline_color": outline, "size": size}), label) for v, c, label in classes]
        layer.setRenderer(QgsCategorizedSymbolRenderer(field, cats))
    return style


def _gardens(layer, spec):
    if layer.fields().indexOf("priority_band") < 0:      # Sulya: shape only, no risk model
        _outline("#606060", 0.15)(layer, spec)
        return
    cats = [QgsRendererCategory(b, QgsFillSymbol.createSimple({"color": c, "outline_color": "#606060",
                                                               "outline_width": "0.1"}), b)
            for b, c in core.PRIORITY_BAND_CLASSES]
    layer.setRenderer(QgsCategorizedSymbolRenderer("priority_band", cats))


def _marker(shape, color, size, outline="#000000"):
    def style(layer, spec):
        _single(layer, QgsMarkerSymbol.createSimple({"name": shape, "color": color, "outline_color": outline,
                                                     "size": str(size), "outline_width": "0.4"}))
    return style


def _monitor(layer, spec):
    field = "pct_persistent"
    if layer.fields().indexOf(field) < 0:
        return
    ranges = [QgsRendererRange(lo, hi, QgsMarkerSymbol.createSimple(
        {"name": "square", "color": c, "outline_color": "#555555", "size": "1.6", "outline_width": "0.1"}),
        f"{lo:g} - {min(hi, 100):g} %") for lo, hi, c in core.MONITOR_BINS]
    layer.setRenderer(QgsGraduatedSymbolRenderer(field, ranges))


_STYLES = {
    "landcover": _paletted(core.LANDCOVER_CLASSES),
    "confidence": _paletted(core.CONFIDENCE_CLASSES),
    "decline": _paletted(core.DECLINE_CLASSES),
    "worldcover": _paletted(core.WORLDCOVER_CLASSES),
    "risk": _pseudocolor(core.RISK_RAMP, (0.0, 1.0)),
    "areca_prob": _pseudocolor(core.ARECA_RAMP, (0.0, 1.0)),
    **{f"index_{ix.lower()}": _pseudocolor(ramp, rng) for ix, (ramp, rng) in core.INDEX_STYLES.items()},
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
    "combined_points": _combined_points,
    # multi-sensor extension (ramps match the PNG maps)
    "s1_fcc": _fcc,
    "s3_fcc": _fcc,
    "s1_db": _gray,
    "rvi": _pseudocolor(core.GREENS),
    "otci": _pseudocolor(core.GREENS),
    "lst": _pseudocolor(core.ORANGES),
    # Improvements round
    "uncertainty": _pseudocolor(core.BLUES),
    "hotspots": _categorized("hotspot", core.HOTSPOT_CLASSES, "square", "1.4", "0,0,0,0"),
    "gardens": _gardens,
    "field_plan": _marker("circle", "#ffffff", 3.0),
    "next_visits": _marker("diamond", "#ffd700", 3.4),
    "field_labels": _categorized("yld_severity", [(v, c, lab) for v, lab, c in core.SEVERITY_CLASSES], "circle",
                                 "3.0", "#000000"),
    "monitor": _monitor,
    "monitor_top": _marker("star", "#7a1d1d", 4.0, "#ffffff"),
    "twi": _pseudocolor(core.BLUES),
    "hand": _pseudocolor(["#08306b", "#4a98c9", "#d0e1f2", "#fff5eb", "#fdbe85", "#d94701"]),
    "dist_stream": _pseudocolor(list(reversed(core.BLUES))),
    "soil_clay": _pseudocolor(core.ORANGES),
}
