"""Plugin entry: registers the Processing provider and adds a 'YLD Toolkit' menu and toolbar button."""
from __future__ import annotations

from qgis.core import QgsApplication
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .algorithms import saved_repo
from .provider import ICON, YLDProvider

MENU = "&YLD Toolkit"


class YLDToolkitPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.actions = []

    def initProcessing(self):
        self.provider = YLDProvider()
        QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        for text, alg_id, toolbar in (("Load YLD outputs…", "yld:load_outputs", True),
                                      ("Run merged pipeline…", "yld:run_pipeline", False)):
            action = QAction(QIcon(ICON), text, self.iface.mainWindow())
            action.triggered.connect(lambda _checked=False, a=alg_id: self._open(a))
            self.iface.addPluginToMenu(MENU, action)
            if toolbar:
                self.iface.addToolBarIcon(action)
            self.actions.append(action)

    def unload(self):
        for action in self.actions:
            self.iface.removePluginMenu(MENU, action)
            self.iface.removeToolBarIcon(action)
        self.actions = []
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None

    @staticmethod
    def _open(alg_id):
        import processing  # QGIS's processing plugin; available once QGIS has started

        params = {"REPO": saved_repo()} if saved_repo() else {}
        processing.execAlgorithmDialog(alg_id, params)
