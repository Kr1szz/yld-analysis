# YLD monitoring: Koppa, November 2026

Decline proxy from Sentinel-2 NDRE, not field-verified. Use it to choose gardens to visit.

## Data coverage

- Sentinel-2: 100% of arecanut pixels clear (composite: clear data).
- Sentinel-1: no monthly composite (sensors_monthly step) for this month.
- Units: gardens (segmented arecanut patches of the gardens step); 10,294 units with arecanut.

## Model scoring

- No saved classifier bundle for Koppa (no labelled points): proxy only.

## Status

- Arecanut flagged this month (Suspected or persistent, of clear pixels): 8.6%.
- Persistent decline: 4.1% of arecanut (previous month 4.1%).

## Gardens to visit first (top 20)

| Rank | Unit | Lon | Lat | Area (ha) | Persistent % | Flagged this month % | Change (pp) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 602 | 75.26370 | 13.56203 | 0.72 | 100 | 100 | +0 |
| 2 | 802 | 75.35176 | 13.55035 | 0.58 | 100 | 100 | +0 |
| 3 | 3267 | 75.38776 | 13.37514 | 0.61 | 100 | 100 | +0 |
| 4 | 6396 | 75.26531 | 13.55864 | 0.94 | 100 | 100 | +0 |
| 5 | 6988 | 75.35097 | 13.54763 | 0.73 | 100 | 100 | +0 |
| 6 | 3310 | 75.37546 | 13.36983 | 2.29 | 94 | 100 | +0 |
| 7 | 6994 | 75.35199 | 13.54673 | 1.36 | 90 | 90 | +0 |
| 8 | 3937 | 75.34401 | 13.33407 | 1.05 | 86 | 100 | +0 |
| 9 | 3589 | 75.35706 | 13.35123 | 3.54 | 82 | 89 | +0 |
| 10 | 1611 | 75.21558 | 13.50294 | 0.66 | 80 | 80 | +0 |
| 11 | 2694 | 75.39387 | 13.41384 | 0.89 | 80 | 80 | +0 |
| 12 | 5703 | 75.21753 | 13.51659 | 0.64 | 80 | 80 | +0 |
| 13 | 7816 | 75.25371 | 13.51176 | 1.84 | 79 | 79 | +0 |
| 14 | 3314 | 75.37315 | 13.36938 | 1.37 | 78 | 78 | +0 |
| 15 | 5502 | 75.26639 | 13.52938 | 0.63 | 75 | 100 | +0 |
| 16 | 1388 | 75.33138 | 13.51556 | 0.44 | 75 | 75 | +0 |
| 17 | 5613 | 75.24822 | 13.52398 | 0.52 | 75 | 75 | +0 |
| 18 | 10007 | 75.37507 | 13.38045 | 0.59 | 75 | 75 | +0 |
| 19 | 3633 | 75.35452 | 13.35046 | 0.83 | 71 | 100 | +14 |
| 20 | 5797 | 75.21614 | 13.50411 | 1.77 | 67 | 89 | +0 |

## Files

- `tables/unit_status.csv`, `tables/top_gardens.csv`, `tables/coverage.csv`
- `maps/map_25_monitor_status.png`, `maps/map_26_monitor_change.png`
- `inputs.json` (what was used)
