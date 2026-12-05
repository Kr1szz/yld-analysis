# Garden-level analysis: Sringeri

Exploratory. Gardens are segmented patches of the arecanut map, not surveyed boundaries.

## Gardens

- Source: segmented: arecanut confidence >= moderate, NDVI-texture watershed.
- 7,508 gardens (from 10,926 connected patches; 231 patches over 5 ha split by the watershed; 194 gardens still over 5 ha; pieces under 0.2 ha dropped).
- Area: median 0.82 ha, total 9,879 ha; median compactness 0.20.

## Pixel level vs garden level (same labels, same folds)

27 labelled points fall inside 27 gardens (8 at risk); the other labelled points lie outside the segmented gardens and are not used here. Random Forest, published pipeline and grid; folds are spatial blocks of garden centroids (garden-blocked CV).

With 27 points neither level does better than chance here (the published RF reaches kappa 0.22 on all 95 canopy points); the comparison needs field labels at garden level.

| Level | Kappa | Recall at risk | ROC AUC | PR AUC |
|---|---:|---:|---:|---:|
| pixel level (point features) | -0.100 ± 0.161 | 0.225 | 0.507 | 0.353 |
| garden level (garden median + IQR + shape) | -0.157 ± 0.052 | 0.250 | 0.359 | 0.257 |

Mean ± SD over repeats.

## Garden priority

| Band | Gardens | Area (ha) | Mean P(at-risk) |
|---|---:|---:|---:|
| Next 15% | 1,127 | 2,011 | 0.535 |
| Remaining 75% | 5,630 | 6,431 | 0.297 |
| Top 10% | 751 | 1,436 | 0.683 |

## Files

- `tables/garden_risk.csv` (one row per garden), `tables/garden_segmentation.json`
- `gardens.gpkg` (polygons with the same columns; not tracked in git)
- `maps/map_24_garden_segmentation_check.png`
- `maps/map_23_garden_priority.png`
- `tables/garden_vs_pixel_summary.csv`, `garden_vs_pixel_per_repeat.csv`
