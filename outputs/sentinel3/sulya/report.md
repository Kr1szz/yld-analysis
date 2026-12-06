# Sulya taluk: Sentinel-3 optical and land surface temperature

**Scale.** Sentinel-3 optical (~300 m) and SLSTR LST (~1 km) cells span many gardens: they are used as covariates and for comparison only, never for garden-level mapping.

Products: SYN surface reflectance and OLCI land products (OTCI, GIFAPAR) at ~300 m, SLSTR land surface temperature at ~1 km, streamed for the taluk window only and binned to UTM 43N; each composite is the median of valid observations per cell over the clearest 12 scenes of the season. Planetary Computer holds far fewer Sentinel-3 items after June 2023, so later seasons use fewer scenes.

## Maps

![Sentinel-3 true colour, 300 m cells.](maps/s3_map_01_truecolour_3yr.png)

*Sentinel-3 true colour, 300 m cells.*

![Sentinel-3 NIR false colour (Oa17/Oa08/Oa06), 300 m cells.](maps/s3_map_02_fcc_3yr.png)

*Sentinel-3 NIR false colour (Oa17/Oa08/Oa06), 300 m cells.*

![Sentinel-3 SWIR false colour (S6/Oa17/Oa08), 300 m cells.](maps/s3_map_03_swir_fcc_3yr.png)

*Sentinel-3 SWIR false colour (S6/Oa17/Oa08), 300 m cells.*

![NDVI, NDRE- and NDMI-equivalents from SYN, Sentinel-2 ranges.](maps/s3_map_04_indices_3yr.png)

*NDVI, NDRE- and NDMI-equivalents from SYN, Sentinel-2 ranges.*

![OLCI OTCI and GIFAPAR (land products).](maps/s3_map_05_otci_gifapar_3yr.png)

*OLCI OTCI and GIFAPAR (land products).*

![Daytime land surface temperature, 1 km cells, arecanut outline.](maps/s3_map_06_lst_day_dry_3yr.png)

*Daytime land surface temperature, 1 km cells, arecanut outline.*

![Valid Sentinel-3 observations per cell in the monsoon.](maps/s3_map_08_monsoon_coverage.png)

*Valid Sentinel-3 observations per cell in the monsoon.*

## Figures

![Sentinel-3 scenes used per month.](figures/eda_s3_availability_heatmap.png)

*Sentinel-3 scenes used per month.*

![Sentinel-2 bands and their Sentinel-3 equivalents.](figures/eda_s3_band_mapping.png)

*Sentinel-2 bands and their Sentinel-3 equivalents.*

![SYN reflectance of near-pure 300 m cells by class.](figures/eda_s3_class_signatures.png)

*SYN reflectance of near-pure 300 m cells by class.*

## Tables

### Sentinel-2 to Sentinel-3 band mapping

| s2_band   | s3_band   |   s2_centre_nm |   s2_width_nm |   s3_centre_nm |   s3_width_nm |   centre_offset_nm | note                                                         |
|:----------|:----------|---------------:|--------------:|---------------:|--------------:|-------------------:|:-------------------------------------------------------------|
| B02       | Oa04      |         492.40 |            66 |         490.00 |         10.00 |              -2.40 | nan                                                          |
| B03       | Oa06      |         559.80 |            36 |         560.00 |         10.00 |               0.20 | nan                                                          |
| B04       | Oa08      |         664.60 |            31 |         665.00 |         10.00 |               0.40 | nan                                                          |
| B05       | Oa11      |         704.10 |            15 |         708.75 |         10.00 |               4.65 | nan                                                          |
| B06       | Oa12      |         740.50 |            15 |         753.75 |          7.50 |              13.25 | Oa13-Oa15 are not in the SYN product; nearest available band |
| B07       | Oa16      |         782.80 |            20 |         778.75 |         15.00 |              -4.05 | nan                                                          |
| B08       | Oa17      |         832.80 |           106 |         865.00 |         20.00 |              32.20 | S2 B8 is broad; Oa17 is narrow and sits at the B8A position  |
| B8A       | Oa17      |         864.70 |            21 |         865.00 |         20.00 |               0.30 | shared with B08                                              |
| B11       | S5        |        1613.70 |            91 |        1613.40 |         60.00 |              -0.30 | SLSTR nadir, resampled by SYN to the OLCI grid               |
| B12       | S6        |        2202.40 |           175 |        2255.70 |         50.00 |              53.30 | SLSTR nadir, resampled by SYN to the OLCI grid               |

### Sentinel-2 indices on SYN

| index   | status      | reason                                                                                                   |
|:--------|:------------|:---------------------------------------------------------------------------------------------------------|
| NDVI    | formed      | all bands have a close SYN equivalent                                                                    |
| RVI     | formed      | all bands have a close SYN equivalent                                                                    |
| SAVI    | formed      | all bands have a close SYN equivalent                                                                    |
| EVI     | formed      | all bands have a close SYN equivalent                                                                    |
| GNDVI   | formed      | all bands have a close SYN equivalent                                                                    |
| NDRE    | formed      | all bands have a close SYN equivalent                                                                    |
| CIre    | formed      | all bands have a close SYN equivalent                                                                    |
| MTCI    | approximate | uses Oa12 (754 nm) for B6 (740 nm); the native OLCI equivalent is OTCI (Oa10/Oa11/Oa12), kept separately |
| IRECI   | approximate | uses Oa12 for B6                                                                                         |
| PSRI    | approximate | uses Oa12 for B6                                                                                         |
| NDMI    | approximate | SWIR from SLSTR S5 (1613 nm): different sensor, resampled to the OLCI grid                               |
| MSI     | approximate | SWIR from SLSTR S5                                                                                       |
| NDWI    | formed      | all bands have a close SYN equivalent                                                                    |
| NDBI    | approximate | SWIR from SLSTR S5                                                                                       |
| BSI     | approximate | SWIR from SLSTR S5                                                                                       |

### Scenes used

| product   |   year | season   |   scenes | platforms               |   median_cloud |
|:----------|-------:|:---------|---------:|:------------------------|---------------:|
| lfr       |   2018 | dry      |       12 | SENTINEL-3A             |            6.0 |
| lfr       |   2019 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            3.0 |
| lfr       |   2020 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            4.0 |
| lfr       |   2021 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            4.0 |
| lfr       |   2022 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            4.0 |
| lfr       |   2026 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            5.0 |
| lst       |   2018 | dry      |        5 | SENTINEL-3A             |           71.6 |
| lst       |   2019 | dry      |       12 | SENTINEL-3B             |           18.1 |
| lst       |   2020 | dry      |        9 | SENTINEL-3A,SENTINEL-3B |           13.1 |
| lst       |   2021 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |           13.5 |
| lst       |   2022 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            8.2 |
| lst       |   2026 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            7.4 |
| syn       |   2019 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            2.7 |
| syn       |   2019 | monsoon  |       12 | SENTINEL-3A,SENTINEL-3B |           40.8 |
| syn       |   2020 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            3.9 |
| syn       |   2020 | monsoon  |       12 | SENTINEL-3A,SENTINEL-3B |           39.2 |
| syn       |   2021 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            3.6 |
| syn       |   2021 | monsoon  |       12 | SENTINEL-3A,SENTINEL-3B |           35.0 |
| syn       |   2022 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            4.0 |
| syn       |   2022 | monsoon  |       12 | SENTINEL-3A,SENTINEL-3B |           30.4 |
| syn       |   2025 | monsoon  |       12 | SENTINEL-3A,SENTINEL-3B |           65.6 |
| syn       |   2026 | dry      |       12 | SENTINEL-3A,SENTINEL-3B |            5.1 |
| syn       |   2026 | monsoon  |       12 | SENTINEL-3A,SENTINEL-3B |           18.5 |

## Caveats

- Sentinel-3 optical (~300 m) and SLSTR LST (~1 km) cells span many gardens: they are used as covariates and for comparison only, never for garden-level mapping.
- B6 (740 nm) is approximated by Oa12 (754 nm); SWIR comes from SLSTR resampled by SYN.
- LST is a ~10:00 skin temperature; ERA5 is a daily-mean 2 m air temperature.
- Monsoon seasons give almost no valid optical observations; only their counts are mapped.
- Sulya has no GEE sample points, so the YLD, regression and fusion parts are Sringeri-only; plantation maps, Sentinel-1, Sentinel-3 and the sensor comparison cover both taluks.
