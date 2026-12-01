#!/usr/bin/env python3
"""Inspect and ingest locally downloaded official IMD rainfall files."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]  # the rainfall/ project folder
sys.path.insert(0, str(ROOT / "src"))

from rainfall_analysis.imd_rainfall import (IMD_GRID_URL, inspect_csv, normalize_daily_csv,  # noqa: E402
                                   read_grid_year, write_catalogue, write_data_dictionary)

OUT = ROOT.parent / "outputs" / "rainfall" / "imd"


def save_analysis(frame: pd.DataFrame, source_type: str, label: str,
                  metadata: dict, wrd_location: str | None = None) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    safe = "_".join(str(label).lower().replace("/", " ").split()) or source_type
    daily_path = OUT / f"{source_type}_{safe}_daily.csv"
    frame.to_csv(daily_path, index=False)
    (OUT / f"{source_type}_{safe}_metadata.json").write_text(
        json.dumps(metadata, indent=2, default=str) + "\n", encoding="utf-8")
    if not frame["rainfall_mm"].notna().any():
        raise ValueError("No valid rainfall rows to analyze")
    # Keep every station/region as an independent series; never sum stations.
    group_keys = [c for c in ("source_location", "station_id") if c in frame]
    groups = frame.groupby(group_keys, dropna=False) if group_keys else [(label, frame)]
    monthly_parts = []
    for group_key, observations in groups:
        series_label = " / ".join(map(str, group_key if isinstance(group_key, tuple) else (group_key,)))
        series_safe = "_".join(series_label.lower().replace("/", " ").split()) or safe
        dated = observations.dropna(subset=["rainfall_mm"]).copy()
        if dated.empty:
            continue
        daily = dated.groupby("date", as_index=False).rainfall_mm.sum(min_count=1)
        fig, ax = plt.subplots(figsize=(12, 4))
        ax.plot(daily.date, daily.rainfall_mm, linewidth=.8)
        ax.set(title=f"{source_type}: daily rainfall — {series_label}", xlabel="Date", ylabel="Rainfall (mm)")
        fig.tight_layout()
        fig.savefig(OUT / f"{source_type}_{series_safe}_daily.png", dpi=150)
        plt.close(fig)
        observed = observations.assign(month=observations.date.dt.to_period("M").dt.to_timestamp())
        summary = observed.groupby("month").agg(
            rainfall_mm=("rainfall_mm", lambda x: x.sum(min_count=1)),
            observed_days=("rainfall_mm", "count")).reset_index()
        summary["expected_days"] = summary.month.dt.days_in_month
        summary["is_complete_month"] = summary.observed_days == summary.expected_days
        for key_column in group_keys:
            summary[key_column] = observations[key_column].iloc[0]
        monthly_parts.append(summary)
        fig, ax = plt.subplots(figsize=(12, 4))
        ax.plot(summary.month, summary.rainfall_mm, marker=".")
        ax.set(title=f"{source_type}: monthly rainfall totals — {series_label}", xlabel="Month", ylabel="Rainfall (mm)")
        fig.tight_layout()
        fig.savefig(OUT / f"{source_type}_{series_safe}_monthly.png", dpi=150)
        plt.close(fig)
    if not monthly_parts:
        raise ValueError("No valid rainfall series to analyze")
    monthly = pd.concat(monthly_parts, ignore_index=True)
    monthly.to_csv(OUT / f"{source_type}_{safe}_monthly.csv", index=False)
    fig, ax = plt.subplots(figsize=(12, 4))
    ax.plot(monthly.month, monthly.rainfall_mm, marker=".")
    ax.set(title=f"{source_type}: monthly rainfall totals — {label}", xlabel="Month", ylabel="Rainfall (mm)")
    fig.tight_layout()
    fig.savefig(OUT / f"{source_type}_{safe}_monthly.png", dpi=150)
    plt.close(fig)
    # Comparisons are opt-in; plots are prominently labeled as spatially
    # non-equivalent even when a station has been verified for a locality.
    if source_type in {"imd_gridded_025deg", "imd_station"} and wrd_location:
        wrd = pd.read_csv(ROOT.parent / "outputs" / "rainfall" / "data" / "cleaned_rainfall.csv", parse_dates=["date"])
        wrd = wrd[(wrd.location == wrd_location) & wrd.rainfall.notna()].copy()
        wrd_monthly = wrd.assign(month=wrd.date.dt.to_period("M").dt.to_timestamp())
        wrd_monthly = wrd_monthly.groupby("month", as_index=False).rainfall.sum(min_count=1)
        wrd_monthly = wrd_monthly.rename(columns={"rainfall": "rainfall_wrd_sms"})
        joined = wrd_monthly.merge(monthly[["month", "rainfall_mm", "is_complete_month"]], on="month")
        joined = joined[joined.is_complete_month].rename(columns={"rainfall_mm": "rainfall_imd_grid"})
        joined = joined.drop(columns="is_complete_month")
        joined.to_csv(OUT / f"comparison_{safe}_vs_wrd_sms_{wrd_location.lower()}.csv", index=False)
        if len(joined):
            fig, ax = plt.subplots(figsize=(12, 4))
            ax.plot(joined.month, joined.rainfall_wrd_sms, marker="o", label="WRD-SMS taluk workbook")
            ax.plot(joined.month, joined.rainfall_imd_grid, marker=".", label="IMD nearest grid cell")
            ax.set(title=f"Matched monthly totals: {source_type} vs WRD-SMS — {wrd_location}\n"
                          "Temporal overlap only; spatial supports differ",
                   xlabel="Matched month", ylabel="Monthly rainfall total (mm)")
            ax.legend()
            fig.tight_layout()
            fig.savefig(OUT / f"comparison_{safe}_vs_wrd_sms_{wrd_location.lower()}.png", dpi=150)
            plt.close(fig)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    inspect = sub.add_parser("inspect-csv", help="Inventory CSV headers/sample/hash without parsing")
    inspect.add_argument("file", type=Path)
    csvp = sub.add_parser("ingest-csv", help="Ingest a locally downloaded NWDP CSV")
    csvp.add_argument("file", type=Path)
    csvp.add_argument("--source-type", choices=["imd_station", "imd_district", "imd_state"], required=True)
    csvp.add_argument("--date-column", required=True)
    csvp.add_argument("--rainfall-column", required=True)
    csvp.add_argument("--unit", required=True, help="Explicitly verified source unit (mm or cm)")
    for flag in ("location", "station-id", "station-name", "latitude", "longitude"):
        csvp.add_argument(f"--{flag}-column")
    csvp.add_argument("--station-id", help="Select one verified station ID from a station CSV")
    csvp.add_argument("--compare-wrd-location", choices=["Sringeri", "Sulya"])
    csvp.add_argument("--site-match-verified", action="store_true",
                      help="Attest station ID/coordinates were verified against authoritative metadata")
    csvp.add_argument("--missing-marker", action="append", default=[])
    grid = sub.add_parser("ingest-grid-year", help="Extract one verified IMD binary grid cell")
    grid.add_argument("file", type=Path)
    grid.add_argument("--year", type=int, required=True)
    grid.add_argument("--latitude", type=float, required=True)
    grid.add_argument("--longitude", type=float, required=True)
    grid.add_argument("--byte-order", choices=["little", "big"], required=True,
                      help="Verify against file metasource documentation before use")
    grid.add_argument("--label", required=True)
    grid.add_argument("--compare-wrd-location", choices=["Sringeri", "Sulya"])
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    write_catalogue(OUT / "source_catalogue.csv")
    write_data_dictionary(OUT / "data_dictionary.md")
    if args.mode == "inspect-csv":
        metadata = inspect_csv(args.file)
        (OUT / (args.file.stem + "_inspection.json")).write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(metadata, indent=2))
        return 0
    if args.mode == "ingest-csv":
        frame, metadata = normalize_daily_csv(
            args.file, source_type=args.source_type, date_column=args.date_column,
            rainfall_column=args.rainfall_column, unit=args.unit,
            location_column=getattr(args, "location_column"),
            station_id_column=getattr(args, "station_id_column"),
            station_name_column=getattr(args, "station_name_column"),
            latitude_column=getattr(args, "latitude_column"),
            longitude_column=getattr(args, "longitude_column"),
            missing_markers=tuple(args.missing_marker))
        if args.station_id:
            if "station_id" not in frame:
                parser.error("--station-id requires --station-id-column")
            frame = frame[frame.station_id == args.station_id].copy()
            if frame.empty:
                parser.error("Requested station ID is not present in the source file")
        if args.compare_wrd_location:
            if args.source_type != "imd_station":
                parser.error("NWDP district/state aggregates cannot be compared/assigned to a taluk")
            if not (args.station_id and args.site_match_verified):
                parser.error("Station comparison requires --station-id and --site-match-verified")
            if not {"latitude", "longitude"}.issubset(frame.columns):
                parser.error("Station comparison requires source latitude and longitude columns")
            if frame.station_id.nunique() != 1 or frame.latitude.nunique() != 1 or frame.longitude.nunique() != 1:
                parser.error("Selected station identity and coordinates must be present and constant")
        labels = frame.get("source_location", pd.Series([args.file.stem])).dropna().unique()
        label = args.station_id or (str(labels[0]) if len(labels) == 1 else args.file.stem)
        metadata["selected_station_id"] = args.station_id
        metadata["site_match_verified_by_operator"] = bool(args.site_match_verified)
        save_analysis(frame, args.source_type, label, metadata, args.compare_wrd_location)
        print(f"Ingested {len(frame)} rows from {args.file}; preserved source type {args.source_type}.")
        return 0
    frame, metadata = read_grid_year(args.file, args.year, args.latitude, args.longitude,
                                     byte_order=args.byte_order)
    metadata["source_url"] = IMD_GRID_URL
    metadata["requested_label"] = args.label
    save_analysis(frame, "imd_gridded_025deg", args.label, metadata, args.compare_wrd_location)
    print(f"Ingested {len(frame)} daily grid-cell rows for {args.year} from {args.file}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
