"""Exploratory summaries and plots for the observed rainfall records."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

TARGET = "rainfall"
UNIT = "mm"
SEASONS = {
    "Winter": [1, 2],
    "Pre-monsoon": [3, 4, 5],
    "Southwest monsoon": [6, 7, 8, 9],
    "Post-monsoon": [10, 11, 12],
}


def annual_summary(clean: pd.DataFrame) -> pd.DataFrame:
    """Return annual observed sums and only mark totals complete at 12/12 months."""
    rows: list[dict[str, Any]] = []
    for (location, year), group in clean.groupby(["location", clean.date.dt.year]):
        values = group[TARGET].dropna()
        observed_months = int(values.size)
        observed_sum = float(values.sum()) if observed_months else np.nan
        complete = observed_months == 12 and group.date.dt.month.nunique() == 12
        rows.append({"location": location, "year": int(year), "observed_months": observed_months,
                     "expected_months": 12, "coverage_fraction": observed_months / 12,
                     "observed_sum_mm": observed_sum,
                     "annual_total_mm": observed_sum if complete else np.nan,
                     "is_complete_year": bool(complete),
                     "status": "complete" if complete else "incomplete; sum is partial"})
    return pd.DataFrame(rows).sort_values(["location", "year"]).reset_index(drop=True)


def monthly_profile(clean: pd.DataFrame) -> pd.DataFrame:
    """Descriptive distribution by calendar month, based only on observed values."""
    data = clean.dropna(subset=[TARGET]).assign(month=lambda x: x.date.dt.month)
    return (data.groupby(["location", "month"])[TARGET]
            .agg(observations="count", mean_mm="mean", median_mm="median", std_mm="std",
                 minimum_mm="min", maximum_mm="max")
            .reset_index().sort_values(["location", "month"]))


def matched_period(clean: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    wide = clean.pivot(index="date", columns="location", values=TARGET)
    if not {"Sringeri", "Sulya"}.issubset(wide.columns):
        raise ValueError("Matched comparison requires both Sringeri and Sulya")
    paired = wide.dropna(subset=["Sringeri", "Sulya"]).reset_index()
    paired["difference_sringeri_minus_sulya_mm"] = paired.Sringeri - paired.Sulya
    paired["absolute_difference_mm"] = paired.difference_sringeri_minus_sulya_mm.abs()
    correlation = paired.Sringeri.corr(paired.Sulya) if len(paired) >= 2 else np.nan
    summary = pd.DataFrame([{
        "matched_months": len(paired),
        "start": paired.date.min().strftime("%Y-%m-%d") if len(paired) else None,
        "end": paired.date.max().strftime("%Y-%m-%d") if len(paired) else None,
        "pearson_correlation": correlation,
        "mean_sringeri_mm": paired.Sringeri.mean(),
        "mean_sulya_mm": paired.Sulya.mean(),
        "mean_difference_mm": paired.difference_sringeri_minus_sulya_mm.mean(),
        "median_absolute_difference_mm": paired.absolute_difference_mm.median(),
    }])
    return paired, summary


def annual_season_summary(clean: pd.DataFrame) -> pd.DataFrame:
    """Observed seasonal sums; a season total is valid only when all its months exist."""
    data = clean.assign(year=clean.date.dt.year, month=clean.date.dt.month)
    rows = []
    for (location, year), group in data.groupby(["location", "year"]):
        for season, months in SEASONS.items():
            part = group[group.month.isin(months)]
            vals = part[TARGET].dropna()
            expected = len(months)
            complete = vals.size == expected
            rows.append({"location": location, "year": int(year), "season": season,
                         "observed_months": int(vals.size), "expected_months": expected,
                         "observed_sum_mm": float(vals.sum()) if vals.size else np.nan,
                         "season_total_mm": float(vals.sum()) if complete else np.nan,
                         "is_complete_season": bool(complete)})
    return pd.DataFrame(rows).sort_values(["location", "year", "season"])


def _audit_source_workbook(path: Path, location: str) -> dict[str, Any]:
    book = pd.ExcelFile(path)
    raw = pd.read_excel(path, sheet_name=0, header=None, dtype=object)
    header_row = next(i for i, row in raw.iterrows()
                      if str(row.iloc[0]).strip().lower() == "year")
    headers = [re.sub(r"\s+", " ", str(v).strip()) for v in raw.iloc[header_row].tolist()]
    header = {re.sub(r"[^a-z]+", "", str(v).lower()): i for i, v in enumerate(raw.iloc[header_row])}
    source, district = None, None
    for _, row in raw.iterrows():
        cells = [str(x).strip() for x in row.tolist() if pd.notna(x)]
        if "Data Source :" in cells:
            idx = cells.index("Data Source :")
            if idx + 1 < len(cells): source = cells[idx + 1]
        if "District :" in cells:
            idx = cells.index("District :")
            if idx + 1 < len(cells): district = cells[idx + 1]
    return {"location": location, "file": path.name, "sheet_names": book.sheet_names,
            "worksheet": book.sheet_names[0], "header_row_excel": header_row + 1,
            "column_headings": [x for x in headers if x and x.lower() != "nan"],
            "has_explicit_unit_in_headings": any("mm" in x.lower() or "cm" in x.lower() for x in headers),
            "district": district, "taluk": location, "data_source": source,
            "year_column_detected": "year" in header,
            "month_columns_detected": [h for h in headers if h.lower()[:3] in
                                       ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]]}


def source_audit(source_files: dict[str, str], data_dir: Path, quality: dict[str, Any]) -> dict[str, Any]:
    files = {location: _audit_source_workbook(data_dir / name, location)
             for location, name in source_files.items()}
    return {"workbooks": files, "data_quality": quality,
            "unit_confirmation": {"unit": UNIT,
                "evidence": "The Excel column headings do not specify a unit. The matching WRD-SMS source on the official Karnataka WRIS Rainfall Analytics page labels the rainfall measures in mm; values are used unchanged.",
                "source_url": "https://kwris.aciwrm.org/RainfallAnalytics.aspx",
                "source_accessed": "2026-10-20",
                "source_status": "Provisional data, subject to revision."}}


def _save(fig: plt.Figure, path: Path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def create_eda_plots(clean: pd.DataFrame, annual: pd.DataFrame, profile: pd.DataFrame,
                     matched: pd.DataFrame, plots_dir: Path) -> None:
    plots_dir.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid")
    palette = {"Sringeri": "#2463a5", "Sulya": "#e17c28"}
    for location, group in clean.groupby("location"):
        fig, ax = plt.subplots(figsize=(11, 4))
        ax.plot(group.date, group[TARGET], marker="o", linewidth=1.5, color=palette.get(location))
        ax.set(title=f"Observed monthly rainfall — {location}", xlabel="Month", ylabel="Rainfall (mm)")
        _save(fig, plots_dir / f"eda_monthly_rainfall_{location.lower()}.png")

        yearly = annual[annual.location == location]
        fig, ax = plt.subplots(figsize=(10, 4))
        colors = [palette.get(location) if complete else "#e6a15c" for complete in yearly.is_complete_year]
        bars = ax.bar(yearly.year.astype(str), yearly.observed_sum_mm, color=colors)
        for bar, n in zip(bars, yearly.observed_months):
            ax.text(bar.get_x() + bar.get_width()/2, bar.get_height(), f"{n}/12 months",
                    ha="center", va="bottom", fontsize=8, rotation=0)
        ax.set(title=f"Annual rainfall totals — {location} (partial years flagged)",
               xlabel="Calendar year", ylabel="Observed sum (mm)")
        ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=palette.get(location), label="Complete year"),
                           plt.Rectangle((0, 0), 1, 1, color="#e6a15c", label="Incomplete; partial sum")])
        _save(fig, plots_dir / f"eda_annual_totals_{location.lower()}.png")

        p = profile[profile.location == location]
        fig, ax = plt.subplots(figsize=(10, 4))
        ax.plot(p.month, p.mean_mm, marker="o", label="Mean")
        ax.plot(p.month, p.median_mm, marker="s", label="Median")
        ax.set(xticks=range(1, 13), title=f"Monthly seasonal profile — {location}",
               xlabel="Calendar month", ylabel="Rainfall (mm)")
        ax.legend()
        _save(fig, plots_dir / f"eda_seasonal_profile_{location.lower()}.png")

        observed = clean[clean.location == location].dropna(subset=[TARGET]).copy()
        observed["month"] = observed.date.dt.month
        fig, ax = plt.subplots(figsize=(10, 4))
        sns.boxplot(data=observed, x="month", y=TARGET, ax=ax, color=palette.get(location))
        ax.set(title=f"Rainfall distributions by calendar month — {location}",
               xlabel="Calendar month", ylabel="Rainfall (mm)")
        _save(fig, plots_dir / f"eda_monthly_boxplot_{location.lower()}.png")

    fig, axes = plt.subplots(2, 1, figsize=(12, 7), sharex=False,
                             gridspec_kw={"height_ratios": [1, 1]})
    # matched is wide and includes only months observed at both locations.
    axes[0].plot(matched.date, matched.Sringeri, marker=".", label="Sringeri", color=palette["Sringeri"])
    axes[0].plot(matched.date, matched.Sulya, marker=".", label="Sulya", color=palette["Sulya"])
    axes[0].set(title="Matched-period monthly rainfall", ylabel="Rainfall (mm)")
    axes[0].legend()
    axes[1].scatter(matched.Sringeri, matched.Sulya, alpha=0.8)
    lim = [0, float(np.nanmax([matched.Sringeri.max(), matched.Sulya.max()]))]
    axes[1].plot(lim, lim, "--", color="black", label="Equal rainfall")
    axes[1].set(xlabel="Sringeri rainfall (mm)", ylabel="Sulya rainfall (mm)",
                title="Matched-month rainfall comparison")
    axes[1].legend()
    _save(fig, plots_dir / "eda_matched_period_comparison.png")

    obs_matrix = clean.assign(is_observed=clean[TARGET].notna()).pivot(
        index="location", columns="date", values="is_observed").astype(int)
    fig, ax = plt.subplots(figsize=(13, 3.5))
    sns.heatmap(obs_matrix, cmap=sns.color_palette(["#d95f5f", "#3a9d69"], as_cmap=True),
                cbar_kws={"ticks": [0, 1], "label": "Missing (0) / observed (1)"}, ax=ax)
    tick_positions = np.arange(0, len(obs_matrix.columns), 6) + .5
    ax.set_xticks(tick_positions)
    ax.set_xticklabels([obs_matrix.columns[i].strftime("%Y-%m")
                        for i in range(0, len(obs_matrix.columns), 6)], rotation=35, ha="right")
    ax.set(title="Monthly observation coverage by location", xlabel="Month", ylabel="Location")
    _save(fig, plots_dir / "eda_missingness_heatmap.png")

    coverage = (clean.assign(year=clean.date.dt.year, observed=clean[TARGET].notna())
                .groupby(["location", "year"])["observed"].sum().reset_index(name="observed_months"))
    fig, ax = plt.subplots(figsize=(10, 4))
    sns.barplot(data=coverage, x="year", y="observed_months", hue="location", ax=ax)
    ax.axhline(12, color="black", linestyle="--", linewidth=1, label="12 months")
    ax.set(title="Monthly observation counts by year", xlabel="Calendar year", ylabel="Observed months (of 12)")
    _save(fig, plots_dir / "eda_annual_observation_coverage.png")


def run_eda(clean: pd.DataFrame, quality: dict[str, Any], source_files: dict[str, str],
            data_dir: Path, eda_dir: Path, plots_dir: Path) -> dict[str, pd.DataFrame]:
    eda_dir.mkdir(parents=True, exist_ok=True)
    annual = annual_summary(clean)
    profile = monthly_profile(clean)
    matched, matched_summary = matched_period(clean)
    coverage = (clean.assign(year=clean.date.dt.year, observed=clean[TARGET].notna())
                .groupby(["location", "year"])["observed"].sum().reset_index(name="observed_months"))
    audit = source_audit(source_files, data_dir, quality)
    (eda_dir / "source_audit.json").write_text(json.dumps(audit, indent=2, allow_nan=False))
    annual.to_csv(eda_dir / "annual_rainfall_totals.csv", index=False)
    profile.to_csv(eda_dir / "monthly_seasonal_profiles.csv", index=False)
    matched.to_csv(eda_dir / "matched_period_monthly.csv", index=False)
    matched_summary.to_csv(eda_dir / "matched_period_summary.csv", index=False)
    coverage.to_csv(eda_dir / "observation_coverage_by_year.csv", index=False)
    create_eda_plots(clean, annual, profile, matched, plots_dir)
    return {"annual": annual, "monthly_profile": profile, "matched": matched,
            "matched_summary": matched_summary, "coverage": coverage}
