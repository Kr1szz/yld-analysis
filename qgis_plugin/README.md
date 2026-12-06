# YLD Toolkit: QGIS plugin

This plugin adds a **YLD Toolkit** menu, a toolbar button, and a **Processing provider** to QGIS for the merged pipeline in this repository. It supports QGIS 3.22 or later, including QGIS 4 (Qt6).

For a step-by-step user guide with screenshots (layer groups, field-visit planning, QField, troubleshooting), see [docs/qgis/QGIS_GUIDE.md](../docs/qgis/QGIS_GUIDE.md).

| Tool | What it does |
|---|---|
| **Run merged pipeline (rainfall → Sentinel-2 → fusion)** | Runs `pipeline/run_pipeline.py` and streams its log into the Processing dialog. Stages: `all`, `rainfall`, `sentinel`, `combined` (with optional robustness experiments and a repeat count), and `animate` (monthly composites and GIFs). Each stage uses its own virtual environment, so QGIS's Python needs no extra packages. **Cancel** stops the pipeline and every process it started, even during silent steps such as training. |
| **Load YLD outputs** | Adds a styled `YLD - <Taluk>` layer group containing: <ul><li>context: taluk, district, OSM roads and places</li><li>YLD proxy classes and the reference sample</li><li>the combined model's point probabilities</li><li>YLD risk probability</li><li>arecanut confidence and land cover</li><li>NDVI, NDRE and NDMI for every year found on disk</li><li>Sentinel-2 false colour composites</li><li>DEM, WorldCover and Sentinel-1</li><li>the WRD-SMS rainfall tables, filtered to the taluk</li></ul> Palettes and index ranges match the pipeline's PNG maps (this is tested). It also prints the acreage. |
| **Score points with the combined model** | Runs `run_combined.py predict` with the saved two-stage rainfall + satellite bundle, then adds the result as graded points. The bundle only scores histories from its trained window (features up to 2024-04-30, Sringeri). |
| **Prepare reference labelling layer** | Copies the stratified reference sample to `reference_points.gpkg` and gives its `label` field a drop-down of the four map classes. Label the points, then rerun the plantation step with `--reference-file <gpkg>`. An existing GeoPackage is never overwritten. |

## Monthly layers and the Temporal Controller

After `--stage animate`, tick **Add monthly NDVI / NDRE / YLD-decline layers** in *Load YLD outputs*. Each monthly raster carries its calendar month as a fixed temporal range. To animate them inside QGIS:

1. Tick one monthly group.
2. Open *View → Panels → Temporal Controller* and press play.

This is the in-QGIS counterpart of the GIFs in `outputs/sentinel2/<taluk>/animations/`.

## Install

```bash
python qgis_plugin/package_plugin.py        # -> qgis_plugin/dist/yld_toolkit-0.2.0.zip (metadata checked, LICENSE included)
```

In QGIS, go to *Plugins → Manage and Install Plugins → Install from ZIP*, then select that file. For development, you can instead symlink `qgis_plugin/yld_toolkit` into your QGIS profile's `python/plugins/` folder.

## Use

1. Open *YLD Toolkit → Run merged pipeline…* and set the repository folder (the folder containing `pipeline/` and `rainfall/`). The folder is remembered. Then run. The default steps `train,maps,report` reuse cached imagery, so they work offline.
2. Open *YLD Toolkit → Load YLD outputs…*, choose Sringeri, Sulya, Koppa, Tirthahalli or both (Sringeri and Sulya), and run.

All four tools are also in the Processing Toolbox under **YLD Toolkit → YLD pipeline**, so you can use them in models and batch runs.

Risk and YLD classes come from proxy labels. They are relative field-check priorities, not diagnoses.

## Tests

| Suite | Needs | Covers |
|---|---|---|
| `test_core.py`, `test_runner.py`, `test_consistency.py`, `test_package.py` | Python only | command building, layer discovery on a synthetic repository, the process-tree cancel (real subprocesses), palettes and stage names against the pipeline, and the install zip |
| `tests/qgis/test_in_qgis.py` | a real QGIS (skipped otherwise) | provider registration, opening and styling every layer type, the layer tree built by *Load YLD outputs*, temporal properties, the labelling GeoPackage, streaming and exit codes, and plugin load and unload |

```bash
python -m pytest -q qgis_plugin/tests                 # without QGIS (the QGIS suite skips)
qgis_plugin/scripts/qgis_docker_test.sh               # everything, inside the official qgis/qgis image
```

CI runs both suites. The real-QGIS job uses `qgis/qgis:latest` and `qgis/qgis:ltr`, and the plugin zip is uploaded as a build artifact.
