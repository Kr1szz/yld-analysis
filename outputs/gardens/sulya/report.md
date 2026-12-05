# Garden-level analysis: Sulya

Exploratory. Gardens are segmented patches of the arecanut map, not surveyed boundaries.

## Gardens

- Source: segmented: arecanut confidence >= moderate, NDVI-texture watershed.
- 13,765 gardens (from 6,506 connected patches; 170 patches over 5 ha split by the watershed; 609 gardens still over 5 ha; pieces under 0.2 ha dropped).
- Area: median 1.07 ha, total 22,084 ha; median compactness 0.19.

Sulya has no labelled points: garden objects and shape metrics only, no model.

## Files

- `tables/garden_risk.csv` (one row per garden), `tables/garden_segmentation.json`
- `gardens.gpkg` (polygons with the same columns; not tracked in git)
- `maps/map_24_garden_segmentation_check.png`

Scene manifests: none recorded yet for this taluk (they are written on the next imagery fetch; rasters built earlier came from live catalogue searches).
