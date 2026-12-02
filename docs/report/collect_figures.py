#!/usr/bin/env python3
"""Copy the figures the consolidated report uses from outputs/ into docs/report/figures/.

    python docs/report/collect_figures.py            # add figures that are missing
    python docs/report/collect_figures.py --refresh  # re-copy everything after a new pipeline run

Names are prefixed by stage (rainfall_, sringeri_, sulya_, combined_) so the report can include figures
from all three stages side by side. Full-resolution maps (300 dpi PNG, often >10 MB) are written as
downscaled JPEGs to keep the report and repository small; charts are copied as PNG.
"""
from __future__ import annotations

import argparse
import shutil
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "outputs"
DEST = Path(__file__).resolve().parent / "figures"
MAP_WIDTH = 2400  # px; plenty for a full-width A4 figure

RAINFALL = ["eda_missingness_heatmap", "eda_seasonal_profile_sringeri", "eda_seasonal_profile_sulya",
            "eda_annual_totals_sringeri", "temporal_autocorrelation_sringeri", "temporal_autocorrelation_sulya",
            "time_series_holdout_sringeri", "time_series_holdout_sulya", "model_comparison_mae",
            "feature_importance_sringeri", "feature_importance_sulya",
            "actual_vs_predicted_sringeri_randomforest", "actual_vs_predicted_sulya_randomforest"]
SENTINEL_FIGURES = {
    "sringeri": ["eda_availability_heatmap", "eda_feature_correlation", "eda_index_timeseries_rainfall",
                 "eda_monthly_boxplots", "eda_rainfall_monthly", "labels_dndre_histogram", "plant_acreage",
                 "plant_class_signatures", "plant_rule_agreement_confusion", "clf_confusion_matrices",
                 "clf_metric_comparison", "clf_permutation_importance", "clf_roc_pr", "reg_actual_vs_predicted",
                 "reg_holdout_timeseries", "reg_metric_comparison"],
    "sulya": ["eda_rainfall_monthly", "plant_acreage", "plant_class_signatures"],
}
SENTINEL_MAPS = {
    "sringeri": ["map_01_study_area", "map_02_fcc_2025", "map_02_fcc_3yr", "map_02_swir_fcc_3yr", "map_03_ndre_3yr",
                 "map_03_ndvi_3yr", "map_04_dndre_change", "map_04b_relative_dndre_arecanut",
                 "map_05_derived_classes", "map_06_model_predictions_points", "map_08_risk_priority_rf",
                 "map_09_sringeri_taluk_sheet", "map_10_arecanut_confidence", "map_11_landcover_final"],
    "sulya": ["map_01_study_area", "map_02_fcc_2025", "map_09_sulya_taluk_sheet", "map_10_arecanut_confidence",
              "map_11_landcover_final"],
}
COMBINED = ["metric_comparison", "roc_baseline_vs_fused", "rainfall_forecasts", "rain_cov_by_class"]
EXPERIMENTS = ["delta_kappa_by_variant", "permutation_null"]
ANIMATION_SHEETS = {"sringeri": ["ndvi", "ndre", "fcc", "yld_spread", "rainfall"], "sulya": ["yld_spread"]}


def jobs():
    for name in RAINFALL:
        yield OUT / "rainfall" / "figures" / f"{name}.png", f"rainfall_{name}.png"
    for aoi, names in SENTINEL_FIGURES.items():
        for name in names:
            yield OUT / "sentinel2" / aoi / "figures" / f"{name}.png", f"{aoi}_{name}.png"
    for aoi, names in SENTINEL_MAPS.items():
        for name in names:
            yield OUT / "sentinel2" / aoi / "maps" / f"{name}.png", f"{aoi}_{name}.jpg"
    yield OUT / "sentinel2" / "sringeri" / "labelling" / "chips_001.png", "sringeri_chips_001.jpg"
    for name in COMBINED:
        yield OUT / "combined" / "sringeri" / "figures" / f"{name}.png", f"combined_{name}.png"
    for name in EXPERIMENTS:
        yield OUT / "combined" / "sringeri" / "experiments" / "figures" / f"{name}.png", f"combined_experiments_{name}.png"
    for aoi, names in ANIMATION_SHEETS.items():
        for name in names:   # contact sheets of the month-by-month GIFs (a PDF cannot animate)
            yield OUT / "sentinel2" / aoi / "animations" / f"{name}_sheet.png", f"{aoi}_anim_{name}_sheet.jpg"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refresh", action="store_true", help="overwrite figures that already exist")
    args = ap.parse_args(argv)
    DEST.mkdir(parents=True, exist_ok=True)
    copied = skipped = 0
    missing = []
    for src, name in jobs():
        dst = DEST / name
        if dst.exists() and not args.refresh:
            skipped += 1
            continue
        if not src.exists():
            missing.append(str(src.relative_to(REPO)))
            continue
        if dst.suffix == ".jpg":
            im = Image.open(src).convert("RGB")
            if im.width > MAP_WIDTH:
                im = im.resize((MAP_WIDTH, round(im.height * MAP_WIDTH / im.width)), Image.LANCZOS)
            im.save(dst, quality=85, optimize=True)
        else:
            shutil.copyfile(src, dst)
        copied += 1
    print(f"{copied} copied, {skipped} already present -> {DEST.relative_to(REPO)}")
    if missing:
        print("missing sources (run the pipeline stage first):\n  " + "\n  ".join(missing))


if __name__ == "__main__":
    main()
