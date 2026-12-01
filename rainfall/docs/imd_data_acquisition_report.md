# Official IMD rainfall data acquisition report

**Status:** Pipeline prepared; no IMD file was downloaded or added during this run. The primary WRD-SMS workbooks and their analysis outputs were not modified by the new ingestion command.

## Sources and inspection results

| Source | Official information inspected | Download status | Processing status |
|---|---|---|---|
| IMD Pune 0.25° daily grid | Official page states daily data for 1901–2024, 0.25° spacing, 135 longitude × 129 latitude points, values in mm; sample reader documents -999 undefined values and coordinate origins/steps. | The page opened. No yearly binary was downloaded. The page itself does not clearly state byte order, so the reader requires it as an explicit option and checks file length/value plausibility. | Reader is implemented for one requested cell/year. Coordinates must be supplied; nearest cell center is used, with offsets reported. |
| NWDP district-wise daily IMD | Official dataset page says it contains IMD station observations and lists district-wise and state-wise CSV resources. The page displayed a last-update time of 20 Oct 2026 06:28 UTC. | CSV fetch was attempted through the web retrieval tool but it rejected the `text/csv` response as unsupported; no CSV was saved. A prior shell fetch attempt failed DNS resolution. | Local CSV inspection and schema-configured ingestion are implemented. Actual headers, periods, units, row spatial support (district or station), identifiers, and missing sentinels remain unverified until a local file is inspected. |
| NWDP state-wise daily IMD | Listed as a separate CSV resource on the same official page. | Same web-tool content-type failure; no file saved. | Same local inspection/ingestion path; state aggregates are never assigned to taluks. |
| WRD-SMS workbooks | Existing source files identify WRD-SMS. Karnataka WRIS rainfall page shows mm and labels data provisional. | Present in `rainfall/data/raw/`; retained as primary dataset. | Existing modelling and results are not modified by this separate ingestion script. |

Official pages: [IMD 0.25° grid](https://imdpune.gov.in/cmpg/GridRainfall_25_Bin.html), [NWDP dataset](https://nwdp.nwic.gov.in/dataset/rainfall-daily-imd), [NWDP district CSV](https://nwdp.nwic.gov.in/dataset/9380580f-9bf0-4708-9773-0cea3cbc595a/resource/8752174f-1d17-4aaf-8058-2eb396f50157/download/rainfall_districtwise_daily_imd.csv), [NWDP state CSV](https://nwdp.nwic.gov.in/dataset/9380580f-9bf0-4708-9773-0cea3cbc595a/resource/acd3023c-df96-4af8-8815-a7393cb80839/download/rainfall_statewise_daily_imd.csv).

## Acquisition and local processing steps

1. Open the NWDP dataset page above. Use **Download** for the district-wise and state-wise resources and save the original files, without editing them, in `rainfall/data/external/`.
2. For the gridded product, open the IMD Pune page, choose the yearly 0.25° binary rainfall file in its selector, and save each requested year unchanged in the same folder. Retain any accompanying metadata or readme and note the selected year and file checksum. IMD page: `https://imdpune.gov.in/cmpg/GridRainfall_25_Bin.html`.
3. Inventory CSV structure before interpretation:

   ```bash
   python scripts/ingest_imd_rainfall.py inspect-csv data/external/rainfall_districtwise_daily_imd.csv
   ```

4. Review the emitted header/sample/hash JSON and the downloaded source metadata. Determine the source date convention, rainfall column, unit, station/region identifiers, coordinate columns, missing markers, and date coverage. Do not map district rows to Sringeri/Sulya taluks. The NWDP download links did not expose schema/unit details in the browsable metadata inspected for this report.
5. Ingest only after those fields are verified. Example syntax (replace the placeholder headers and unit with the values confirmed from the downloaded file):

   ```bash
   python scripts/ingest_imd_rainfall.py ingest-csv data/external/rainfall_districtwise_daily_imd.csv \
     --source-type imd_district --date-column '<verified date header>' \
     --rainfall-column '<verified rainfall header>' --location-column '<verified district header>' \
     --unit '<verified mm or cm>' --missing-marker '<source-documented sentinel>'
   ```

   The command rejects unknown units, invalid dates, unexpected columns, nonnumeric values, and duplicate observation keys. A missing marker must be explicitly supplied if the source uses a numeric sentinel.
6. For grid extraction, supply coordinates whose provenance you have checked, and verify byte order against the downloaded file metadata or readme before running:

   ```bash
   python scripts/ingest_imd_rainfall.py ingest-grid-year data/external/ind2024_rfp25.grd \
     --year 2024 --latitude '<verified latitude>' --longitude '<verified longitude>' \
     --byte-order '<verified little or big>' --label '<location label>'
   ```

   The nearest grid-cell center (no interpolation) and coordinate offsets are recorded. A 0.25° cell is areal gridded rainfall, not a local station measurement.
7. Review generated IMD CSVs and plots in `outputs/rainfall/imd/` before any research use. CSVs and plots preserve source type; station series are grouped separately and are not summed together. Do not assign district-level or state-level records to a taluk. If inspection shows station-level rows in the district-wise file, ingest them as station observations only after station IDs and coordinates are verified. An optional station-versus-WRD comparison requires a selected station ID, source coordinates, an explicit operator attestation that the station and coordinates were verified against authoritative metadata, and a WRD location. It compares only overlapping complete monthly totals and displays the spatial-support caveat. The optional grid-versus-WRD comparison similarly requires explicitly supplied grid coordinates and a selected WRD location.

## Harmonization policy

IMD station, district-level, state-level, IMD grid, and WRD-SMS taluk monthly data remain distinct. Units are canonicalized to mm only after explicit verification (the grid source declares mm; NWDP CSV units and spatial row schema are pending local-file inspection). Empty values and configured missing markers remain missing; they are never converted to zero. Duplicate keys stop processing for review. No IMD data is added to the existing Random Forest/SVR training data.

## Tests and execution

The added tests cover date parsing, missing-value preservation, unit validation/conversion, source-type separation, and duplicate rejection. These test synthetic tiny **fixtures** created inside temporary test directories; they are software tests and are not represented as rainfall research observations. Existing research results come only from the original Excel workbooks.

Run `python -m pytest -q` from the repository root to execute old and new tests. This report records only actual download attempts listed above; no download success is claimed.
