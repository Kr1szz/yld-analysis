"""Processing provider that groups the YLD algorithms under 'YLD Toolkit' in the toolbox."""
from __future__ import annotations

from pathlib import Path

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtGui import QIcon

from .algorithms import (LabellingLayerAlgorithm, LoadOutputsAlgorithm, PredictCombinedAlgorithm,
                         RunPipelineAlgorithm)

ICON = str(Path(__file__).with_name("icon.png"))


class YLDProvider(QgsProcessingProvider):
    def id(self):
        return "yld"

    def name(self):
        return "YLD Toolkit"

    def icon(self):
        return QIcon(ICON)

    def loadAlgorithms(self):
        self.addAlgorithm(RunPipelineAlgorithm())
        self.addAlgorithm(LoadOutputsAlgorithm())
        self.addAlgorithm(PredictCombinedAlgorithm())
        self.addAlgorithm(LabellingLayerAlgorithm())
