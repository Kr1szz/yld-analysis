# YLD monitoring: Tirthahalli, November 2026

Decline proxy from Sentinel-2 NDRE, not field-verified. Use it to choose gardens to visit.

## Data coverage

- Sentinel-2: 100% of arecanut pixels clear (composite: clear data).
- Sentinel-1: no monthly composite (sensors_monthly step) for this month.
- Units: gardens (segmented arecanut patches of the gardens step); 32,085 units with arecanut.

## Model scoring

- No saved classifier bundle for Tirthahalli (no labelled points): proxy only.

## Status

- Arecanut flagged this month (Suspected or persistent, of clear pixels): 7.7%.
- Persistent decline: 4.1% of arecanut (previous month 4.1%).

## Gardens to visit first (top 20)

| Rank | Unit | Lon | Lat | Area (ha) | Persistent % | Flagged this month % | Change (pp) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 4196 | 75.25744 | 13.67099 | 0.67 | 100 | 100 | +25 |
| 2 | 99 | 75.23393 | 13.88595 | 0.62 | 100 | 100 | +0 |
| 3 | 185 | 75.22911 | 13.87483 | 0.51 | 100 | 100 | +0 |
| 4 | 666 | 75.25041 | 13.84190 | 0.99 | 100 | 100 | +0 |
| 5 | 1480 | 75.28401 | 13.81401 | 0.76 | 100 | 100 | +0 |
| 6 | 2197 | 75.29157 | 13.78850 | 0.59 | 100 | 100 | +0 |
| 7 | 4039 | 75.32302 | 13.68566 | 0.41 | 100 | 100 | +0 |
| 8 | 5357 | 75.16019 | 13.57658 | 1.27 | 100 | 100 | +0 |
| 9 | 5931 | 75.23010 | 13.89780 | 1.05 | 100 | 100 | +0 |
| 10 | 5939 | 75.22371 | 13.89626 | 0.76 | 100 | 100 | +0 |
| 11 | 6222 | 75.25345 | 13.87354 | 0.56 | 100 | 100 | +0 |
| 12 | 6246 | 75.25280 | 13.87336 | 0.74 | 100 | 100 | +0 |
| 13 | 6260 | 75.22846 | 13.87212 | 0.86 | 100 | 100 | +0 |
| 14 | 6398 | 75.22466 | 13.86507 | 0.85 | 100 | 100 | +0 |
| 15 | 7802 | 75.30189 | 13.79617 | 0.64 | 100 | 100 | +0 |
| 16 | 7813 | 75.30110 | 13.79572 | 0.84 | 100 | 100 | +0 |
| 17 | 7828 | 75.30240 | 13.79514 | 0.45 | 100 | 100 | +0 |
| 18 | 8393 | 75.27277 | 13.77193 | 1.93 | 100 | 100 | +0 |
| 19 | 9324 | 75.28907 | 13.86979 | 0.76 | 100 | 100 | +0 |
| 20 | 9598 | 75.16554 | 13.83383 | 0.73 | 100 | 100 | +0 |

## Files

- `tables/unit_status.csv`, `tables/top_gardens.csv`, `tables/coverage.csv`
- `maps/map_25_monitor_status.png`, `maps/map_26_monitor_change.png`
- `inputs.json` (what was used)
