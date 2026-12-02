# What is new in this project

A short answer to "what is new here?", strongest contribution first, with the evidence for each. Numbers come from the files under `outputs/`, and the full write-up is `docs/report/YLD_Consolidated_Report.pdf`.

## Contributions

1. **A confidence-graded arecanut map for Sringeri and Sulya from free Sentinel-2 data.**
   - **Method:** the NRSC *Coffee Plantation Atlas* workflow, adapted to arecanut at 10 m.
   - **Result:** 12,910 ha (29.1% of the taluk) in Sringeri and 24,529 ha (33.8%) in Sulya, at high and moderate confidence.
   - **Accuracy:** it ships the stratified 300-point labelling kit and the design-based estimator (Olofsson et al., 2014) needed to turn this into accuracy-assessed acreage. The QGIS plugin now creates the labelling layer with a class drop-down.

2. **A weather-adjusted YLD proxy at taluk scale, without drones or leaf photographs.**
   - **Method:** red-edge (NDRE) decline from 2023 to 2025 is adjusted for rainfall and season. It is mapped only on arecanut pixels, as a field-check priority.
   - **Result:** the satellite-only classifier reaches κ = 0.22 ± 0.09 (Random Forest, five distinct spatial repeats).

3. **A rigorous test of rainfall–satellite fusion for YLD risk, and an honest negative answer.**
   - **Design:** rainfall forecasts, each fitted only on data before its month, enter the classifier as six `rain_cov` features. These describe how each garden's canopy moved with the expected rainfall. The fused model is compared with a satellite-only model on the same points, folds and grids.
   - **Checks:** a bootstrap of the difference, a McNemar test, an ERA5-filled variant, an observed-rainfall upper bound, and a shuffled-rainfall control.
   - **Result:** rainfall forecasts add no measurable skill. Random Forest Δκ = +0.01, 95% CI −0.11 to 0.11. Shuffled forecasts do as well as the real ones (p = 0.35).
   - **Upper bound:** even perfectly known same-month rainfall gives only +0.08, and its interval also includes zero.

4. **Two documented negative results, with the reason one earlier result did not hold.**
   - **Canopy forecasting:** gauge rainfall does not improve next-month NDRE forecasting (RF MAE 0.0281 without, 0.0287 with).
   - **Fusion:** rainfall forecasts do not improve YLD-risk classification.
   - **Why the earlier figure fell:** an earlier single-split run had suggested κ 0.08 → 0.23. That came from one favourable spatial partition. The "repeated" folds had also silently reused the same three partitions. Validation now re-allocates fixed spatial blocks and checks that every repeat is distinct, and the gain disappeared.

5. **Month-by-month animations** of NDVI, NDRE, false colour, relative YLD-like decline and rainfall for both taluks, January 2023 to December 2025.
   - **Data:** built from monthly cloud-masked Sentinel-2 composites, with a 36-month timeline on every frame.
   - **In QGIS:** the plugin loads the same monthly rasters into the Temporal Controller.

6. **One reproducible, tested system.**
   - **Pipeline:** one command runs rainfall → Sentinel-2 → fusion → animations.
   - **Validation:** chronological hold-outs, blocked spatial CV, origin-month joins between stages, and fingerprinted model bundles.
   - **Traceability:** a run manifest records the git commit and input hashes for every stage.
   - **CI:** it runs all test suites, and runs the QGIS plugin's tests inside a real QGIS.

## Say this before your guide asks

- **The labels are proxies** derived from spectral change, not field diagnoses. Every YLD number measures agreement with that proxy.
- **κ is far below the 0.80 target.** With 72–95 proxy-labelled points, that is expected. The bottleneck is field-verified labels, which both pipelines already accept (`--yld-labels-file`).
- **The fusion result is negative.** It rules out a large rainfall effect, but with 72 points a small one (below about Δκ 0.1) cannot be excluded. The experiment and its controls rerun with one command (`--stage combined --experiments`) once field labels or a second outcome year are available.
- **Why the negative result is worth reporting:** it shows the evaluation is strict enough to catch an effect that looked good on one split.
