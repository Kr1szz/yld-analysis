# Monthly imagery from three sensors, Sringeri

Sentinel-1 and Sentinel-3 were first built as seasonal composites (three a year), Sentinel-2 as monthly composites, so there were far fewer S1/S3 images. This stage builds all three monthly, monsoon months included.

| Sensor | Mean usable share, Jun-Sep | Mean usable share, other months | Monsoon months > 25 % usable |
|---|---|---|---|
| Sentinel-2 | 17% | 98% | 3 of 12 |
| Sentinel-1 | 100% | 92% | 12 of 12 |
| Sentinel-3 | 0% | 0% | 0 of 12 |

Sentinel-1 is C-band radar: clouds and rain are transparent to it, so it is the only sensor that images the gardens every monsoon month. It measures structure and moisture (backscatter), not leaf colour, so it complements rather than replaces the optical indices. Sentinel-3 passes daily, which gives it more clear chances than Sentinel-2's 5-day revisit, but at 300 m a cell mixes many gardens.

- Animation: `comparison/sringeri/animation/monthly_s2_s1_s3.gif`
- Coverage figure: `comparison/sringeri/figures/monthly_sensor_coverage.png`
- Table: `comparison/sringeri/tables/monthly_sensor_coverage.csv`
