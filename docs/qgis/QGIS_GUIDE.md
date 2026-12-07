# Using the YLD outputs in QGIS: a guide to the YLD Toolkit plugin

This guide is for extension staff, researchers and students who want to open the arecanut and Yellow Leaf Disease
(YLD) maps in QGIS, plan field visits from them, and rerun parts of the pipeline without the command line. It covers
installing the **YLD Toolkit** plugin, its four tools, every layer group it loads, and the common workflows.

The outputs cover four taluks from January 2018 to November 2026. The screenshots come from the plugin itself,
run on the Sringeri outputs (`docs/qgis/make_guide_figures.py` regenerates them).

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

The tool adds a group named **YLD - &lt;Taluk&gt;** with the sub-groups below, top to bottom. Only the main layer of each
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

### What the four taluks show, 2018–2026

The outputs cover January 2018 to November 2026 for all four taluks. Use these figures to check that a loaded
project matches the published results:

| Taluk | Arecanut (ha) | Plantation κ (AdaBoost) | Garden units | Persistent decline, Nov 2021 → Nov 2026 (ha) | Share of arecanut, Nov 2026 |
|---|--:|--:|--:|--:|--:|
| Sringeri | 12,910 | 0.879 | 7,462 | 234 → 507 | 3.8 % |
| Sulya | 24,529 | 0.874 | 13,694 | 423 → 937 | 3.6 % |
| Koppa | 17,374 | 0.907 | 10,294 | 433 → 753 | 4.1 % |
| Tirthahalli | 56,092 | 0.929 | 32,085 | 1,726 → 2,501 | 4.1 % |
| **Total** | **110,905** | | **63,535** | **2,816 → 4,698 (+67 %)** | **3.9 %** |

- κ measures agreement with the rule-based weak labels, not field accuracy (section 5.5 sets up the accuracy
  assessment). The Tirthahalli share of arecanut (44.7 %) is probably too high: paddy valleys look like arecanut to
  the weak-label rules.
- Persistent decline rose in every taluk, through wet and dry monsoons alike. None of 170 rainfall–decline tests is
  significant, so rainfall does not explain it.
- The layers available differ by taluk:

  | Group | Sringeri | Sulya | Koppa | Tirthahalli |
  |---|---|---|---|---|
  | Sentinel-2 imagery and indices (dry season) | 2018–2026 | 2018–2026 | 2018–2026 | 2018–2026 |
  | Monitor (monthly) | to Nov 2026 | to Nov 2026 | to Nov 2026 | to Nov 2026 |
  | Sentinel-1 (dry and monsoon) | 2018–2026 | 2018–2026 | 2018–2026 | 2018–2026 |
  | Sentinel-3 SYN false colour | 2019–2026 | 2019–2026 | 2019–2026 | 2019–2026 |
  | Sentinel-3 OTCI and LST | 2018–2026 | 2018–2026 | — | — |
  | Variants (other sensor sets) | yes | plantation only | — | — |
  | Combined model (rainfall + satellite) | yes | — | — | — |

  Sentinel-3 has no SYN scenes in the 2018 dry season. OTCI and LST were built only for Sringeri and Sulya, to save
  download time.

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

1. Open the **Monitoring** group and switch on *Monitor &lt;newest month&gt;: % persistent decline per garden*. Darker
   red means more of the garden is in persistent decline.

   ![Monitor, Sringeri, November 2026](img/map_monitor.png)

2. Switch on *Monitor &lt;month&gt;: top gardens*. Open its attribute table (F6) and sort by the decline share. Each row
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

### 5.6 Comparing Sentinel-1, Sentinel-2 and Sentinel-3

The three sensors answer different questions. Sentinel-2 measures canopy colour, including the red-edge decline the
YLD layers are built on. Sentinel-1 radar measures canopy structure and sees through cloud. Sentinel-3 sees daily
but at 300 m to 1 km.

| | Sentinel-2 (MSI) | Sentinel-1 (C-band radar) | Sentinel-3 (SYN, OLCI, SLSTR) |
|---|---|---|---|
| Pixel in the layers | 10 m (dry season), 40 m (monthly) | 20 m seasonal composites | 300 m (SYN, OTCI), 1 km (LST) |
| Revisit | 5 days, needs clear sky | 6 days (12 days in 2022-2025, with Sentinel-1A alone), any weather | about daily, needs clear sky |
| What it measures | Reflectance: greenness, chlorophyll, red edge, moisture | Backscatter: VV, VH, VH/VV, radar vegetation index | Reflectance, chlorophyll index (OTCI), surface temperature |
| QGIS group | *Sentinel-2 imagery*, *Vegetation indices* | *Sentinel-1* | *Sentinel-3* |
| Main layer | *FCC B8-B4-B3, &lt;year&gt; (Jan-Apr)* | *SAR FCC VV/VH/VH-VV, &lt;year&gt; (Jun-Sep)* | *S3 FCC Oa17/Oa08/Oa06, &lt;year&gt; (Jan-Apr, 300 m)* |

The same Sringeri extent in 2025, each sensor at its own resolution:

| | |
|---|---|
| ![Sentinel-2 false colour, 2025 dry season](img/map_cmp_s2.jpg) | ![Sentinel-1 radar false colour, 2025 monsoon](img/map_cmp_s1.jpg) |
| *Sentinel-2 imagery → FCC B8-B4-B3, 2025 (Jan-Apr)*: 10 m, arecanut and forest in red | *Sentinel-1 → SAR FCC VV/VH/VH-VV, 2025 (Jun-Sep)*: 20 m, in the middle of the monsoon |
| ![Sentinel-3 SYN false colour, 2025 dry season](img/map_cmp_s3.jpg) | ![Sentinel-3 land surface temperature, 2025 dry season](img/map_cmp_lst.jpg) |
| *Sentinel-3 → S3 FCC Oa17/Oa08/Oa06, 2025*: 300 m cells | *Sentinel-3 → LST day (deg C), 2025*: 1 km cells |

**How to compare them in QGIS**

1. **Same place, one layer at a time.** Switch on one layer from each group for the same year and toggle them with
   the eye icon. A swipe plugin such as *MapSwipe Tool* shows two layers on one map.
2. **Side by side.** *View → New 2D Map View* opens a second map. In its settings tick *Synchronize View Center
   with Main Map* and *Synchronize Scale*, then show Sentinel-2 in one and Sentinel-1 or Sentinel-3 in the other.
3. **Pixel size.** Zoom to about 1:10,000 over a valley. A 300 m Sentinel-3 cell covers a whole hamlet of gardens,
   forest and road; a 20 m radar cell covers part of one garden.
4. **Values at one point.** With the *Identify Features* tool set to *Mode: Top Down*, one click reads every
   switched-on layer at that point.
5. **The monsoon.** Tick *Add monthly NDVI / NDRE / YLD-decline layers* when loading. June–September months are
   mostly empty in the Sentinel-2 monthly layers, while the *Sentinel-1 → … (Jun-Sep)* composites cover the whole
   taluk.
6. **Model variants.** The *Variants* group holds land-cover and risk maps trained with other sensor sets (`s1`,
   `s3opt`, `lst`, `all`, and the `_only` sets without Sentinel-2). Compare *Land cover, sensor set s1* with
   *Land cover (final)*, or *P(At-risk) RF, sensor set s1* with *P(At-risk), RandomForest*.

**What the comparison found** (full tables in `outputs/comparison/<taluk>/report.md`):

| Taluk | Sentinel-2 usable, Jun–Sep | Sentinel-2 usable, other months | Monsoon months Sentinel-2 sees < 25 % (of 36) | Sentinel-1 usable, Jun–Sep | Pure arecanut cells, Sentinel-1 20 m | Pure arecanut cells, Sentinel-3 300 m |
|---|--:|--:|--:|--:|--:|--:|
| Sringeri | 42 % | 98 % | 14 | 97 % | 43 % | 1.4 % |
| Sulya | 62 % | 99 % | 5 | 97 % | 58 % | 5.1 % |
| Koppa | 39 % | 99 % | 17 | 97 % | 45 % | 1.1 % |
| Tirthahalli | 40 % | 99 % | 17 | 97 % | 58 % | 5.5 % |

*Usable*: mean share of the taluk with a usable observation in a month, 2018–2026. *Pure*: share of cells containing
arecanut that are at least 80 % arecanut. No 1 km LST cell is.

- **Coverage.** Radar fills the monsoon gap: it misses a quarter of a taluk in only one of the 36 monsoon months.
  Its few empty months are gaps in acquisition, not weather.
- **Resolution.** Sentinel-3 cannot resolve gardens. Its layers are covariates for a whole hamlet, not garden maps.
- **Consistency.** Sentinel-3 SYN agrees with Sentinel-2 averaged to 300 m: NDVI r = 0.83–0.91 across the four
  taluks in 2024 and 2025. Radar barely correlates with NDVI on arecanut (|r| < 0.2), as expected for structure
  against greenness.
- **Separating at-risk from healthy points** (Sringeri, Jeffries–Matusita distance, maximum 2): Sentinel-2 1.99,
  Sentinel-3 optical 1.42, Sentinel-1 1.38, LST 0.56.
- **YLD-risk classifier** (Random Forest, Sringeri, change in κ from Sentinel-2 alone): Sentinel-1 −0.04,
  Sentinel-3 optical −0.03, LST −0.05, all three −0.13. None helps.
- **Plantation map.** Adding a sensor changes κ by at most 0.02 and the arecanut area by −982 to +2,045 ha. Alone,
  Sentinel-1 or Sentinel-3 cannot map gardens (κ 0.33–0.51).
- **Field priority.** The top-10 % priority pixels overlap only partly between sensor sets in Sringeri (Jaccard
  0.17–0.43 when a sensor is added to Sentinel-2, about 0.05 without Sentinel-2), so a sensor change reorders the
  visit list. Use the Sentinel-2 list until field labels decide.
- **Bias.** The YLD proxy labels and the plantation weak labels both come from Sentinel-2, so these tests favour
  Sentinel-2. Only field or reference labels give a fair comparison (section 5.5).

The comparison stage also writes, per taluk:

| File in `outputs/comparison/<taluk>/` | What it shows |
|---|---|
| `maps/cmp_map_01_fcc_side_by_side.png` | One extent, every sensor at its own resolution |
| `maps/cmp_map_02_zoom_pixel_size.png` | Pixel and cell size over one arecanut valley |
| `maps/cmp_map_03_ndvi_cross_sensor.png` | NDVI from Sentinel-2, Sentinel-2 at 300 m and Sentinel-3, and their difference |
| `maps/cmp_map_04_priority_agreement.png` | How many sensor sets put each pixel in the top-10 % priority band (Sringeri) |
| `figures/monthly_sensor_coverage.png` | Monthly coverage by Sentinel-2 and Sentinel-1, with CHIRPS rainfall; crosses mark months with no Sentinel-1 scene |
| `animation/monthly_s2_s1.gif` | Monthly Sentinel-2 and Sentinel-1 side by side, 2018–2026 |
| `tables/m1_availability.csv` … `m7_bias_disclosure.txt` | Availability, spatial fitness, cross-sensor consistency, separability, performance, map agreement, bias |

These are figures, not GIS layers: open them in an image viewer next to QGIS, or read them in the taluk's
`report.md`.

![One extent, every sensor at its own resolution, Sringeri](../../outputs/comparison/sringeri/maps/cmp_map_01_fcc_side_by_side.png)

![Monthly coverage by sensor, Koppa](../../outputs/comparison/koppa/figures/monthly_sensor_coverage.png)

To rebuild the comparison for a taluk, run *Run merged pipeline* with stage **comparison** (section 6). The
Sentinel-1 and Sentinel-3 steps must have run first.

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
| "No outputs found for &lt;taluk&gt;; run the pipeline first." | The repository folder is wrong, or nothing has been produced for that taluk. Check that the folder contains `pipeline/run_pipeline.py` and `outputs/`. |
| Point layers and tables load but rasters are missing | GeoTIFFs are not kept in git. Run *Run merged pipeline* with stage **sentinel** (steps `all`, or `imagery,ancillary,plantation,train,maps`) for the taluk. |
| No *Monitoring* group | The monitor has not been run for that taluk. From `sentinel2/`: `.venv/bin/python scripts/monitor.py --aoi <taluk> --month <YYYY-MM>`. |
| No *Sentinel-1* or *Sentinel-3* layers | These are opt-in steps: add `s1` or `s3` to the Sentinel-2 steps. |
| No OTCI or LST layers for Koppa or Tirthahalli | Only Sentinel-3 SYN was built for these taluks. Run the `s3` step for the taluk to add OTCI and LST; it reads full-orbit granules and can take a day or more. |
| No *Variants* layers for Koppa or Tirthahalli | The sensor-set experiments were run for Sringeri and Sulya. Add the `experiments` step for the taluk. |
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
