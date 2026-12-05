# YLD monitoring: Sringeri, November 2026

Decline proxy from Sentinel-2 NDRE, not field-verified. Use it to choose gardens to visit.

## Data coverage

- Sentinel-2: 100% of arecanut pixels clear (composite: clear data).
- Sentinel-1: no monthly composite (sensors_monthly step) for this month.
- Units: gardens (segmented arecanut patches of the gardens step); 7,462 units with arecanut.

## Model scoring

- Model scoring refused (feature schema mismatch: the bundle needs 53 features the monthly composites do not provide (e.g. B2_2023); it was trained on predictors as of 2024-04-30. Scoring 2026-11 needs a model retrained on monthly features.).

## Status

- Arecanut flagged this month (Suspected or persistent, of clear pixels): 9.5%.
- Persistent decline: 3.8% of arecanut (previous month 3.8%).

## Gardens to visit first (top 20)

| Rank | Unit | Lon | Lat | Area (ha) | Persistent % | Flagged this month % | Change (pp) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5792 | 75.26524 | 13.41500 | 1.99 | 92 | 100 | +8 |
| 2 | 1060 | 75.25144 | 13.42320 | 0.87 | 83 | 83 | +0 |
| 3 | 3385 | 75.21466 | 13.50484 | 0.94 | 83 | 83 | +0 |
| 4 | 4964 | 75.24268 | 13.43826 | 1.07 | 80 | 80 | +0 |
| 5 | 5532 | 75.27477 | 13.42267 | 0.43 | 75 | 100 | +0 |
| 6 | 23 | 75.21249 | 13.50719 | 0.45 | 75 | 75 | +0 |
| 7 | 6205 | 75.22370 | 13.39316 | 0.30 | 75 | 75 | +0 |
| 8 | 7001 | 75.24952 | 13.35312 | 1.86 | 75 | 75 | +0 |
| 9 | 1057 | 75.24558 | 13.42275 | 2.63 | 71 | 79 | +7 |
| 10 | 4205 | 75.26442 | 13.46125 | 2.49 | 62 | 88 | +12 |
| 11 | 4392 | 75.23757 | 13.44835 | 1.31 | 62 | 75 | +0 |
| 12 | 302 | 75.25242 | 13.47107 | 0.53 | 60 | 80 | +0 |
| 13 | 1046 | 75.25094 | 13.42388 | 0.80 | 60 | 60 | +0 |
| 14 | 6558 | 75.28086 | 13.38080 | 2.94 | 59 | 59 | -5 |
| 15 | 953 | 75.19792 | 13.43170 | 1.96 | 58 | 58 | +0 |
| 16 | 1163 | 75.20802 | 13.41749 | 1.21 | 57 | 86 | +0 |
| 17 | 4118 | 75.24359 | 13.47018 | 2.91 | 53 | 82 | +6 |
| 18 | 4148 | 75.24765 | 13.46412 | 0.88 | 50 | 83 | +0 |
| 19 | 5719 | 75.23606 | 13.41693 | 1.14 | 50 | 75 | +0 |
| 20 | 5735 | 75.24788 | 13.41610 | 3.87 | 50 | 65 | +4 |

## Files

- `tables/unit_status.csv`, `tables/top_gardens.csv`, `tables/coverage.csv`
- `maps/map_25_monitor_status.png`, `maps/map_26_monitor_change.png`
- `inputs.json` (what was used)
