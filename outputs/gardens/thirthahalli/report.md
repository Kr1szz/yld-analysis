# Garden-level analysis: Tirthahalli

Exploratory. Gardens are segmented patches of the arecanut map, not surveyed boundaries.

## Gardens

- Source: segmented: arecanut confidence >= moderate, NDVI-texture watershed.
- 32,227 gardens (from 17,730 connected patches; 465 patches over 5 ha split by the watershed; 1,131 gardens still over 5 ha; pieces under 0.2 ha dropped).
- Area: median 1.10 ha, total 50,277 ha; median compactness 0.20.

Tirthahalli has no labelled points: garden objects and shape metrics only, no model.

## Files

- `tables/garden_risk.csv` (one row per garden), `tables/garden_segmentation.json`
- `gardens.gpkg` (polygons with the same columns; not tracked in git)
- `maps/map_24_garden_segmentation_check.png`

Scene manifests (sentinel2/data/manifests/thirthahalli/): `manifest_dem.csv` (1 items, 1 searches), `manifest_s1.csv` (20 items, 1 searches), `manifest_s2.csv` (2029 items, 117 searches), `manifest_worldcover.csv` (1 items, 1 searches). Replay exactly with `--use-manifest`.
