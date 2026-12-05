"""Processing algorithms: run the merged pipeline, load its outputs, score points with the combined model,
and prepare the editable reference-labelling layer."""
from __future__ import annotations

from pathlib import Path

from qgis.core import (QgsCoordinateTransformContext, QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingOutputFile, QgsProcessingOutputNumber, QgsProcessingParameterBoolean,
                       QgsProcessingParameterEnum, QgsProcessingParameterFile,
                       QgsProcessingParameterFileDestination, QgsProcessingParameterNumber,
                       QgsProcessingParameterString, QgsProject, QgsSettings, QgsVectorFileWriter, QgsVectorLayer)

from . import compat, core

SETTINGS_KEY = "yld_toolkit/repo"
EXPANDED_GROUPS = ("Boundaries & context", "Plantation map", "YLD risk")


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


def _stream(cmd, root, feedback) -> int:
    """Run a pipeline command, streaming its log; cancelling stops the whole process tree."""
    feedback.pushCommandInfo(core.format_command(cmd))
    try:
        return core.run_streaming(cmd, root, feedback.pushConsoleInfo, feedback.isCanceled)
    except core.Cancelled as exc:
        raise QgsProcessingException("Cancelled; the pipeline and its child processes were stopped") from exc
    except OSError as exc:
        raise QgsProcessingException(f"Could not start {cmd[0]}: {exc}") from exc


class _Base(QgsProcessingAlgorithm):
    def group(self):
        return "YLD pipeline"

    def groupId(self):
        return "yld_pipeline"

    def createInstance(self):
        return type(self)()

    def _repo_param(self):
        return QgsProcessingParameterFile("REPO", "YLD repository folder (contains pipeline/run_pipeline.py)",
                                          behavior=compat.FOLDER, defaultValue=saved_repo() or None)

    def _python_param(self):
        return QgsProcessingParameterString(
            "PYTHON", "Python interpreter (blank = repository .venv, else python3 on PATH)", defaultValue="",
            optional=True)

    def _python(self, parameters, context, root) -> str:
        try:
            return core.find_python(self.parameterAsString(parameters, "PYTHON", context) or None, root)
        except ValueError as exc:
            raise QgsProcessingException(str(exc)) from exc


class RunPipelineAlgorithm(_Base):
    """Runs run_pipeline.py in a subprocess and streams its log into the Processing dialog."""

    def name(self):
        return "run_pipeline"

    def displayName(self):
        return "Run merged pipeline (rainfall → Sentinel-2 → fusion)"

    def shortHelpString(self):
        return ("Runs <b>pipeline/run_pipeline.py</b>.<ul>"
                "<li><b>all</b>: rainfall analysis (WRD-SMS cleaning, features, RF/SVR forecasts), then the "
                "selected Sentinel-2 steps.</li>"
                "<li><b>combined</b>: the rainfall-forecast + satellite YLD classifier against a satellite-only "
                "baseline (needs an empty output folder); <i>experiments</i> adds the robustness tests.</li>"
                "<li><b>animate</b>: monthly Sentinel-2 composites (downloads about 1-2 h the first time) and the "
                "month-by-month GIFs; afterwards load the monthly layers and use the Temporal Controller.</li></ul>"
                "Each stage uses its own virtual environment (<i>sentinel2/.venv</i>, repository <i>.venv</i>), so "
                "QGIS's Python needs no extra packages. Cancel stops the pipeline and every process it started.")

    def initAlgorithm(self, config=None):
        self.addParameter(self._repo_param())
        self.addParameter(QgsProcessingParameterEnum("STAGE", "Stage", options=core.STAGES, defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum("AOI", "Taluk", options=["all"] + core.AOIS, defaultValue=0))
        self.addParameter(QgsProcessingParameterString(
            "STEPS", f"Sentinel-2 steps (comma-separated, or 'all'; {', '.join(core.SENTINEL_STEPS)})",
            defaultValue=core.DEFAULT_STEPS))
        self.addParameter(QgsProcessingParameterBoolean(
            "RAINFALL_FEATURES", "Use gauge-rainfall features in the NDRE regression", defaultValue=True))
        self.addParameter(QgsProcessingParameterNumber(
            "REPEATS", "Spatial CV repeats (combined stage)", type=compat.INTEGER, defaultValue=5, minValue=1))
        self.addParameter(QgsProcessingParameterBoolean(
            "EXPERIMENTS", "Also run the fusion robustness experiments (combined stage, about 30 min)",
            defaultValue=False))
        self.addParameter(self._python_param())
        self.addOutput(QgsProcessingOutputNumber("EXIT_CODE", "Exit code"))

    def processAlgorithm(self, parameters, context, feedback):
        root = _repo(self, parameters, context)
        stage = core.STAGES[self.parameterAsEnum(parameters, "STAGE", context)]
        aoi = (["all"] + core.AOIS)[self.parameterAsEnum(parameters, "AOI", context)]
        try:
            cmd = core.pipeline_command(root, self._python(parameters, context, root), stage, aoi,
                                        self.parameterAsString(parameters, "STEPS", context),
                                        self.parameterAsBool(parameters, "RAINFALL_FEATURES", context),
                                        experiments=self.parameterAsBool(parameters, "EXPERIMENTS", context),
                                        repeats=self.parameterAsInt(parameters, "REPEATS", context))
        except ValueError as exc:
            raise QgsProcessingException(str(exc)) from exc
        code = _stream(cmd, root, feedback)
        if code != 0:
            raise QgsProcessingException(f"run_pipeline.py exited with code {code}; see the log above")
        feedback.pushInfo("Pipeline finished. Run 'Load YLD outputs' to add the layers.")
        return {"EXIT_CODE": code}


class PredictCombinedAlgorithm(_Base):
    """Scores points with the saved two-stage rainfall + satellite model (run_combined.py predict)."""

    def name(self):
        return "predict_combined"

    def displayName(self):
        return "Score points with the combined rainfall + satellite model"

    def shortHelpString(self):
        return ("Runs <b>run_combined.py predict</b> on a CSV of monthly Sentinel-2 histories (the same columns as "
                "<i>sentinel2/data/raw/sringeri_points.csv</i>). Both saved stages run: the rainfall forecasts, "
                "then the YLD classifiers.<br><br><b>Limits:</b> the bundle only scores histories from the window it "
                "was trained on (features up to 2024-04-30, Sringeri). Probabilities come from proxy labels; the "
                "fusion gain over the satellite-only model is not statistically established (see the experiments "
                "report). Use the result as a relative field-check ranking.")

    def initAlgorithm(self, config=None):
        self.addParameter(self._repo_param())
        self.addParameter(QgsProcessingParameterFile("POINTS", "Monthly point histories (CSV)", behavior=compat.FILE,
                                                     extension="csv"))
        self.addParameter(QgsProcessingParameterFile(
            "BUNDLE", "Combined model bundle (blank = outputs/combined/sringeri/models/combined_model.joblib)",
            behavior=compat.FILE, extension="joblib", optional=True))
        self.addParameter(QgsProcessingParameterFile(
            "RAINFALL", "Monthly rainfall CSV (date, location, rainfall; blank = the repository's WRD-SMS workbooks)",
            behavior=compat.FILE, extension="csv", optional=True))
        self.addParameter(QgsProcessingParameterFileDestination("OUTPUT", "Predictions", "CSV files (*.csv)"))
        self.addParameter(QgsProcessingParameterBoolean("LOAD", "Add the predictions to the project",
                                                        defaultValue=True))
        self.addParameter(self._python_param())
        self.addOutput(QgsProcessingOutputFile("PREDICTIONS", "Predictions CSV"))

    def flags(self):
        return super().flags() | compat.NO_THREADING  # optionally adds a layer to the project

    def processAlgorithm(self, parameters, context, feedback):
        root = _repo(self, parameters, context)
        out = self.parameterAsFileOutput(parameters, "OUTPUT", context)
        try:
            cmd = core.predict_command(root, self._python(parameters, context, root),
                                       self.parameterAsFile(parameters, "POINTS", context), out,
                                       self.parameterAsFile(parameters, "BUNDLE", context) or None,
                                       self.parameterAsFile(parameters, "RAINFALL", context) or None)
        except ValueError as exc:
            raise QgsProcessingException(str(exc)) from exc
        code = _stream(cmd, root, feedback)
        if code != 0:
            raise QgsProcessingException(f"run_combined.py predict exited with code {code}; see the log above")
        if self.parameterAsBool(parameters, "LOAD", context) and Path(out).exists():
            from . import styles
            spec = core.LayerSpec("Combined model P(At-risk)", Path(out), "points_csv", "", "combined_points")
            layer = styles.open_layer(spec)
            if layer is None:
                feedback.reportError(f"Predictions written but could not be opened as points: {out}")
            else:
                styles.apply_style(layer, spec)
                (context.project() or QgsProject.instance()).addMapLayer(layer)
        return {"PREDICTIONS": out}


class LabellingLayerAlgorithm(_Base):
    """Copies the reference sample into an editable GeoPackage with a drop-down on 'label'."""

    def name(self):
        return "labelling_layer"

    def displayName(self):
        return "Prepare reference labelling layer"

    def shortHelpString(self):
        return ("Copies <i>outputs/sentinel2/&lt;taluk&gt;/labelling/reference_points.csv</i> into "
                "<i>reference_points.gpkg</i> next to it and loads it in edit-ready form: the <b>label</b> field "
                "gets a drop-down of the four map classes (Arecanut, Forest &amp; other tree crops, Other "
                "vegetation, Non-vegetation). Label the points against high-resolution imagery, save, then rerun "
                "the plantation step with <i>--reference-file &lt;that .gpkg&gt;</i> for the design-based accuracy "
                "estimate. An existing GeoPackage is never overwritten, so labels are not lost.")

    def flags(self):
        return super().flags() | compat.NO_THREADING

    def initAlgorithm(self, config=None):
        self.addParameter(self._repo_param())
        self.addParameter(QgsProcessingParameterEnum("AOI", "Taluk", options=core.AOIS, defaultValue=0))
        self.addOutput(QgsProcessingOutputFile("GPKG", "Reference GeoPackage"))

    def processAlgorithm(self, parameters, context, feedback):
        from . import styles

        root = _repo(self, parameters, context)
        aoi = core.AOIS[self.parameterAsEnum(parameters, "AOI", context)]
        gpkg = core.reference_gpkg(root, aoi)
        csv_path = gpkg.with_suffix(".csv")
        if gpkg.exists():
            feedback.pushInfo(f"Using the existing {gpkg} (not overwritten)")
        else:
            if not csv_path.exists():
                raise QgsProcessingException(f"No reference sample at {csv_path}; run the plantation step first")
            src = QgsVectorLayer(core.csv_points_uri(csv_path, detect_types=False), "ref",
                                 "delimitedtext")
            if not src.isValid():
                raise QgsProcessingException(f"Could not read {csv_path}")
            opts = QgsVectorFileWriter.SaveVectorOptions()
            opts.driverName, opts.layerName = "GPKG", "reference_points"
            res = QgsVectorFileWriter.writeAsVectorFormatV3(src, str(gpkg), QgsCoordinateTransformContext(), opts)
            if res[0] != 0:  # QgsVectorFileWriter.NoError
                raise QgsProcessingException(f"Could not write {gpkg}: {res[1]}")
            feedback.pushInfo(f"Wrote {gpkg}")
        spec = core.LayerSpec(f"Reference sample, {aoi.capitalize()} (editable labels)", gpkg, "vector",
                              "Field points", "reference", sublayer="reference_points", editable=True)
        layer = styles.open_layer(spec)
        if layer is None:
            raise QgsProcessingException(f"Could not open {gpkg}")
        styles.apply_style(layer, spec)
        try:  # store the drop-down with the data, so it survives reopening the file
            save = getattr(layer, "saveStyleToDatabaseV2", None)  # QGIS >= 3.34; the old name is deprecated in 4
            if save is not None:
                save("default", "YLD reference labelling", True, "")
            else:
                layer.saveStyleToDatabase("default", "YLD reference labelling", True, "")
        except Exception as exc:  # noqa: BLE001 - optional
            feedback.pushInfo(f"Style not stored in the GeoPackage ({exc}); the drop-down applies to this project")
        (context.project() or QgsProject.instance()).addMapLayer(layer)
        return {"GPKG": str(gpkg)}


class LoadOutputsAlgorithm(_Base):
    """Adds the pipeline's rasters, vectors and tables to the current project, styled and grouped."""

    def name(self):
        return "load_outputs"

    def displayName(self):
        return "Load YLD outputs"

    def shortHelpString(self):
        return ("Adds the outputs of the merged pipeline for a taluk to the project in a layer group: taluk, "
                "district and OSM context; YLD proxy classes and the reference sample; the combined model's "
                "point probabilities; YLD risk probability; arecanut confidence and land cover; NDVI/NDRE/NDMI; "
                "Sentinel-2 false colour composites; DEM, WorldCover and Sentinel-1; and the WRD-SMS rainfall "
                "tables. Palettes match the pipeline's maps.<br><br><b>Monthly layers</b> (after the animate "
                "stage) carry their month as a temporal range: tick the monthly group and open "
                "<i>View → Panels → Temporal Controller</i> to animate them.<br><br>Risk and YLD classes are "
                "relative rankings from proxy labels, not field diagnoses.")

    def flags(self):
        # Layers are added to the project and the layer tree, which must happen on the main thread.
        return super().flags() | compat.NO_THREADING

    def initAlgorithm(self, config=None):
        self.addParameter(self._repo_param())
        self.addParameter(QgsProcessingParameterEnum("AOI", "Taluk", options=core.AOIS + ["both"], defaultValue=0))
        self.addParameter(QgsProcessingParameterBoolean(
            "EXTRAS", "Also add model variants, all indices and ancillary layers (hidden)", defaultValue=True))
        self.addParameter(QgsProcessingParameterBoolean(
            "MONTHLY", "Add monthly NDVI / NDRE / YLD-decline layers for the Temporal Controller", defaultValue=False))
        self.addParameter(QgsProcessingParameterBoolean(
            "REPLACE", "Replace an existing group for the taluk", defaultValue=True))
        self.addOutput(QgsProcessingOutputNumber("LOADED", "Layers loaded"))

    def processAlgorithm(self, parameters, context, feedback):
        from . import styles  # needs QGIS GUI-side classes; import lazily

        root = _repo(self, parameters, context)
        choice = (core.AOIS + ["both"])[self.parameterAsEnum(parameters, "AOI", context)]
        aois = core.PUBLISHED_AOIS if choice == "both" else [choice]
        extras = self.parameterAsBool(parameters, "EXTRAS", context)
        monthly = self.parameterAsBool(parameters, "MONTHLY", context)
        replace = self.parameterAsBool(parameters, "REPLACE", context)
        project = context.project() or QgsProject.instance()
        tree = project.layerTreeRoot()
        loaded = 0
        for aoi in aois:
            if feedback.isCanceled():
                break
            specs = core.discover_layers(root, aoi, include_extras=extras, include_monthly=monthly)
            if not specs:
                feedback.reportError(f"No outputs found for {aoi}; run the pipeline first.")
                continue
            title = f"YLD - {aoi.capitalize()}"
            old = tree.findGroup(title)
            if old is not None and replace:
                for lyr in old.findLayers():
                    project.removeMapLayer(lyr.layerId())
                tree.removeChildNode(old)
            top, subgroups = None, {}
            for i, spec in enumerate(specs):
                if feedback.isCanceled():
                    break
                feedback.setProgress(100.0 * (aois.index(aoi) + i / len(specs)) / len(aois))
                layer = styles.open_layer(spec)
                if layer is None:
                    feedback.reportError(f"Could not open {spec.path}")
                    continue
                try:
                    styles.apply_style(layer, spec)
                except Exception as exc:  # noqa: BLE001 - a styling problem must not lose the layer
                    feedback.reportError(f"Default style kept for {spec.name}: {exc}")
                if top is None:  # created only once a layer has opened, so failures leave no empty group
                    top = tree.insertGroup(0, title)
                project.addMapLayer(layer, False)
                if spec.group not in subgroups:
                    subgroups[spec.group] = top.addGroup(spec.group)
                node = subgroups[spec.group].addLayer(layer)
                node.setItemVisibilityChecked(spec.visible)
                node.setExpanded(False)
                loaded += 1
                feedback.pushInfo(f"added {spec.name}")
            for name, grp in subgroups.items():
                grp.setExpanded(name in EXPANDED_GROUPS)
                if name in core.MONTHLY_GROUPS:
                    grp.setItemVisibilityChecked(False)
            try:
                acreage = core.acreage_summary(root, aoi)
            except ValueError as exc:
                feedback.reportError(f"Acreage table not read: {exc}")
                acreage = []
            if acreage:
                feedback.pushInfo(f"{aoi.capitalize()} final map: " + "; ".join(
                    f"{c} {ha:,.0f} ha ({pct:.1f}%)" for c, ha, pct in acreage))
        if feedback.isCanceled():
            feedback.reportError(f"Cancelled after {loaded} layer(s)")
        return {"LOADED": loaded}
