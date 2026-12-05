# Field-label plan: Sringeri

Where to visit arecanut gardens to collect YLD severity labels, and the form to fill in. Exploratory tooling: no field labels exist yet, so nothing here is a result.

## Design

- Domain: interior arecanut pixels of the final land-cover map inside the taluk (7455 ha).
- Priority score: P(at-risk), Random Forest risk map; bands are within-taluk percentiles (Top 10% / Next 15% / Remaining 75%).
- Uncertainty: SD of P(at-risk) across RF, SVM and AdaBoost; terciles cut within each priority band (Top 10%: 0.131 / 0.150; Next 15%: 0.113 / 0.136; Remaining 75%: 0.057 / 0.097), so every band gets low-uncertainty gardens (with taluk-wide terciles the Sringeri top band had none: high risk comes with high model disagreement).
- 10 visits per stratum (9 strata, target 90); minimum spacing 300 m (achieved minimum 306 m); no road-distance limit (distance to the nearest OSM road is listed per visit).

## Strata

| Priority band | Uncertainty | Area (ha) | Target | Drawn |
|---|---|---:|---:|---:|
| Top 10% | low | 249 | 10 | 10 |
| Top 10% | mid | 249 | 10 | 10 |
| Top 10% | high | 249 | 10 | 10 |
| Next 15% | low | 373 | 10 | 10 |
| Next 15% | mid | 373 | 10 | 10 |
| Next 15% | high | 373 | 10 | 10 |
| Remaining 75% | low | 1864 | 10 | 10 |
| Remaining 75% | mid | 1864 | 10 | 10 |
| Remaining 75% | high | 1864 | 10 | 10 |

## Files

- `field_plan.csv`: the visit list for surveyors (point_id, lon, lat and the empty form columns). It does not show the priority band, so surveyors stay blind to the prediction.
- `tables/field_plan_key.csv`: the same visits with stratum, score, uncertainty and road distance (for the analyst).
- `field_plan.kml` (Google Earth / phone), `field_plan.gpkg` (QGIS; not tracked in git), `chips/reference_chips.pdf` (600 m image windows per visit; not tracked).
- `maps/map_14_field_plan.png`.

## Field form (schema checked on load)

| Column | Content |
|---|---|
| point_id | as in field_plan.csv |
| lon, lat | WGS84 degrees (phone GPS at the garden) |
| visit_date | YYYY-MM-DD |
| yld_severity | 0 none, 1 slight yellowing of the outer whorl, 2 moderate, 3 severe, 4 crown reduction / dead |
| garden_area_ha | optional |
| drainage | good / moderate / poor |
| surveyor, photo_ref, notes | free text |

Use the filled file with `--yld-labels-file`: severity >= 2 counts as at risk (`--severity-threshold` changes it) and the 0-4 severity is kept for ordinal models.
