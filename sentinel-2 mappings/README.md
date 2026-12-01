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

### Combined rainfall and YLD model

The repository also provides `run_combined.py` at its root. It connects historical rainfall predictions to monthly satellite histories, trains the YLD classifiers with the combined features, and compares them with a satellite baseline on the same spatial folds. See the [combined pipeline guide](../README.md) for installation, training and saved-model prediction.

The combined experiment currently covers Sringeri, with 2023–2024 predictor histories and 2025 outcome labels. Its outputs are separate from the raster maps below, which retain their original satellite-only models.

```bash
cd "sentinel-2 mappings"
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Run

```bash
.venv/bin/python scripts/run_all.py --aoi all --step all            # everything, both taluks
.venv/bin/python scripts/run_all.py --aoi sulya --step maps          # one taluk, one step
.venv/bin/python -m pytest -q                                        # offline tests
```

Steps run in this order: `extract`, `boundaries`, `imagery`, `ancillary`, `plantation`, `train`, `maps`, `report`. Downloads are cached, so re-runs are quick.

### Options

| Flag | Purpose |
|---|---|
| `--aoi sringeri\|sulya\|all` | Choose the taluk(s). Add more in `config.AOIS`. |
| `--reference-file pts.csv` | Labelled reference points (CSV, KML or GeoJSON). Adds the accuracy assessment and area-adjusted acreage with 95% CIs. |
| `--yld-labels-file f.csv` | Field YLD labels. Either `lon,lat,label` matched to the GEE points, or the notebook's `Sringeri_YLD_ML_Features.csv` (`YLD_Hotspot_Flag` plus `.geo`). |
| `--boundaries-file kgis.shp` | Official KGIS taluk polygons instead of geoBoundaries. |
| `--repeats N` | Spatial-CV repeats for the YLD classifiers. |

## Labelling workflow: turn the first-pass arecanut map into an assessed map

1. Run `--step plantation`. It writes `outputs/<taluk>/labelling/`, containing about 300 stratified random points:
   - `reference_points.csv` and `.kml`, which are blind (no predicted class shown)
   - `reference_chips.pdf`, with FCC, true-colour and NDVI-change chips for each point
2. Open the KML in **Google Earth Pro**. Using the chips as a guide, set each point's `label` to one of: `Arecanut`, `Forest & other tree crops`, `Other vegetation` or `Non-vegetation`. Field GPS checks are best.
3. Re-run `--step plantation --reference-file outputs/<taluk>/labelling/reference_points.csv` (or your KML).

The report then gives overall, user's and producer's accuracy, kappa, and **area-adjusted arecanut acreage with 95% confidence intervals** (Olofsson et al. 2014; Stehman 2014).

## Outputs (per taluk, under `outputs/<taluk>/`)

- `report.md`: the full write-up. `outputs/report.md` is an index of both taluks.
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
  - Every map is PNG (300 dpi) plus PDF.
- `figures/`: EDA and model diagnostics (Sringeri).
- `tables/`: acreage, rule agreement, confidence areas, YLD metrics, risk priority areas, calibration, labels.
- `labelling/`: the reference sample kit.
- `models/`: joblib bundles with model, feature order, data hash and versions.
- `data/imagery/<taluk>/`: composites, index rasters, ancillary layers, and land-cover, arecanut-confidence and risk GeoTIFFs.

## Caveats

- **The arecanut map is a first pass trained on weak labels**, using rules that encode "irrigated evergreen canopy on valley floors near cultivation". Area depends heavily on the probability threshold, so it is reported as a confidence range until reference labels are added.
- **YLD labels are proxies** unless field labels are supplied. The risk map is a relative ranking for field checks.
- **Pixel size:** Sentinel-2 is 10 m, against the atlas's 2.5 m. Coffee, arecanut and shade canopy mix (atlas p. 45).
- **Boundaries:** geoBoundaries outlines date from 2018. Sulya predates the Kadaba split. Use KGIS where available.
- See `docs/references.md` for every source and how it is used.
