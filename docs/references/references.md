# Reference papers (from `refs.txt`)

Checked on 2026-11-08 with an automated fetch. Three of the five publisher pages blocked automated access, so they still need to be read by hand. **None of the five readable or listed papers uses Sentinel-2 for arecanut YLD.** The project's index and model choices therefore rest on the project paper (`Project_Documentation_1Column (1)(2).docx`) and standard Sentinel-2 practice.

| # | Link | Status | Summary | Relevance to this pipeline |
|---|------|--------|---------|----------------------------|
| 1 | [Nature Sci. Rep. s41598-025-27845-6](https://www.nature.com/articles/s41598-025-27845-6) | **Not read.** Redirected to a Nature login page. | — | Read it by hand and add a summary here. |
| 2 | [Hou et al., 2026, *Trans. CSAE* 42(9):250-258](https://www.sciopen.com/article/10.11975/j.issn.1002-6819.202512027), DOI 10.11975/j.issn.1002-6819.202512027 | Read (abstract and metadata) | Precise identification of arecanut yellowing-disease plants in Hainan, China. Uses a UAV with a MicaSense RedEdge-M 5-band camera (blue, green, red, NIR, red-edge). Spectral indices are screened by Euclidean and Jeffreys-Matusita separability. An improved YOLOv10 (GhostNet, BiFPN, SIoU) reaches mAP@0.5 90.6%, precision 91.2%, recall 92.7%. | It confirms the **red-edge band** is used for arecanut yellowing. The J-M separability screening could replace or complement the RF-importance step in our feature funnel. It flags discoloured shrubs as a confounder, which matters even more at 10 m Sentinel-2 pixels. |
| 3 | [MDPI Remote Sensing 13(22):456](https://www.mdpi.com/2072-4292/13/22/456) | **Not read.** HTTP 403. | — | Read it by hand. |
| 4 | [MDPI Agronomy 12(1):14](https://www.mdpi.com/2073-4395/12/1/14) | **Not read.** HTTP 403. | — | Read it by hand. |
| 5 | [Shadrach et al., 2026, *Sci. Rep.* 16:15785](https://pmc.ncbi.nlm.nih.gov/articles/PMC13195169/), DOI 10.1038/s41598-026-46535-5 | Read (abstract and metadata) | Classifies 9 arecanut disease and health classes (including yellow leaf disease) from RGB leaf photographs, using a Kaggle dataset of 1,000 images. A graph neural network tuned with the Bat Algorithm reports accuracy 98.45% and F1 95.05%. | **Low.** These are leaf photos, not remote sensing. It is useful only as a citation for the YLD symptoms. The free PDF is at `.../PMC13195169/pdf/41598_2026_Article_46535.pdf`, but PMC served a bot-check page, so download it in a browser. |

## NRSC Coffee Plantation Atlas of India (`docs/references/Coffee_Plantation_Atlas_of_India_NRSC.pdf`)

NRSC/ISRO and the Coffee Board, *Geospatial Inventory of Coffee Plantations at National Level (Geo-CUP)*. 154 pages, bilingual Hindi/English. It is a mapping and cartography reference: it maps coffee, not arecanut, and Sringeri taluk is not covered, since the atlas includes only taluks with more than 1,000 ha of coffee.

| Atlas element | Page | How this pipeline uses it |
|---|---|---|
| **Data:** Cartosat-1 + LISS-IV merged 2.5 m (2016-17), UTM/WGS 84; ancillary 10 m DEM, Survey of India topo-sheets, forest/road/settlement/village vectors, geo-tagged ground truth | 27 | Sentinel-2 10 m in UTM 43N / WGS 84 instead. Ancillary: **Copernicus DEM GLO-30**, **ESA WorldCover**, **Sentinel-1 RTC** and **OpenStreetMap** roads and places. Ground truth comes from the **labelling kit**. |
| **Method:** processing → classification (object-based or visual interpretation for homogeneous areas; visual interpretation plus field data for heterogeneous areas) → **accuracy assessment → refinement → coffee plantation maps → acreage statistics** | 28 | `plantation.py` follows the same chain. The classifier is RF/SVM/AdaBoost on weak labels. Refinement is a majority filter, minimum patch size and DEM terrain grading. Outputs are the plantation map, the acreage tables and a design-based accuracy assessment (`accuracy.py`) once reference labels exist. |
| **FCC rendering:** standard false colour, vegetation in red, with plantations under shade appearing as textured deep red | 3, 20, 32 | `map_02_*` FCC (B8-B4-B3). The taluk sheet's left panel is the Sentinel-2 FCC. |
| **Taluk sheet:** a text page (location, area under plantation, dominant variety, highlights), then a map page with an "FCC Image" panel (places, major roads, taluk boundary) beside a single-class "Plantation Map", plus a compass rose, 0-2.5-5-10 km scale bar and Karnataka locator | 45-46 | `maps.taluk_sheet` → `map_09_<taluk>_taluk_sheet`, using `add_compass_rose`, `add_atlas_scalebar` and `add_locator`. The highlights sentence is generated from quadrant shares and elevation bands. |
| **Koppa taluk** (Chikkamagaluru, next to Sringeri): 9,538 ha coffee, mostly Robusta, "under silver oak, mixed shade of jungle trees and **arecanut plantations**" | 45 | Coffee and shade trees are a confusion class for arecanut. They are grouped as "Forest & other tree crops" and flagged as the main source of uncertainty. |
| **Disclaimer:** mapping under diverse shade is hard; maps are for planning, not legal use | 153 | Repeated in each report and on the taluk sheet. |

## Project documentation figure (`Project_Documentation_1Column.docx`, embedded figure)

The "Spotting Yellow Leaf Disease from Space" overview figure shows:
- The study area: **Sringeri and Sulya** taluks.
- Data sources: Sentinel-2, KSNDMC, KGIS and Google Earth Pro.
- The six steps. **Step 4 "Find":** RF trained on Google Earth Pro and field GPS points produces an **Arecanut / Non-arecanut / Other vegetation** map. **Step 5 "Diagnose":** gardens are compared with healthy baselines, adjusted for rainfall and drought, and flagged Healthy / Stressed / Suspected YLD. **Step 6 "Track":** monthly.
- Targets: OA ≥ 85% and κ ≥ 0.80.

How the pipeline follows it:
- **Step 4:** implemented as the 4-class plantation map.
- **Step 5:** the YLD risk map is now restricted to the arecanut map.
- **Sulya:** added for imagery-based maps. There are no Sulya GEE points, so it has no YLD models.

## Other sources used by the pipeline

- **Project paper** (`docs/references/Project_Documentation.docx`): 15 vegetation indices (Table I), the 6-step method, the Healthy / Stressed / Suspected-YLD classes, and targets of OA ≥ 85% and κ ≥ 0.80.
- **Olofsson, P., et al. (2014).** Good practices for estimating area and assessing accuracy of land change. *Remote Sensing of Environment* 148, 42-57. **Stehman, S. V. (2014).** Estimating area and map accuracy for stratified random sampling when the strata are different from the map classes. *Int. J. Remote Sensing* 35, 4923-4939. These are the estimators in `accuracy.py`; the test suite reproduces the Olofsson worked example.
- **OpenStreetMap** contributors (ODbL), via the Overpass API: major roads and places on the taluk sheets.
- **Colab notebook** (`docs/references/areca_nut_gee_notebook.ipynb`): the NDVI > 0.45 canopy mask and the RF/XGBoost baseline on `Sringeri_YLD_ML_Features.csv` (not stored locally).
- **ESA Sentinel-2 L2A documentation**: since processing baseline 04.00 (25 Jan 2022), DN = 10000·ρ + 1000 (BOA_ADD_OFFSET). This offset is removed in `imagery.dn_to_reflectance`.
- **geoBoundaries gbOpen IND** (ADM1-ADM3), source Pathways Data / lgdirectory.gov.in: state, district and taluk borders.

To add papers: put the PDFs in `docs/references/papers/` and extend this table.
