# Using the YLD outputs in QGIS: a guide to the YLD Toolkit plugin

This guide is for extension staff, researchers and students who want to open the arecanut and Yellow Leaf Disease
(YLD) maps in QGIS, plan field visits from them, and rerun parts of the pipeline without the command line. It covers
installing the **YLD Toolkit** plugin, its four tools, every layer group it loads, and the common workflows.

The screenshots come from the plugin itself, run on the Sringeri outputs (`docs/qgis/make_guide_figures.py`
regenerates them).

> **Read the maps as priorities, not diagnoses.** The YLD classes and risk layers come from proxy labels (canopy
> decline measured from space), not from field-confirmed disease. They rank gardens for a field check. A garden is
> confirmed only by a field visit.

---

## 1. What you need

| | |
|---|---|
| QGIS | 3.22 or later, including QGIS 4 (Qt6). Tested in CI on `qgis/qgis:ltr` and `qgis/qgis:latest`. |
| The repository | A copy of `yld-analysis` on disk. The plugin reads the outputs from it and runs the pipeline in it. |
| The outputs | The tables, CSVs and GeoPackages are in git. The GeoTIFF rasters are not (they are large and can be rebuilt), so a fresh clone needs one pipeline run before the raster layers appear (see [section 6](#6-running-the-pipeline-from-qgis)). |
| Python packages | None inside QGIS. The pipeline runs in the repository's own virtual environments (`.venv` for the rainfall and fusion stages, `sentinel2/.venv` for the satellite stages). |

Taluks: **Sringeri**, **Sulya**, **Koppa** and **Tirthahalli** (`thirthahalli` in file names). All layers are in
UTM zone 43N (EPSG:32643). QGIS reprojects them on the fly if your project uses another CRS.

## 2. Install

1. Build the install file from the repository folder:
   ```bash
   python qgis_plugin/package_plugin.py      # writes qgis_plugin/dist/yld_toolkit-0.2.0.zip
   ```
   A ready-made zip is also attached to every CI run as a build artifact.
2. In QGIS, open *Plugins → Manage and Install Plugins → Install from ZIP*, choose the zip and press **Install Plugin**.
   The plugin is marked experimental, so tick *Show also experimental plugins* in the *Settings* tab if QGIS asks.
3. A **YLD Toolkit** menu and toolbar button appear. The same four tools are in the *Processing Toolbox* under
   **YLD Toolkit → YLD pipeline**, so they also work in the graphical modeler and as batch processes.

For development, symlink `qgis_plugin/yld_toolkit` into your profile's `python/plugins/` folder instead of installing
the zip, and reload it with the *Plugin Reloader* plugin after edits.

## 3. The four tools

| Tool | Use it to |
|---|---|
| **Load YLD outputs** | Add a taluk's maps, points and tables to the project as one styled layer group. This is the tool most users need. |
| **Run merged pipeline (rainfall → Sentinel-2 → fusion)** | Rerun the pipeline, or a part of it, and watch its log in the dialog. |
| **Prepare reference labelling layer** | Make an editable GeoPackage of the stratified reference sample, with a drop-down for the four map classes, for labelling in QGIS. |
| **Score points with the combined rainfall + satellite model** | Score monthly point histories with the saved fused model and add them as graded points. |

Every tool asks first for the **YLD repository folder**, the folder that contains `pipeline/run_pipeline.py`. QGIS
remembers it after the first run.

## 4. Loading the outputs

Open *YLD Toolkit → Load YLD outputs…*:

![The Load YLD outputs dialog](img/dialog_load_outputs.png)

| Option | Meaning |
|---|---|
| Taluk | One of the four taluks, or **both** (Sringeri and Sulya, the published pair). Run the tool once per taluk to load Koppa and Tirthahalli as well. |
| Also add model variants, all indices and ancillary layers (hidden) | Adds every model variant, all fifteen indices and the ancillary rasters, switched off. Untick for a faster, lighter project. |
| Add monthly NDVI / NDRE / YLD-decline layers | Adds the monthly rasters for the Temporal Controller (section 5.4). Off by default: there are about a hundred months per taluk. |
| Replace an existing group for the taluk | Running the tool again replaces the group instead of adding a second copy. |

The tool adds a group named **YLD - \<Taluk\>** with the sub-groups below, top to bottom. Only the main layer of each
group is switched on, and the log prints the arecanut acreage.

![The layer panel after loading Sringeri](img/layer_panel.png)

| Group | What is in it |
|---|---|
| Boundaries & context | Taluk, neighbouring taluks, district, OpenStreetMap places and major roads. |
| Field points | YLD proxy classes at the 100 sample points, and the reference sample (editable once the labelling layer exists). |
| Combined model (rainfall + satellite) | Point probabilities from the fused model and its comparison tables (Sringeri). |
| YLD risk | Probability that a 10 m arecanut pixel is at risk, per model (Random Forest switched on). |
| Spread & uncertainty | Disagreement between models, and hot and cold spots of NDRE change (Gi\* statistic, 100 m cells). |
| Gardens & field visits | Garden units by priority band, the field plan, the next visits and any field labels already collected. |
| Monitoring | The monthly monitor: share of each garden in persistent decline, and the top gardens to visit, newest month first. |
| Monthly YLD decline, Monthly NDRE, Monthly NDVI | The monthly rasters (only with the monthly option ticked). |
| Plantation map | Arecanut confidence, the final land-cover map, the arecanut probability and the unconstrained model maps. |
| Vegetation indices | NDVI, NDRE, NDMI and the other indices for each dry season (January–April). |
| Sentinel-2 imagery | False colour composites (near-infrared, red, green) for each dry and post-monsoon season. |
| Sentinel-1 | Radar composites: false colour (VV, VH, VH/VV), VH in dB and the radar vegetation index. |
| Sentinel-3 | 300 m false colour (SYN), the OLCI chlorophyll index (OTCI) and 1 km land surface temperature. |
| Variants | Land cover and risk from the other sensor sets (Sentinel-1, Sentinel-3 and combinations). |
| Drainage & soil | Topographic wetness index, height above nearest drainage, distance to a stream, and SoilGrids clay. |
| Ancillary | Copernicus DEM, slope, ESA WorldCover 2021 and the Sentinel-1 VH backscatter used as a feature. |
| Rainfall (WRD-SMS) | Monthly gauge rainfall with its features, and the gap-filled monthly series, filtered to the taluk. |

Colours and value ranges match the PNG maps in `outputs/`, so a layer in QGIS reads the same as the figure in the
report (a test checks this).

| | |
|---|---|
| ![Arecanut confidence with roads](img/map_plantation.png) | ![YLD risk, Random Forest](img/map_risk.png) |
| *Plantation map → Arecanut confidence (RF)*, with the OSM roads | *YLD risk → P(At-risk), RandomForest*, on arecanut only |
| ![Gardens by priority band](img/map_gardens.png) | ![Sentinel-2 false colour composite](img/map_fcc.jpg) |
| *Gardens & field visits → Gardens by priority band* | *Sentinel-2 imagery → FCC B8-B4-B3, 2026 (Jan–Apr)* |

## 5. Workflows

### 5.1 Arecanut area and the plantation map

1. Load the taluk. The log of *Load YLD outputs* prints the area of each land-cover class in hectares and as a share
   of the taluk.
2. *Arecanut confidence (RF)* shows how sure the classifier is, from light (low) to dark brown (high). *Land cover
   (final)* is the four-class map used for the acreage.
3. To measure one area, draw a polygon in a scratch layer and run *Raster analysis → Zonal histogram* on *Land cover
   (final)*. Each pixel is 10 m × 10 m, or 0.01 ha.

### 5.2 Planning field visits from the monitor

The monthly monitor ranks garden units by the share of their area that has been in persistent decline.

1. Open the **Monitoring** group and switch on *Monitor \<newest month\>: % persistent decline per garden*. Darker
   red means more of the garden is in persistent decline.

   ![Monitor, Sringeri, November 2026](img/map_monitor.png)

2. Switch on *Monitor \<month\>: top gardens*. Open its attribute table (F6) and sort by the decline share. Each row
   has the garden's centre coordinates.
3. Right-click the layer → *Export → Save Features As…* to write a KML (Google Earth, phones) or GPX (handheld GPS).
   The same lists are in `outputs/monitoring/<taluk>/<month>/tables/` as CSV. The stratified field plan and the
   next visits are also written as KML in `outputs/fieldwork/<taluk>/`.
4. *Gardens by priority band* (in *Gardens & field visits*) shows whole gardens coloured Top 10 %, Next 15 % and the
   rest, for planning a route through a village.

### 5.3 Collecting labels in the field with QField

QField is the free QGIS app for Android and iOS.

1. Build the field package (from `sentinel2/`):
   ```bash
   .venv/bin/python scripts/run_all.py --aoi sringeri --step qfield
   ```
   This writes `outputs/fieldwork/sringeri/qfield/` with `yld_field_sringeri.gpkg` (the visit plan and the garden
   polygons) and `yld_field_sringeri.qgs` (the project, with drop-downs for YLD severity 0–4 and drainage, a date that
   defaults to today, a photo field, and OpenStreetMap and satellite basemaps).
2. Copy the folder to the phone (QFieldSync, or a USB cable into the QField folder) and open the `.qgs` file in QField.
3. At each garden, open the point, fill in the form and take a photo.
4. Back at the office, copy the edited GeoPackage back and merge it:
   ```bash
   .venv/bin/python scripts/run_all.py --aoi sringeri --step qfield --qfield-import <edited .gpkg>
   ```
   The rows are checked against the field schema and added to `outputs/fieldwork/sringeri/field_labels.csv`. They
   appear in QGIS as *Field labels (visited)*, and the pipeline uses them as training labels with `--yld-labels-file`.

### 5.4 Watching decline month by month (Temporal Controller)

1. Build the monthly rasters once, if they are not on disk: *Run merged pipeline* with stage **animate** (it downloads
   one to two hours of imagery per taluk).
2. Run *Load YLD outputs* with **Add monthly NDVI / NDRE / YLD-decline layers** ticked.
3. Switch on one monthly group, for example *Monthly YLD decline*.
4. Open *View → Panels → Temporal Controller*, choose *Animated temporal navigation* and press play. Each raster
   carries its calendar month, so QGIS shows one month at a time.

This is the in-QGIS version of the GIFs in `outputs/sentinel2/<taluk>/animations/`.

### 5.5 Labelling the reference sample (accuracy assessment)

1. Run *YLD Toolkit → Prepare reference labelling layer*, choosing the taluk.

   ![Prepare reference labelling layer](img/dialog_labelling.png)

2. It copies the stratified sample to `reference_points.gpkg` and gives the `label` field a drop-down of the four map
   classes. An existing GeoPackage is never overwritten, so labels already entered are safe.
3. Toggle editing, then label each point against the Sentinel-2 false colour composite, a basemap or a field visit.
   Save.
4. Rerun the plantation step with the labels to get an accuracy assessment with confidence intervals:
   ```bash
   cd sentinel2 && .venv/bin/python scripts/run_all.py --aoi sringeri --step plantation --reference-file <gpkg>
   ```

### 5.6 Comparing sensors

The *Sentinel-1*, *Sentinel-3* and *Variants* groups hold the multi-sensor layers. The variants are land-cover and
risk maps trained with other sensor sets. Toggle a variant against the Sentinel-2-only layer with the layer panel's
eye icon, or compare them side by side with a swipe plugin such as MapSwipe Tool. On the current proxy labels
the extra sensors do not improve the maps; the layers are there for comparison and for when field labels arrive.

## 6. Running the pipeline from QGIS

Open *YLD Toolkit → Run merged pipeline…*:

![The Run merged pipeline dialog](img/dialog_run_pipeline.png)

| Option | Meaning |
|---|---|
| Stage | **all** (rainfall, then Sentinel-2), **rainfall**, **sentinel**, **combined** (rainfall forecasts + satellite YLD classifier against a satellite-only baseline), **animate** (monthly composites and GIFs), **comparison** (the sensor comparison) or **rain_yld** (rainfall against yearly decline). |
| Taluk | **all** (Sringeri and Sulya) or one of the four taluks. |
| Sentinel-2 steps | Comma-separated steps of the Sentinel-2 stage. The default `train,maps,report` reuses cached imagery, so it works offline. `all` starts from point extraction and downloads imagery. Opt-in steps such as `s1`, `s3`, `gardens`, `fieldplan` or `qfield` can be listed too. |
| Use gauge-rainfall features | Uses the WRD-SMS gauge features in the NDRE regression (on by default). |
| Spatial CV repeats, robustness experiments | Settings of the combined stage. |
| Python interpreter | Leave blank to use the repository's `.venv`. |

The log streams into the dialog's *Log* tab. **Cancel** stops the pipeline and every process it started, even during
long silent steps such as model training. When a run finishes, run *Load YLD outputs* again (with *Replace* ticked)
to see the new layers.

Downloads (the `imagery`, `s1`, `s3`, `animate` steps) need internet access and can take hours. They resume where they
stopped, so a cancelled or failed download can simply be run again.

## 7. Scoring points with the combined model

*Score points with the combined rainfall + satellite model* runs the saved two-stage model on a CSV of monthly point
histories and adds the predictions as graded points. The model was trained on Sringeri with features up to April
2024, so it only scores histories from that window. It is mainly for reproducing the fusion experiment.

![Score points with the combined model](img/dialog_predict.png)

## 8. Troubleshooting

| Problem | What to do |
|---|---|
| "No outputs found for \<taluk\>; run the pipeline first." | The repository folder is wrong, or nothing has been produced for that taluk. Check that the folder contains `pipeline/run_pipeline.py` and `outputs/`. |
| Point layers and tables load but rasters are missing | GeoTIFFs are not kept in git. Run *Run merged pipeline* with stage **sentinel** (steps `all`, or `imagery,ancillary,plantation,train,maps`) for the taluk. |
| No *Monitoring* group | The monitor has not been run for that taluk. From `sentinel2/`: `.venv/bin/python scripts/monitor.py --aoi <taluk> --month <YYYY-MM>`. |
| No *Sentinel-1* or *Sentinel-3* layers | These are opt-in steps: add `s1` or `s3` to the Sentinel-2 steps. |
| The pipeline fails at once with a Python error | The virtual environments are missing. Create them as described in the repository README, or point *Python interpreter* at a working one. |
| Loading is slow | Untick *Also add model variants, all indices and ancillary layers*. |
| Layers look shifted against a basemap | Set the project CRS to EPSG:32643 or let QGIS reproject; the rasters carry their CRS, so they line up once the project transformation is set. |
| The plugin does not appear after install | Tick *Show also experimental plugins* in the Plugin Manager's *Settings* and enable **YLD Toolkit** in *Installed*. |

## 9. For developers

- Source: `qgis_plugin/yld_toolkit/` (`core.py` finds layers and builds commands without QGIS, `styles.py` styles
  them, `algorithms.py` holds the Processing tools, `compat.py` covers QGIS 3 and 4 differences).
- Tests: `python -m pytest -q qgis_plugin/tests` without QGIS; `qgis_plugin/scripts/qgis_local_test.sh` or
  `qgis_plugin/scripts/qgis_docker_test.sh` for the suite inside a real QGIS.
- Screenshots in this guide:
  ```bash
  QGIS_PREFIX_PATH=/opt/qgis-git QT_QPA_PLATFORM=offscreen \
    PYTHONPATH=/opt/qgis-git/share/qgis/python:/opt/qgis-git/share/qgis/python/plugins \
    .venv-qgis/bin/python docs/qgis/make_guide_figures.py sringeri
  ```
