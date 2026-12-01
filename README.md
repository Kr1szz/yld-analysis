# Rainfall and Yellow Leaf Disease analysis

Python research pipelines for rainfall forecasting, arecanut plantation mapping, and Yellow Leaf Disease (YLD) risk in Karnataka. The combined pipeline connects rainfall predictions to the satellite YLD classifiers. Its current training data supports **Sringeri**. The separate rainfall and plantation pipelines also cover Sulya.

## Run the combined model

Use Python 3.10 or newer from this repository root:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-combined.txt
python run_combined.py train --jobs 2 --repeats 1
```

The command uses the supplied rainfall workbooks, cached satellite point CSV and Sringeri boundary. It does not download imagery or require Google Earth Engine access. All outputs go to `outputs/combined/sringeri/`. Existing output directories must be empty so a later run cannot silently replace an evaluated experiment. Use `--output outputs/combined/experiment-2` for a new run.

The default compares Random Forest, calibrated SVM and AdaBoost. `--models RandomForest` runs a smaller comparison. `--repeats 3` repeats the spatial validation with three geographic cluster seeds. `--jobs 1` disables process parallelism. Training time depends on these options.

## How the models are connected

1. **Rainfall stage:** reuse the original rainfall loader, calendar features, imputation and Random Forest estimator. Fit a separate model before each January–April month in 2023 and 2024, using only observations dated before that target month. The configuration is fixed for this experiment. The later, 2026 holdout-trained models are not reused.
2. **Monthly join:** pair each forecast with satellite observations from the same month, only at points inside the Sringeri boundary. Rainfall remains taluk-level context. Missing rainfall observations remain missing and forecasts never replace them.
3. **Combined features:** for each point and year, calculate how NDRE, NDMI and NDVI vary with the predicted rainfall across January–April. These six extra features allow different vegetation histories to respond differently to a shared rainfall series.
4. **YLD stage:** train the existing classifier families with satellite features and the six forecast interaction features. The final target remains Healthy versus At-risk, where At-risk combines Stressed and Suspected YLD.
5. **Paired evaluation:** train a satellite baseline on the same locations and geographic folds. Both variants get the same monthly satellite means and observation counts. Only the combined variant gets the rainfall interactions.

Each interaction is the population covariance of the monthly vegetation index and predicted rainfall divided by 100 mm:

```text
rain_cov = mean((vegetation - mean(vegetation))
                * (predicted_rainfall_mm - mean(predicted_rainfall_mm)) / 100)
```

A summary needs at least three valid observations in a four-month season. Otherwise it remains missing for imputation inside each training fold. This feature describes co-variation; it is not an estimated causal effect of rainfall on disease. A forecast copied unchanged onto every point would provide no spatial discrimination, which is why the integration uses monthly vegetation histories.

## Outputs and interpretation

| File | Purpose |
| --- | --- |
| `report.md` | Baseline versus combined results, forecast audit and limitations |
| `classification_comparison.csv` | Held-out spatial metrics for each model and variant |
| `classification_folds.csv` | Fold sizes, scores and selected parameters |
| `oof_predictions.csv` | Predictions made while each location was held out |
| `rainfall_forecasts.csv` | Predictions, training cutoffs, history counts, stale-observation ages and hashes |
| `monthly_fusion_audit.csv` | Monthly satellite/forecast joins used to build features |
| `baseline_features.csv`, `combined_features.csv` | Exact classifier inputs |
| `selected_features.csv` | Whether each final classifier retained rainfall features |
| `combined_model.joblib` | Both stages, feature order, boundary and metadata |
| `metadata.json` | Data fingerprints, versions, seeds, dates and label provenance |
| `final_fit_predictions.csv` | Predictions from models fitted on all labelled training locations; not independent evaluation |

Use the held-out metrics to assess whether fusion helps. The pipeline reports losses as well as gains and does not assume the combined model is superior. Model selection and feature selection occur inside nested spatial validation. The final fitted models may discard rainfall features if they are redundant.

## Prediction with the saved combined model

```bash
python run_combined.py predict \
  --bundle outputs/combined/sringeri/combined_model.joblib \
  --points "sentinel-2 mappings/data/raw/sringeri_points.csv" \
  --output outputs/combined/sringeri/predictions-reloaded.csv
```

This executes the saved rainfall models, rebuilds the combined features, and returns each classifier's At-risk probability and category. The example uses training locations to check the saved pipeline. For spatial inference, supply new locations inside Sringeri with the same monthly input schema and the **same 2023–2024 history window**. Prediction input does not require 2025 outcome observations or labels. The bundle stores the boundary and excludes outside points.

Prediction rows include a `prediction_status`. Locations with fewer than three usable observations in either season, or baseline NDVI below the existing canopy threshold, receive `Not scored` and no probability.

This model's feature cutoff is **30 April 2024**, and its labels refer to **2025**. It is a historical early-warning experiment, not a current-date disease diagnosis service. Later prediction windows require later labelled data and retraining. Probabilities refer to the training categories, not confirmed infection probabilities.

Optional `--rainfall observed.csv` takes original observations with `location,date,rainfall` columns and rainfall in mm. Without it, the supplied workbooks are loaded. Values must be monthly totals with first-of-month dates. The standalone forecast helper rejects duplicate monthly keys. Workbook preparation retains the original duplicate-resolution rules.

For independently collected 2025 YLD labels:

```bash
python run_combined.py train \
  --yld-labels-file field-labels-2025.csv \
  --output outputs/combined/field-label-experiment
```

The file must contain `lon,lat,label`, with Healthy/0, Stressed, or YLD/1 labels, matched within 30 m of satellite sample points. A precomputed notebook feature table cannot substitute for the monthly histories needed by fusion. The pipeline records supplied label provenance; it cannot verify how those labels were collected.

## Evidence limits

- The default labels are proxies derived from weather-adjusted NDRE decline between 2023 and 2025. Spatial scores measure agreement with those proxies, not field-confirmed disease accuracy. Proxy construction uses the full study population, so this is not an independent prospective disease evaluation.
- Only Sringeri has paired satellite samples. Sulya rainfall cannot validate a Sulya disease classifier without corresponding satellite histories and labels.
- The rainfall data has a long 2023 gap. The January 2024 forecast uses a latest observation ten months earlier; missing lag features are imputed and explicitly reported.
- Historical forecasts obey observation-month cutoffs. Actual publication times and historical data revisions are unavailable, so this is a retrospective simulation rather than a fully vintage-aware backtest.
- The experiment contains one outcome year and relatively few labelled locations. It cannot establish performance in future years or other regions.
- The combined model operates on monthly point histories. The existing raster maps continue to use their original satellite models. Applying the combined model to whole rasters requires matching monthly raster histories; seasonal composite rasters alone cannot reproduce these features.

## Existing pipelines

- [Rainfall analysis](rainfall%20analysis/README.md): independent rainfall training, EDA, temporal analysis and optional IMD ingestion. Run `python train_rainfall.py` from that directory after installing its requirements.
- [Sentinel-2 mapping](sentinel-2%20mappings/README.md): imagery processing, plantation mapping, satellite-only models and maps. Run its `scripts/run_all.py` after installing its requirements.

The original outputs and saved models are separate from the combined experiment. `rainfall analysis/rainfall_model/core.py` now provides the shared rainfall implementation; the original `pipeline.py` continues to expose its public helper functions.

## Tests

```bash
python -m pytest tests/test_combined.py -q
```

With the requirements for both original pipelines also installed, `python -m pytest -q` runs all suites from the repository root. Tests cover future-data exclusion, monthly alignment, duplicate joins, location separation, missing history, feature dependence on rainfall predictions, saved-model inference and boundary filtering.
<div align="center">

# Spotting Yellow Leaf Disease from Space

**Rainfall analytics + Sentinel-2 mapping for arecanut Yellow Leaf Disease (YLD) risk in Sringeri and Sulya taluks, Karnataka**

![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-RF%20%7C%20SVM%20%7C%20AdaBoost-F7931E?logo=scikitlearn&logoColor=white)
![Sentinel-2](https://img.shields.io/badge/Sentinel--2-L2A%2C%2010%20m-1c5cab)
![QGIS](https://img.shields.io/badge/QGIS-plugin-589632?logo=qgis&logoColor=white)
![Tests](https://img.shields.io/badge/tests-61%20passing-0ca30c)

</div>

![Project overview: study area, data sources and the six-step method](sentinel-2%20mappings/docs/report/figures/project_overview.png)

YLD is a phytoplasma disease that can cut arecanut yield by about half within three years. Surveys around Sringeri have found it in 87–96% of gardens. Today it is found by ground scouting, a few gardens at a time. This project builds a reproducible, Python-only pipeline that uses **only free data** to answer three questions at taluk scale:

1. **Where is arecanut grown?** A confidence-graded plantation map, with acreage.
2. **Which gardens are declining more than the weather explains?** A YLD-risk ranking for field checks.
3. **Does rainfall help forecast canopy condition?** Official WRD-SMS rain-gauge data feeds the forecast, and an ablation measures the effect.

It runs with one command, and a QGIS plugin opens the results as styled map layers.

---

## Contents

- [Highlights](#highlights)
- [How it works](#how-it-works)
- [Results](#results)
- [Quick start](#quick-start)
- [QGIS plugin](#qgis-plugin)
- [Repository layout](#repository-layout)
- [Testing](#testing)
- [Limitations](#limitations)
- [Data sources](#data-sources)

## Highlights

| | |
|---|---|
| 🌧️ **Rainfall analytics** | WRD-SMS monthly rainfall, 2021–2026. Missing months stay missing; nothing is imputed. Lags respect the calendar, and validation is strictly chronological. |
| 🛰️ **Sentinel-2 pipeline** | Cloud-masked composites from Microsoft Planetary Computer, calibrated against Earth Engine (r = 0.90–0.97). Computes 15 vegetation indices. |
| 🌴 **Plantation map** | Random Forest, SVM and AdaBoost trained on rule-based weak labels, following the NRSC *Coffee Plantation Atlas* method. Confidence-graded, with a stratified labelling kit for accuracy assessment. |
| 🍂 **YLD risk** | NDRE decline adjusted for weather and season, risk classifiers checked with spatial cross-validation, and field-check priority maps drawn on arecanut only. |
| 🔗 **Merged** | Gauge-rainfall features feed the next-month NDRE forecast, joined without look-ahead, and every run reports a with/without ablation. |
| 🗺️ **QGIS plugin** | Run the pipeline and load every output as styled layers, from QGIS. |

## How it works

```mermaid
flowchart LR
    subgraph R["rainfall analysis/"]
        W[WRD-SMS workbooks] --> C[clean & audit] --> F[lag / accumulation features] --> M[RF / SVR<br/>time-series CV + hold-out]
        F --> I[(rainfall_monthly_<br/>integration.csv)]
    end
    subgraph S["sentinel-2 mappings/"]
        P[Sentinel-2, S1, DEM,<br/>WorldCover, ERA5, GEE points] --> X[composites & indices]
        X --> PL[plantation map<br/>RF / SVM / AdaBoost]
        X --> Y[YLD labels & risk models]
        X --> N[next-month NDRE forecast]
        PL --> MP[maps & report]
        Y --> MP
    end
    I -- "gauge features<br/>(origin month only)" --> N
    RP[[run_pipeline.py]] -.-> R
    RP -.-> S
    MP --> Q[[QGIS plugin]]
```

The six steps of the Sentinel-2 stage:

| Step | What happens | Taluks |
|---|---|---|
| **1 Collect** | Sentinel-2 L2A via STAC; Copernicus DEM, ESA WorldCover, Sentinel-1 RTC, OpenStreetMap; geoBoundaries (or KGIS) polygons; the Earth Engine point export parsed from PDF | both |
| **2 Clean** | SCL cloud/shadow mask, removal of the baseline-04.00 reflectance offset, median composites (Jan–Apr each year, Oct–Dec 2024) | both |
| **3 Measure** | 15 indices (NDVI, NDRE, CIre, MTCI, IRECI, PSRI, NDMI, MSI, …) | both |
| **4 Find** | Arecanut plantation map with confidence levels, acreage, labelling kit | both |
| **5 Diagnose** | Healthy / Stressed / Suspected-YLD proxy labels → risk classifiers → field-check priority on arecanut | Sringeri |
| **6 Track** | Next-month NDRE regression (+ gauge rainfall), NDRE change maps | Sringeri / both |

## Results

<table>
<tr>
<td width="50%"><img src="sentinel-2%20mappings/docs/report/figures/sringeri_map_11_landcover_final.jpg" alt="Sringeri land cover"/><br/><sub><b>Sringeri</b>: final land-cover and arecanut map</sub></td>
<td width="50%"><img src="sentinel-2%20mappings/docs/report/figures/sulya_map_11_landcover_final.jpg" alt="Sulya land cover"/><br/><sub><b>Sulya</b>: final land-cover and arecanut map</sub></td>
</tr>
<tr>
<td><img src="sentinel-2%20mappings/docs/report/figures/sringeri_map_08_risk_priority_rf.jpg" alt="YLD field-check priority"/><br/><sub>YLD field-check priority on arecanut (Random Forest)</sub></td>
<td><img src="sentinel-2%20mappings/docs/report/figures/sringeri_map_09_sringeri_taluk_sheet.jpg" alt="Atlas-style taluk sheet"/><br/><sub>Atlas-style taluk sheet (NRSC layout)</sub></td>
</tr>
</table>

**Arecanut acreage (High + Moderate confidence)**

| Taluk | Arecanut | Share of taluk | Rule agreement (κ) |
|---|---:|---:|---:|
| Sringeri | 12,910 ha | 29.1% | 0.86–0.88 |
| Sulya | 24,529 ha | 33.8% | 0.86–0.87 |

**Rainfall forecasting.** Results are for a 12-month chronological hold-out (Nov 2025 – Oct 2026); errors are in mm.

| Location | Random Forest MAE | R² | Seasonal-naive MAE | Persistence MAE |
|---|---:|---:|---:|---:|
| Sringeri | **253** | 0.56 | 258 | 285 |
| Sulya | **203** | 0.44 | 233 | 220 |

**Next-month NDRE forecasting (Sringeri, 2025 hold-out), with and without gauge rainfall**

| Model | Without gauge | With gauge (merged) |
|---|---:|---:|
| Random Forest | **0.0281** (R² 0.78) | 0.0287 (R² 0.77) |
| AdaBoost | 0.0295 | 0.0295 |
| SVR | 0.0308 | 0.0554 |
| Persistence | 0.0323 | 0.0323 |

Random Forest beats persistence by 13%. **Adding gauge rainfall does not help**, which is an honest negative result. Because of the Apr–Dec 2023 gauge gap, 36–55% of the training rows have no gauge value, while every test row does, and the RBF-SVR extrapolates badly on that shift. ERA5 weather already covers these months at every point.

**YLD risk.** With 95 proxy-labelled points, the best classifier reaches κ = 0.24, far below the target of κ ≥ 0.80. The bottleneck is the lack of field-verified labels, not the models. The pipeline accepts field labels via `--yld-labels-file`.

<details>
<summary><b>More figures</b></summary>

![Index time series with rainfall](sentinel-2%20mappings/docs/report/figures/sringeri_eda_index_timeseries_rainfall.png)
![FCC 2023–2025](sentinel-2%20mappings/docs/report/figures/sringeri_map_02_fcc_3yr.jpg)
![Relative NDRE change on arecanut](sentinel-2%20mappings/docs/report/figures/sringeri_map_04b_relative_dndre_arecanut.jpg)
![Arecanut confidence, Sulya](sentinel-2%20mappings/docs/report/figures/sulya_map_10_arecanut_confidence.jpg)

</details>

## Quick start

**Requirements:** Linux or macOS, Python 3.12+, about 4 GB of disk, and internet access for the first Sentinel-2 download.

```bash
git clone https://github.com/Kr1szz/yld-analysis.git
cd yld-analysis

# rainfall stage environment
python3 -m venv .venv
.venv/bin/pip install -r "rainfall analysis/requirements.txt"

# Sentinel-2 stage environment
python3 -m venv "sentinel-2 mappings/.venv"
"sentinel-2 mappings/.venv/bin/pip" install -r "sentinel-2 mappings/requirements.txt"
```

Run the merged pipeline:

```bash
python3 run_pipeline.py                                # rainfall, then Sentinel-2 train/maps/report (both taluks)
python3 run_pipeline.py --sentinel-step all            # first run: download imagery, build composites and plantation maps
python3 run_pipeline.py --stage rainfall               # rainfall stage only
python3 run_pipeline.py --stage sentinel --aoi sringeri --sentinel-step train,report
python3 run_pipeline.py --rainfall-features off        # NDRE regression without gauge features
```

`run_pipeline.py` uses each folder's virtual environment automatically. Downloads are cached in `sentinel-2 mappings/data/imagery/`, so later runs work offline.

<details>
<summary><b>Sentinel-2 options (scripts/run_all.py)</b></summary>

| Flag | Purpose |
|---|---|
| `--aoi sringeri\|sulya\|all` | Taluk(s) to process; add more in `config.AOIS` |
| `--step extract\|boundaries\|imagery\|ancillary\|plantation\|train\|maps\|report\|all` | Run one step or all |
| `--reference-file pts.csv` | Labelled reference points → accuracy and area-adjusted acreage with 95% CIs (Olofsson et al. 2014) |
| `--yld-labels-file f.csv` | Field-verified YLD labels instead of the proxy labels |
| `--boundaries-file kgis.shp` | Official KGIS taluk polygons instead of geoBoundaries |
| `--rainfall-features on\|off` | Gauge-rainfall features in the NDRE regression |

</details>

### Outputs

| Where | What |
|---|---|
| `sentinel-2 mappings/outputs/<taluk>/report.md` | Per-taluk write-up with every metric |
| `…/outputs/<taluk>/maps/` | Study area, FCC, indices, NDRE change, land cover, confidence, risk and taluk sheet (PNG at 300 dpi, plus PDF) |
| `…/outputs/<taluk>/tables/` | Acreage, classification and regression metrics, gauge ablation, labels |
| `…/outputs/<taluk>/labelling/` | Blind 300-point reference sample (CSV/KML) with image chips |
| `…/data/imagery/<taluk>/` | GeoTIFF composites, indices, land cover, confidence and risk rasters |
| `rainfall analysis/` | Cleaned series, features, metrics, plots, `rainfall_analysis_report.md` |

## QGIS plugin

The **YLD Toolkit** plugin (QGIS 3.22+) adds two Processing tools and a menu:

- **Run merged pipeline:** runs `run_pipeline.py` with a live log and a cancel button.
- **Load YLD outputs:** adds a styled `YLD - <Taluk>` group with risk, arecanut confidence, land cover, indices, false colour composites, DEM/WorldCover/Sentinel-1, boundaries, OSM roads and places, field points and rainfall tables. The colours match the PNG maps.

```bash
python3 qgis_plugin/package_plugin.py   # → qgis_plugin/dist/yld_toolkit-0.1.0.zip
```

Install it with *Plugins → Manage and Install Plugins → Install from ZIP*. See [qgis_plugin/README.md](qgis_plugin/README.md) for details.

## Repository layout

```
.
├── run_pipeline.py            # merged runner: rainfall → Sentinel-2
├── rainfall analysis/         # WRD-SMS cleaning, EDA, temporal analysis, RF/SVR, IMD ingestion
├── sentinel-2 mappings/
│   ├── src/s2yld/             # extract, imagery, indices, plantation, labels, models, maps, report, weather …
│   ├── scripts/run_all.py     # Sentinel-2 CLI
│   ├── tests/
│   ├── data/                  # boundaries, raw points, cached imagery
│   └── outputs/               # maps, figures, tables, model bundles per taluk
└── qgis_plugin/               # YLD Toolkit plugin + tests + packaging
```

More detail is in [rainfall analysis/README.md](rainfall%20analysis/README.md) and [sentinel-2 mappings/README.md](sentinel-2%20mappings/README.md).

## Testing

```bash
(cd "rainfall analysis"   && ../.venv/bin/python -m pytest -q)   # 17 tests
(cd "sentinel-2 mappings" && .venv/bin/python -m pytest -q)      # 33 tests
.venv/bin/python -m pytest -q qgis_plugin/tests                   # 11 tests
```

All suites run offline. They cover workbook parsing, gap and zero handling, leakage-free features, chronological hold-outs, PDF extraction, index formulas, the reflectance offset, weak-label rules, the stratified accuracy estimator (it reproduces Olofsson et al. 2014), the origin-month gauge join, and the plugin's layer discovery.

## Limitations

- **The YLD labels are proxies** derived from spectral change, not field diagnoses. Treat the risk maps as a relative ranking for field visits.
- **The arecanut map is a first pass** trained on weak labels. Its area depends on the confidence threshold until the reference sample is labelled.
- **10 m pixels** are larger than a single palm. Arecanut, coffee, pepper and shade trees mix within a pixel.
- **Monsoon cloud** removes most June–September optical observations.
- **The gauge record** has a nine-month gap (Apr–Dec 2023), and the WRD-SMS data is provisional.
- **geoBoundaries outlines date from 2018** (Sulya predates the Kadaba split). Use KGIS polygons where available.

## Data sources

Karnataka WRD-SMS rainfall (via [Karnataka WRIS](https://kwris.aciwrm.org/RainfallAnalytics.aspx)) · Copernicus Sentinel-2 L2A and Sentinel-1 RTC, Copernicus DEM, ESA WorldCover (via [Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/)) · ERA5 reanalysis (via [Open-Meteo](https://open-meteo.com/)) · [geoBoundaries](https://www.geoboundaries.org/) · © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors · method and map layout after the NRSC/ISRO *Coffee Plantation Atlas of India*.

---

<sub>Gopal Krishna JS · MCA, RV College of Engineering, Bengaluru</sub>
