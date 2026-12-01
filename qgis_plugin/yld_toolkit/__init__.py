"""YLD Toolkit: QGIS plugin for the merged rainfall + Sentinel-2 arecanut Yellow Leaf Disease pipeline."""


def classFactory(iface):  # noqa: N802 - name required by QGIS
    from .plugin import YLDToolkitPlugin

    return YLDToolkitPlugin(iface)
