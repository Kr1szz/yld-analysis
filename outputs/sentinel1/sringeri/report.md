# Sringeri taluk: Sentinel-1 radar

C-band SAR (IW, VV + VH) from Planetary Computer `sentinel-1-rtc`; only Sentinel-1A descending passes (relative orbit 63) exist here for 2023-2025. Seasonal composites are medians of linear backscatter, converted to dB; RVI = 4 VH / (VV + VH). Composites are 20 m (the 10 m plantation layer is unchanged); point features use 3 x 3 windows of 10 m pixels.

**Summary.** 9 of 9 seasonal composites built from 67 scene-dates; platforms: SENTINEL-1A.

## Maps

![Radar false colour (VV, VH, VV-VH), Jan-Apr of each year, one stretch.](maps/s1_map_01_fcc_dry_3yr.png)

*Radar false colour (VV, VH, VV-VH), Jan-Apr of each year, one stretch.*

![The same for Jun-Sep: radar sees through monsoon cloud.](maps/s1_map_02_fcc_monsoon_3yr.png)

*The same for Jun-Sep: radar sees through monsoon cloud.*

![VV and VH backscatter, Jan-Apr 2025.](maps/s1_map_03_vv_vh_dry_2025.png)

*VV and VH backscatter, Jan-Apr 2025.*

![VH in the dry season (top) and the monsoon (bottom), one colour scale.](maps/s1_map_04_vh_dry_vs_monsoon_3yr.png)

*VH in the dry season (top) and the monsoon (bottom), one colour scale.*

![Radar vegetation index, Jan-Apr of each year.](maps/s1_map_05_rvi_3yr.png)

*Radar vegetation index, Jan-Apr of each year.*

![Change composite: VH dry 2025 / monsoon 2024 / dry 2024.](maps/s1_map_06_multitemporal_rgb.png)

*Change composite: VH dry 2025 / monsoon 2024 / dry 2024.*

![Monsoon VH of arecanut pixels relative to the arecanut median.](maps/s1_map_07_relative_monsoon_vh_arecanut.png)

*Monsoon VH of arecanut pixels relative to the arecanut median.*

## Figures

![Sentinel-1 scenes per month.](figures/eda_s1_availability_heatmap.png)

*Sentinel-1 scenes per month.*

![Radar features by proxy YLD class.](figures/eda_s1_by_class.png)

*Radar features by proxy YLD class.*

![Monthly VH at the sample points, with rainfall.](figures/eda_s1_monthly_timeseries_rainfall.png)

*Monthly VH at the sample points, with rainfall.*

![Radar vs red-edge greenness at the same point and month.](figures/eda_s1_vs_ndre.png)

*Radar vs red-edge greenness at the same point and month.*

## Tables

### Seasonal composites

|   year | season   | path                    |   n_scenes | platforms   | orbit_state   | dates                  |
|-------:|:---------|:------------------------|-----------:|:------------|:--------------|:-----------------------|
|   2023 | dry      | anc_s1_2023_dry.tif     |          5 | SENTINEL-1A | descending    | 2023-01-08..2023-04-26 |
|   2023 | monsoon  | anc_s1_2023_monsoon.tif |          9 | SENTINEL-1A | descending    | 2023-06-01..2023-09-17 |
|   2023 | post     | anc_s1_2023_post.tif    |          4 | SENTINEL-1A | descending    | 2023-10-11..2023-11-16 |
|   2024 | dry      | anc_s1_2024_dry.tif     |          7 | SENTINEL-1A | descending    | 2024-01-27..2024-04-20 |
|   2024 | monsoon  | anc_s1_2024_monsoon.tif |         10 | SENTINEL-1A | descending    | 2024-06-07..2024-09-23 |
|   2024 | post     | anc_s1_2024_post.tif    |          6 | SENTINEL-1A | descending    | 2024-10-05..2024-12-16 |
|   2025 | dry      | anc_s1_2025_dry_20m.tif |         10 | SENTINEL-1A | descending    | 2025-01-09..2025-04-27 |
|   2025 | monsoon  | anc_s1_2025_monsoon.tif |         10 | SENTINEL-1A | descending    | 2025-06-02..2025-09-30 |
|   2025 | post     | anc_s1_2025_post.tif    |          6 | SENTINEL-1A | descending    | 2025-10-12..2025-12-23 |

## Caveats

- Backscatter mixes canopy structure, moisture and terrain (RTC removes most of the terrain brightness, not all of it on steep slopes).
- Speckle: seasonal medians and 3 x 3 windows reduce it; single pixels remain noisy.
- Monsoon radar is wetter (higher VH) everywhere: compare within a season, not across seasons.
