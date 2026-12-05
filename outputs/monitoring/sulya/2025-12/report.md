# YLD monitoring: Sulya, December 2025

Decline proxy from Sentinel-2 NDRE, not field-verified. Use it to choose gardens to visit.

## Data coverage

- Sentinel-2: 100% of arecanut pixels clear (composite: clear data).
- Sentinel-1: monthly composite s1_2025_12.tif.
- Units: gardens (segmented arecanut patches of the gardens step); 13,694 units with arecanut.

## Model scoring

- No saved classifier bundle for Sulya (no labelled points): proxy only.

## Status

- Arecanut flagged this month (Suspected or persistent, of clear pixels): 12.0%.
- Persistent decline: 2.1% of arecanut (previous month 2.0%).

## Gardens to visit first (top 20)

| Rank | Unit | Lon | Lat | Area (ha) | Persistent % | Flagged this month % | Change (pp) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4666 | 75.36029 | 12.64826 | 0.33 | 100 | 100 | +25 |
| 2 | 2393 | 75.37361 | 12.69133 | 0.48 | 100 | 100 | +0 |
| 3 | 5615 | 75.51518 | 12.62702 | 0.91 | 100 | 100 | +0 |
| 4 | 6588 | 75.50635 | 12.60723 | 1.32 | 100 | 100 | +0 |
| 5 | 7256 | 75.49881 | 12.58853 | 0.43 | 100 | 100 | +0 |
| 6 | 11342 | 75.35514 | 12.54924 | 0.76 | 100 | 100 | +0 |
| 7 | 4262 | 75.36804 | 12.65729 | 1.49 | 89 | 100 | +0 |
| 8 | 11354 | 75.35343 | 12.54915 | 1.31 | 86 | 86 | +0 |
| 9 | 1406 | 75.35486 | 12.54825 | 1.14 | 83 | 83 | +0 |
| 10 | 4445 | 75.52688 | 12.65404 | 2.55 | 81 | 100 | +6 |
| 11 | 2173 | 75.34876 | 12.69981 | 0.58 | 80 | 100 | +0 |
| 12 | 5748 | 75.54625 | 12.62343 | 0.68 | 80 | 80 | +0 |
| 13 | 11182 | 75.34318 | 12.55554 | 0.42 | 80 | 80 | +0 |
| 14 | 4446 | 75.40735 | 12.65325 | 0.70 | 75 | 100 | +50 |
| 15 | 2082 | 75.36604 | 12.70513 | 0.60 | 75 | 100 | +0 |
| 16 | 777 | 75.40327 | 12.60108 | 2.47 | 75 | 94 | +19 |
| 17 | 2136 | 75.41347 | 12.70144 | 1.15 | 75 | 75 | +0 |
| 18 | 2567 | 75.38940 | 12.68755 | 1.12 | 75 | 75 | +0 |
| 19 | 11371 | 75.35274 | 12.54852 | 0.50 | 75 | 75 | +0 |
| 20 | 11722 | 75.43782 | 12.56241 | 0.55 | 75 | 75 | +0 |

## Files

- `tables/unit_status.csv`, `tables/top_gardens.csv`, `tables/coverage.csv`
- `maps/map_25_monitor_status.png`, `maps/map_26_monitor_change.png`
- `inputs.json` (what was used)
