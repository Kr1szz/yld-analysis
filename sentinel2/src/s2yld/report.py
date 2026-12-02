"""Per-taluk report (outputs/sentinel2/<aoi>/report.md) and an index (outputs/sentinel2/report.md)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from . import config as C


def _md(df: pd.DataFrame, floatfmt: str = ".3f") -> str:
    return df.to_markdown(index=False, floatfmt=floatfmt)


def _rel(p: Path, base: Path) -> str:
    """Path of ``p`` relative to ``base``.

    Saved state bundles hold absolute paths from the machine that produced them. When the repository has
    moved, re-anchor on the part of ``p`` after the last ``outputs`` folder, which is what ``base`` is under.
    """
    p, base = Path(p), Path(base)
    try:
        return str(p.relative_to(base))
    except ValueError:
        parts = p.parts
        if "outputs" not in parts:
            raise
        tail = Path(*parts[len(parts) - parts[::-1].index("outputs"):])
        anchor = base.relative_to(C.OUT) if base.is_relative_to(C.OUT) else Path()
        return str(tail.relative_to(anchor)) if tail.is_relative_to(anchor) else str(tail)


def _final_area(pl: dict) -> pd.Series:
    t = pl["area_table"]
    return t[t["map"].str.startswith("Final")].set_index("class")["area_ha"]


# ------------------------------------------------------------------ sections
def plantation_section(pl: dict) -> list[str]:
    a = _final_area(pl)
    ct = pl["conf_table"].set_index("level")["area_ha"]
    hi, mod, pos = (ct.get(C.ARECA_CONF[k], 0.0) for k in (3, 2, 1))
    R = C.RULES
    ra = pl["train"]["metrics"]
    lines = [
        "## Arecanut plantation mapping (paper Step 4; NRSC Coffee Atlas method)",
        "",
        "The workflow follows the NRSC Coffee Plantation Atlas (p. 28): processing, then classification, accuracy "
        "assessment, refinement, plantation maps and acreage statistics. It uses Sentinel-2 at 10 m in place of the "
        "atlas's 2.5 m Cartosat-1 + LISS-IV data.",
        "",
        "**Inputs:**",
        f"- Sentinel-2 dry season (Jan-Apr {C.PLANTATION_YEAR}) and post-monsoon (Oct-Dec {C.PLANTATION_YEAR - 1}) "
        "composites: 10 bands and 15 indices each, plus seasonal differences",
        "- Local texture",
        "- Sentinel-1 RTC VV, VH and VH/VV",
        "- Copernicus DEM and ESA WorldCover. These are used only to select weak labels and for the terrain "
        "refinement, never as model inputs.",
        "",
        "### Weak labels (automatic first pass)",
        "",
        "Only pixels where every rule agrees, and no other class's rules match, become training samples:",
        "",
        f"- **Arecanut:** WorldCover tree, at most {R['areca_relelev_max_m']:g} m above the local valley floor "
        f"(500 m window), slope at most {R['areca_slope_max_deg']:g}°, NDVI at least {R['areca_ndvi_min']} in both "
        f"seasons (irrigated, evergreen), and within {R['areca_near_settle_m']:g} m of built-up, cropland or "
        "valley-floor grass (paddy).",
        f"- **Forest & other tree crops:** WorldCover tree, with slope at least {R['forest_slope_min_deg']:g}° or at "
        f"least {R['forest_relelev_min_m']:g} m above the valley floor, and at least {R['forest_far_settle_m']:g} m "
        "from cultivation.",
        f"- **Other vegetation:** WorldCover grass, crop or shrub with dry-season NDVI below "
        f"{R['other_ndvi_dry_max']}, or a seasonal NDVI swing of at least {R['other_seasonal_amp_min']} on non-tree "
        "land.",
        f"- **Non-vegetation:** WorldCover built-up, bare or water, or NDVI below {R['nonveg_ndvi_max']}.",
        "",
        "Weak-label pixel pools:",
        "",
        _md(pd.Series(pl["weak_counts"], name="pixels").rename_axis("class").reset_index(), ".0f"),
        "",
        f"Up to {C.SAMPLES_PER_CLASS} pixels per class were sampled, capped per 1 km block. The models use only "
        "spectral, phenological, texture and radar features. When the rule variables were included, the models "
        "re-learned 'low terrain means arecanut' and mapped half the taluk as arecanut.",
        "",
        "### Agreement with the weak labels (spatial GroupKFold over 1 km blocks)",
        "",
        "> These are **rule agreement** figures, not accuracy. They show how well the rule-defined classes separate "
        "on spectral, radar and texture data. They are not a check against ground truth.",
        "",
        _md(ra),
        "",
        "### Refinement and confidence grading",
        "",
        f"- **Clean-up:** a 3×3 majority filter, then arecanut patches under {C.MIN_PATCH_HA} ha are reassigned to "
        "their next most probable class.",
        "- **Confidence grading:**",
        f"  - High: RF P(Arecanut) at least {C.ARECA_P_HIGH}",
        f"  - Moderate: RF P(Arecanut) at least {C.ARECA_P_MOD}",
        f"  - Both also need terrain consistent with gardens (slope at most {C.ARECA_MAX_SLOPE:g}°, at most "
        f"{C.ARECA_MAX_RELELEV:g} m above the valley floor), the DEM refinement step from the atlas.",
        "  - Possible: all other RF arecanut pixels. These are folded into 'Forest & other tree crops' in the final "
        "map.",
        "",
        "Arecanut area by confidence level:",
        "",
        _md(pl["conf_table"], ".1f"),
        "",
        "### Acreage statistics (ha, within the taluk)",
        "",
        _md(pl["area_table"], ".1f"),
        "",
        f"**Final map:** arecanut covers **{a.get('Arecanut', 0):,.0f} ha** "
        f"({100 * a.get('Arecanut', 0) / pl['taluk_ha']:.1f}% of the taluk, High + Moderate). The defensible range "
        f"from this unvalidated first pass is {hi:,.0f} ha (High only) to {hi + mod + pos:,.0f} ha (all RF "
        "arecanut). The uncertainty is large because arecanut and other tree canopy (coffee under shade, forest) "
        "separate only moderately at 10 m. The NRSC atlas notes the same mixing for neighbouring Koppa: coffee "
        "'under silver oak, mixed shade of jungle trees and arecanut plantations'.",
        "",
        "Compare these figures with Department of Horticulture taluk statistics before using them. A large gap "
        "should be reported, not tuned away.",
        "",
        f"**Highlights (atlas style):** {pl['highlights']['text']}",
        "",
        "### Labelling kit and accuracy assessment",
        "",
        f"`{_rel(pl['kit']['dir'], C.OUT)}/` holds a stratified random sample of {pl['kit']['n_points']} points: "
        f"{C.LABELKIT_PER_STRATUM} per stratum, with strata of High, Moderate and Possible arecanut plus the three "
        "other classes. It contains:",
        "",
        "- `reference_points.csv` and `reference_points.kml` for Google Earth Pro. They are blind: no predicted class "
        "is shown.",
        "- `reference_chips.pdf`: FCC, true-colour and NDVI-change chips for each point.",
        "",
        "To label:",
        "",
        "1. Fill `label` with one of: Arecanut, Forest & other tree crops, Other vegetation, Non-vegetation.",
        "2. Re-run `python scripts/run_all.py --step plantation --reference-file <file>`.",
        "",
        "The pipeline then reports overall, user's and producer's accuracy, kappa, and **area-adjusted acreage with "
        "95% confidence intervals**, using the stratified estimator of Olofsson et al. (2014) and Stehman (2014).",
        "",
    ]
    est = pl.get("assessment")
    if est:
        lines += [f"**Reference assessment (n = {est['n']}):** OA {est['overall_accuracy']:.3f} "
                  f"± {1.96 * est['overall_accuracy_se']:.3f}, kappa {est['kappa']:.3f}. "
                  f"Project targets: OA ≥ {C.TARGET_OA}, κ ≥ {C.TARGET_KAPPA}.", "",
                  _md(est["accuracy"]), "", "Area-adjusted estimates (ha):", "",
                  _md(est["area"][["class", "area", "area_ci95"]], ".1f"), ""]
    else:
        lines += ["No reference labels have been supplied yet, so no accuracy assessment is available.", ""]
    return lines


def yld_section(train: dict, quality: dict, inside: pd.DataFrame, calibration, maps: dict) -> list[str]:
    li, clf, reg = train["label_info"], train["clf"], train["reg"]
    s = clf["summary"]
    cls_tab = s[["model", "n_points", "n_atrisk"] + [c for c in s.columns if c.endswith("_mean") or c.endswith("_std")]]
    reg_tab = reg["metrics"][["model", "n_train", "n_test", "MAE", "RMSE", "R2", "best_params"]]
    pers = reg["metrics"].set_index("model").loc["Persistence", "MAE"]
    best_reg = reg["metrics"].query("model != 'Persistence'").sort_values("MAE").iloc[0]
    best_clf = s.sort_values("Kappa_mean", ascending=False).iloc[0]
    lines = [
        "## Yellow Leaf Disease (paper Steps 5-6)",
        "",
        "### Point data",
        "",
        f"- **Source:** `data/raw/Sringeri_3Y_Dataset.pdf`, {quality['rows']} point-month rows from {quality['points']} "
        "points, 2023-01 to 2025-12. Point IDs come from coordinates, because `system:index` positions shift from "
        "month to month.",
        f"- **Months with no cloud-free data:** {', '.join(quality['months_without_data'])}.",
        f"- **Index check:** NDVI, NDRE and NDMI recomputed from the bands match the PDF (max diff "
        f"{max(quality['index_max_abs_diff_vs_pdf'].values()):.1e}; the GEE formulas use B8).",
        "- **Rainfall:** the GEE table carries ERA5 weather only on rows with a cloud-free observation, so the "
        "wettest months had no rainfall. `tables/monthly_rainfall_complete.csv` fills all 36 months from ERA5 "
        "(Open-Meteo archive at every point; r = 0.997 against the GEE values on overlapping months) and adds the "
        "WRD-SMS gauge series from the rainfall-analysis project. Index medians from fewer than 30 points are "
        "flagged as unreliable in the time-series figure.",
    ]
    if inside is not None:
        n_in = int(inside["inside"].sum())
        lines.append(f"- **Location:** {n_in} of {len(inside)} points lie inside the {C.TALUK_NAME} taluk polygon. "
                     f"The rest are in the neighbouring taluk, mostly Koppa (`taluk` column in `labels.csv`).")
    lines += [
        "",
        "### Labels",
        "",
        f"- **Source:** {li.get('label_source', 'proxy')}.",
        f"- **Counts:** {li['class_counts']}.",
        "- **Proxy rule:** the weather-adjusted NDRE change from 2023 to 2025 (pooled OLS on month, rainfall, "
        "temperature, humidity and dewpoint), converted to a z-score:",
        "  - Healthy: z > -0.5",
        "  - Stressed: -1.5 < z ≤ -0.5",
        "  - Suspected YLD: z ≤ -1.5 with no drought-like NDMI drop",
        "- The classifiers predict Healthy vs At-risk (Stressed or Suspected).",
        "",
        "### Classification: Random Forest, SVM (calibrated RBF-SVC) and AdaBoost",
        "",
        "- **Features:** 2023 and 2024 Jan-Apr data only, for early warning.",
        f"- **Validation:** repeated blocked spatial CV ({C.N_SPATIAL_GROUPS} folds × {C.CV_REPEATS} repeats; "
        f"{C.N_SPATIAL_GROUPS * C.BLOCKS_PER_FOLD} KMeans blocks re-allocated to folds in each repeat, every "
        "partition distinct), with the correlation filter and RF top-8 selection inside each fold.",
        f"- **Best model:** {best_clf['model']}, OA {best_clf['OA_mean']:.2f} and κ {best_clf['Kappa_mean']:.2f}. "
        f"Targets are OA ≥ {C.TARGET_OA} and κ ≥ {C.TARGET_KAPPA}.",
        "",
        _md(cls_tab),
        "",
        "### Regression: next-month NDRE (Random Forest, SVR, AdaBoost)",
        "",
        "- **Split:** chronological. Training origins are 2023-24 and test origins are 2025.",
        f"- **Best model:** {best_reg['model']}, MAE {best_reg['MAE']:.4f}, compared with persistence "
        f"{pers:.4f} ({100 * (1 - best_reg['MAE'] / pers):.0f}% lower error).",
        "",
        _md(reg_tab, ".4f"),
        "",
        f"- **Rainfall features (merged pipeline):** {li.get('regression_rainfall_features', 'not recorded')}. "
        "The gauge columns (month-t total, previous month, prior 3- and 6-month sums) come from "
        "`outputs/rainfall/analysis/rainfall_monthly_integration.csv` and are joined on the origin month only.",
        "",
    ]
    if reg.get("ablation") is not None:
        lines += ["#### Ablation: with vs without gauge rainfall features", "",
                  _md(reg["ablation"][["features", "model", "MAE", "RMSE", "R2"]], ".4f"), ""]
    if calibration is not None and len(calibration):
        lines += ["### Imagery calibration (Planetary Computer composites vs GEE point values)", "",
                  _md(calibration, ".4f"), ""]
    if maps and maps.get("risk_area") is not None:
        lines += [f"### Field-check priority ({maps['risk_resolution']:.0f} m, mask = {maps['risk_mask']})", "",
                  "Risk is shown as within-taluk percentile ranks of P(At-risk), because the probabilities are not "
                  "calibrated (proxy labels, balanced class weights).", "",
                  _md(maps["risk_area"], ".2f"), ""]
    if maps and maps.get("rel_dndre"):
        r = maps["rel_dndre"]
        lines += ["### Relative NDRE change on arecanut", "",
                  f"The raw ΔNDRE over arecanut has a median of {r['median_dNDRE_arecanut']:+.3f}. This is a "
                  "taluk-wide weather and season shift, which the relative map removes (robust z = (ΔNDRE − median) / "
                  f"{r['robust_sd']:.3f}). Arecanut declining well beyond typical gardens covers "
                  f"z ≤ −1.5: {r['ha_z_le_-1.5']:,.0f} ha; z ≤ −2: {r['ha_z_le_-2']:,.0f} ha.", ""]
    return lines


def write_aoi_report(quality, inside, train, plantation, maps, calibration) -> Path:
    base = C.OUT / C.AOI
    lines = [f"# {C.TALUK_NAME} taluk: arecanut plantations and YLD from Sentinel-2", "",
             f"{C.DISTRICT_NAME} district, Karnataka. Generated by `scripts/run_all.py`; all processing is Python.",
             ""]
    if plantation:
        a = _final_area(plantation)
        lines += ["## Key results", "",
                  f"- **Arecanut (final map, High + Moderate confidence):** {a.get('Arecanut', 0):,.0f} ha, "
                  f"{100 * a.get('Arecanut', 0) / plantation['taluk_ha']:.1f}% of {plantation['taluk_ha']:,.0f} ha. "
                  "This is an unvalidated first pass; see the labelling kit."]
        if train:
            s = train["clf"]["summary"].sort_values("Kappa_mean", ascending=False).iloc[0]
            lines.append(f"- **YLD At-risk classification:** best κ {s['Kappa_mean']:.2f} ({s['model']}), using "
                         f"{train['label_info'].get('label_source', 'proxy')} labels.")
        lines.append("")
        lines += plantation_section(plantation)
    if train:
        lines += yld_section(train, quality, inside, calibration, maps)
    if maps:
        if maps.get("figures"):
            lines += ["## Figures", ""] + [f"- [{Path(f).stem}]({_rel(f, base)})" for f in maps["figures"]] + [""]
        lines += ["## Maps (PNG 300 dpi + PDF)", ""] + [f"- [{Path(m).stem}]({_rel(m, base)})" for m in maps["maps"]]
    lines += ["", "## Limitations", "",
              "- **Arecanut weak labels** encode assumptions: irrigated evergreen canopy on valley floors near "
              "cultivation. Gardens on slopes are under-sampled, and riparian forest, coconut or home gardens on "
              "valley floors can be confused with arecanut. Reference labels from the labelling kit are needed "
              "for real accuracy and area estimates.",
              "- **Pixel size:** Sentinel-2 is 10 m, against the atlas's 2.5 m. Mixed coffee, arecanut and shade "
              "canopy (NRSC atlas, p. 45) cannot be fully separated at 10 m.",
              "- **YLD labels are proxies** unless `--yld-labels-file` is given. The risk map is a relative ranking "
              "for field checks.",
              "- **Boundaries:** geoBoundaries outlines (2018) may differ from KGIS. Sulya's 2018 outline may not "
              "match the post-2018 Kadaba split. Use `--boundaries-file` for KGIS.",
              "- **Monsoon cloud** limits composites to Jan-Apr and Oct-Dec.",
              "- **Disclaimer (after NRSC):** these maps are for planning and research, not legal use.", ""]
    out = base / "report.md"
    out.write_text("\n".join(lines))
    if train:
        (C.TABLES / "label_info.json").write_text(json.dumps(train["label_info"], indent=2, default=str))
    return out


def write_index() -> Path:
    import joblib
    lines = ["# Sentinel-2 arecanut and YLD mapping: index", "",
             "One report per taluk. All processing is in Python; see `README.md`.", "",
             "| Taluk | District | Arecanut (final map, ha) | % of taluk | Report |", "|---|---|---|---|---|"]
    current = C.AOI
    for aoi in C.AOIS:
        C.set_aoi(aoi)
        p = C.MODELS / "_plantation_state.joblib"
        acreage = C.TABLES / "plantation_acreage.csv"
        ha = pct = "n/a"
        if acreage.exists():
            # The tracked table is enough; the (untracked) state file may be absent on a fresh checkout.
            t = pd.read_csv(acreage)
            row = t[t["map"].str.startswith("Final") & t["class"].eq("Arecanut")]
            if len(row):
                ha, pct = f"{row.area_ha.iloc[0]:,.0f}", f"{row.pct_of_taluk.iloc[0]:.1f}"
        elif p.exists():
            pl = joblib.load(p)
            a = _final_area(pl).get("Arecanut", 0)
            ha, pct = f"{a:,.0f}", f"{100 * a / pl['taluk_ha']:.1f}"
        rep = C.OUT / aoi / "report.md"
        link = f"[{aoi}/report.md]({aoi}/report.md)" if rep.exists() else "not generated"
        lines.append(f"| {C.TALUK_NAME} | {C.DISTRICT_NAME} | {ha} | {pct} | {link} |")
    C.set_aoi(current)
    lines += ["", "Arecanut figures come from an unvalidated first pass. Use the labelling kits in "
              "`outputs/sentinel2/<taluk>/labelling/` to produce accuracy-assessed, area-adjusted estimates."]
    out = C.OUT / "report.md"
    out.write_text("\n".join(lines) + "\n")
    return out
