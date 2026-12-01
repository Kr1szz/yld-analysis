"""Descriptive temporal diagnostics; no inferential claims for short series."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

from .eda import TARGET, annual_season_summary

LAGS = [1, 2, 3, 6, 12]
ACCUMULATIONS = ["rainfall_roll_sum_3", "rainfall_roll_sum_6"]


def pairwise_lag_correlations(clean: pd.DataFrame, max_lag: int = 12,
                              min_pairs: int = 15) -> pd.DataFrame:
    """Correlate values exactly k calendar months apart; never compress gaps."""
    rows: list[dict[str, Any]] = []
    for location, group in clean.groupby("location"):
        series = group.sort_values("date").set_index("date")[TARGET]
        for lag in range(1, max_lag + 1):
            paired = pd.concat([series.rename("current"), series.shift(lag).rename("prior")], axis=1).dropna()
            enough = len(paired) >= min_pairs and paired.current.nunique() > 1 and paired.prior.nunique() > 1
            rows.append({"location": location, "lag_months": lag, "valid_pairs": len(paired),
                         "pearson_correlation": float(paired.current.corr(paired.prior)) if enough else np.nan,
                         "status": "descriptive estimate" if enough else "insufficient valid pairs or variance",
                         "unit": "correlation (unitless)"})
    return pd.DataFrame(rows)


def build_accumulations(features: pd.DataFrame) -> pd.DataFrame:
    columns = ["location", "date", "rainfall", "rainfall_observed", *ACCUMULATIONS]
    if "rainfall_unit" in features:
        columns.append("rainfall_unit")
    result = features[columns].copy()
    for window in (3, 6):
        result[f"prior_{window}_observed_count"] = 0
        for location, indexes in result.groupby("location").groups.items():
            observed = result.loc[indexes, "rainfall"].shift(1).notna()
            counts = observed.rolling(window, min_periods=1).sum()
            result.loc[indexes, f"prior_{window}_observed_count"] = counts.to_numpy(dtype=int)
    result["rainfall_missing"] = ~result.rainfall_observed.astype(bool)
    return result


def create_temporal_plots(acf: pd.DataFrame, lags: pd.DataFrame,
                          accumulations: pd.DataFrame, seasonals: pd.DataFrame,
                          plots_dir: Path) -> None:
    sns.set_theme(style="whitegrid")
    plots_dir.mkdir(parents=True, exist_ok=True)
    for location, group in acf.groupby("location"):
        fig, ax = plt.subplots(figsize=(8, 4))
        valid = group.dropna(subset=["pearson_correlation"])
        ax.bar(valid.lag_months, valid.pearson_correlation, color="#507c9b")
        ax.axhline(0, color="black", linewidth=0.8)
        ax.set(title=f"Pairwise monthly autocorrelation — {location}",
               xlabel="Calendar lag (months)", ylabel="Pearson correlation (unitless)",
               xticks=range(1, 13), ylim=(-1, 1))
        fig.text(.01, .01, "Descriptive pairwise correlations; missing months are not compressed; no significance claim.", fontsize=8)
        fig.tight_layout(rect=(0, .04, 1, 1))
        fig.savefig(plots_dir / f"temporal_autocorrelation_{location.lower()}.png", dpi=160, bbox_inches="tight")
        plt.close(fig)

    fig, ax = plt.subplots(figsize=(8, 4))
    sns.lineplot(data=lags, x="lag_months", y="pearson_correlation", hue="location",
                 marker="o", ax=ax)
    ax.set(title="Observed rainfall relationships at selected calendar lags",
           xlabel="Lag (months)", ylabel="Pearson correlation (unitless)", xticks=LAGS, ylim=(-1, 1))
    fig.tight_layout()
    fig.savefig(plots_dir / "temporal_selected_lag_relationships.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    for location, group in accumulations.groupby("location"):
        fig, ax = plt.subplots(figsize=(11, 4))
        for column, label in (("rainfall_roll_sum_3", "Previous 3-month accumulation"),
                              ("rainfall_roll_sum_6", "Previous 6-month accumulation")):
            ax.plot(group.date, group[column], label=label, linewidth=1.5)
        ax.set(title=f"Prior rainfall accumulation — {location}", xlabel="Month",
               ylabel="Accumulated rainfall (mm)")
        ax.legend()
        fig.tight_layout()
        fig.savefig(plots_dir / f"temporal_prior_accumulation_{location.lower()}.png", dpi=160, bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), sharey=True)
    for ax, location in zip(axes, ["Sringeri", "Sulya"]):
        g = seasonals[seasonals.location == location]
        table = g.pivot(index="year", columns="season", values="season_total_mm")
        sns.heatmap(table, cmap="YlGnBu", annot=True, fmt=".0f", linewidths=.5,
                    cbar=ax is axes[-1], ax=ax, mask=table.isna())
        ax.set(title=f"Complete seasonal totals — {location}", xlabel="Season", ylabel="Year")
        ax.tick_params(axis="x", rotation=25)
        ax.tick_params(axis="y", rotation=0)
    fig.suptitle("Seasonal rainfall by year (incomplete seasons left blank)")
    fig.tight_layout(rect=(0, 0, 1, .94))
    fig.savefig(plots_dir / "temporal_seasonal_interannual_comparison.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def run_temporal_analysis(clean: pd.DataFrame, features: pd.DataFrame,
                          analysis_dir: Path, plots_dir: Path) -> dict[str, pd.DataFrame]:
    analysis_dir.mkdir(parents=True, exist_ok=True)
    acf = pairwise_lag_correlations(clean)
    lag_relationships = acf[acf.lag_months.isin(LAGS)].copy()
    accumulations = build_accumulations(features)
    seasonals = annual_season_summary(clean)

    acf.to_csv(analysis_dir / "autocorrelation_by_lag.csv", index=False)
    lag_relationships.to_csv(analysis_dir / "selected_lag_relationships.csv", index=False)
    accumulations.to_csv(analysis_dir / "prior_rainfall_accumulations.csv", index=False)
    seasonals.to_csv(analysis_dir / "annual_seasonal_totals.csv", index=False)

    integration = features.copy()
    integration["rainfall_missing"] = ~integration.rainfall_observed.astype(bool)
    for window in (3, 6):
        integration[f"prior_{window}_observed_count"] = 0
        for _, indexes in integration.groupby("location").groups.items():
            obs = integration.loc[indexes, "rainfall"].shift(1).notna()
            integration.loc[indexes, f"prior_{window}_observed_count"] = obs.rolling(window, min_periods=1).sum().to_numpy(dtype=int)
    keep = ["location", "year", "month", "date", "rainfall", "rainfall_observed", "rainfall_missing",
            "rainfall_unit", "rainfall_lag_1", "rainfall_lag_2", "rainfall_lag_3",
            "rainfall_lag_6", "rainfall_lag_12", "rainfall_roll_mean_3", "rainfall_roll_mean_6",
            *ACCUMULATIONS, "prior_3_observed_count", "prior_6_observed_count"]
    integration[keep].to_csv(analysis_dir / "rainfall_monthly_integration.csv", index=False)
    create_temporal_plots(acf, lag_relationships, accumulations, seasonals, plots_dir)
    return {"autocorrelation": acf, "lag_relationships": lag_relationships,
            "accumulations": accumulations, "seasonals": seasonals,
            "integration": integration[keep]}
