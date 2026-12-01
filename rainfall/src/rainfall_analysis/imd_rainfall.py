"""Conservative ingestion helpers for locally downloaded official IMD rainfall."""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

IMD_GRID_URL = "https://imdpune.gov.in/cmpg/GridRainfall_25_Bin.html"
NWDP_DATASET_URL = "https://nwdp.nwic.gov.in/dataset/rainfall-daily-imd"
NWDP_DISTRICT_CSV_URL = "https://nwdp.nwic.gov.in/dataset/9380580f-9bf0-4708-9773-0cea3cbc595a/resource/8752174f-1d17-4aaf-8058-2eb396f50157/download/rainfall_districtwise_daily_imd.csv"
NWDP_STATE_CSV_URL = "https://nwdp.nwic.gov.in/dataset/9380580f-9bf0-4708-9773-0cea3cbc595a/resource/acd3023c-df96-4af8-8815-a7393cb80839/download/rainfall_statewise_daily_imd.csv"
GRID_NLON, GRID_NLAT = 135, 129
GRID_LON0, GRID_LAT0, GRID_STEP = 66.5, 6.5, 0.25
MISSING_MARKERS = {"", "na", "n/a", "null", "none", "nan"}


def inspect_csv(path: Path) -> dict[str, Any]:
    """Return raw header/sample/hash metadata without interpreting columns."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(path)
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        sample = stream.read(65536)
    try:
        dialect = csv.Sniffer().sniff(sample)
    except csv.Error:
        dialect = csv.excel
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, dialect)
        header = next(reader, [])
        rows = [next(reader, []) for _ in range(5)]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"file": str(path), "bytes": path.stat().st_size, "sha256": digest,
            "encoding": "utf-8-sig", "delimiter": dialect.delimiter,
            "headers": header, "first_rows": rows}


def parse_dates(values: pd.Series) -> pd.Series:
    """Parse ISO, YYYYMMDD, and unambiguous day-first dates; reject invalids."""
    raw = values.astype("string").str.strip()
    result = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    compact = raw.str.fullmatch(r"\d{8}", na=False)
    result.loc[compact] = pd.to_datetime(raw.loc[compact], format="%Y%m%d", errors="coerce")
    unresolved = ~compact
    # ISO/year-first values parse without locale assumptions.
    year_first = raw.str.match(r"^\d{4}[-/]", na=False) & unresolved
    result.loc[year_first] = pd.to_datetime(raw.loc[year_first], errors="coerce", yearfirst=True)
    # For remaining slash/dash dates, the government daily CSV convention is
    # explicit at the callsite via this parser's day-first rule.
    remaining = result.isna() & raw.notna()
    result.loc[remaining] = pd.to_datetime(raw.loc[remaining], errors="coerce", dayfirst=True)
    if result.isna().any():
        bad = raw.loc[result.isna()].drop_duplicates().head(5).tolist()
        raise ValueError(f"Unparseable date values (sample): {bad}")
    return result.dt.normalize()


def inspect_unit(unit: str) -> tuple[str, float]:
    """Validate an explicitly sourced unit and return canonical unit + factor."""
    normalized = unit.strip().lower()
    factors = {"mm": ("mm", 1.0), "millimeter": ("mm", 1.0),
               "millimeters": ("mm", 1.0), "millimetre": ("mm", 1.0),
               "millimetres": ("mm", 1.0), "cm": ("cm", 10.0),
               "centimeter": ("cm", 10.0), "centimeters": ("cm", 10.0),
               "centimetre": ("cm", 10.0), "centimetres": ("cm", 10.0)}
    if normalized not in factors:
        raise ValueError("Rainfall unit must be explicitly verified as mm or cm before ingestion")
    return factors[normalized]


def normalize_daily_csv(path: Path, *, source_type: str, date_column: str,
                        rainfall_column: str, unit: str,
                        location_column: str | None = None,
                        station_id_column: str | None = None,
                        station_name_column: str | None = None,
                        latitude_column: str | None = None,
                        longitude_column: str | None = None,
                        missing_markers: tuple[str, ...] = ()) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Normalize only caller-identified columns; never infer site assignment.

    NWDP district/state data should be passed as district/state source types;
    station identifiers and coordinates are retained verbatim when present.
    """
    if source_type not in {"imd_station", "imd_district", "imd_state"}:
        raise ValueError("source_type must be imd_station, imd_district, or imd_state")
    inventory = inspect_csv(path)
    headers = inventory["headers"]
    required = [date_column, rainfall_column]
    optional = [location_column, station_id_column, station_name_column,
                latitude_column, longitude_column]
    absent = [c for c in required + [x for x in optional if x] if c not in headers]
    if absent:
        raise ValueError(f"Configured columns missing from CSV: {absent}; actual headers: {headers}")
    verified_unit, to_mm = inspect_unit(unit)
    frame = pd.read_csv(path, encoding="utf-8-sig", dtype="string", keep_default_na=False)
    parsed_date = parse_dates(frame[date_column])
    marker_set = MISSING_MARKERS | {str(x).strip().lower() for x in missing_markers}
    raw_rain = frame[rainfall_column].astype("string").str.strip()
    missing = raw_rain.str.lower().isin(marker_set)
    numeric = pd.to_numeric(raw_rain.mask(missing), errors="coerce")
    invalid = ~missing & numeric.isna()
    if invalid.any():
        raise ValueError(f"Non-numeric rainfall values: {raw_rain.loc[invalid].head(5).tolist()}")
    result = pd.DataFrame({"source_type": source_type, "date": parsed_date,
                           "rainfall_source_value": numeric.astype(float),
                           "rainfall_source_unit": verified_unit,
                           "rainfall_mm": numeric.astype(float) * to_mm,
                           "rainfall_missing": missing})
    for canonical, column in (("source_location", location_column), ("station_id", station_id_column),
                              ("station_name", station_name_column), ("latitude", latitude_column),
                              ("longitude", longitude_column)):
        if column:
            result[canonical] = frame[column].str.strip()
    for coord in ("latitude", "longitude"):
        if coord in result:
            result[coord] = pd.to_numeric(result[coord], errors="coerce")

    key = [c for c in ("source_location", "station_id", "date") if c in result]
    if "source_location" not in key and "station_id" not in key:
        key = ["date"]
    duplicate_mask = result.duplicated(key, keep=False)
    if duplicate_mask.any():
        samples = result.loc[duplicate_mask, key + ["rainfall_source_value"]].head(10).to_dict("records")
        raise ValueError(f"Duplicate source observations for key {key}; review before processing: {samples}")
    inventory.update({"source_type": source_type, "configured_columns": {
        "date": date_column, "rainfall": rainfall_column, "location": location_column,
        "station_id": station_id_column, "station_name": station_name_column,
        "latitude": latitude_column, "longitude": longitude_column},
        "verified_unit": verified_unit, "unit_to_mm_factor": to_mm,
        "rows": len(result), "date_min": str(result.date.min().date()),
        "date_max": str(result.date.max().date()), "missing_rainfall_rows": int(missing.sum()),
        "duplicate_key": key, "spatial_assignment": "not assigned to Sringeri/Sulya"})
    return result, inventory


def grid_coordinates() -> tuple[np.ndarray, np.ndarray]:
    return (GRID_LON0 + np.arange(GRID_NLON) * GRID_STEP,
            GRID_LAT0 + np.arange(GRID_NLAT) * GRID_STEP)


def nearest_grid_cell(latitude: float, longitude: float) -> dict[str, float | int]:
    """Select nearest grid-cell center, requiring explicit caller coordinates."""
    if not (6.5 <= latitude <= 38.5 and 66.5 <= longitude <= 100.0):
        raise ValueError("Coordinate is outside the documented IMD grid extent")
    lons, lats = grid_coordinates()
    ix, iy = int(np.abs(lons - longitude).argmin()), int(np.abs(lats - latitude).argmin())
    return {"grid_i_longitude": ix, "grid_j_latitude": iy,
            "grid_longitude": float(lons[ix]), "grid_latitude": float(lats[iy]),
            "longitude_offset_degrees": float(lons[ix] - longitude),
            "latitude_offset_degrees": float(lats[iy] - latitude),
            "method": "nearest 0.25-degree grid-cell center; no interpolation"}


def read_grid_year(path: Path, year: int, latitude: float, longitude: float,
                   *, byte_order: str) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Read one IMD GRD year after validating expected byte count and values.

    The published IMD sample defines 135 x 129 float values per day and -999
    as undefined. Native binary endianness must be confirmed from the file
    and is therefore an explicit required argument.
    """
    path = Path(path)
    days = 366 if pd.Timestamp(year, 12, 31).dayofyear == 366 else 365
    expected = days * GRID_NLON * GRID_NLAT * 4
    actual = path.stat().st_size
    if actual != expected:
        raise ValueError(f"Unexpected GRD size for {year}: {actual} bytes; expected {expected}")
    if byte_order not in {"little", "big"}:
        raise ValueError("byte_order must be explicitly little or big")
    selection = nearest_grid_cell(latitude, longitude)
    endian = "<" if byte_order == "little" else ">"
    # Official sample reads each longitude then latitude index in sequence.
    grid = np.memmap(path, dtype=endian + "f4", mode="r", shape=(days, GRID_NLON, GRID_NLAT))
    values = np.asarray(grid[:, selection["grid_i_longitude"], selection["grid_j_latitude"]], dtype=float)
    grid._mmap.close()
    valid = values[(values != -999.0) & np.isfinite(values)]
    if len(valid) and (np.nanmin(valid) < 0 or np.nanmax(valid) > 2000):
        raise ValueError("Selected grid values are implausible; verify binary byte order/layout before use")
    values[values == -999.0] = np.nan
    dates = pd.date_range(f"{year}-01-01", periods=days, freq="D")
    frame = pd.DataFrame({"source_type": "imd_gridded_025deg", "date": dates,
                          "rainfall_mm": values, "rainfall_missing": ~np.isfinite(values),
                          **selection})
    return frame, {"file": str(path), "year": year, "bytes": actual,
                   "expected_bytes": expected, "byte_order": byte_order,
                   "source_url": IMD_GRID_URL, "unit": "mm", "missing_sentinel": -999.0,
                   "days": days, "selected_cell": selection,
                   "spatial_limitation": "nearest 0.25-degree grid-cell center; represents an area, not a rain gauge"}


def write_catalogue(path: Path) -> None:
    """Write source inventory with verified and pending metadata clearly split."""
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [
        {"source_type": "wrd_sms_taluk_monthly", "provider": "Karnataka WRIS / WRD-SMS",
         "url": "https://kwris.aciwrm.org/RainfallAnalytics.aspx", "granularity": "taluk monthly",
         "unit": "mm (confirmed by source page; workbook headings omit it)",
         "period": "2021-01 to 2026-10 observed in supplied files", "status": "existing primary data",
         "assignment": "Sringeri and Sulya as labeled in workbook", "caveats": "Provisional; existing analysis remains primary."},
        {"source_type": "imd_gridded_025deg", "provider": "India Meteorological Department (IMD Pune)",
         "url": IMD_GRID_URL, "granularity": "daily 0.25 degree grid", "unit": "mm (official page)",
         "period": "1901-2024 per source page", "status": "source documented; data not downloaded",
         "assignment": "requires supplied coordinates; nearest grid-cell center", "caveats": "Grid cell is areal estimate, not site gauge."},
        {"source_type": "imd_district", "provider": "NWDP / IMD",
         "url": NWDP_DISTRICT_CSV_URL, "granularity": "district-wise daily CSV; row spatial schema pending local inspection",
         "unit": "not verified; inspect local CSV metadata before use", "period": "not verified",
         "status": "download failed in current environment; local ingestion ready",
         "assignment": "not assigned; district-level rows cannot map to taluks; station rows require verified ID/coordinates",
         "caveats": "Column schema, units, and missing convention pending file inspection."},
        {"source_type": "imd_state", "provider": "NWDP / IMD",
         "url": NWDP_STATE_CSV_URL, "granularity": "daily state-wise CSV",
         "unit": "not verified; inspect local CSV metadata before use", "period": "not verified",
         "status": "download failed in current environment; local ingestion ready",
         "assignment": "not assigned; state-level rows cannot represent either taluk; station rows require verified ID/coordinates", "caveats": "Column schema, units, and missing convention pending file inspection."},
    ]
    pd.DataFrame(rows).to_csv(path, index=False)


def write_data_dictionary(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("""# IMD ingestion data dictionary\n\n| Field | Meaning | Rule |\n|---|---|---|\n| `source_type` | Distinguishes IMD station, district, state, or 0.25° grid from WRD-SMS | Never merge source types implicitly. |\n| `date` | Daily observation date | Parsed only after caller chooses the date column; invalid values stop ingestion. |\n| `rainfall_source_value` | Numeric value in the source unit | Original numeric value retained. |\n| `rainfall_source_unit` | Verified source unit | Required explicit `mm` or `cm` for NWDP files. |\n| `rainfall_mm` | Canonical rainfall in mm | Produced only after unit verification; conversion factor recorded. |\n| `rainfall_missing` | Missing observation flag | Blank and common textual NA retained as missing; sentinel values require source-confirmed config. |\n| `source_location` | Source region label, if provided | District/state aggregates remain at their native spatial level. |\n| `station_id`, `station_name` | Gauge identity fields, if present | Must be verified against authoritative station metadata before site assignment. |\n| `latitude`, `longitude` | Source station coordinates, if present | Retained as supplied; not inferred. |\n| `grid_latitude`, `grid_longitude` | Chosen IMD grid center | Nearest documented 0.25° center; exact offsets recorded. |\n\nAll outputs preserve source provenance. The local parser rejects duplicate observation keys for manual review rather than silently dropping rows.\n""", encoding="utf-8")
