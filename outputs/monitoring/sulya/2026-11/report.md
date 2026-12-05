# YLD monitoring: Sulya, November 2026

Decline proxy from Sentinel-2 NDRE, not field-verified. Use it to choose gardens to visit.

## Data coverage

- Sentinel-2: 100% of arecanut pixels clear (composite: clear data).
- Sentinel-1: no monthly composite (sensors_monthly step) for this month.
- Units: gardens (segmented arecanut patches of the gardens step); 13,694 units with arecanut.

## Model scoring

- No saved classifier bundle for Sulya (no labelled points): proxy only.

## Status

- Arecanut flagged this month (Suspected or persistent, of clear pixels): 9.3%.
- Persistent decline: 3.6% of arecanut (previous month 3.7%).

## Gardens to visit first (top 20)

| Rank | Unit | Lon | Lat | Area (ha) | Persistent % | Flagged this month % | Change (pp) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4775 | 75.51476 | 12.64538 | 0.84 | 100 | 100 | +0 |
| 2 | 5615 | 75.51518 | 12.62702 | 0.91 | 100 | 100 | +0 |
| 3 | 1278 | 75.52196 | 12.56118 | 1.16 | 88 | 88 | +0 |
| 4 | 6685 | 75.52494 | 12.60403 | 1.30 | 88 | 88 | +0 |
| 5 | 10152 | 75.61268 | 12.56560 | 0.90 | 83 | 83 | +0 |
| 6 | 4882 | 75.53519 | 12.64217 | 0.79 | 80 | 100 | +0 |
| 7 | 5696 | 75.36993 | 12.62559 | 1.14 | 80 | 80 | +0 |
| 8 | 10239 | 75.62503 | 12.55155 | 0.87 | 80 | 80 | +0 |
| 9 | 10366 | 75.52639 | 12.59011 | 0.72 | 80 | 80 | +0 |
| 10 | 10445 | 75.54300 | 12.58655 | 0.91 | 80 | 80 | +0 |
| 11 | 5732 | 75.37577 | 12.62427 | 0.73 | 75 | 100 | +0 |
| 12 | 13227 | 75.41799 | 12.50801 | 0.44 | 75 | 100 | +0 |
| 13 | 2393 | 75.37361 | 12.69133 | 0.48 | 75 | 75 | +0 |
| 14 | 3333 | 75.44657 | 12.67362 | 0.64 | 75 | 75 | +0 |
| 15 | 3458 | 75.44588 | 12.67118 | 0.76 | 75 | 75 | +0 |
| 16 | 6574 | 75.50525 | 12.60724 | 0.71 | 75 | 75 | +0 |
| 17 | 13229 | 75.41555 | 12.50720 | 0.48 | 75 | 75 | +0 |
| 18 | 11422 | 75.34018 | 12.54664 | 0.94 | 75 | 75 | -25 |
| 19 | 5974 | 75.54274 | 12.61946 | 1.02 | 71 | 100 | +57 |
| 20 | 2416 | 75.45687 | 12.69070 | 1.39 | 71 | 86 | +0 |

## Files

- `tables/unit_status.csv`, `tables/top_gardens.csv`, `tables/coverage.csv`
- `maps/map_25_monitor_status.png`, `maps/map_26_monitor_change.png`
- `inputs.json` (what was used)
