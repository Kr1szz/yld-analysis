# Garden-level analysis: Koppa

Exploratory. Gardens are segmented patches of the arecanut map, not surveyed boundaries.

## Gardens

- Source: segmented: arecanut confidence >= moderate, NDVI-texture watershed.
- 10,356 gardens (from 14,035 connected patches; 332 patches over 5 ha split by the watershed; 286 gardens still over 5 ha; pieces under 0.2 ha dropped).
- Area: median 0.78 ha, total 13,576 ha; median compactness 0.21.

Koppa has no labelled points: garden objects and shape metrics only, no model.

## Files

- `tables/garden_risk.csv` (one row per garden), `tables/garden_segmentation.json`
- `gardens.gpkg` (polygons with the same columns; not tracked in git)
- `maps/map_24_garden_segmentation_check.png`

Scene manifests (sentinel2/data/manifests/koppa/): `manifest_dem.csv` (1 items, 1 searches), `manifest_s1.csv` (10 items, 1 searches), `manifest_s2.csv` (981 items, 117 searches), `manifest_worldcover.csv` (1 items, 1 searches). Replay exactly with `--use-manifest`.
