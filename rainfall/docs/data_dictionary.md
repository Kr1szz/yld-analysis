# IMD ingestion data dictionary

| Field | Meaning | Rule |
|---|---|---|
| `source_type` | Distinguishes IMD station, district, state, or 0.25° grid from WRD-SMS | Never merge source types implicitly. |
| `date` | Daily observation date | Parsed only after caller chooses the date column; invalid values stop ingestion. |
| `rainfall_source_value` | Numeric value in the source unit | Original numeric value retained. |
| `rainfall_source_unit` | Verified source unit | Required explicit `mm` or `cm` for NWDP files. |
| `rainfall_mm` | Canonical rainfall in mm | Produced only after unit verification; conversion factor recorded. |
| `rainfall_missing` | Missing observation flag | Blank and common textual NA retained as missing; sentinel values require source-confirmed config. |
| `source_location` | Source region label, if provided | District/state aggregates remain at their native spatial level. |
| `station_id`, `station_name` | Gauge identity fields, if present | Must be verified against authoritative station metadata before site assignment. |
| `latitude`, `longitude` | Source station coordinates, if present | Retained as supplied; not inferred. |
| `grid_latitude`, `grid_longitude` | Chosen IMD grid center | Nearest documented 0.25° center; exact offsets recorded. |

All outputs preserve source provenance. The local parser rejects duplicate observation keys for manual review rather than silently dropping rows.
