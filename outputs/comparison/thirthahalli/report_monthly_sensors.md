# Monthly imagery from two sensors, Tirthahalli

Sentinel-1 was first built as seasonal composites (three a year), Sentinel-2 as monthly composites. This stage builds Sentinel-1 monthly too, monsoon months included. Sentinel-3 stays seasonal (dry, monsoon, post-monsoon; `s3/`): at 300 m a cell mixes many gardens, and a monthly series would cost ~40 min of download per month per taluk.

| Sensor | Mean usable share, Jun-Sep | Mean usable share, other months | Monsoon months > 25 % usable |
|---|---|---|---|
| Sentinel-2 | 40% | 99% | 19 of 36 |
| Sentinel-1 | 97% | 94% | 35 of 36 |

Sentinel-1 is C-band radar: clouds and rain are transparent to it, so it is the only sensor that images the gardens every monsoon month. It measures structure and moisture (backscatter), not leaf colour, so it complements rather than replaces the optical indices.

- Animation: `comparison/thirthahalli/animation/monthly_s2_s1.gif`
- Coverage figure: `comparison/thirthahalli/figures/monthly_sensor_coverage.png`
- Table: `comparison/thirthahalli/tables/monthly_sensor_coverage.csv`
