# YLD Toolkit: QGIS plugin

This plugin adds a **YLD Toolkit** menu, a toolbar button, and a **Processing provider** to QGIS (3.22 or later) for the merged pipeline in this repository.

| Tool | What it does |
|---|---|
| **Run merged pipeline (rainfall → Sentinel-2)** | Runs `pipeline/run_pipeline.py` and streams its log into the Processing dialog. You choose the stage, taluk, Sentinel-2 steps and whether the gauge-rainfall features are used. It can be cancelled. Each stage uses its own virtual environment, so QGIS's Python needs no extra packages. |
| **Load YLD outputs** | Adds a styled `YLD - <Taluk>` layer group containing: taluk, district and OSM context; YLD proxy classes and the reference sample; YLD risk probability; arecanut confidence and land cover; NDVI, NDRE and NDMI; Sentinel-2 false colour composites; DEM, WorldCover and Sentinel-1; and the WRD-SMS rainfall tables. Palettes match the pipeline's PNG maps. It also prints the acreage. |

## Install

```bash
python qgis_plugin/package_plugin.py        # -> qgis_plugin/dist/yld_toolkit-0.1.0.zip
```

In QGIS, go to *Plugins → Manage and Install Plugins → Install from ZIP*, then select that file. (For development, you can instead symlink `qgis_plugin/yld_toolkit` into your QGIS profile's `python/plugins/` folder.)

## Use

1. Open *YLD Toolkit → Run merged pipeline…* and set the repository folder (the folder containing `pipeline/` and `rainfall/`). The folder is remembered. Then run. The default steps `train,maps,report` reuse cached imagery, so they work offline.
2. Open *YLD Toolkit → Load YLD outputs…*, choose Sringeri, Sulya or both, and run.

Both tools are also in the Processing Toolbox under **YLD Toolkit → YLD pipeline**, so you can use them in models and batch runs.

Risk and YLD classes come from proxy labels. They are relative field-check priorities, not diagnoses.

## Tests

The QGIS-independent logic (`core.py`) is tested without QGIS:

```bash
.venv/bin/python -m pytest -q qgis_plugin/tests
```
