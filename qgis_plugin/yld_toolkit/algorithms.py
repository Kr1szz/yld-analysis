"""Processing algorithms: run the merged pipeline, and load its outputs into the current project."""
from __future__ import annotations

import subprocess

from qgis.core import (QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingParameterBoolean, QgsProcessingParameterEnum, QgsProcessingParameterFile,
                       QgsProcessingParameterString, QgsProcessingOutputNumber, QgsProject, QgsSettings)

from . import core

SETTINGS_KEY = "yld_toolkit/repo"


def saved_repo() -> str:
    return QgsSettings().value(SETTINGS_KEY, "", type=str)


def _repo(alg, parameters, context) -> str:
    path = alg.parameterAsFile(parameters, "REPO", context)
    try:
        root = core.validate_repo(path)
    except ValueError as exc:
        raise QgsProcessingException(str(exc)) from exc
    QgsSettings().setValue(SETTINGS_KEY, str(root))
    return str(root)


class _Base(QgsProcessingAlgorithm):
    def group(self):
        return "YLD pipeline"

    def groupId(self):
        return "yld_pipeline"

    def createInstance(self):
        return type(self)()

    def _repo_param(self):
        return QgsProcessingParameterFile("REPO", "YLD repository folder (contains pipeline/run_pipeline.py)",
                                          behavior=QgsProcessingParameterFile.Folder,
                                          defaultValue=saved_repo() or None)


class RunPipelineAlgorithm(_Base):
    """Runs run_pipeline.py in a subprocess and streams its log into the Processing dialog."""

    def name(self):
        return "run_pipeline"

    def displayName(self):
        return "Run merged pipeline (rainfall → Sentinel-2)"

    def shortHelpString(self):
        return ("Runs <b>pipeline/run_pipeline.py</b>: the rainfall-analysis stage (WRD-SMS cleaning, features, RF/SVR "
                "models, integration export), then the selected Sentinel-2 steps, whose next-month NDRE "
                "regression uses the gauge-rainfall features.<br><br>Each stage uses its own virtual environment "
                "(<i>sentinel2/.venv</i>, repository <i>.venv</i>), so QGIS's Python needs no extra "
                "packages. Imagery is cached, so the default steps (train, maps, report) run offline. "
                "Afterwards use <b>Load YLD outputs</b> to add the layers.")

    def initAlgorithm(self, config=None):
        self.addParameter(self._repo_param())
        self.addParameter(QgsProcessingParameterEnum("STAGE", "Stage", options=core.STAGES, defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum("AOI", "Taluk", options=["all"] + core.AOIS, defaultValue=0))
        self.addParameter(QgsProcessingParameterString(
            "STEPS", f"Sentinel-2 steps (comma-separated, or 'all'; {', '.join(core.SENTINEL_STEPS)})",
            defaultValue=core.DEFAULT_STEPS))
        self.addParameter(QgsProcessingParameterBoolean(
            "RAINFALL_FEATURES", "Use gauge-rainfall features in the NDRE regression", defaultValue=True))
        self.addParameter(QgsProcessingParameterString("PYTHON", "Python interpreter (blank = python3 on PATH)",
                                                       defaultValue="", optional=True))
        self.addOutput(QgsProcessingOutputNumber("EXIT_CODE", "Exit code"))

    def processAlgorithm(self, parameters, context, feedback):
        root = _repo(self, parameters, context)
        stage = core.STAGES[self.parameterAsEnum(parameters, "STAGE", context)]
        aoi = (["all"] + core.AOIS)[self.parameterAsEnum(parameters, "AOI", context)]
        try:
            cmd = core.pipeline_command(root, core.find_python(self.parameterAsString(parameters, "PYTHON", context)
                                                               or None),
                                        stage, aoi, self.parameterAsString(parameters, "STEPS", context),
                                        self.parameterAsBool(parameters, "RAINFALL_FEATURES", context))
        except ValueError as exc:
            raise QgsProcessingException(str(exc)) from exc
        feedback.pushCommandInfo(" ".join(cmd))
        proc = subprocess.Popen(cmd, cwd=root, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                bufsize=1)
        for line in proc.stdout:
            if feedback.isCanceled():
                proc.terminate()
                break
            feedback.pushConsoleInfo(line.rstrip())
        code = proc.wait()
        if feedback.isCanceled():
            raise QgsProcessingException("Pipeline cancelled")
        if code != 0:
            raise QgsProcessingException(f"run_pipeline.py exited with code {code}; see the log above")
        feedback.pushInfo("Pipeline finished. Run 'Load YLD outputs' to add the layers.")
        return {"EXIT_CODE": code}


class LoadOutputsAlgorithm(_Base):
    """Adds the pipeline's rasters, vectors and tables to the current project, styled and grouped."""

    def name(self):
        return "load_outputs"

    def displayName(self):
        return "Load YLD outputs"

    def shortHelpString(self):
        return ("Adds the outputs of the merged pipeline for a taluk to the project in a layer group: taluk, "
                "district and OSM context; YLD proxy classes and the reference sample; YLD risk probability; "
                "arecanut confidence and land cover; NDVI/NDRE/NDMI; Sentinel-2 false colour composites; DEM, "
                "WorldCover and Sentinel-1; and the WRD-SMS rainfall tables. Palettes match the pipeline's maps."
                "<br><br>Risk and YLD classes are relative rankings from proxy labels, not field diagnoses.")

    def flags(self):
        # Layers are added to the project and the layer tree, which must happen on the main thread.
        return super().flags() | QgsProcessingAlgorithm.FlagNoThreading

    def initAlgorithm(self, config=None):
        self.addParameter(self._repo_param())
        self.addParameter(QgsProcessingParameterEnum("AOI", "Taluk", options=core.AOIS + ["both"], defaultValue=0))
        self.addParameter(QgsProcessingParameterBoolean(
            "EXTRAS", "Also add model variants, all indices and ancillary layers (hidden)", defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            "REPLACE", "Replace an existing group for the taluk", defaultValue=True))
        self.addOutput(QgsProcessingOutputNumber("LOADED", "Layers loaded"))

    def processAlgorithm(self, parameters, context, feedback):
        from . import styles  # needs QGIS GUI-side classes; import lazily

        root = _repo(self, parameters, context)
        choice = (core.AOIS + ["both"])[self.parameterAsEnum(parameters, "AOI", context)]
        aois = core.AOIS if choice == "both" else [choice]
        extras = self.parameterAsBool(parameters, "EXTRAS", context)
        replace = self.parameterAsBool(parameters, "REPLACE", context)
        project = context.project() or QgsProject.instance()
        tree = project.layerTreeRoot()
        loaded = 0
        for aoi in aois:
            specs = core.discover_layers(root, aoi, include_extras=extras)
            if not specs:
                feedback.reportError(f"No outputs found for {aoi}; run the pipeline first.")
                continue
            title = f"YLD - {aoi.capitalize()}"
            old = tree.findGroup(title)
            if old is not None and replace:
                for lyr in old.findLayers():
                    project.removeMapLayer(lyr.layerId())
                tree.removeChildNode(old)
            top = tree.insertGroup(0, title)
            subgroups = {}
            for spec in specs:
                if feedback.isCanceled():
                    break
                layer = styles.open_layer(spec)
                if layer is None:
                    feedback.reportError(f"Could not open {spec.path}")
                    continue
                try:
                    styles.apply_style(layer, spec)
                except Exception as exc:  # noqa: BLE001 - a styling problem must not lose the layer
                    feedback.reportError(f"Default style kept for {spec.name}: {exc}")
                project.addMapLayer(layer, False)
                if spec.group not in subgroups:
                    subgroups[spec.group] = top.addGroup(spec.group)
                node = subgroups[spec.group].addLayer(layer)
                node.setItemVisibilityChecked(spec.visible)
                node.setExpanded(False)
                loaded += 1
                feedback.pushInfo(f"added {spec.name}")
            for name, grp in subgroups.items():
                grp.setExpanded(name in ("Boundaries & context", "Plantation map", "YLD risk"))
            acreage = core.acreage_summary(root, aoi)
            if acreage:
                feedback.pushInfo(f"{aoi.capitalize()} final map: " + "; ".join(
                    f"{c} {ha:,.0f} ha ({pct:.1f}%)" for c, ha, pct in acreage))
        return {"LOADED": loaded}
