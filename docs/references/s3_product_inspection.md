# Sentinel-3 products on Planetary Computer: inspection record

One item per collection over Sringeri ([75.15, 13.33, 75.36, 13.52]), 2024-02. Written by `sentinel2/scripts/inspect_s3.py`; the readers in `s2yld/s3.py` follow these names.

## sentinel-3-synergy-syn-l2-netcdf

Item `S3B_SY_2_SYN_20240220T050240_20240220T050540_0179_090_019_2700` (2024-02-20 05:04 UTC), orbit descending, platform Sentinel-3B, cloud 3.45071

| asset | file | MB |
|---|---|---:|
| `annotations-removed-pixels` | Syn_annot_rem.nc | 0.3 |
| `geolocation` | geolocation.nc | 56.5 |
| `safe-manifest` | xfdumanifest.xml | 0.1 |
| `syn-amin` | Syn_AMIN.nc | 0.3 |
| `syn-angstrom-exp550` | Syn_Angstrom_exp550.nc | 0.3 |
| `syn-ato550` | Syn_AOT550.nc | 16.1 |
| `syn-flags` | flags.nc | 8.0 |
| `syn-oa01-reflectance` | Syn_Oa01_reflectance.nc | 8.9 |
| `syn-oa02-reflectance` | Syn_Oa02_reflectance.nc | 12.1 |
| `syn-oa03-reflectance` | Syn_Oa03_reflectance.nc | 15.0 |
| `syn-oa04-reflectance` | Syn_Oa04_reflectance.nc | 17.8 |
| `syn-oa05-reflectance` | Syn_Oa05_reflectance.nc | 17.7 |
| `syn-oa06-reflectance` | Syn_Oa06_reflectance.nc | 17.9 |
| `syn-oa07-reflectance` | Syn_Oa07_reflectance.nc | 18.2 |
| `syn-oa08-reflectance` | Syn_Oa08_reflectance.nc | 18.1 |
| `syn-oa09-reflectance` | Syn_Oa09_reflectance.nc | 18.2 |
| `syn-oa10-reflectance` | Syn_Oa10_reflectance.nc | 18.1 |
| `syn-oa11-reflectance` | Syn_Oa11_reflectance.nc | 17.9 |
| `syn-oa12-reflectance` | Syn_Oa12_reflectance.nc | 18.1 |
| `syn-oa16-reflectance` | Syn_Oa16_reflectance.nc | 18.1 |
| `syn-oa17-reflectance` | Syn_Oa17_reflectance.nc | 18.1 |
| `syn-oa18-reflectance` | Syn_Oa18_reflectance.nc | 18.2 |
| `syn-oa21-reflectance` | Syn_Oa21_reflectance.nc | 17.9 |
| `syn-s1n-reflectance` | Syn_S1N_reflectance.nc | 9.5 |
| `syn-s1o-reflectance` | Syn_S1O_reflectance.nc | 8.8 |
| `syn-s2n-reflectance` | Syn_S2N_reflectance.nc | 9.8 |
| `syn-s2o-reflectance` | Syn_S2O_reflectance.nc | 9.0 |
| `syn-s3n-reflectance` | Syn_S3N_reflectance.nc | 10.3 |
| `syn-s3o-reflectance` | Syn_S3O_reflectance.nc | 9.6 |
| `syn-s5n-reflectance` | Syn_S5N_reflectance.nc | 10.3 |
| `syn-s5o-reflectance` | Syn_S5O_reflectance.nc | 9.4 |
| `syn-s6n-reflectance` | Syn_S6N_reflectance.nc | 9.9 |
| `syn-s6o-reflectance` | Syn_S6O_reflectance.nc | 8.8 |
| `syn-sdr-removed-pixels` | Syn_SDR_removed_pixel.nc | 12.6 |
| `tiepoints-meteo` | tiepoints_meteo.nc | 1.3 |
| `tiepoints-olci` | tiepoints_olci.nc | 1.8 |
| `tiepoints-slstr-n` | tiepoints_slstr_n.nc | 71.6 |
| `tiepoints-slstr-o` | tiepoints_slstr_o.nc | 64.3 |
| `time` | time.nc | 0.0 |

### `syn-flags` (8.0 MB)

- `CLOUD_flags` ('rows', 'columns') (4091, 4865) uint8 {'long_name': 'Synergy cloud flags'}
  - flags: CLOUD=1, CLOUD_AMBIGUOUS=2, CLOUD_MARGIN=4, SNOW_ICE=8
- `OLC_flags` ('rows', 'columns') (4091, 4865) uint16 {'long_name': 'Selected quality and classification flags for OLCI SYN channels'}
  - flags: OLC_land=4096, OLC_coastline=2048, OLC_fresh_inland_water=1024, OLC_tidal_region=512, OLC_bright=256, OLC_invalid=16, OLC_cosmetic=8, OLC_sun_glint_risk=4, OLC_dubious=2, OLC_summary_saturated=1
- `SLN_flags` ('rows', 'columns') (4091, 4865) uint32 {'long_name': 'Exception summary and confidence flags for SLSTR nadir-view SYN channels'}
  - flags: SLN_summary_pointing=8388608, SLN_summary_cloud=4194304, SLN_snow=2097152, SLN_sun_glint=1048576, SLN_twilight=524288, SLN_day=262144, SLN_cosmetic=65536, SLN_inland_water=4096, SLN_land=2048, SLN_tidal=1024, SLN_ocean=512, SLN_coastline=256, SLN_summary_unfilled_pixel=128, SLN_summary_no_parameters=64, SLN_summary_invalid_radiance=32, SLN_summary_saturation=16, SLN_summary_no_signal=8, SLN_summary_not_decompressed=4, SLN_summary_pixel_absent=2, SLN_summary_ISP_absent=1
- `SLO_flags` ('rows', 'columns') (4091, 4865) uint32 {'long_name': 'Exception summary and confidence flags for SLSTR oblique-view SYN channels'}
  - flags: SLO_summary_pointing=8388608, SLO_summary_cloud=4194304, SLO_snow=2097152, SLO_sun_glint=1048576, SLO_twilight=524288, SLO_day=262144, SLO_cosmetic=65536, SLO_inland_water=4096, SLO_land=2048, SLO_tidal=1024, SLO_ocean=512, SLO_coastline=256, SLO_summary_unfilled_pixel=128, SLO_summary_no_parameters=64, SLO_summary_invalid_radiance=32, SLO_summary_saturation=16, SLO_summary_no_signal=8, SLO_summary_not_decompressed=4, SLO_summary_pixel_absent=2, SLO_summary_ISP_absent=1
- `SYN_flags` ('rows', 'columns') (4091, 4865) uint16 {'long_name': 'Synergy classification and aerosol retrieval flags'}
  - flags: SYN_high_error=32768, SYN_too_low=16384, SYN_negative_curvature=8192, SYN_success=4096, SYN_aerosol_filled=2048, SYN_border=1024, SYN_partly_water=512, SYN_partly_cloudy=256, SYN_no_slo=128, SYN_no_sln=64, SYN_no_olc=32, SYN_land=16, SYN_AOT_climato=8, SYN_SDR_OOR=4, SYN_snow_risk=2, SYN_cloud=1

### `geolocation` (56.5 MB)

- `altitude` ('rows', 'columns') (4091, 4865) int16 {'_FillValue': np.int16(-32768), 'long_name': 'DEM corrected altitude', 'units': 'meters', 'valid_max': np.int16(9000), 'valid_min': np.int16(-1000)}
- `lat` ('rows', 'columns') (4091, 4865) int32 {'_FillValue': np.int32(-2147483648), 'long_name': 'DEM corrected latitude', 'scale_factor': np.float32(1e-06), 'units': 'degrees_north', 'valid_max': np.int32(90000000), 'valid_min': np.int32(-90000000)}
- `lon` ('rows', 'columns') (4091, 4865) int32 {'_FillValue': np.int32(-2147483648), 'long_name': 'DEM corrected longitude', 'scale_factor': np.float32(1e-06), 'units': 'degrees_east', 'valid_max': np.int32(180000000), 'valid_min': np.int32(-180000000)}

### `syn-oa17-reflectance` (18.1 MB)

- `SDR_Oa17` ('rows', 'columns') (4091, 4865) int16 {'_FillValue': np.int16(-10000), 'long_name': 'Surface directional reflectance associated with OLCI channel 17', 'scale_factor': np.float32(1e-04), 'valid_max': np.int16(10000), 'valid_min': np.int16(0)}
- `SDR_Oa17_err` ('rows', 'columns') (4091, 4865) int16 {'_FillValue': np.int16(-10000), 'long_name': 'Surface directional reflectance error estimate associated with OLCI channel 17', 'scale_factor': np.float32(1e-04), 'valid_max': np.int16(10000), 'valid_min': np.int16(0)}

### `syn-s5n-reflectance` (10.3 MB)

- `SDR_S5N` ('rows', 'columns') (4091, 4865) int16 {'_FillValue': np.int16(-10000), 'long_name': 'Surface directional reflectance associated with SLSTR channel 05 acquired in nadir view', 'scale_factor': np.float32(1e-04), 'valid_max': np.int16(10000), 'valid_min': np.int16(0)}
- `SDR_S5N_err` ('rows', 'columns') (4091, 4865) int16 {'_FillValue': np.int16(-10000), 'long_name': 'Surface directional reflectance error estimate associated with SLSTR channel 05 acquired in nadir view', 'scale_factor': np.float32(1e-04), 'valid_max': np.int16(10000), 'valid_min': np.int16(0)}

### `time` (0.0 MB)

- `Time` ('rows',) (4091,) int64 {'_FillValue': np.int64(-1), 'long_name': 'Time of measurement', 'units': 'microseconds since 2000-01-01 00:00:00', 'valid_max': np.int64(9223372036854775807), 'valid_min': np.int64(0)}

## sentinel-3-olci-lfr-l2-netcdf

Item `S3B_OL_2_LFR_20240228T045511_20240228T045811_0179_090_133_2700` (2024-02-28 04:56 UTC), orbit descending, platform Sentinel-3B, cloud 3.0

| asset | file | MB |
|---|---|---:|
| `geo-coordinates` | geo_coordinates.nc | 58.1 |
| `gifapar` | gifapar.nc | 12.1 |
| `instrument-data` | instrument_data.nc | 1.1 |
| `iwv` | iwv.nc | 16.8 |
| `lqsf` | lqsf.nc | 2.6 |
| `otci` | otci.nc | 12.9 |
| `rc-gifapar` | rc_gifapar.nc | 43.9 |
| `safe-manifest` | xfdumanifest.xml | 0.2 |
| `tie-geo-coordinates` | tie_geo_coordinates.nc | 1.1 |
| `tie-geometries` | tie_geometries.nc | 2.0 |
| `tie-meteo` | tie_meteo.nc | 18.6 |
| `time-coordinates` | time_coordinates.nc | 0.0 |

### `otci` (12.9 MB)

- `OTCI` ('rows', 'columns') (4090, 4865) uint8 {'_FillValue': np.uint8(255), 'add_offset': np.float32(0.0), 'long_name': 'OLCI Terrestrial Chlorophyll Index of the current land pixel', 'scale_factor': np.float32(0.025590552)}
- `OTCI_quality_flags` ('rows', 'columns') (4090, 4865) uint8 {'long_name': 'OLCI Terrestrial Vegetation Index Quality Flags'}
  - flags: Soil_flag_1=1, Soil_flag_2=2, Angle_flag_1=16, Angle_flag_2=32, Radiometry_flag=64, TCI_flag=128
- `OTCI_unc` ('rows', 'columns') (4090, 4865) uint8 {'_FillValue': np.uint8(255), 'add_offset': np.float32(0.0), 'long_name': 'Uncertainty estimate for the OLCI Terrestrial Chlorophyll Index of the current land pixel', 'scale_factor': np.float32(0.025590552)}

### `gifapar` (12.1 MB)

- `GIFAPAR` ('rows', 'columns') (4090, 4865) uint8 {'_FillValue': np.uint8(255), 'add_offset': np.float32(0.0), 'long_name': 'Green Instantaneous Fraction of Absorbed Photosynthetically Available Radiation (GIFAPAR) of the current land pixel', 'scale_factor': np.float32(0.003937008)}
- `GIFAPAR_unc` ('rows', 'columns') (4090, 4865) uint8 {'_FillValue': np.uint8(255), 'add_offset': np.float32(0.0), 'long_name': 'Uncertainty estimate for the GIFAPAR of the current land pixel', 'scale_factor': np.float32(0.003937008)}

### `lqsf` (2.6 MB)

- `LQSF` ('rows', 'columns') (4090, 4865) uint32 {'long_name': 'Classification flags, quality and science flags for Land pixels'}
  - flags: INVALID=1, WATER=2, LAND=4, COASTLINE=2097152, CLOUD=8, CLOUD_AMBIGUOUS=8388608, CLOUD_MARGIN=16777216, SNOW_ICE=16, INLAND_WATER=32, TIDAL=64, COSMETIC=128, SUSPECT=256, HISOLZEN=512, SATURATED=1024, WV_FAIL=2048, GIFAPAR_FAIL=4096, OTCI_FAIL=8192, LRAYFAIL=16384, GIFAPAR_CLASS_BAD=32768, GIFAPAR_CLASS_WS=65536, GIFAPAR_CLASS_CSI=131072, GIFAPAR_CLASS_BRIGHT=262144, GIFAPAR_CLASS_INVAL_REC=524288, OTCI_BAD_IN=1048576, OTCI_CLASS_CLSN=4194304

### `geo-coordinates` (58.1 MB)

- `altitude` ('rows', 'columns') (4090, 4865) int16 {'_FillValue': np.int16(-32768), 'long_name': 'DEM corrected altitude', 'units': np.bytes_(b'm'), 'valid_max': np.int16(9000), 'valid_min': np.int16(-1000)}
- `latitude` ('rows', 'columns') (4090, 4865) int32 {'_FillValue': np.int32(-2147483648), 'long_name': 'DEM corrected latitude', 'scale_factor': np.float64(1e-06), 'units': 'degrees_north', 'valid_max': np.int32(90000000), 'valid_min': np.int32(-90000000)}
- `longitude` ('rows', 'columns') (4090, 4865) int32 {'_FillValue': np.int32(-2147483648), 'long_name': 'DEM corrected longitude', 'scale_factor': np.float64(1e-06), 'units': 'degrees_east', 'valid_max': np.int32(180000000), 'valid_min': np.int32(-180000000)}

### `time-coordinates` (0.0 MB)

- `time_stamp` ('rows',) (4090,) int64 {'_FillValue': np.int64(-1), 'long_name': 'Elapsed time since 01 Jan 2000 0h', 'units': 'microseconds since 2000-01-01 00:00:00'}

## sentinel-3-slstr-lst-l2-netcdf

Item `S3B_SL_2_LST_20240221T172223_20240221T172523_0179_090_041_0180` (2024-02-21 17:23 UTC), orbit ascending, platform Sentinel-3B, cloud 3.473222

| asset | file | MB |
|---|---|---:|
| `lst-ancillary-ds` | LST_ancillary_ds.nc | 2.0 |
| `lst-in` | LST_in.nc | 0.8 |
| `safe-manifest` | xfdumanifest.xml | 0.1 |
| `slstr-cartesian-in` | cartesian_in.nc | 4.5 |
| `slstr-cartesian-tx` | cartesian_tx.nc | 0.0 |
| `slstr-flags-in` | flags_in.nc | 0.8 |
| `slstr-geodetic-in` | geodetic_in.nc | 7.5 |
| `slstr-geodetic-tx` | geodetic_tx.nc | 1.7 |
| `slstr-geometry-tn` | geometry_tn.nc | 3.3 |
| `slstr-indices-in` | indices_in.nc | 0.9 |
| `slstr-met-tx` | met_tx.nc | 33.0 |
| `slstr-time-in` | time_in.nc | 0.1 |

### `lst-in` (0.8 MB)

- `LST` ('rows', 'columns') (1200, 1500) int16 {'_FillValue': np.int16(-32768), 'add_offset': np.float32(290.0), 'long_name': 'Gridded Land Surface Temperature', 'scale_factor': np.float32(0.002), 'units': np.bytes_(b'K'), 'valid_max': np.int16(32767), 'valid_min': np.int16(-32767)}
- `LST_orphan` ('rows', 'orphan_pixels') (1200, 187) int16 {'_FillValue': np.int16(-32768), 'add_offset': np.float32(290.0), 'long_name': 'Ungridded Land Surface Temperature', 'scale_factor': np.float32(0.002), 'units': np.bytes_(b'K'), 'valid_max': np.int16(32767), 'valid_min': np.int16(-32767)}
- `LST_uncertainty` ('rows', 'columns') (1200, 1500) int16 {'_FillValue': np.int16(-32768), 'add_offset': np.float32(0.0), 'long_name': 'Gridded Land Surface Temperature estimated total uncertainty', 'scale_factor': np.float32(0.002), 'units': np.bytes_(b'K'), 'valid_max': np.int16(4000), 'valid_min': np.int16(0)}
- `LST_uncertainty_orphan` ('rows', 'orphan_pixels') (1200, 187) int16 {'_FillValue': np.int16(-32768), 'add_offset': np.float32(0.0), 'long_name': 'Ungridded Land Surface Temperature estimated total uncertainty', 'scale_factor': np.float32(0.002), 'units': np.bytes_(b'K'), 'valid_max': np.int16(4000), 'valid_min': np.int16(0)}
- `exception` ('rows', 'columns') (1200, 1500) int16 {'long_name': 'Gridded LST pixel exception flags'}
  - flags: ISP_absent=1, pixel_absent=2, not_decompressed=4, no_signal=8, saturation=16, invalid_radiance=32, no_parameters=64, unfilled_pixel=128, LST_underflow=256, LST_overflow=512, biome=1024
- `exception_orphan` ('rows', 'orphan_pixels') (1200, 187) int16 {'long_name': 'Ungridded LST pixel exception flags'}
  - flags: ISP_absent=1, pixel_absent=2, not_decompressed=4, no_signal=8, saturation=16, invalid_radiance=32, no_parameters=64, unfilled_pixel=128, LST_underflow=256, LST_overflow=512, biome=1024

### `slstr-flags-in` (0.8 MB)

- `bayes_in` ('rows', 'columns') (1200, 1500) uint8 {}
  - flags: single_low=1, single_moderate=2, dual_low=4, dual_moderate=8, spare=16, spare=32, spare=64, spare=128
- `bayes_orphan_in` ('rows', 'orphan_pixels') (1200, 187) uint8 {}
  - flags: single_low=1, single_moderate=2, dual_low=4, dual_moderate=8, spare=16, spare=32, spare=64, spare=128
- `cloud_in` ('rows', 'columns') (1200, 1500) uint16 {}
  - flags: visible=1, 1.37_threshold=2, 1.6_small_histogram=4, 1.6_large_histogram=8, 2.25_small_histogram=16, 2.25_large_histogram=32, 11_spatial_coherence=64, gross_cloud=128, thin_cirrus=256, medium_high=512, fog_low_stratus=1024, 11_12_view_difference=2048, 3.7_11_view_difference=4096, thermal_histogram=8192, spare=16384, spare=32768
- `cloud_orphan_in` ('rows', 'orphan_pixels') (1200, 187) uint16 {}
  - flags: visible=1, 1.37_threshold=2, 1.6_small_histogram=4, 1.6_large_histogram=8, 2.25_small_histogram=16, 2.25_large_histogram=32, 11_spatial_coherence=64, gross_cloud=128, thin_cirrus=256, medium_high=512, fog_low_stratus=1024, 11_12_view_difference=2048, 3.7_11_view_difference=4096, thermal_histogram=8192, spare=16384, spare=32768
- `confidence_in` ('rows', 'columns') (1200, 1500) uint16 {}
  - flags: coastline=1, ocean=2, tidal=4, land=8, inland_water=16, unfilled=32, spare=64, spare=128, cosmetic=256, duplicate=512, day=1024, twilight=2048, sun_glint=4096, snow=8192, summary_cloud=16384, summary_pointing=32768
- `confidence_orphan_in` ('rows', 'orphan_pixels') (1200, 187) uint16 {}
  - flags: coastline=1, ocean=2, tidal=4, land=8, inland_water=16, unfilled=32, spare=64, spare=128, cosmetic=256, duplicate=512, day=1024, twilight=2048, sun_glint=4096, snow=8192, summary_cloud=16384, summary_pointing=32768
- `pointing_in` ('rows', 'columns') (1200, 1500) uint8 {}
  - flags: FlipMirrorAbsoluteError=1, FlipMirrorIntegratedError=2, FlipMirrorRMSError=4, ScanMirrorAbsoluteError=8, ScanMirrorIntegratedError=16, ScanMirrorRMSError=32, ScanTimeError=64, Platform_Mode=128
- `pointing_orphan_in` ('rows', 'orphan_pixels') (1200, 187) uint8 {}
  - flags: FlipMirrorAbsoluteError=1, FlipMirrorIntegratedError=2, FlipMirrorRMSError=4, ScanMirrorAbsoluteError=8, ScanMirrorIntegratedError=16, ScanMirrorRMSError=32, ScanTimeError=64, Platform_Mode=128
- `probability_cloud_dual_in` ('rows', 'columns') (1200, 1500) int16 {'_FillValue': np.int16(-32768), 'add_offset': np.float64(0.5), 'long_name': 'Probability of cloud in pixel (dual view)', 'scale_factor': np.float64(0.005), 'valid_max': np.int16(19900), 'valid_min': np.int16(-20100)}
- `probability_cloud_single_in` ('rows', 'columns') (1200, 1500) int16 {'_FillValue': np.int16(-32768), 'add_offset': np.float64(0.5), 'long_name': 'Probability of cloud in pixel (single view)', 'scale_factor': np.float64(0.005), 'valid_max': np.int16(19900), 'valid_min': np.int16(-20100)}

### `slstr-geodetic-in` (7.5 MB)

- `elevation_in` ('rows', 'columns') (1200, 1500) int16 {'_FillValue': np.int16(-32768), 'add_offset': np.float64(0.0), 'long_name': 'Surface elevation of detector FOV centre above reference ellipsoid', 'scale_factor': np.float64(1.0), 'units': np.bytes_(b'm'), 'valid_max': np.int16(9000), 'valid_min': np.int16(-450)}
- `elevation_orphan_in` ('rows', 'orphan_pixels') (1200, 187) int16 {'_FillValue': np.int16(-32768), 'add_offset': np.float32(0.0), 'long_name': 'Surface elevation of detector FOV centre above reference ellipsoid', 'scale_factor': np.float32(1.0), 'units': np.bytes_(b'm'), 'valid_max': np.int16(9000), 'valid_min': np.int16(-450)}
- `latitude_in` ('rows', 'columns') (1200, 1500) int32 {'_FillValue': np.int32(-2147483648), 'add_offset': np.float64(0.0), 'long_name': "Latitude of detector FOV centre on the earth's surface", 'scale_factor': np.float64(1e-06), 'units': 'degrees_north', 'valid_max': np.int32(90000000), 'valid_min': np.int32(-90000000)}
- `latitude_orphan_in` ('rows', 'orphan_pixels') (1200, 187) int32 {'_FillValue': np.int32(-2147483648), 'add_offset': np.float32(0.0), 'long_name': "Latitude of detector FOV centre on the earth's surface", 'scale_factor': np.float32(1e-06), 'units': 'degrees_north', 'valid_max': np.int32(90000000), 'valid_min': np.int32(-90000000)}
- `longitude_in` ('rows', 'columns') (1200, 1500) int32 {'_FillValue': np.int32(-2147483648), 'add_offset': np.float64(0.0), 'long_name': "Longitude of detector FOV centre on the earth's surface", 'scale_factor': np.float64(1e-06), 'units': 'degrees_east', 'valid_max': np.int32(180000000), 'valid_min': np.int32(-180000000)}
- `longitude_orphan_in` ('rows', 'orphan_pixels') (1200, 187) int32 {'_FillValue': np.int32(-2147483648), 'add_offset': np.float32(0.0), 'long_name': "Longitude of detector FOV centre on the earth's surface", 'scale_factor': np.float32(1e-06), 'units': 'degrees_east', 'valid_max': np.int32(180000000), 'valid_min': np.int32(-180000000)}

### `slstr-time-in` (0.1 MB)

- `NADIR_FIRST_PIXEL_i` ('one',) (1,) int32 {'_FillValue': np.int32(-2147483648), 'long_name': 'First pixel acquisition in nadir view relative to SCANSYNC'}
- `Nadir_First_scan_i` ('rows',) (1200,) uint16 {'_FillValue': np.uint16(65535), 'long_name': 'Scan number of the first nadir scan contributing to each line', 'valid_max': np.uint16(19353), 'valid_min': np.uint16(0)}
- `Nadir_Last_scan_i` ('rows',) (1200,) uint16 {'_FillValue': np.uint16(65535), 'long_name': 'Scan number of the last nadir scan contributing to each line', 'valid_max': np.uint16(19353), 'valid_min': np.uint16(0)}
- `Nadir_Maximal_ts_i` ('rows',) (1200,) int64 {'_FillValue': np.int64(-9223372036854775808), 'long_name': 'Time at SCANSYNC of the last scan contributing to each nadir image row', 'units': 'microseconds since 2000-01-01T00:00:00Z'}
- `Nadir_Minimal_ts_i` ('rows',) (1200,) int64 {'_FillValue': np.int64(-9223372036854775808), 'long_name': 'Time at SCANSYNC of the first scan contributing to each nadir image row', 'units': 'microseconds since 2000-01-01T00:00:00Z'}
- `OBLIQUE_FIRST_PIXEL_i` ('one',) (1,) int32 {'_FillValue': np.int32(-2147483648), 'long_name': 'First pixel acquisition in oblique view relative to SCANSYNC'}
- `Oblique_First_scan_i` ('rows',) (1200,) uint16 {'_FillValue': np.uint16(65535), 'long_name': 'Scan number of the first oblique scan contributing to each line', 'valid_max': np.uint16(19353), 'valid_min': np.uint16(0)}
- `Oblique_Last_scan_i` ('rows',) (1200,) uint16 {'_FillValue': np.uint16(65535), 'long_name': 'Scan number of the last oblique scan contributing to each line', 'valid_max': np.uint16(19353), 'valid_min': np.uint16(0)}
- `Oblique_Maximal_ts_i` ('rows',) (1200,) int64 {'_FillValue': np.int64(-9223372036854775808), 'long_name': 'Time at SCANSYNC of the last scan contributing to each oblique image row', 'units': 'microseconds since 2000-01-01T00:00:00Z'}
- `Oblique_Minimal_ts_i` ('rows',) (1200,) int64 {'_FillValue': np.int64(-9223372036854775808), 'long_name': 'Time at SCANSYNC of the first scan contributing to each oblique image row', 'units': 'microseconds since 2000-01-01T00:00:00Z'}
- `PIXSYNC_i` ('one',) (1,) float32 {'_FillValue': np.float32(nan), 'long_name': 'Time sampling interval for pixels along each scan', 'units': 'us'}
- `SCANSYNC` ('one',) (1,) int32 {'_FillValue': np.int32(-2147483648), 'long_name': 'Scan period, defined as a complete rotation of the scan mirrors consisting of exactly 3670 1km (or 7340 500m) pixel acquisitions', 'units': 'us'}
- `time_stamp_i` ('rows',) (1200,) int64 {'_FillValue': np.int64(-9223372036854775808), 'long_name': 'Time at which the sub-satellite point crosses the image row', 'units': 'microseconds since 2000-01-01T00:00:00Z'}

