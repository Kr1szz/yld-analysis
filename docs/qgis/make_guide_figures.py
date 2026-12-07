"""Screenshots for the QGIS guide (docs/qgis/QGIS_GUIDE.md), made headless with the real plugin and outputs.

    QGIS_PREFIX_PATH=/opt/qgis-git QT_QPA_PLATFORM=offscreen \
      PYTHONPATH=/opt/qgis-git/share/qgis/python:/opt/qgis-git/share/qgis/python/plugins:qgis_plugin \
      .venv-qgis/bin/python docs/qgis/make_guide_figures.py [taluk]

Runs "Load YLD outputs" for one taluk (default sringeri) into an empty project, then writes to docs/qgis/img/:
the Processing dialogs of the four tools, the layer panel, and map renders of the main layers.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "img"


def main(aoi: str = "sringeri") -> None:
    from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsLayerTreeModel, QgsMapRendererParallelJob,
                           QgsMapSettings, QgsProcessingContext, QgsProcessingFeedback, QgsProject)
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor

    QgsApplication.setPrefixPath(os.environ.get("QGIS_PREFIX_PATH", "/opt/qgis-git"), True)
    app = QgsApplication([], True)
    app.initQgis()
    from qgis.PyQt.QtWidgets import QStyleFactory
    app.setStyle(QStyleFactory.create("Fusion"))       # light, platform-neutral look for the screenshots
    from qgis.PyQt.QtGui import QPalette, QColor as _C
    pal = QPalette()
    roles = QPalette.ColorRole if hasattr(QPalette, "ColorRole") else QPalette
    for role, col in [("Window", "#efefef"), ("WindowText", "#1a1a1a"), ("Base", "#ffffff"), ("AlternateBase", "#f5f5f5"),
                      ("Text", "#1a1a1a"), ("Button", "#e6e6e6"), ("ButtonText", "#1a1a1a"), ("Highlight", "#2e7d4f"),
                      ("HighlightedText", "#ffffff"), ("ToolTipBase", "#ffffdc"), ("ToolTipText", "#1a1a1a")]:
        pal.setColor(getattr(roles, role), _C(col))
    app.setPalette(pal)
    app.setStyleSheet("")
    from processing.core.Processing import Processing
    Processing.initialize()
    sys.path.insert(0, str(ROOT / "qgis_plugin"))
    from yld_toolkit import core
    from yld_toolkit.provider import YLDProvider
    provider = YLDProvider()
    QgsApplication.processingRegistry().addProvider(provider)
    OUT.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- the tools' dialogs
    try:
        try:
            from processing.gui.AlgorithmDialog import AlgorithmDialog          # QGIS 3
        except ImportError:
            from processing.gui.algorithm_widget import AlgorithmWidget as AlgorithmDialog  # QGIS 4
        for alg_id, name in [("yld:run_pipeline", "dialog_run_pipeline"), ("yld:load_outputs", "dialog_load_outputs"),
                             ("yld:labelling_layer", "dialog_labelling"), ("yld:predict_combined", "dialog_predict")]:
            alg = QgsApplication.processingRegistry().createAlgorithmById(alg_id)
            dlg = AlgorithmDialog(alg)
            dlg.setParameters({"REPO": "/home/you/yld-analysis"})  # a neutral path in the pictures
            dlg.resize(980, 640)
            dlg.show()
            app.processEvents()
            dlg.grab().save(str(OUT / f"{name}.png"))
            dlg.close()
            print("dialog", name)
    except Exception as exc:  # noqa: BLE001 - dialogs need parts of the GUI that may be missing headless
        print("dialogs skipped:", exc)

    # ---------------------------------------------------------------- load the outputs
    project = QgsProject.instance()
    project.setCrs(QgsCoordinateReferenceSystem(core.UTM_EPSG))
    context = QgsProcessingContext()
    context.setProject(project)
    import processing
    res = processing.run("yld:load_outputs", {"REPO": str(ROOT), "AOI": core.AOIS.index(aoi), "EXTRAS": True,
                                              "MONTHLY": False, "REPLACE": True},
                         context=context, feedback=QgsProcessingFeedback())
    print("layers loaded:", res["LOADED"])

    # ---------------------------------------------------------------- layer panel
    from qgis.gui import QgsLayerTreeView
    root = project.layerTreeRoot()
    model = QgsLayerTreeModel(root)
    view = QgsLayerTreeView()
    view.setModel(model)
    top = root.children()[0]
    top.setExpanded(True)
    for g in top.children():
        g.setExpanded(g.name() in ("Plantation map", "Monitoring"))
    view.resize(520, 720)
    view.show()
    app.processEvents()
    view.grab().save(str(OUT / "layer_panel.png"))

    # ---------------------------------------------------------------- map renders
    layers = {lyr.name(): lyr for lyr in project.mapLayers().values()}
    taluk = layers[f"{aoi.capitalize()} taluk"]
    from qgis.core import QgsCoordinateTransform
    ext = QgsCoordinateTransform(taluk.crs(), project.crs(), project).transformBoundingBox(taluk.extent())
    ext.scale(1.06)

    def first(prefix):  # newest layer whose name starts with prefix
        names = sorted(n for n in layers if n.startswith(prefix))
        return layers[names[-1]] if names else None

    views = {
        "map_plantation": [taluk, layers.get("Major roads (OSM)"), layers.get("Arecanut confidence (RF)")],
        "map_landcover": [taluk, layers.get("Land cover (final)")],
        "map_risk": [taluk, layers.get("P(At-risk), RandomForest")],
        "map_monitor": [taluk, layers.get("Major roads (OSM)"),
                        next((layers[n] for n in sorted(layers, reverse=True) if n.startswith("Monitor") and "per garden" in n), None)],
        "map_fcc": [taluk, first("FCC B8-B4-B3, 20")],
        "map_gardens": [taluk, layers.get("Gardens by priority band")],
        # one year, three sensors, each at its own resolution (section 5.6 of the guide)
        "map_cmp_s2": [taluk, layers.get("FCC B8-B4-B3, 2025 (Jan-Apr)")],
        "map_cmp_s1": [taluk, layers.get("SAR FCC VV/VH/VH-VV, 2025 (Jun-Sep)")],
        "map_cmp_s3": [taluk, layers.get("S3 FCC Oa17/Oa08/Oa06, 2025 (Jan-Apr, 300 m)")],
        "map_cmp_lst": [taluk, layers.get("LST day (deg C), 2025 (Jan-Apr, 1 km)")],
    }
    for name, lyrs in views.items():
        lyrs = [x for x in lyrs if x is not None]
        if len(lyrs) < 2:
            print("map skipped:", name)
            continue
        ms = QgsMapSettings()
        ms.setDestinationCrs(project.crs())
        ms.setLayers(lyrs)               # first = drawn on top
        ms.setExtent(ext)
        ms.setOutputSize(QSize(900, int(900 * ext.height() / ext.width())))
        ms.setBackgroundColor(QColor("white"))
        job = QgsMapRendererParallelJob(ms)
        job.start()
        job.waitForFinished()
        jpg = name == "map_fcc" or name.startswith("map_cmp_")  # imagery compresses better as JPEG
        job.renderedImage().save(str(OUT / f"{name}.{'jpg' if jpg else 'png'}"))
        print("map", name, [x.name() for x in lyrs])

    QgsApplication.processingRegistry().removeProvider(provider)
    app.exitQgis()


if __name__ == "__main__":
    main(*sys.argv[1:2])
