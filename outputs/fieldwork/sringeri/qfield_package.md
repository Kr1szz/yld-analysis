# QField package: Sringeri

- `yld_field_sringeri.gpkg`: 120 visits to make (90 from the stratified plan, 30 next visits), garden polygons by priority band.
- `yld_field_sringeri.qgs`: open it in QField (copy the whole `qfield/` folder to the phone, or use QFieldSync / QFieldCloud). Photos go to `DCIM/`.

## Form

| Field | Widget |
|---|---|
| point_id, lon, lat, plan | read-only |
| visit_date | date, defaults to today |
| yld_severity | 0 none, 1 slight yellowing of the outer whorl, 2 moderate, 3 severe, 4 crown reduction / dead |
| drainage | good / moderate / poor |
| garden_area_ha | number (optional) |
| photo_ref | camera; files saved in DCIM/ |
| surveyor, notes | text |

## Back from the field

```bash
python scripts/run_all.py --aoi sringeri --step qfield --qfield-import <edited>.gpkg   # -> outputs/fieldwork/<taluk>/field_labels.csv
python scripts/run_all.py --aoi sringeri --step fieldplan --yld-labels-file ../outputs/fieldwork/sringeri/field_labels.csv
```
