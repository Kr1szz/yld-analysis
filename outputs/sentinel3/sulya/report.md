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

## Figures

![Sentinel-2 bands and their Sentinel-3 equivalents.](figures/eda_s3_band_mapping.png)

*Sentinel-2 bands and their Sentinel-3 equivalents.*

![SYN reflectance of near-pure 300 m cells by class.](figures/eda_s3_class_signatures.png)

*SYN reflectance of near-pure 300 m cells by class.*

## Tables

## Caveats

- Sentinel-3 optical (~300 m) and SLSTR LST (~1 km) cells span many gardens: they are used as covariates and for comparison only, never for garden-level mapping.
- B6 (740 nm) is approximated by Oa12 (754 nm); SWIR comes from SLSTR resampled by SYN.
- LST is a ~10:00 skin temperature; ERA5 is a daily-mean 2 m air temperature.
- Monsoon seasons give almost no valid optical observations; only their counts are mapped.
- Sulya has no GEE sample points, so the YLD, regression and fusion parts are Sringeri-only; plantation maps, Sentinel-1, Sentinel-3 and the sensor comparison cover both taluks.
