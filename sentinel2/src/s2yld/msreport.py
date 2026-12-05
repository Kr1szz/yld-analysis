"""Reports of the multi-sensor extension, mirroring outputs/sentinel2/<taluk>/report.md: a short summary, every
map and figure embedded with a one-line caption, metric tables, then caveats. Each stage folder also gets an
index report.md. Writers only touch outputs/{sentinel1,sentinel3,experiments,comparison}/."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import config as C

CAPTIONS = {
    "s1_map_01_fcc_dry_3yr": "Radar false colour (VV, VH, VV-VH), Jan-Apr of each year, one stretch.",
    "s1_map_02_fcc_monsoon_3yr": "The same for Jun-Sep: radar sees through monsoon cloud.",
    "s1_map_03_vv_vh_dry_2025": "VV and VH backscatter, Jan-Apr 2025.",
    "s1_map_04_vh_dry_vs_monsoon_3yr": "VH in the dry season (top) and the monsoon (bottom), one colour scale.",
    "s1_map_05_rvi_3yr": "Radar vegetation index, Jan-Apr of each year.",
    "s1_map_06_multitemporal_rgb": "Change composite: VH dry 2025 / monsoon 2024 / dry 2024.",
    "s1_map_07_relative_monsoon_vh_arecanut": "Monsoon VH of arecanut pixels relative to the arecanut median.",
    "s3_map_01_truecolour_3yr": "Sentinel-3 true colour, 300 m cells.",
    "s3_map_02_fcc_3yr": "Sentinel-3 NIR false colour (Oa17/Oa08/Oa06), 300 m cells.",
    "s3_map_03_swir_fcc_3yr": "Sentinel-3 SWIR false colour (S6/Oa17/Oa08), 300 m cells.",
    "s3_map_04_indices_3yr": "NDVI, NDRE- and NDMI-equivalents from SYN, Sentinel-2 ranges.",
    "s3_map_05_otci_gifapar_3yr": "OLCI OTCI and GIFAPAR (land products).",
    "s3_map_06_lst_day_dry_3yr": "Daytime land surface temperature, 1 km cells, arecanut outline.",
    "s3_map_07_lst_minus_era5": "LST minus ERA5 air temperature (skin minus air), 1 km cells.",
    "s3_map_08_monsoon_coverage": "Valid Sentinel-3 observations per cell in the monsoon.",
    "cmp_map_01_fcc_side_by_side": "One extent, four sensors at their own resolution.",
    "cmp_map_02_zoom_pixel_size": "Pixel and cell size over one arecanut valley.",
    "cmp_map_03_ndvi_cross_sensor": "NDVI: Sentinel-2, Sentinel-2 at 300 m, Sentinel-3, difference.",
    "cmp_map_04_priority_agreement": "How many sensor sets put each pixel in the top-10% priority band.",
    "map_10_arecanut_confidence": "Arecanut confidence levels of this sensor set.",
    "map_11_landcover_final": "Final land-cover map of this sensor set.",
    "map_12_landcover_change_vs_baseline": "Change against the published final map.",
    "map_07_risk_probability_models": "P(At-risk) per model (proxy labels).",
    "map_08_risk_priority_rf": "Field-check priority bands, Random Forest.",
    "map_13_priority_shift_vs_baseline": "Priority-band shift against the Sentinel-2 baseline.",
}
FIG_CAPTIONS = {
    "eda_s1_availability_heatmap": "Sentinel-1 scenes per month.",
    "eda_s1_monthly_timeseries_rainfall": "Monthly VH at the sample points, with rainfall.",
    "eda_s1_by_class": "Radar features by proxy YLD class.",
    "eda_s1_vs_ndre": "Radar vs red-edge greenness at the same point and month.",
    "eda_s3_availability_heatmap": "Sentinel-3 scenes used per month.",
    "eda_s3_band_mapping": "Sentinel-2 bands and their Sentinel-3 equivalents.",
    "eda_s3_class_signatures": "SYN reflectance of near-pure 300 m cells by class.",
    "eda_lst_vs_era5": "Land surface temperature vs ERA5 air temperature.",
    "eda_lst_monthly_timeseries": "Monthly daytime LST at the sample points.",
    "clf_metric_comparison_ablation": "Classifier metrics, baseline vs this sensor set.",
    "clf_roc_pr_ablation": "Out-of-fold ROC curves, baseline vs this sensor set.",
    "clf_permutation_importance": "Permutation importance; added-sensor features coloured.",
    "missingness_train_vs_test": "Missing values of the added features in training and test folds.",
    "plant_rf_importance": "Plantation Random Forest importance.",
    "plant_acreage": "Final-map area by class.",
    "reg_ablation_grid": "Next-month NDRE regression: added month-t predictors.",
    "cmp_availability_timeline": "Usable observations per month and sensor, with rainfall.",
    "cmp_pure_pixel_share": "Share of pure-arecanut cells by sensor resolution.",
    "cmp_cross_sensor_scatter": "Sentinel-2 at 300 m vs Sentinel-3, matched indices.",
    "cmp_separability_heatmap": "Class separability of the strongest features per sensor.",
    "cmp_performance_by_sensor_set": "YLD classifier kappa by sensor set with paired CIs.",
    "cmp_tradeoff": "Resolution vs availability vs kappa.",
}
SULYA_NOTE = ("Sulya has no GEE sample points, so the YLD, regression and fusion parts are Sringeri-only; plantation "
              "maps, Sentinel-1, Sentinel-3 and the sensor comparison cover both taluks.")


def _md(df: pd.DataFrame, floatfmt: str = ".3f") -> str:
    return df.to_markdown(index=False, floatfmt=floatfmt) if len(df) else "_(no rows)_"


def _embed(paths, base: Path, captions: dict) -> list[str]:
    lines = []
    for p in sorted(paths, key=lambda q: q.name):
        if p.suffix != ".png":
            continue
        cap = captions.get(p.stem, p.stem.replace("_", " "))
        lines += [f"![{cap}]({p.relative_to(base)})", "", f"*{cap}*", ""]
    return lines


def _table(path: Path, title: str, floatfmt: str = ".3f", cols=None) -> list[str]:
    if not path.exists():
        return []
    t = pd.read_csv(path)
    if cols:
        t = t[[c for c in cols if c in t]]
    return [f"### {title}", "", _md(t, floatfmt), ""]


def _write(path: Path, lines: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines).rstrip() + "\n")
    return path


def sentinel1_report() -> Path | None:
    base = C.S1_OUT
    if not base.exists():
        return None
    inv = base / "tables" / "s1_composite_inventory.csv"
    lines = [f"# {C.TALUK_NAME} taluk: Sentinel-1 radar", "",
             "C-band SAR (IW, VV + VH) from Planetary Computer `sentinel-1-rtc`; only Sentinel-1A descending passes "
             "(relative orbit 63) exist here for 2023-2025. Seasonal composites are medians of linear backscatter, "
             "converted to dB; RVI = 4 VH / (VV + VH). Composites are 20 m (the 10 m plantation layer is unchanged); "
             "point features use 3 x 3 windows of 10 m pixels.", ""]
    if inv.exists():
        t = pd.read_csv(inv)
        lines += [f"**Summary.** {int((t.n_scenes > 0).sum())} of {len(t)} seasonal composites built from "
                  f"{int(t.n_scenes.sum())} scene-dates; platforms: {', '.join(sorted(t.platforms.dropna().unique()))}.", ""]
    lines += ["## Maps", ""] + _embed((base / "maps").glob("*.png"), base, CAPTIONS)
    lines += ["## Figures", ""] + _embed((base / "figures").glob("*.png"), base, FIG_CAPTIONS)
    lines += ["## Tables", ""] + _table(inv, "Seasonal composites")
    lines += ["## Caveats", "", "- Backscatter mixes canopy structure, moisture and terrain (RTC removes most of the "
              "terrain brightness, not all of it on steep slopes).",
              "- Speckle: seasonal medians and 3 x 3 windows reduce it; single pixels remain noisy.",
              "- Monsoon radar is wetter (higher VH) everywhere: compare within a season, not across seasons."]
    if not C.HAS_POINTS:
        lines += [f"- {SULYA_NOTE}"]
    return _write(base / "report.md", lines)


def sentinel3_report() -> Path | None:
    base = C.S3_OUT
    if not base.exists():
        return None
    lines = [f"# {C.TALUK_NAME} taluk: Sentinel-3 optical and land surface temperature", "",
             f"**Scale.** {C.SCALE_NOTE}", "",
             "Products: SYN surface reflectance and OLCI land products (OTCI, GIFAPAR) at ~300 m, SLSTR land surface "
             "temperature at ~1 km, streamed for the taluk window only and binned to UTM 43N; each composite is the "
             f"median of valid observations per cell over the clearest {C.S3_MAX_SCENES_PER_SEASON} scenes of the "
             "season. Planetary Computer holds far fewer Sentinel-3 items after June 2023, so later seasons use fewer "
             "scenes.", ""]
    lines += ["## Maps", ""] + _embed((base / "maps").glob("*.png"), base, CAPTIONS)
    lines += ["## Figures", ""] + _embed((base / "figures").glob("*.png"), base, FIG_CAPTIONS)
    lines += ["## Tables", ""]
    lines += _table(base / "tables" / "s3_band_mapping.csv", "Sentinel-2 to Sentinel-3 band mapping", ".2f")
    lines += _table(base / "tables" / "s3_index_availability.csv", "Sentinel-2 indices on SYN")
    used = base / "tables" / "s3_scenes_used.csv"
    if used.exists():
        u = pd.read_csv(used)
        s = u.groupby(["product", "year", "season"]).agg(scenes=("item", "count"),
                                                         platforms=("platform", lambda v: ",".join(sorted(set(v)))),
                                                         median_cloud=("cloud_cover", "median")).reset_index()
        lines += ["### Scenes used", "", _md(s, ".1f"), ""]
    lines += ["## Caveats", "", f"- {C.SCALE_NOTE}",
              "- B6 (740 nm) is approximated by Oa12 (754 nm); SWIR comes from SLSTR resampled by SYN.",
              "- LST is a ~10:00 skin temperature; ERA5 is a daily-mean 2 m air temperature.",
              "- Monsoon seasons give almost no valid optical observations; only their counts are mapped."]
    if not C.HAS_POINTS:
        lines += [f"- {SULYA_NOTE}"]
    return _write(base / "report.md", lines)


def variant_report(variant: str) -> Path | None:
    base = C.variant_dir(variant)
    if not base.exists():
        return None
    sensors = "+".join(C.VARIANT_SETS[variant][0])
    lines = [f"# {C.TALUK_NAME}: sensor set `{variant}` ({sensors})", "", C.VARIANT_SETS[variant][1] + ".", "",
             "Compared with the published Sentinel-2 baseline on identical points, folds, repeats, seeds and grids. "
             "Descriptive results on proxy labels.", ""]
    lines += ["## Maps", ""] + _embed((base / "maps").glob("*.png"), base, CAPTIONS)
    lines += ["## Figures", ""] + _embed((base / "figures").glob("*.png"), base, FIG_CAPTIONS)
    lines += ["## Tables", ""]
    lines += _table(base / "tables" / "classification_metrics.csv", "YLD classifier",
                    cols=["model", "OA_mean", "Kappa_mean", "Kappa_std", "F1_macro_mean", "Recall_atrisk_mean",
                          "ROC_AUC_mean"])
    lines += _table(base / "tables" / "map_agreement_vs_baseline.csv", "Plantation map vs the published map")
    lines += _table(base / "tables" / "missingness_train_vs_test.csv", "Missing values of the added features")
    lines += ["## Caveats", "", "- YLD labels are proxies derived from Sentinel-2; plantation labels are Sentinel-2 "
              "rules. Both favour Sentinel-2 (see the comparison report)."]
    if not C.HAS_POINTS:
        lines += [f"- {SULYA_NOTE}"]
    return _write(base / "report.md", lines)


def experiments_taluk_report() -> Path | None:
    base = C.EXP_OUT
    if not base.exists():
        return None
    t = base / "tables"
    lines = [f"# {C.TALUK_NAME}: sensor ablation experiments", ""]
    lines += _table(t / "primary_comparisons.csv", "Primary comparisons (P1, P2)", cols=[
        "comparison", "metric", "reference", "variant", "delta", "ci_low", "ci_high"])
    lines += _table(t / "yld_variant_summary.csv", "YLD classifier by sensor set (exploratory)",
                    cols=["variant", "model", "Kappa_mean", "Kappa_std", "F1_macro_mean", "Recall_atrisk_mean",
                          "ROC_AUC_mean"])
    lines += _table(t / "yld_bootstrap_ci.csv", "Paired differences vs the Sentinel-2 baseline (bootstrap 95% CI)",
                    cols=["variant", "model", "metric", "delta", "ci_low", "ci_high"])
    lines += _table(t / "plantation_variant_summary.csv", "Plantation map by sensor set",
                    cols=["variant", "n_features", "rule_agreement_OA", "rule_agreement_kappa", "agreement_kappa",
                          "arecanut_area_difference_ha"])
    lines += _table(t / "regression_ablation_grid.csv", "Next-month NDRE regression grid",
                    cols=["variant", "model", "n_train", "n_test", "MAE", "RMSE", "R2", "rows_with_all_extra_inputs"],
                    floatfmt=".4f")
    lines += _table(t / "fusion_window_comparison.csv", "Fusion: fused minus baseline per window and rain source",
                    cols=["run", "model", "metric", "baseline_mean", "fused_mean", "delta", "ci_low", "ci_high"])
    fig = list((base / "figures").glob("*.png")) if (base / "figures").exists() else []
    lines += _embed(fig, base, FIG_CAPTIONS)
    variants = sorted(p.name for p in base.iterdir() if p.is_dir() and p.name in C.VARIANT_SETS)
    lines += ["## Variants", ""] + [f"- [{v}]({v}/report.md): {C.VARIANT_SETS[v][1]}" for v in variants] + [""]
    lines += ["## Caveats", "", "- All differences are descriptive (proxy labels, one outcome year, small samples); "
              "none is claimed significant.", "- Proxy and weak labels come from Sentinel-2, which favours it."]
    if not C.HAS_POINTS:
        lines += [f"- {SULYA_NOTE}"]
    return _write(base / "report.md", lines)


def comparison_taluk_report() -> Path | None:
    from .comparison import BIAS_DISCLOSURE
    base = C.CMP_OUT
    if not base.exists():
        return None
    t = base / "tables"
    lines = [f"# {C.TALUK_NAME}: sensor comparison", "", f"**Bias disclosure (M7).** {BIAS_DISCLOSURE}", ""]
    lines += _table(t / "sensor_comparison_summary.csv", "Summary (one row per sensor)",
                    cols=["sensor", "nominal_resolution_m", "months_with_obs_annual", "months_with_obs_monsoon",
                          "longest_gap_days", "pure_arecanut_cell_share", "r_vs_s2_ndvi_300m", "r_vs_s2_mtci_300m",
                          "yld_rf_kappa_with_s2", "yld_rf_delta_kappa_vs_s2", "plantation_rule_kappa", "scale_note"])
    lines += ["## Maps", ""] + _embed((base / "maps").glob("*.png"), base, CAPTIONS)
    lines += ["## Figures", ""] + _embed((base / "figures").glob("*.png"), base, FIG_CAPTIONS)
    for name, title in (("m1_availability", "M1 availability"), ("m2_spatial_fitness", "M2 spatial fitness"),
                        ("m3_cross_sensor_consistency", "M3 cross-sensor consistency"),
                        ("m4_separability_sets", "M4 separability of sensor feature sets"),
                        ("m5_performance_by_sensor_set", "M5 performance by sensor set"),
                        ("m6_map_agreement", "M6 map agreement with the Sentinel-2 baseline")):
        lines += _table(t / f"{name}.csv", title)
    lines += ["## Caveats", "", f"- {C.SCALE_NOTE}", f"- {BIAS_DISCLOSURE}"]
    if not C.HAS_POINTS:
        lines += [f"- {SULYA_NOTE}"]
    return _write(base / "report.md", lines)


def write_indices() -> list[Path]:
    """outputs/<stage>/report.md for sentinel1, sentinel3, experiments and comparison (all taluks)."""
    from .comparison import BIAS_DISCLOSURE
    out = []
    cur = C.AOI
    for stage, title in (("sentinel1", "Sentinel-1 radar"), ("sentinel3", "Sentinel-3 optical and LST"),
                         ("experiments", "Sensor ablation experiments"), ("comparison", "Sensor comparison")):
        root = C.OUTPUTS / stage
        if not root.exists():
            continue
        lines = [f"# {title}", ""]
        if stage == "comparison":
            lines += [f"**Bias disclosure.** {BIAS_DISCLOSURE}", ""]
        rows = []
        for aoi in C.AOIS:
            C.set_aoi(aoi)
            if not (root / aoi / "report.md").exists():
                continue
            rows.append(f"- [{C.TALUK_NAME}]({aoi}/report.md)")
            first = {"experiments": C.EXP_OUT / "tables" / "primary_comparisons.csv",
                     "comparison": C.CMP_OUT / "tables" / "sensor_comparison_summary.csv"}.get(stage)
            if first is not None and first.exists():
                t = pd.read_csv(first)
                keep = [c for c in ("comparison", "metric", "reference", "variant", "delta", "ci_low", "ci_high",
                                    "sensor", "nominal_resolution_m", "months_with_obs_annual",
                                    "pure_arecanut_cell_share", "yld_rf_delta_kappa_vs_s2") if c in t]
                lines += [f"## {C.TALUK_NAME}", "", _md(t[keep]), ""]
        lines += ["## Taluks", ""] + rows + [""]
        if stage == "experiments":
            lines += ["P1 and P2 were declared before the runs; everything else is exploratory. Differences are "
                      "descriptive, never significance claims.", ""]
        out.append(_write(root / "report.md", lines))
    C.set_aoi(cur)
    return out


# ----------------------------------------------------------------------------- LaTeX chapter
def _tex_escape(s) -> str:
    s = str(s)
    for a, b in (("\\", r"\textbackslash{}"), ("&", r"\&"), ("%", r"\%"), ("_", r"\_"), ("#", r"\#"),
                 ("+/-", r"$\pm$"), ("~", r"$\sim$")):
        s = s.replace(a, b)
    return s


def _tex_table(df: pd.DataFrame, caption: str, label: str, floatfmt: str = "{:.3f}") -> list[str]:
    if df is None or not len(df):
        return []
    cols = list(df.columns)
    fmt = lambda v: floatfmt.format(v) if isinstance(v, float) else _tex_escape(v)  # noqa: E731
    lines = [r"\begin{table}[H]", r"\centering\footnotesize\setlength{\tabcolsep}{3pt}",
             rf"\caption{{{_tex_escape(caption)}}}\label{{{label}}}", r"\resizebox{\linewidth}{!}{%",
             r"\begin{tabular}{@{}" + "l" * len(cols) + r"@{}}", r"\toprule",
             " & ".join(rf"\textbf{{{_tex_escape(c)}}}" for c in cols) + r"\\ \midrule"]
    lines += [" & ".join(fmt(v) for v in row) + r"\\" for row in df.itertuples(index=False)]
    lines += [r"\bottomrule", r"\end{tabular}}", r"\end{table}", ""]
    return lines


def _tex_figure(name: str, caption: str, label: str) -> list[str]:
    fig = C.ROOT.parent / "docs" / "report" / "figures" / name
    if not fig.exists():
        return []
    return [r"\begin{figure}[H]", r"\centering", rf"\includegraphics[width=\linewidth]{{{name}}}",
            rf"\caption{{{_tex_escape(caption)}}}\label{{{label}}}", r"\end{figure}", ""]


def latex_chapter(path: Path | None = None) -> Path:
    """docs/report/multisensor_chapter.tex, generated from the output tables (\\input by the main report)."""
    from .comparison import BIAS_DISCLOSURE
    path = path or C.ROOT.parent / "docs" / "report" / "multisensor_chapter.tex"
    cur = C.AOI
    L = [r"% generated by s2yld.msreport.latex_chapter(); do not edit by hand", r"\chapter{Multi-Sensor Extension}",
         r"\label{ch:multisensor}", "",
         r"The extension adds Sentinel-1 radar and Sentinel-3 optical and thermal data to the Sentinel-2 system, "
         r"links them with the rainfall stage, and measures what each sensor contributes. Every new option is off by "
         r"default: with all of them off, the published results are reproduced byte for byte (a test compares the "
         r"SHA-256 of 29 result tables). " + _tex_escape(C.SCALE_NOTE), "",
         r"\section{Data and Methods}",
         r"\textbf{Sentinel-1.} Planetary Computer holds only Sentinel-1A descending passes (relative orbit 63) over "
         r"both taluks for 2023--2025. Seasonal composites (dry, monsoon, post-monsoon) are medians of linear "
         r"backscatter converted to dB, at 20~m, with the radar vegetation index RVI $= 4\,VH/(VV+VH)$. A monthly "
         r"table at the 100 sample points uses $3\times3$ windows of 10~m pixels.", "",
         r"\textbf{Sentinel-3.} SYN surface reflectance and OLCI land products ($\sim$300~m) and SLSTR land surface "
         r"temperature ($\sim$1~km) are streamed for the taluk window only, masked with the product flags, and binned "
         r"to a fixed UTM grid as the median of valid observations over the clearest twelve scenes per season. "
         r"Sentinel-2 bands are mapped to the nearest SYN band; B6 maps to Oa12 because Oa13--Oa15 are absent.", "",
         r"\textbf{Rainfall links.} A dry+monsoon fusion window adds June--September forecasts for 2023 and 2024 and "
         r"fused-only covariances of monthly Sentinel-1 VH and VH$-$VV with forecast rain; the Sentinel-2 part of the "
         r"baseline keeps the dry-season cutoff. ERA5 can replace the gauge as rain source. Every forecast is fitted "
         r"only on months before its target, and the window ends on 30 September 2024, before the 2025 label year.", "",
         r"\textbf{Experiments.} Each sensor set is compared with the Sentinel-2 baseline on identical points, spatial "
         r"folds, repeats, seeds and parameter grids. The primary comparisons were declared in advance: P1, YLD "
         r"classifier with and without Sentinel-1; P2, fusion in the dry versus the dry+monsoon window. Differences "
         r"are reported with paired bootstrap intervals and are descriptive.", "",
         r"\textbf{Bias disclosure.} " + _tex_escape(BIAS_DISCLOSURE), ""]
    C.set_aoi("sringeri")
    prim = C.EXP_OUT / "tables" / "primary_comparisons.csv"
    if prim.exists():
        t = pd.read_csv(prim)[["comparison", "metric", "reference", "variant", "delta", "ci_low", "ci_high"]]
        L += [r"\section{Primary Comparisons}"] + _tex_table(t, "Primary comparisons (Random Forest; mean +/- SD over "
                                                             "repeats; paired bootstrap 95% CI).", "tab:ms_primary")
    L += [r"\section{Sensor Comparison}"]
    for aoi in C.AOIS:
        C.set_aoi(aoi)
        s = C.CMP_OUT / "tables" / "sensor_comparison_summary.csv"
        if s.exists():
            t = pd.read_csv(s)
            keep = [c for c in ("sensor", "nominal_resolution_m", "months_with_obs_annual", "months_with_obs_monsoon",
                                "longest_gap_days", "pure_arecanut_cell_share", "r_vs_s2_ndvi_300m",
                                "yld_rf_kappa_with_s2", "yld_rf_delta_kappa_vs_s2", "plantation_rule_kappa") if c in t]
            L += _tex_table(t[keep], f"Sensor comparison summary, {C.TALUK_NAME}.", f"tab:ms_summary_{aoi}")
    C.set_aoi("sringeri")
    for name, cap, lab in (("comparison_sringeri_cmp_map_01_fcc_side_by_side.jpg",
                            "Four sensors on one extent, Sringeri.", "fig:ms_fcc"),
                           ("comparison_sringeri_cmp_map_02_zoom_pixel_size.jpg",
                            "Pixel and cell size over one arecanut valley.", "fig:ms_zoom"),
                           ("comparison_sringeri_cmp_performance_by_sensor_set.png",
                            "YLD classifier by sensor set (paired differences and intervals).", "fig:ms_perf"),
                           ("comparison_sringeri_cmp_availability_timeline.png",
                            "Usable observations per month and sensor.", "fig:ms_avail"),
                           ("sentinel1_sringeri_s1_map_02_fcc_monsoon_3yr.jpg",
                            "Sentinel-1 false colour in the monsoon.", "fig:ms_s1"),
                           ("sentinel3_sringeri_s3_map_02_fcc_3yr.jpg", "Sentinel-3 false colour (300 m cells).",
                            "fig:ms_s3"),
                           ("experiments_sringeri_s1_map_13_priority_shift_vs_baseline.jpg",
                            "Priority-band shift when Sentinel-1 is added.", "fig:ms_shift")):
        L += _tex_figure(name, cap, lab)
    C.set_aoi(cur)
    path.write_text("\n".join(L) + "\n")
    return path
