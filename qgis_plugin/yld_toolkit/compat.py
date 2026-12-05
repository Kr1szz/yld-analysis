"""Enums and classes whose names differ between QGIS 3.22-3.34, 3.36+ and QGIS 4 (Qt6).

QGIS 3.36 moved most enums to the scoped ``Qgis.*`` namespace and QGIS 4 removes the old
unscoped aliases, so every lookup tries the new name first and falls back to the old one.
"""
from __future__ import annotations

from qgis.core import (Qgis, QgsColorRampShader, QgsProcessingAlgorithm, QgsProcessingParameterFile,
                       QgsProcessingParameterNumber,
                       QgsRasterBandStats, QgsRasterLayerTemporalProperties, QgsVectorLayerTemporalProperties)

try:  # Qt6 moved QAction to QtGui
    from qgis.PyQt.QtGui import QAction  # noqa: F401
except ImportError:  # Qt5
    from qgis.PyQt.QtWidgets import QAction  # noqa: F401


def _pick(new_scope: str, new_name: str, old_owner, old_name: str):
    scope = getattr(Qgis, new_scope, None)
    if scope is not None and hasattr(scope, new_name):
        return getattr(scope, new_name)
    return getattr(old_owner, old_name)


FOLDER = _pick("ProcessingFileParameterBehavior", "Folder", QgsProcessingParameterFile, "Folder")
FILE = _pick("ProcessingFileParameterBehavior", "File", QgsProcessingParameterFile, "File")
INTEGER = _pick("ProcessingNumberParameterType", "Integer", QgsProcessingParameterNumber, "Integer")
NO_THREADING = _pick("ProcessingAlgorithmFlag", "NoThreading", QgsProcessingAlgorithm, "FlagNoThreading")
INTERPOLATED = _pick("ShaderInterpolationMethod", "Linear", QgsColorRampShader, "Interpolated")
STATS_MIN = _pick("RasterBandStatistic", "Min", QgsRasterBandStats, "Min")
STATS_MAX = _pick("RasterBandStatistic", "Max", QgsRasterBandStats, "Max")
FIXED_TEMPORAL_RANGE = _pick("RasterTemporalMode", "FixedTemporalRange", QgsRasterLayerTemporalProperties,
                             "ModeFixedTemporalRange")
VECTOR_FIXED_TEMPORAL_RANGE = _pick("VectorTemporalMode", "FixedTemporalRange", QgsVectorLayerTemporalProperties,
                                    "ModeFixedTemporalRange")
