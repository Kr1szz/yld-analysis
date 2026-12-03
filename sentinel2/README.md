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
.venv/bin/pip install -r requirements.txt
```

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
| `--yld-labels-file f.csv` | Field YLD labels. Either `lon,lat,label` matched to the GEE points, or the notebook's `Sringeri_YLD_ML_Features.csv` (`YLD_Hotspot_Flag` plus `.geo`). |
| `--boundaries-file kgis.shp` | Official KGIS taluk polygons instead of geoBoundaries. |
| `--repeats N` | Spatial-CV repeats for the YLD classifiers. |

## Multi-sensor extension (opt-in steps)

These steps are never part of `--step all`; with none of them, the published Sentinel-2 results are reproduced byte for byte (`pipeline/tests/test_reproducibility.py`).

| Step | Data | Writes |
|---|---|---|
| `s1` | Sentinel-1 RTC, S1A descending: 20 m seasonal composites (VV, VH, VH−VV, RVI) for 2023–2025 dry, monsoon and post-monsoon, plus a monthly point table (3 × 3 windows of 10 m pixels) | `data/imagery/<taluk>/anc_s1_<year>_<season>.tif`, `s1_points_monthly.csv`; maps, figures and a report in `../outputs/sentinel1/<taluk>/` |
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
