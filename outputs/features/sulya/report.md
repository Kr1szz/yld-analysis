# Feature extraction: drainage, spread and time series (Sulya)

Improvements round, Phases C to E. Proxy labels (from NDRE change between the 2023 and 2025 dry seasons) are used throughout, so every association below is descriptive.

## D. Spatial clustering of decline

| level               | statistic   |   band_m |     n |   n_significant_q05 |   n_decline_cluster |   n_gain_cluster |   median_neighbours |
|:--------------------|:------------|---------:|------:|--------------------:|--------------------:|-----------------:|--------------------:|
| arecanut grid 100 m | Gi*         |      500 | 26675 |                8596 |                4221 |             4375 |                  52 |

Gi* uses binary distance bands (500 m on the 100 m grid, 2 km at the points) with Benjamini-Hochberg FDR at 5 %. The value is relative dNDRE, so a 'decline cluster' is a group of cells that lost more NDRE than typical arecanut. Bands are fixed defaults until Phase F estimates a variogram range. Map: `maps/map_18_dndre_hotspots.png`; tables: `tables/hotspot_summary.csv`, `tables/hotspots_grid_100m.csv`, `tables/hotspots_points.csv`.
