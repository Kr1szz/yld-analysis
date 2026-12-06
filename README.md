# Spotting Yellow Leaf Disease from Space

**Rainfall analytics, Sentinel-2 mapping, a Sentinel-1/Sentinel-3 multi-sensor comparison and rainfall–satellite fusion for arecanut Yellow Leaf Disease (YLD) risk in Sringeri, Sulya, Koppa and Tirthahalli taluks, Karnataka (2018 – November 2026)**

![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-RF%20%7C%20SVM%20%7C%20AdaBoost-F7931E?logo=scikitlearn&logoColor=white)
![Sentinel-2](https://img.shields.io/badge/Sentinel--2-L2A%2C%2010%20m-1c5cab)
![Sentinel-1](https://img.shields.io/badge/Sentinel--1-RTC%20VV%2FVH%2C%2020%20m-5a5a5a)
![Sentinel-3](https://img.shields.io/badge/Sentinel--3-SYN%20%7C%20OTCI%20%7C%20LST-b5541c)
![QGIS](https://img.shields.io/badge/QGIS-plugin-589632?logo=qgis&logoColor=white)
[![tests](https://github.com/Kr1szz/yld-analysis/actions/workflows/tests.yml/badge.svg)](https://github.com/Kr1szz/yld-analysis/actions/workflows/tests.yml)

![System architecture: rainfall, Sentinel-2 and the fusion and test stage, from data to monitoring](docs/figures/system_overview.png)

Yellow Leaf Disease is a phytoplasma disease of arecanut that can halve yield within three years of infection; surveys around Sringeri have recorded it in 87–96% of gardens. It is currently found by ground scouting, a few gardens at a time. This repository contains a reproducible, Python-only system that uses **only free data** to answer four questions at taluk scale:

1. **Where is arecanut grown?** A confidence-graded plantation map with acreage statistics.
2. **Which gardens are declining more than the weather explains?** A YLD-risk ranking for field checks.
3. **How predictable is monthly rainfall?** Gauge-based forecasts with strictly chronological validation.
4. **Does rainfall add information to the satellite models?** Two controlled experiments: gauge features in the canopy forecast, and rainfall forecasts fused into the YLD classifier.

A single command runs every stage, all outputs are written to one `outputs/` folder, and a QGIS plugin loads the results as styled map layers. The full write-up is the [consolidated project report](docs/report/YLD_Consolidated_Report.pdf).

---

## Contents

- [Highlights](#highlights)
- [What is new](#what-is-new)
- [Pipeline](#pipeline)
  - [System design](#system-design)
- [Results](#results)
  - [Four taluks, 2018–2026](#four-taluks-20182026)
- [Quick start](#quick-start)
- [Outputs](#outputs)
- [Repository layout](#repository-layout)
- [QGIS plugin](#qgis-plugin)
- [Project report and presentation](#project-report-and-presentation)
- [Testing](#testing)
- [Limitations](#limitations)
- [Data sources](#data-sources)

## Highlights

| Component | Summary |
|---|---|
| **Rainfall analytics** | Karnataka WRD-SMS monthly rainfall, 2021–2026. Missing months stay missing and nothing is imputed; lags follow the calendar, and validation is strictly chronological with seasonal-naive and persistence baselines. |
| **Sentinel-2 pipeline** | Cloud-masked composites from Microsoft Planetary Computer, calibrated against Earth Engine values (r = 0.90–0.97), and 15 vegetation indices. |
| **Plantation map** | Random Forest, SVM and AdaBoost trained on rule-based weak labels, following the NRSC *Coffee Plantation Atlas* method; confidence-graded, with a stratified labelling kit for design-based accuracy assessment. |
| **YLD risk** | NDRE decline adjusted for weather and season, classifiers evaluated with spatially blocked cross-validation, and field-check priority maps restricted to arecanut. |
| **Rainfall–satellite fusion** | Month-by-month rainfall forecasts, each fitted only on earlier observations, enter the YLD classifiers as index–rainfall covariance features and are compared with a satellite-only baseline on identical spatial folds, with significance tests and a shuffled-rainfall control. |
| **Multi-sensor extension** | Sentinel-1 radar (VV/VH, VH/VV, RVI) and Sentinel-3 SYN reflectance, OTCI/GIFAPAR and LST, added as opt-in feature sets. Every variant is compared with the Sentinel-2 baseline on the same points, folds and grids, and a separate stage scores each sensor on availability, spatial fitness, cross-sensor consistency, separability and map agreement. |
| **Four taluks, 2018–2026** | Plantation maps, persistent YLD-like decline, a monthly garden monitor and monsoon-rainfall tests for Sringeri, Sulya, Koppa and Tirthahalli: 110,905 ha of arecanut, with persistent decline rising from 2,816 ha (2021) to 4,698 ha (2026). |
| **QGIS plugin** | Runs the pipeline and loads every output as styled layers, including Sentinel-1, Sentinel-3 and variant groups. |

## What is new

- **Rainfall–satellite fusion for YLD risk, tested as a paired, leakage-free experiment with controls.** Forecast rainfall is linked to each garden's own January–April vegetation history, and the fused model is compared with a satellite-only model on the same points, folds and parameter grids. The comparison adds bootstrap intervals, a McNemar test, a shuffled-rainfall control, an ERA5-filled variant and an observed-rainfall upper bound. **Result: rainfall forecasts add no measurable skill** (Random Forest Δκ = +0.01, 95% CI −0.11 to 0.11). Even same-month observed rainfall gives only +0.08 (CI −0.04 to 0.19).
- **A weather-adjusted YLD proxy at taluk scale from free satellite data.** Published YLD detection relies on UAV or leaf-photograph imagery. Here red-edge decline is adjusted for rainfall and season and mapped only on arecanut.
- **A confidence-graded arecanut map for Sringeri and Sulya from Sentinel-2.** The NRSC coffee-atlas workflow is adapted to arecanut at 10 m, together with the sampling design needed to turn it into accuracy-assessed acreage.
- **Two documented negative results.** Gauge rainfall does not improve next-month NDRE forecasting, and rainfall forecasts do not improve the YLD-risk classifier. An earlier single-split estimate (κ 0.08 → 0.23) did not survive repeated, distinct spatial folds.
- **Month-by-month animations** of NDVI, NDRE, false colour, YLD-like decline and rainfall for every taluk (January 2018 – November 2026), built from monthly cloud-masked Sentinel-2 composites. Monthly layers can also be played in the QGIS Temporal Controller.
- **Leakage-free, reproducible evaluation.** Chronological hold-outs for time series, repeated blocked spatial CV with distinct partitions, origin-month joins between stages, fingerprinted model bundles, a per-stage run manifest, and CI that also tests the QGIS plugin inside QGIS.

- **Four taluks, 2018 – November 2026.** Koppa and Tirthahalli join Sringeri and Sulya. All four get plantation maps (AdaBoost κ 0.87–0.93), a persistent-decline layer referenced to 2018, a monthly monitor with a garden visit list, and monsoon-rainfall tests on CHIRPS and ERA5. Persistent decline grew by two-thirds between 2021 and 2026 while none of 170 rainfall tests passed a 5% false-discovery rate.

## Pipeline

![Methodology flowchart: plantation mapping, YLD risk and decline, rainfall and fusion](docs/figures/methodology_flowchart.png)

Three tracks share one satellite pre-processing chain. **Plantation mapping** trains Random Forest, SVM and AdaBoost on weak labels and validates them over 1 km blocks. **YLD risk and decline** builds weather-adjusted proxy labels, a monthly robust-z decline layer on the arecanut mask and the garden monitor. **Rainfall and fusion** forecasts gauge rainfall, tests whether the forecasts improve the YLD classifier, and runs 170 monsoon–decline association tests. Field verification of the monitor's visit lists closes the loop. Slanted boxes are data inputs, dashed boxes validation or tests, tinted boxes products.

The Sentinel-2 stage follows six steps:

| Step | What happens | Taluks |
|---|---|---|
| **1 Collect** | Sentinel-2 L2A via STAC; Sentinel-1 RTC and Sentinel-3; Copernicus DEM, ESA WorldCover, OpenStreetMap; geoBoundaries (or KGIS) polygons; the Earth Engine point export parsed from PDF | all four |
| **2 Clean** | SCL cloud and shadow mask, removal of the baseline-04.00 reflectance offset, dry-season (Jan–Apr) and monthly median composites, 2018–2026 | all four |
| **3 Measure** | 15 indices (NDVI, NDRE, CIre, MTCI, IRECI, PSRI, NDMI, MSI and others) | all four |
| **4 Find** | Arecanut plantation map with confidence levels, acreage and labelling kit | all four |
| **5 Diagnose** | Healthy / Stressed / Suspected-YLD proxy labels, risk classifiers, field-check priority on arecanut; monthly decline layer and monitor | Sringeri (labels); all four (decline, monitor) |
| **6 Track** | Next-month NDRE regression with and without gauge rainfall; NDRE change and trend maps; persistent decline 2018–2026 | Sringeri (regression); all four |

### System design

The design diagrams of the [consolidated report](docs/report/YLD_Consolidated_Report.pdf) (Chapter 4), also used in the [presentation](docs/presentation/YLD_Presentation_RVCE.pdf).

![Three-stage architecture: solid arrows are steps inside a stage, dashed arrows the only hand-overs between stages](docs/presentation/assets/design_stages.png)

<table>
<tr>
<td width="58%"><img src="docs/presentation/assets/design_dfd0.png" alt="Level-0 data flow diagram"/><br/><sub><b>Data flow, level 0</b>: the system and its external entities</sub></td>
<td width="42%"><img src="docs/presentation/assets/design_dfd1.png" alt="Level-1 data flow diagram"/><br/><sub><b>Data flow, level 1</b>: six processes and six data stores</sub></td>
</tr>
<tr>
<td><img src="docs/presentation/assets/design_s2_layers.png" alt="Layered architecture of the Sentinel-2 package"/><br/><sub><b>Layered architecture</b>: sources, acquisition, processing, modelling, presentation</sub></td>
<td><img src="docs/presentation/assets/design_modules.png" alt="Module diagram"/><br/><sub><b>Modules</b> and their key functions</sub></td>
</tr>
<tr>
<td><img src="docs/presentation/assets/design_usecase.png" alt="Use case diagram"/><br/><sub><b>Use cases</b>: researcher, extension officer, field surveyor</sub></td>
<td><img src="docs/presentation/assets/design_activity.png" alt="Activity diagram"/><br/><sub><b>Activity</b>: one pipeline run per taluk</sub></td>
</tr>
</table>

## Results

<table>
<tr>
<td width="50%"><img src="docs/report/figures/sringeri_map_11_landcover_final.jpg" alt="Sringeri land cover"/><br/><sub><b>Sringeri</b>: final land-cover and arecanut map</sub></td>
<td width="50%"><img src="docs/report/figures/sulya_map_11_landcover_final.jpg" alt="Sulya land cover"/><br/><sub><b>Sulya</b>: final land-cover and arecanut map</sub></td>
</tr>
<tr>
<td><img src="docs/report/figures/sringeri_map_08_risk_priority_rf.jpg" alt="YLD field-check priority"/><br/><sub>YLD field-check priority on arecanut (Random Forest)</sub></td>
<td><img src="docs/report/figures/sringeri_map_09_sringeri_taluk_sheet.jpg" alt="Atlas-style taluk sheet"/><br/><sub>Atlas-style taluk sheet (NRSC layout)</sub></td>
</tr>
</table>

### Arecanut acreage (high + moderate confidence)

| Taluk | Arecanut | Share of taluk | Rule agreement (κ) |
|---|---:|---:|---:|
| Sringeri | 12,910 ha | 29.1% | 0.86–0.88 |
| Sulya | 24,529 ha | 33.8% | 0.86–0.87 |
| Koppa | 17,374 ha | 30.6% | 0.89–0.91 |
| Tirthahalli | 56,092 ha | 44.7% | 0.90–0.93 |
| **Total** | **110,905 ha** | **37.1%** | |

κ is the range over Random Forest, SVM and AdaBoost against the rule-based labels (AdaBoost is highest in every taluk). The 63,535 garden polygons and the low–high acreage range are in the [report](docs/report/YLD_Consolidated_Report.pdf), Chapter 8.

### Rainfall forecasting

12-month chronological hold-out (November 2025 – October 2026); errors in mm.

| Location | Random Forest MAE | R² | Seasonal-naive MAE | Persistence MAE |
|---|---:|---:|---:|---:|
| Sringeri | **253** | 0.56 | 258 | 285 |
| Sulya | **203** | 0.44 | 233 | 220 |

### Next-month NDRE forecasting (Sringeri, 2025 hold-out)

| Model | MAE without gauge | MAE with gauge |
|---|---:|---:|
| Random Forest | **0.0281** (R² 0.78) | 0.0287 (R² 0.77) |
| AdaBoost | 0.0295 | 0.0295 |
| SVR | 0.0308 | 0.0554 |
| Persistence | 0.0323 | 0.0323 |

Random Forest improves on persistence by 13%. Adding gauge rainfall does not help. The April–December 2023 gauge gap leaves 36–55% of training rows without a gauge value while every test row has one, and the RBF-SVR extrapolates poorly under that shift. ERA5 weather already covers these months at every point.

### YLD risk and rainfall–satellite fusion (Sringeri)

Satellite-only YLD classification with 95 proxy-labelled points reaches κ = 0.22 ± 0.09 (Random Forest, five distinct spatial repeats), far below the κ ≥ 0.80 target. The fusion experiment uses the 72 points inside the taluk boundary with complete January–April histories. It compares the same classifiers with and without the six rainfall-forecast features on identical spatial folds (mean ± std over five repeats):

| Model | Variant | Overall accuracy | κ | Macro F1 | At-risk recall | ROC AUC |
|---|---|---:|---:|---:|---:|---:|
| Random Forest | Satellite only | 0.606 ± 0.021 | 0.163 ± 0.032 | 0.577 ± 0.018 | 0.539 ± 0.024 | 0.617 ± 0.018 |
| Random Forest | + rainfall forecasts | 0.611 ± 0.038 | 0.172 ± 0.066 | 0.581 ± 0.035 | 0.539 ± 0.039 | 0.611 ± 0.025 |
| AdaBoost | Satellite only | 0.589 ± 0.029 | 0.112 ± 0.043 | 0.552 ± 0.023 | 0.478 ± 0.053 | 0.594 ± 0.037 |
| AdaBoost | + rainfall forecasts | 0.561 ± 0.053 | 0.064 ± 0.089 | 0.524 ± 0.047 | 0.461 ± 0.125 | 0.560 ± 0.030 |
| SVM | Satellite only | 0.675 ± 0.025 | 0.079 ± 0.084 | 0.503 ± 0.051 | 0.139 ± 0.071 | 0.603 ± 0.029 |
| SVM | + rainfall forecasts | 0.642 ± 0.023 | 0.014 ± 0.064 | 0.479 ± 0.036 | 0.130 ± 0.043 | 0.598 ± 0.035 |

![Baseline versus fused metrics](outputs/combined/sringeri/figures/metric_comparison.png)

**Robustness and significance** ([full report](outputs/combined/sringeri/experiments/report.md)):

| Rainfall input (Random Forest unless noted) | Δκ vs satellite only | 95% bootstrap CI | Repeats with Δκ > 0 | McNemar p |
|---|---:|---|---:|---:|
| Forecasts (the deployable model) | +0.009 | −0.108 to 0.112 | 3 of 5 | 1.00 |
| Forecasts, AdaBoost | −0.049 | −0.169 to 0.068 | 1 of 5 | 0.42 |
| Forecasts, SVM | −0.065 | −0.151 to 0.021 | 1 of 5 | 0.69 |
| Forecasts with the 2023 gauge gap filled from ERA5 | −0.004 | −0.132 to 0.110 | 2 of 5 | 1.00 |
| Same-month *observed* rainfall (upper bound, not deployable) | +0.078 | −0.040 to 0.193 | 5 of 5 | 1.00 |

In a shuffled-rainfall control, 19 random permutations of the forecasts perform about as well as the real ones (permutation p = 0.35). Rainfall forecasts therefore add no measurable information to the YLD classifier on these data. Observed rainfall, which is not available at forecast time, shows at most a small, non-significant gain.

An earlier single-split run reported κ 0.08 → 0.23. That figure was an artefact of one favourable fold partition. Re-seeding KMeans for each repeat also turned out to reproduce the same three partitions, so the repeats were not independent. Repeats now re-allocate fixed spatial blocks and are checked to be distinct. The limiting factor remains field-verified labels, which both pipelines accept (`--yld-labels-file`).

![Robustness of the fusion result](outputs/combined/sringeri/experiments/figures/delta_kappa_by_variant.png)

### Month by month (2018 – November 2026)

Monthly cloud-masked Sentinel-2 composites (40 m) animate how the canopy, the relative YLD-like decline on arecanut and rainfall change through the seasons. The strip under each map shows all 36 months and highlights the current one, so the trend stays readable through monsoon months without clear-sky imagery (shown in grey).

| NDVI | NDRE |
|---|---|
| ![Monthly NDVI, Sringeri](outputs/sentinel2/sringeri/animations/ndvi.gif) | ![Monthly NDRE, Sringeri](outputs/sentinel2/sringeri/animations/ndre.gif) |
| **YLD-like decline on arecanut (proxy)** | **Rainfall** |
| ![Monthly decline, Sringeri](outputs/sentinel2/sringeri/animations/yld_spread.gif) | ![Monthly rainfall, Sringeri](outputs/sentinel2/sringeri/animations/rainfall.gif) |

![Monthly false colour composite, Sringeri](outputs/sentinel2/sringeri/animations/fcc.gif)

The decline map is a proxy, not a diagnosis. For each arecanut pixel it compares NDRE with the same month of 2018 (the reference year), standardised within the taluk so that a taluk-wide weather shift cancels. Pixels are classed with the label thresholds (Stressed z ≤ −0.5, Suspected z ≤ −1.5). A pixel is *persistent* while it has been Suspected in at least half of its clear months within a rolling 24-month window (minimum three), so the layer shows where decline repeats now, not an irreversible spread, and decline from years ago drops out. Persistent-decline figures for all four taluks are under [Four taluks, 2018–2026](#four-taluks-20182026). The Sulya animations are in [`outputs/sentinel2/sulya/animations/`](outputs/sentinel2/sulya/animations/), and per-month statistics are in `tables/monthly_raster_summary.csv`.

### Four taluks, 2018–2026

![Final land-cover and arecanut maps for the four taluks](docs/report/figures/four_landcover.jpg)

**Persistent YLD-like decline on arecanut** (hectares in persistent decline each November; Share = November 2026 share of arecanut; Ever = persistent at any time since 2021):

| Taluk | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | Share | Ever |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Sringeri | 234 | 225 | 333 | 441 | 474 | 507 | 3.8% | 1,233 |
| Sulya | 423 | 411 | 671 | 965 | 962 | 937 | 3.6% | 2,501 |
| Koppa | 433 | 414 | 480 | 687 | 741 | 753 | 4.1% | 1,865 |
| Tirthahalli | 1,726 | 1,792 | 2,183 | 2,631 | 2,654 | 2,501 | 4.1% | 6,634 |
| **Total** | **2,816** | **2,842** | **3,667** | **4,724** | **4,831** | **4,698** | **3.9%** | **12,233** |

![Persistent decline, % of arecanut, four taluks](docs/report/figures/four_decline_timeseries.png)

**Monsoon (June–September) rainfall, % of the 1991–2017 normal** (CHIRPS v3 taluk mean). 2026 was the driest monsoon since 2018 in every taluk:

| Taluk | Normal (mm) | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Sringeri | 4,867 | 83 | 89 | 115 | 88 | 107 | 59 | 109 | 64 | 44 |
| Sulya | 4,198 | 96 | 91 | 125 | 92 | 106 | 59 | 100 | 84 | 57 |
| Koppa | 3,692 | 80 | 85 | 119 | 92 | 108 | 57 | 108 | 62 | 41 |
| Tirthahalli | 3,462 | 79 | 93 | 115 | 89 | 104 | 50 | 113 | 73 | 51 |

**Rainfall does not explain the decline.** Of 170 tests of monsoon rainfall against the yearly YLD-like index (98 in Sringeri, 24 in each other taluk), none passes a 5% Benjamini–Hochberg false-discovery rate. The decline rose through wet years (2022, 2024) and dry ones (2023, 2025, 2026) alike. With nine years the confidence intervals are wide, so a moderate association cannot be ruled out ([tables](outputs/rain_yld/)).

**Monitor, November 2026.** The monthly monitor flags 7.7–9.5% of arecanut in each taluk this month, and ranks gardens for a field visit by the share of their area in persistent decline ([`outputs/monitoring/`](outputs/monitoring/), [`outputs/gardens/`](outputs/gardens/)). These are candidates for inspection, not confirmed YLD cases.

**Longer label window.** Labelling from 2018 to 2025 instead of the published 2023 to 2025 gives 67 Healthy, 25 Stressed, 1 Suspected and 7 non-canopy points, and lower YLD classifier agreement (κ: AdaBoost 0.13, Random Forest 0.12, SVM 0.04). The published three-year labels stay the default.

<table>
<tr>
<td width="50%"><img src="docs/report/figures/four_monitor_sringeri.jpg" alt="Monitor status, Sringeri"/><br/><sub>Monitor status, November 2026 (Sringeri)</sub></td>
<td width="50%"><img src="docs/report/figures/four_ndre_trend_sringeri.jpg" alt="NDRE trend 2018-2026 on arecanut"/><br/><sub>Per-pixel NDRE trend on arecanut, 2018–2026 (red declined, blue improved)</sub></td>
</tr>
</table>

**Sentinel-1 and Sentinel-3.** Sentinel-1 seasonal composites for 2018–2026 are complete for all four taluks ([`outputs/sentinel1/`](outputs/sentinel1/)); Sentinel-3 for 2018–2026 is still downloading (Koppa and Tirthahalli use Sentinel-3 SYN only). The multi-sensor comparison in the [report](docs/report/YLD_Consolidated_Report.pdf) uses 2023–2025: no added sensor improves the YLD-risk model.

| Sentinel-1 radar, monsoon composite | Sentinel-3 false colour |
|---|---|
| ![Sentinel-1 monsoon composite, Sringeri](docs/report/figures/four_s1_monsoon_fcc_sringeri.jpg) | ![Sentinel-3 false colour, Sringeri](docs/report/figures/four_s3_fcc_sringeri.jpg) |

<details>
<summary><b>More figures</b></summary>

![Project overview of the initial two-taluk build](docs/figures/project_overview.png)
![Rainfall forecasts used as fusion features](outputs/combined/sringeri/figures/rainfall_forecasts.png)
![Rainfall hold-out, Sringeri](outputs/rainfall/figures/time_series_holdout_sringeri.png)
![Index time series with rainfall](docs/report/figures/sringeri_eda_index_timeseries_rainfall.png)
![FCC 2023–2025](docs/report/figures/sringeri_map_02_fcc_3yr.jpg)
![Relative NDRE change on arecanut](docs/report/figures/sringeri_map_04b_relative_dndre_arecanut.jpg)
![Arecanut confidence, Sulya](docs/report/figures/sulya_map_10_arecanut_confidence.jpg)

</details>

## Quick start

**Requirements:** Linux or macOS, Python 3.12+, about 4 GB of free disk, and internet access for the first Sentinel-2 download.

```bash
git clone https://github.com/Kr1szz/yld-analysis.git
cd yld-analysis

# rainfall + fusion environment
python3 -m venv .venv
.venv/bin/pip install -r rainfall/requirements.txt -r pipeline/requirements.txt

# Sentinel-2 environment (geospatial stack)
python3 -m venv sentinel2/.venv
sentinel2/.venv/bin/pip install -r sentinel2/requirements.txt
```

Run the pipeline from the repository root. Each stage picks its own virtual environment automatically.

```bash
python3 pipeline/run_pipeline.py                         # rainfall, then Sentinel-2 train/maps/report (both taluks)
python3 pipeline/run_pipeline.py --sentinel-step all     # first run: download imagery, build composites and plantation maps
python3 pipeline/run_pipeline.py --stage rainfall        # rainfall stage only
python3 pipeline/run_pipeline.py --stage sentinel --aoi sringeri --sentinel-step train,report
python3 pipeline/run_pipeline.py --rainfall-features off # NDRE regression without gauge features
python3 pipeline/run_pipeline.py --stage combined        # rainfall–satellite fusion experiment
python3 pipeline/run_pipeline.py --stage combined --experiments   # + bootstrap, McNemar, ERA5/oracle, shuffled control
python3 pipeline/run_pipeline.py --stage animate --aoi all        # monthly composites (network, ~1 h) + GIFs
```

The multi-sensor extension is opt-in. With none of these options the published results are reproduced byte for byte (`pipeline/tests/test_reproducibility.py`).

```bash
python3 pipeline/run_pipeline.py --stage sentinel --aoi all --sentinel-step s1,s3   # downloads (network, several hours)
python3 pipeline/run_pipeline.py --stage sentinel --aoi all --sentinel-step experiments --variants s1,s1_only
python3 pipeline/run_pipeline.py --stage comparison --aoi all                       # sensor comparison M1–M7
python3 pipeline/run_pipeline.py --stage combined --combined-window dry+monsoon     # Sentinel-1 × monsoon rain
python3 pipeline/run_pipeline.py --stage combined --fusion-rain-source era5         # ERA5 instead of gauge forecasts
python3 pipeline/run_pipeline.py --stage combined --sensors lst                     # + LST × rain features
```

Every completed stage is recorded in `outputs/run_manifest.json`, together with the git commit, interpreter, package versions and SHA-256 hashes of its inputs.

The fusion stage refuses to overwrite an evaluated run. Pass `--combined-output outputs/combined/<name>` for a new experiment. To score new Sringeri locations with the saved two-stage model:

```bash
.venv/bin/python pipeline/run_combined.py predict \
  --bundle outputs/combined/sringeri/models/combined_model.joblib \
  --points sentinel2/data/raw/sringeri_points.csv \
  --output predictions.csv
```

<details>
<summary><b>Sentinel-2 options (passed through to sentinel2/scripts/run_all.py)</b></summary>

| Flag | Purpose |
|---|---|
| `--aoi sringeri\|sulya\|all` | Taluk(s) to process; add more in `sentinel2/src/s2yld/config.py` (`AOIS`) |
| `--sentinel-step extract,boundaries,imagery,ancillary,plantation,train,maps,report\|all` | Steps to run |
| `--reference-file pts.csv` | Labelled reference points: accuracy and area-adjusted acreage with 95% CIs (Olofsson et al. 2014) |
| `--yld-labels-file f.csv` | Field-verified YLD labels instead of the proxy labels |
| `--boundaries-file kgis.shp` | Official KGIS taluk polygons instead of geoBoundaries |
| `--rainfall-features on\|off` | Gauge-rainfall features in the NDRE regression |
| `--sentinel-step s1,s3,experiments,comparison` | Opt-in multi-sensor steps (not part of `all`) |
| `--variants baseline,s1,s3opt,lst,s1_lst,all,s2_only,s1_only,s3opt_only` | Sensor sets for the `experiments` step (default: all) |

</details>

Downloaded imagery is cached in `sentinel2/data/imagery/`, so later runs work offline.

## Outputs

Every stage writes to its own subfolder of `outputs/`:

| Folder | Contents |
|---|---|
| `outputs/rainfall/data/` | Cleaned monthly series, modelling features, data-quality report |
| `outputs/rainfall/eda/`, `analysis/` | Source audit, coverage, seasonal profiles, autocorrelation, accumulations, `rainfall_monthly_integration.csv` |
| `outputs/rainfall/models/` | Metrics, hold-out predictions, CV folds, `*_holdout.pkl` bundles |
| `outputs/rainfall/figures/`, `reports/` | 40+ diagnostic plots; `rainfall_analysis_report.md`, `training_report.md` |
| `outputs/sentinel2/<taluk>/report.md` | Per-taluk write-up with every metric (index: `outputs/sentinel2/report.md`) |
| `outputs/sentinel2/<taluk>/maps/` | Study area, FCC, indices, NDRE change, land cover, confidence, risk and taluk sheet (PNG, 300 dpi) |
| `outputs/sentinel2/<taluk>/figures/`, `tables/` | EDA and model diagnostics; acreage, classification and regression metrics, gauge ablation, labels |
| `outputs/sentinel2/<taluk>/labelling/` | Blind 300-point reference sample (CSV/KML) with image chips |
| `outputs/combined/sringeri/report.md` | Fusion experiment write-up |
| `outputs/combined/sringeri/figures/`, `tables/`, `models/` | Comparison, ROC, forecast and feature plots; forecasts, features, metrics, out-of-fold predictions; the two-stage model bundle |
| `outputs/combined/sringeri/experiments/` | Robustness of the fusion result: per-repeat deltas, bootstrap CIs, McNemar, ERA5-filled and oracle variants, shuffled-rainfall control |
| `outputs/sentinel2/<taluk>/animations/` | Month-by-month GIFs (and MP4s) of NDVI, NDRE, false colour, YLD-like decline and rainfall, plus static contact sheets |
| `outputs/sentinel1/<taluk>/` | Sentinel-1 seasonal composites (maps), scene counts and point-series figures, tables and report |
| `outputs/sentinel3/<taluk>/` | Sentinel-3 SYN, OTCI/GIFAPAR and LST maps at their native 300 m / 1 km cells; scenes used, band mapping and index availability |
| `outputs/experiments/<taluk>/` | Sensor ablations: one folder per variant (`maps/`, `figures/`, `tables/`, `models/`), the paired comparison tables and `report.md` opening with P1/P2 |
| `outputs/comparison/<taluk>/` | Sensor comparison M1–M7 and `sensor_comparison_summary.csv`, with the label-bias disclosure |
| `outputs/combined/sringeri/variants/` | Fusion variants (`dry_era5`, `dry_monsoon_forecast`, …); the published flat folder is never overwritten |
| `outputs/run_manifest.json` | Provenance of the latest run of each stage |

GeoTIFF rasters (composites, indices, land cover, confidence, risk, and the monthly composites under `monthly/`) stay in `sentinel2/data/imagery/<taluk>/`. They are not tracked in git, and neither are the print-ready map PDFs or intermediate state files. Rerunning the pipeline regenerates them.

## Repository layout

```
yld-analysis/
├── pipeline/                 # merged runner and fusion stage
│   ├── run_pipeline.py       #   rainfall → Sentinel-2 → fusion
│   ├── run_combined.py       #   train / predict / figures for the fused YLD model
│   ├── run_monitor.py        #   monthly YLD-decline monitor and garden visit lists
│   ├── requirements.txt
│   └── tests/
├── rainfall/                 # WRD-SMS rainfall analysis
│   ├── src/rainfall_analysis/  # cleaning, EDA, temporal analysis, RF/SVR, IMD ingestion
│   ├── scripts/              #   analyze_rainfall.py, train_rainfall.py, ingest_imd_rainfall.py
│   ├── data/raw/             #   source workbooks
│   ├── docs/                 #   mathematical implementation (LaTeX), IMD acquisition notes
│   └── tests/
├── sentinel2/                # Sentinel-2 arecanut and YLD mapping
│   ├── aois.yaml             #   taluk configuration (Sringeri, Sulya, Koppa, Tirthahalli)
│   ├── src/s2yld/            #   extract, imagery, indices, plantation, labels, models, fusion, maps, animate, report,
│   │                         #   s1, s3, s3indices, sensor_features, experiments, comparison, msmaps, msfigures, msreport
│   ├── scripts/run_all.py    #   Sentinel-2 CLI
│   ├── data/                 #   boundaries, raw points and ERA5; cached imagery and download manifests (not tracked)
│   └── tests/
├── outputs/                  # every result, one subfolder per stage (see "Outputs" above)
│   ├── rainfall/ sentinel2/ sentinel1/ sentinel3/      # per-sensor products, per taluk
│   ├── monitoring/ gardens/ fieldwork/                 # monthly monitor, garden units, field-visit kits
│   ├── combined/ experiments/ comparison/ rain_yld/    # fusion, sensor variants, rainfall-YLD tests
│   └── features/ temporal/ ordinal/ yld_spread/ gapfill/ evaluation/   # improvements round
├── docs/
│   ├── report/               #   consolidated LaTeX report, PDF and figures
│   ├── figures/              #   project overview figure and its generator
│   ├── presentation/         #   project slides (.pptx and .pdf), deck generator build_deck.js, diagram assets
│   └── references/           #   NRSC atlas, reference notes, earlier notebook, what's-new notes
├── qgis_plugin/              # YLD Toolkit plugin, tests (incl. real-QGIS tests via Docker) and packaging
├── .github/workflows/        # CI: all test suites, plus the plugin inside qgis/qgis
├── LICENSE                   # MIT
└── pytest.ini
```

Component documentation: [rainfall/README.md](rainfall/README.md), [sentinel2/README.md](sentinel2/README.md), [qgis_plugin/README.md](qgis_plugin/README.md), and the [QGIS guide](docs/qgis/QGIS_GUIDE.md).

## QGIS plugin

The **YLD Toolkit** plugin (QGIS 3.22 or later, including QGIS 4 / Qt6) adds a menu and four Processing tools. The **[QGIS guide](docs/qgis/QGIS_GUIDE.md)** walks through installing it, every layer group, planning field visits from the monitor, QField data collection and troubleshooting, with screenshots.

![Load YLD outputs and the layer groups it adds](docs/qgis/img/layer_panel.png)

- **Run merged pipeline:** runs any stage of `pipeline/run_pipeline.py` (including `combined` and `animate`) with a live log. Cancel stops the whole process tree.
- **Load YLD outputs:** adds a styled `YLD - <Taluk>` group with risk, the combined model's point probabilities, arecanut confidence, land cover, indices, false-colour composites, DEM, WorldCover and Sentinel-1, boundaries, OSM roads and places, field points and rainfall tables. Optionally it also adds the monthly NDVI, NDRE and YLD-decline rasters with temporal ranges, so the QGIS Temporal Controller can play them. Colours match the PNG maps.
- **Score points with the combined model:** wraps `run_combined.py predict`.
- **Prepare reference labelling layer:** creates an editable GeoPackage with a class drop-down for the accuracy assessment.

```bash
python3 qgis_plugin/package_plugin.py   # → qgis_plugin/dist/yld_toolkit-0.2.0.zip
```

Install it with *Plugins → Manage and Install Plugins → Install from ZIP*. See [qgis_plugin/README.md](qgis_plugin/README.md).

## Project report and presentation

[`docs/report/YLD_Consolidated_Report.pdf`](docs/report/YLD_Consolidated_Report.pdf) consolidates all three stages: problem, literature, design, methodology with proofs, results, testing and limitations. To rebuild it after a pipeline run:

```bash
.venv/bin/python docs/figures/make_overview.py           # overview figure from the latest outputs
.venv/bin/python docs/report/collect_figures.py --refresh
cd docs/report && tectonic YLD_Consolidated_Report.tex   # or: pdflatex (run twice)
```

The last page of the report carries a QR code to [`outputs/`](outputs/) on GitHub.

[`docs/presentation/YLD_Presentation_RVCE.pptx`](docs/presentation/YLD_Presentation_RVCE.pptx) (PDF copy beside it) is the 23-slide project presentation: problem, data, system design diagrams (architecture, data-flow, layers, modules, use cases, activity), methodology, four-taluk results and a closing QR code to the outputs. It is generated by `build_deck.js` with [pptxgenjs](https://gitbrent.github.io/PptxGenJS/); the diagrams in `assets/` are rendered from the report's TikZ figures and are rebuilt when missing.

```bash
npm install pptxgenjs sharp react react-dom react-icons   # once, in any folder on NODE_PATH
node docs/presentation/build_deck.js
```

## Testing

```bash
.venv/bin/python -m pytest -q                              # rainfall (17) + fusion, experiments and run manifest (19)
(cd sentinel2 && .venv/bin/python -m pytest -q)            # Sentinel-2 (43, including the animations)
.venv/bin/python -m pytest -q qgis_plugin/tests            # plugin without QGIS (35)
qgis_plugin/scripts/qgis_docker_test.sh                    # plugin inside QGIS (+9, Docker image qgis/qgis)
```

All suites run offline. They cover:

- workbook parsing, and gap and zero handling
- leakage-free calendar features, chronological hold-outs, and forecasts that cannot see their target month
- PDF extraction, index formulas and the reflectance offset
- weak-label rules, and repeated spatial folds that are distinct, balanced and never split a block
- the stratified accuracy estimator, which reproduces Olofsson et al. (2014)
- the origin-month gauge join, round trips of the fused-model bundle, boundary filtering, and the fusion experiments (shuffled control, ERA5 filling, bootstrap, McNemar)
- the monthly decline proxy, persistence, ERA5 gap filling and GIF writing
- the plugin: commands, layer discovery, the process-tree cancel, palettes and stage names against the pipeline, and packaging; inside QGIS, every layer's styling, the layer tree, temporal properties and the labelling layer

[GitHub Actions](.github/workflows/tests.yml) runs every suite on each push and pull request:
- on Python 3.12 and 3.14;
- with `YLD_BLOCK_NETWORK=1`, so the root `conftest.py` fails any test that opens a non-local connection;
- including the plugin inside `qgis/qgis:latest` and `qgis/qgis:ltr`.

### Reproducible environment and scenes

- **Exact versions.** `sentinel2/requirements.lock` and `pipeline/requirements.lock` pin what the results were produced with; the `requirements.txt` files keep the minimums.
- **Other setups.** `sentinel2/environment.yml` is the conda-forge alternative. The `Dockerfile` builds both stacks on `python:3.14-slim`; the rasterio, pyogrio and pyproj wheels bundle GDAL and PROJ.
- **Scene manifests.** Every STAC search (Sentinel-2, Sentinel-1, Sentinel-3, DEM, WorldCover) records the items it returned in `sentinel2/data/manifests/<taluk>/manifest_<product>.csv`: id, date, platform, processing baseline and the unsigned item URL. SoilGrids requests are recorded too. `--use-manifest` fetches exactly those items instead of searching again, so later catalogue changes cannot change which scenes go in.
- **Linting.** `.pre-commit-config.yaml` is optional: `ruff check` on the files a commit touches, with no reformatting.

```bash
docker build -t yld-analysis . && docker run --rm -v "$PWD:/work" yld-analysis               # offline tests
docker run --rm -v "$PWD:/work" -w /work/sentinel2 yld-analysis \
    python scripts/run_all.py --aoi sringeri --step imagery --use-manifest                        # replay scenes
```

## Limitations

- **YLD labels are proxies** derived from spectral change, not field diagnoses. Treat the risk maps as a relative ranking for field visits.
- **Rainfall fusion shows no reliable gain** on 72 proxy-labelled points in one outcome year. A real effect smaller than about Δκ 0.1 cannot be excluded at this sample size.
- **The arecanut map is a first pass** trained on weak labels; its area depends on the confidence threshold until the reference sample is labelled.
- **10 m pixels** are larger than a single palm; arecanut, coffee, pepper and shade trees mix within a pixel.
- **Monsoon cloud** removes most June–September optical observations.
- **The gauge record** has a nine-month gap (April–December 2023), and the WRD-SMS data are provisional.
- **geoBoundaries outlines date from 2018** (Sulya predates the Kadaba split); use KGIS polygons where available.
- **Sentinel-3 is a covariate, not a garden map.** SYN and OTCI cells are 300 m and LST cells 1 km, far larger than a garden; each Sentinel-3 feature carries the arecanut share of its cell.
- **Sentinel-1 comes from one platform and one track** (S1A, descending, relative orbit 63) after the loss of S1B, with no scenes over the taluks between 16 November 2023 and 27 January 2024.
- **Sentinel-3 on Planetary Computer is sparse after mid-2023**, so 2024–2025 seasonal composites use fewer scenes. SYN has no Oa13–Oa15 bands (B6 maps to Oa12) and LFR has no OGVI.

## Data sources

Karnataka WRD-SMS rainfall (via [Karnataka WRIS](https://kwris.aciwrm.org/RainfallAnalytics.aspx)) · Copernicus Sentinel-2 L2A, Sentinel-1 RTC and Sentinel-3 SYN/LFR/LST, Copernicus DEM, ESA WorldCover (via [Microsoft Planetary Computer](https://planetarycomputer.microsoft.com/)) · ERA5 reanalysis (via [Open-Meteo](https://open-meteo.com/)) · [geoBoundaries](https://www.geoboundaries.org/) · © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors · method and map layout after the NRSC/ISRO *Coffee Plantation Atlas of India*.

---

<sub>Gopal Krishna JS · MCA, RV College of Engineering, Bengaluru</sub>
