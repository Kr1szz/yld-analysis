# YLD monitoring: Sringeri, December 2025

Decline proxy from Sentinel-2 NDRE, not field-verified. Use it to choose gardens to visit.

## Data coverage

- Sentinel-2: 100% of arecanut pixels clear (composite: clear data).
- Sentinel-1: monthly composite s1_2025_12.tif.
- Units: gardens (segmented arecanut patches of the gardens step); 7,462 units with arecanut.

## Model scoring

- Model scoring refused (feature schema mismatch: the bundle needs 53 features the monthly composites do not provide (e.g. B2_2023); it was trained on predictors as of 2024-04-30. Scoring 2025-12 needs a model retrained on monthly features.).

## Status

- Arecanut flagged this month (Suspected or persistent, of clear pixels): 11.1%.
- Persistent decline: 1.1% of arecanut (previous month 1.0%).

## Gardens to visit first (top 20)

| Rank | Unit | Lon | Lat | Area (ha) | Persistent % | Flagged this month % | Change (pp) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 2311 | 75.10186 | 13.34215 | 0.55 | 75 | 75 | +0 |
| 2 | 3172 | 75.11227 | 13.30000 | 0.89 | 71 | 71 | +0 |
| 3 | 2564 | 75.09446 | 13.33216 | 0.86 | 67 | 67 | -17 |
| 4 | 7390 | 75.11232 | 13.30330 | 2.57 | 65 | 65 | -5 |
| 5 | 7310 | 75.11269 | 13.31402 | 0.52 | 60 | 60 | +0 |
| 6 | 3166 | 75.11389 | 13.30045 | 0.99 | 57 | 57 | +0 |
| 7 | 7376 | 75.11292 | 13.30493 | 1.22 | 57 | 57 | +0 |
| 8 | 2534 | 75.09248 | 13.33329 | 1.48 | 55 | 55 | +0 |
| 9 | 5897 | 75.18202 | 13.41064 | 0.74 | 50 | 67 | +0 |
| 10 | 4598 | 75.28045 | 13.46453 | 0.30 | 50 | 50 | +25 |
| 11 | 1176 | 75.19555 | 13.41732 | 0.71 | 50 | 50 | +0 |
| 12 | 1998 | 75.09743 | 13.35517 | 0.85 | 50 | 50 | +0 |
| 13 | 7268 | 75.09488 | 13.32451 | 1.61 | 50 | 50 | +0 |
| 14 | 7382 | 75.11343 | 13.30398 | 2.76 | 50 | 50 | -12 |
| 15 | 3032 | 75.11020 | 13.30932 | 2.85 | 47 | 47 | -6 |
| 16 | 1371 | 75.25775 | 13.40651 | 1.16 | 43 | 100 | +29 |
| 17 | 7373 | 75.11237 | 13.30678 | 1.42 | 43 | 43 | +0 |
| 18 | 2970 | 75.10895 | 13.31293 | 1.72 | 42 | 42 | -8 |
| 19 | 2274 | 75.10712 | 13.34359 | 0.71 | 40 | 40 | +0 |
| 20 | 3221 | 75.13184 | 13.29601 | 0.78 | 40 | 40 | +0 |

## Files

- `tables/unit_status.csv`, `tables/top_gardens.csv`, `tables/coverage.csv`
- `maps/map_25_monitor_status.png`, `maps/map_26_monitor_change.png`
- `inputs.json` (what was used)
