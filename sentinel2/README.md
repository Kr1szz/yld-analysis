# Sentinel-2 arecanut and YLD mapping: Sringeri and Sulya taluks (Python only)

This pipeline implements the project paper's six steps for **Sringeri** (Chikkamagaluru) and **Sulya** (Dakshina Kannada). Its plantation mapping and atlas-style cartography follow the **NRSC Coffee Plantation Atlas of India**. Everything is Python; maps are static PNG/PDF made with matplotlib.

| Paper step | What the pipeline does | Taluks |
|---|---|---|
| 1 Collect | Sentinel-2 L2A from Microsoft Planetary Computer (no account needed). Ancillary data: Copernicus DEM, ESA WorldCover, Sentinel-1 RTC, OpenStreetMap. Boundaries from geoBoundaries, replaceable with KGIS. The GEE point table is parsed from the PDF. | both (points: Sringeri) |
| 2 Clean | SCL cloud and shadow mask, BOA-offset removal, median composites for Jan-Apr (each year) and Oct-Dec. | both |
| 3 Measure | All 15 Table I vegetation indices. | both |
| 4 Find | **Arecanut plantation map** (RF / SVM / AdaBoost), confidence-graded, with acreage statistics and a labelling kit for accuracy assessment. | both |
| 5 Diagnose | Healthy / Stressed / Suspected-YLD labels (proxy, or field labels when supplied). RF / SVM / AdaBoost risk models. Risk mapped **on arecanut only** as field-check priority bands. | Sringeri |
| 6 Track | Next-month NDRE regression (RF / SVR / AdaBoost), plus NDRE change maps (raw and relative to typical gardens). | Sringeri (regression); both (maps) |

## Setup

### Rainfall–satellite fusion

`pipeline/run_combined.py` (or `pipeline/run_pipeline.py --stage combined`) connects month-by-month rainfall forecasts to the monthly satellite histories, trains the YLD classifiers with the fused features and compares them with a satellite baseline on the same spatial folds. Its code lives here (`src/s2yld/fusion.py`, `combined.py`, `combined_plots.py`); its outputs go to `outputs/combined/sringeri/`. See the [repository README](../README.md#results) for results.

The fusion experiment covers Sringeri, with 2023–2024 predictor histories and 2025 outcome labels. The raster maps below keep their original satellite-only models.

```bash
cd sentinel2
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt          # minimum versions
# or, the exact tested environment:  .venv/bin/pip install -r requirements.lock
```

Every catalogue search writes a scene manifest (`data/manifests/<taluk>/manifest_<product>.csv`). `--use-manifest` replays exactly those items. See [Testing](../README.md#testing) for the Docker image and the conda file.

## Run

```bash
.venv/bin/python scripts/run_all.py --aoi all --step all            # everything, both taluks
.venv/bin/python scripts/run_all.py --aoi sulya --step maps          # one taluk, one step
.venv/bin/python -m pytest -q                                        # offline tests
```

From the repository root, `python3 pipeline/run_pipeline.py --stage sentinel` runs the same steps after the rainfall stage. Steps run in this order: `extract`, `boundaries`, `imagery`, `ancillary`, `plantation`, `train`, `maps`, `report`. Downloads are cached, so re-runs are quick.

### Options

| Flag | Purpose |
|---|---|
| `--aoi sringeri\|sulya\|all` | Choose the taluk(s). Add more in `config.AOIS`. |
| `--reference-file pts.csv` | Labelled reference points (CSV, KML or GeoJSON). Adds the accuracy assessment and area-adjusted acreage with 95% CIs. |
| `--yld-labels-file f.csv` | Field YLD labels: `lon,lat,label` matched to the GEE points, the field schema with `yld_severity` 0–4 (see [field-label plan](#field-label-plan-and-field-schema-opt-in)), or the notebook's `Sringeri_YLD_ML_Features.csv` (`YLD_Hotspot_Flag` plus `.geo`). |
| `--boundaries-file kgis.shp` | Official KGIS taluk polygons instead of geoBoundaries. |
| `--repeats N` | Spatial-CV repeats for the YLD classifiers. |

## Multi-sensor extension (opt-in steps)

These steps are never part of `--step all`; with none of them, the published Sentinel-2 results are reproduced byte for byte (`pipeline/tests/test_reproducibility.py`).

| Step | Data | Writes |
|---|---|---|
| `s1` | Sentinel-1 RTC, S1A descending: 20 m seasonal composites (VV, VH, VH−VV, RVI) for 2018–2026 dry, monsoon and post-monsoon (Oct–Dec 2026 is skipped: it ends after November 2026), plus a monthly point table (3 × 3 windows of 10 m pixels) | `data/imagery/<taluk>/anc_s1_<year>_<season>.tif`, `s1_points_monthly.csv`; maps, figures and a report in `../outputs/sentinel1/<taluk>/` |
| `s3` | Sentinel-3 SYN reflectance and OLCI OTCI/GIFAPAR (~300 m), SLSTR LST (~1 km): seasonal medians of valid observations, the 15 Sentinel-2 indices on SYN, monsoon observation counts, a monthly LST point table | `data/imagery/<taluk>/s3_*.tif`, `s3_lst_points_monthly.csv`; `../outputs/sentinel3/<taluk>/` |
| `experiments` | Every `SENSOR_SETS` variant against the Sentinel-2 baseline on identical folds: plantation map (both taluks), YLD classifier, next-month NDRE regression grid and fusion windows (Sringeri) | `../outputs/experiments/<taluk>/<variant>/`, `../outputs/combined/sringeri/variants/` |
| `comparison` | Availability, spatial fitness, cross-sensor consistency, separability, performance and map agreement per sensor | `../outputs/comparison/<taluk>/` |

```bash
python scripts/run_all.py --aoi all --step s1
python scripts/run_all.py --aoi all --step s3
python scripts/run_all.py --aoi all --step experiments --variants all    # or e.g. baseline,s1
python scripts/run_all.py --aoi all --step comparison
```

Sentinel-3 cells (~300 m optical, ~1 km LST) span many gardens: they are covariates and a comparison, never garden-level maps. The Sentinel-3 readers follow the product structure recorded in `../docs/references/s3_product_inspection.md` (`scripts/inspect_s3.py`).

## Feature extraction: drainage, spread and time series (opt-in)

The `features` step builds three groups of covariates and their maps. The classifier variants that use them run through the `experiments` step like the sensor sets (`--variants hydro,spread,hydro_spread,timeseries`; registry `config.FEATURE_SETS`).

| Group | Module | Layers / features | Data |
|---|---|---|---|
| Drainage and waterlogging | `hydro.py`, `waterways.py`, `soil.py`, `drainage_features.py` | `twi`, `flow_acc_log`, `hand`, `dist_drainage_m`, `dist_stream_m`, `soil_clay_0_30`, `soil_sand_0_30` → `anc_hydro.tif`, `anc_soil.tif` | Copernicus DEM (hydrology at 30 m: priority-flood fill, D8, TWI = ln(a/tan β) with slope floor 0.001, HAND to drainage cells with ≥ 0.5 km² upstream); OSM `waterway=river\|stream\|canal\|drain` (cached GeoPackage); SoilGrids 2.0 WCS, 250 m |
| Spread | `spread.py` | `nb_atrisk_share_{1,2,5}km`, `nb_atrisk_idw`, `nb_dist_atrisk_m`; Gi* and local Moran hotspots | Training labels only, computed inside every CV fold through the `fold_features` hook of `models.run_classification` (a test point never sees its own or any other test label) |
| Time series | `timeseries.py` | 19 features: harmonic mean, trend, two amplitudes/phases and residual SD of NDRE and NDVI, Theil–Sen slope, largest negative NDRE break, valid months → `ts_features.tif` | Cached monthly composites (40 m), 2023-01 to 2024-04 (before the label period) |

```bash
python scripts/run_all.py --aoi all --step features                     # rasters, maps, figures, report
python scripts/run_all.py --aoi sringeri --step experiments --variants hydro,spread,hydro_spread,timeseries
```

Points and pixels read the same rasters with the same nearest-cell rule, so a point and the pixel containing it get identical values. Layers that cannot be built (OSM or SoilGrids unreachable) are left out of the feature list, never filled. Outputs: `../outputs/features/<taluk>/` (maps 15–19, figures, `tables/hotspot_summary.csv`, `report.md`); variants under `../outputs/experiments/<taluk>/<variant>/`. Sulya has no labelled points, so it gets the maps, the grid hotspots and the `hydro` plantation variant only.

## Monsoon cloud gaps (opt-in)

June–September scenes over the Western Ghats are almost entirely cloud: the standard monthly rule (scenes below 80 % cloud, the 4 clearest dates) keeps 0–2 dates a month and July is usually empty. The `monsoon` step deals with the gaps in three layers, all kept separate from the default products:

| Layer | What it does | Where |
|---|---|---|
| 1. Recover real observations | Rebuilds Jun–Sep composites from every acquisition (up to 12 dates, no scene cloud limit). Pixels are still SCL-masked, and on dates where every tile is above 80 % cloud the mask is grown by one 40 m pixel against cloud and shadow edges. A date the standard rule keeps is never masked further, so recovery only adds observations. | `data/imagery/<aoi>/monthly_recovered/`, `tables/monsoon_recovery_rasters.csv` |
| 2. Radar estimate | For point-months still missing, a gradient-boosted model of NDRE/NDVI from Sentinel-1 VV, VH, VH/VV, RVI, month and the point's dry-season mean. Validated leave-one-monsoon-season-out on the monsoon observations that do exist. | `data/raw/<aoi>_points_gapfilled.csv` |
| 3. Harmonic / point-mean fallback | Months without radar get the next-best method in the validation ranking. | same file |

Every value in the filled table carries `source_<index>` (`observed`, `radar`, `harmonic`, `point mean`) and `est_rmse_<index>` (0 for observations, the validation RMSE for estimates). Sringeri validation on 229 held-out monsoon observations: NDRE RMSE 0.054 with radar, against 0.060 for the point mean and 0.061 for the harmonic fit (monsoon NDRE SD 0.076). Estimates are for continuity and display (time-series plots, animations). They are **not** used for labels, month-to-month change or the default training, which still use observations only.

```bash
python scripts/run_all.py --aoi all --step monsoon     # needs the s1 step's point table for the radar layer
```

Outputs: `../outputs/gapfill/<taluk>/` (tables, `figures/monsoon_recovery_coverage.png`, `monsoon_fill_validation.png`, `monsoon_example_series.png`, `report.md`). Sulya has no labelled points, so it gets the raster recovery only.

## Field-label plan and field schema (opt-in)

The proxy labels come from NDRE change, so the models can only be checked properly against garden visits. The `fieldplan` step says where to go and what to record.

- **Where.** Interior arecanut pixels of the final map, stratified by priority band (Top 10% / Next 15% / Remaining 75%) × uncertainty tercile. The terciles are cut within each band: across the whole taluk, high risk always comes with high model disagreement, so taluk-wide terciles would leave "top band, low uncertainty" empty. The default is 10 visits per stratum (90 in total), at least 300 m apart, with an optional limit on distance to an OSM road.
- **Score.** Sringeri uses the Random Forest P(at-risk), with the SD across RF, SVM and AdaBoost as the uncertainty. Sulya has no labelled points and so no risk model. There, the score is the share of clear months since January 2024 in which the pixel was flagged Suspected (the YLD-spread proxy), and the uncertainty is its standard error.
- **What to record** (checked on load): `point_id, lon, lat, visit_date, yld_severity, garden_area_ha, drainage, surveyor, photo_ref, notes`.
  - `yld_severity`: 0 none, 1 slight yellowing of the outer whorl, 2 moderate, 3 severe, 4 crown reduction or dead.
  - `drainage`: good, moderate or poor.
  - `garden_area_ha`: optional.
- **Using the filled file.** Pass it as `--yld-labels-file`. Severity ≥ 2 counts as at risk (`--severity-threshold`), and the 0–4 value is kept for ordinal models. For training, only visits within 30 m of a GEE point can be paired with the point time series; the others are dropped and counted. With the same file, `fieldplan` also compares the field severity with the maps: proxy label against field label (confusion matrix, κ), and mean severity per priority band with Spearman ρ.

```bash
python scripts/run_all.py --aoi all --step fieldplan                                   # 90 visits per taluk
python scripts/run_all.py --aoi sringeri --step fieldplan --fieldplan-per-stratum 8 --fieldplan-max-road-m 500
python scripts/run_all.py --aoi sringeri --step fieldplan --yld-labels-file visits_filled.csv
```

Outputs go to `../outputs/fieldwork/<taluk>/`:
- `field_plan.csv`: blind to the priority band, for the surveyors;
- `tables/field_plan_key.csv` and `tables/field_plan_strata.csv`;
- `field_plan.kml`;
- `maps/map_14_field_plan.png`;
- `report.md`.

`field_plan.gpkg`, the map PDF and `chips/` (600 m image windows per visit, reusing the labelling kit) are kept locally and not tracked.

## Ordinal severity models (opt-in)

`--step ordinal` (Sringeri; needs the train step's tables) treats YLD as ordered rather than yes/no. It runs three models on the published spatial folds with the published preprocessing:
- Frank & Hall: K−1 Random Forests for P(y > k);
- proportional-odds logistic regression;
- a nominal multi-class Random Forest as the reference.

It reports quadratic weighted κ, MAE in classes, Spearman ρ of the expected severity, and the binary at-risk metrics derived from the ordinal predictions, and draws `map_22_predicted_severity` (arecanut only). The target is the field severity 0–4 when the labels carry `yld_severity`, otherwise the proxy classes Healthy < Stressed < Suspected YLD.

With the proxy labels only 2 points are Suspected YLD, so the models effectively separate Healthy from Stressed. Frank & Hall reaches QWK 0.20 and binary κ 0.25, against 0.22 for the published binary RF. The step is built for field severity. Outputs: `../outputs/ordinal/<taluk>/`.

```bash
python scripts/run_all.py --aoi sringeri --step ordinal
```

## Garden-level analysis (opt-in)

`--step gardens` turns the arecanut map into garden objects:
1. Start from pixels with arecanut confidence of at least moderate, inside the taluk.
2. Open with a 3 × 3 cross to cut one-pixel bridges, then take 4-connected components.
3. Split patches over 5 ha with a marker watershed (`scipy.ndimage.watershed_ift`). NDVI texture (the 3 × 3 SD of the dry-season NDVI) marks bunds, paths and shade-tree lines; its top 10 % within the patch acts as a barrier, and markers sit at the distance maxima between barriers and edges.
4. Drop pieces under 0.2 ha.

`--gardens-file` (digitised polygons, any vector format) replaces the segmentation.

Each garden gets:
- the median and IQR of every classification feature over its 20 m pixels (the published raster recipe);
- area, perimeter, compactness and elongation.

On Sringeri, a Random Forest (the published pipeline) is trained on the same labelled points two ways: with the point's own features and with its garden's features. The folds are spatial blocks of garden centroids, so a garden is never split across folds. A final garden-level model ranks every garden into priority bands.

Only 27 of the 95 labelled points fall inside a segmented garden. With so few, neither level beats chance (κ around zero, and it moves by ±0.1 between runs), so the comparison waits for field labels. Sulya has no labelled points and gets the garden objects and shape metrics only.

```bash
python scripts/run_all.py --aoi all --step gardens
python scripts/run_all.py --aoi sringeri --step gardens --gardens-file digitised_gardens.gpkg
```

Outputs go to `../outputs/gardens/<taluk>/`:
- `tables/garden_risk.csv`, one row per garden;
- `tables/garden_vs_pixel_summary.csv`;
- `maps/map_23_garden_priority.png`;
- `maps/map_24_garden_segmentation_check.png`, the 3 × 3 km window with the most arecanut;
- `report.md`.

`gardens.gpkg` is kept locally and not tracked.

## Next visits and the QField package (opt-in)

`--step next-visits` picks the next gardens to visit (active learning):
- each garden gets a score and an uncertainty: on Sringeri, the RF P(at-risk) and the SD across RF, SVM and AdaBoost; on Sulya, the decline proxy and its standard error;
- gain = rank(score) × rank(uncertainty), so high-risk gardens the models disagree on come first;
- gardens with a field label already (from `--yld-labels-file`) are skipped;
- picks are greedy by gain with the same minimum spacing as the field plan; ties break on a seeded order, so the list is the same for the same seed.

`--step qfield` packs the stratified plan and the next visits for a phone:
- `yld_field_<taluk>.gpkg` has two layers: the visits (with the empty form columns of the field schema) and the garden polygons by priority band;
- `yld_field_<taluk>.qgs` has the form: severity 0–4 and drainage as drop-downs, a date that defaults to today, a photo field saving to `DCIM/`, and read-only `point_id`, `lon` and `lat`. It also has OpenStreetMap and Esri imagery basemaps, with relative paths throughout.

The project is built inside QGIS's own Python, found through `QGIS_PREFIX_PATH`, `/opt/qgis-git` or `/usr`. Without QGIS the GeoPackage is still written, and `qfield_package.md` gives the command to build the project later. Copy the whole `qfield/` folder to the phone, or use QFieldSync.

Back from the field, `--qfield-import` reads the edited GeoPackage:
- it keeps the rows with a severity and checks them against the field schema;
- every problem is listed, and nothing is written if any is found;
- the rows are merged into `outputs/fieldwork/<taluk>/field_labels.csv`; for a point visited twice, the latest `visit_date` wins.

```bash
python scripts/run_all.py --aoi all --step next-visits --next-visits-n 30
python scripts/run_all.py --aoi all --step qfield
python scripts/run_all.py --aoi sringeri --step qfield --qfield-import yld_field_sringeri.gpkg
python scripts/run_all.py --aoi sringeri --step fieldplan --yld-labels-file ../outputs/fieldwork/sringeri/field_labels.csv
```

Outputs go to `../outputs/fieldwork/<taluk>/`:
- `next_visits.csv` (form), `next_visits.kml`, `tables/next_visits_key.csv` (score, uncertainty, gain);
- `qfield_package.md`;
- `qfield/` (not tracked; rebuild with the step).

## Monthly monitoring (opt-in)

`scripts/monitor.py` (or `../pipeline/run_monitor.py`) reports one month for one taluk:
- the decline proxy per garden: the share of clear arecanut pixels flagged Suspected this month, and the share in persistent decline (Suspected in at least half of the clear months of the last 24, minimum 3);
- the change since the previous month (new, still persistent, recovered);
- the top gardens to visit;
- the data coverage: Sentinel-2 clear share and Sentinel-1 availability.

The units are the gardens of `--step gardens`; without them, 200 m cells of arecanut.

The saved classifier bundles describe the Jan–Apr 2024 dry season. The monitor checks a bundle's features and as-of date against the month, and refuses to score with it when they do not match. The refusal is written in the report. Missing monthly composites are built (`--no-download` uses the cache only). A month whose inputs have not changed is not recomputed unless `--force`.

```bash
python scripts/monitor.py --month 2025-12 --aoi all
```

Outputs go to `../outputs/monitoring/<taluk>/<YYYY-MM>/`:
- `tables/unit_status.csv`, `tables/top_gardens.csv`, `tables/coverage.csv`;
- `maps/map_25_monitor_status.png`, `maps/map_26_monitor_change.png`;
- `report.md`, `inputs.json`.

[Monitor figures for November 2026 are being recomputed with the 2018 reference and the 24-month window.]

## Study areas (`aois.yaml`)

`--aoi <name>` accepts every enabled entry of `aois.yaml`. Each entry gives:
- the taluk and district names as in geoBoundaries ADM3, with the spellings that match them;
- whether labelled GEE points exist (point-based steps skip the taluk otherwise);
- an optional `boundary_file`;
- optional `start_year`: the first dry season (default 2018 for every taluk);
- optional `in_all: false`: the taluk runs only when named.

`--aoi all` runs the taluks with `in_all`, which are still Sringeri and Sulya, so the published run is unchanged.

Every taluk runs from 2018, the first usable Sentinel-2 L2A dry season on Planetary Computer:
- dry-season composites for every year from 2018 to 2026 (maps show 2018, 2022 and 2026). 2023–2025 (the published composites, with the classifier years and the plantation season) are 10 m from the 12 clearest dates; the other years are 20 m from the 6 clearest dates, about a sixth of the download, enough for yearly index and change maps. Each date is cached in `_daycache/` as it downloads, so a failed read or a restart repeats only that date;
- monthly frames from January 2018 to November 2026 (`C.LAST_MONTH`, the last complete month), for Sentinel-2 and for the Sentinel-1/3 monthly composites;
- Sentinel-1 and Sentinel-3 seasonal composites from 2018;
- the decline proxy against the same month of 2018, with persistence over a rolling 24-month window.
- the rainfall normal (CHIRPS v3, monthly, cached from 1991) is 1991–2017, the 27 years before the analysis period; a step refuses to compute a normal from fewer than 20 cached years.

The classifier's labels are not data years: they stay the GEE-point NDRE change from 2023 to 2025 (`BASELINE_YEAR`, `FINAL_YEAR`), because the GEE points have no earlier data. A label run from 2018 to 2025 on the Planetary Computer point table is a separate temporal run (`--label-years 2018,2025 --point-source pc`).

Koppa and Tirthahalli (`--aoi koppa`, `--aoi thirthahalli`) get the steps that need no labelled points, as Sulya does: plantation map, decline proxy, rain–YLD, YLD spread, gardens and monitoring. The Jan–Apr 2022 composite mixes processing baselines below and from 04.00 (the switch was on 25 January 2022), so each date gets its own BOA offset.

Narasimharajapura is a disabled template; `--aoi narasimharajapura` refuses it until `enabled: true`.

## Labelling workflow: turn the first-pass arecanut map into an assessed map

1. Run `--step plantation`. It writes `outputs/sentinel2/<taluk>/labelling/` (at the repository root), containing about 300 stratified random points:
   - `reference_points.csv` and `.kml`, which are blind (no predicted class shown)
   - `reference_chips.pdf`, with FCC, true-colour and NDVI-change chips for each point
2. Open the KML in **Google Earth Pro**. Using the chips as a guide, set each point's `label` to one of: `Arecanut`, `Forest & other tree crops`, `Other vegetation` or `Non-vegetation`. Field GPS checks are best.
3. Re-run `--step plantation --reference-file ../outputs/sentinel2/<taluk>/labelling/reference_points.csv` (or your KML).

The report then gives overall, user's and producer's accuracy, kappa, and **area-adjusted arecanut acreage with 95% confidence intervals** (Olofsson et al. 2014; Stehman 2014).

## Outputs (per taluk, under `../outputs/sentinel2/<taluk>/`)

- `report.md`: the full write-up. `outputs/sentinel2/report.md` is an index of both taluks.
- `maps/`:
  - `map_01` study area
  - `map_02` FCC, true colour and SWIR FCC
  - `map_03` NDVI, NDRE and NDMI
  - `map_04` and `map_04b` ΔNDRE, raw and relative to arecanut
  - `map_05` and `map_06` YLD points
  - `map_07` and `map_08` YLD risk probability and field-check priority
  - `map_09` **atlas-style taluk sheet**
  - `map_10` arecanut confidence
  - `map_11` land-cover map
  - Every map is PNG (300 dpi) plus PDF; the PDFs are print copies and are not tracked in git.
- `figures/`: EDA and model diagnostics (Sringeri).
- `tables/`: acreage, rule agreement, confidence areas, YLD metrics, risk priority areas, calibration, labels.
- `labelling/`: the reference sample kit.
- `models/`: joblib bundles with model, feature order, data hash and versions. `_*_state.joblib` files are intermediate step state and are not tracked in git.
- `data/imagery/<taluk>/`: composites, index rasters, ancillary layers, and land-cover, arecanut-confidence and risk GeoTIFFs.

## Caveats

- **The arecanut map is a first pass trained on weak labels**, using rules that encode "irrigated evergreen canopy on valley floors near cultivation". Area depends heavily on the probability threshold, so it is reported as a confidence range until reference labels are added.
- **YLD labels are proxies** unless field labels are supplied. The risk map is a relative ranking for field checks.
- **Pixel size:** Sentinel-2 is 10 m, against the atlas's 2.5 m. Coffee, arecanut and shade canopy mix (atlas p. 45).
- **Boundaries:** geoBoundaries outlines date from 2018. Sulya predates the Kadaba split. Use KGIS where available.
- See [`docs/references/references.md`](../docs/references/references.md) for every source and how it is used. The Earth Engine point export (`Sringeri_3Y_Dataset.pdf`) is in `data/raw/`.
