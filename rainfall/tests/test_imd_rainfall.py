import pandas as pd
import pytest

from rainfall_analysis.imd_rainfall import inspect_unit, normalize_daily_csv, parse_dates


def test_date_parser_handles_iso_compact_and_day_first():
    values = pd.Series(["2024-01-02", "20240103", "04/01/2024"])
    assert parse_dates(values).tolist() == list(pd.to_datetime(
        ["2024-01-02", "2024-01-03", "2024-01-04"]))


def test_date_parser_rejects_unparseable_date():
    with pytest.raises(ValueError, match="Unparseable"):
        parse_dates(pd.Series(["not-a-date"]))


def test_missing_values_are_preserved_not_zero(tmp_path):
    path = tmp_path / "rain.csv"
    path.write_text("district,date,rain\nA,2024-01-01,0\nA,2024-01-02,\nA,2024-01-03,-999\n")
    data, _ = normalize_daily_csv(path, source_type="imd_district", date_column="date",
                                  rainfall_column="rain", location_column="district",
                                  unit="mm", missing_markers=("-999",))
    assert data.rainfall_mm.iloc[0] == 0
    assert pd.isna(data.rainfall_mm.iloc[1])
    assert pd.isna(data.rainfall_mm.iloc[2])
    assert data.rainfall_missing.tolist() == [False, True, True]


def test_units_require_explicit_supported_unit_and_convert_only_after_confirmation():
    assert inspect_unit("mm") == ("mm", 1.0)
    assert inspect_unit("cm") == ("cm", 10.0)
    with pytest.raises(ValueError, match="explicitly verified"):
        inspect_unit("unknown")


def test_source_types_remain_separate_and_duplicate_records_fail(tmp_path):
    path = tmp_path / "rain.csv"
    path.write_text("station,date,rain\nS1,2024-01-01,2.5\n")
    station, _ = normalize_daily_csv(path, source_type="imd_station", date_column="date",
                                     rainfall_column="rain", station_id_column="station", unit="mm")
    assert station.source_type.eq("imd_station").all()
    assert "wrd_sms" not in set(station.source_type)
    path.write_text("station,date,rain\nS1,2024-01-01,2.5\nS1,2024-01-01,2.5\n")
    with pytest.raises(ValueError, match="Duplicate source observations"):
        normalize_daily_csv(path, source_type="imd_station", date_column="date",
                            rainfall_column="rain", station_id_column="station", unit="mm")
