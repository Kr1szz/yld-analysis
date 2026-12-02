#!/usr/bin/env python3
"""Draw the project overview figure (README hero image and report Figure 1.1).

    python docs/figures/make_overview.py

Reads headline numbers from the pipeline tables under outputs/ and thumbnails of the final land-cover maps,
so the figure stays in step with the latest run. Writes docs/figures/project_overview.png and a copy into
docs/report/figures/.
"""
from __future__ import annotations

import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "outputs"
DEST = Path(__file__).resolve().parent / "project_overview.png"
REPORT_COPY = REPO / "docs" / "report" / "figures" / "project_overview.png"

# Palette shared with the pipeline figures (sentinel2/src/s2yld/style.py)
SURFACE, INK, INK2, MUTED, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#898781", "#e1e0d9"
TEAL, TEAL_LIGHT = "#1f4e5a", "#e7f0f1"
RAIN, RAIN_LIGHT = "#2a78d6", "#e6f0fb"
S2, S2_LIGHT = "#1baf7a", "#e4f6ee"
FUSE, FUSE_LIGHT = "#eb6834", "#fdeee6"


# ----------------------------------------------------------------------------- numbers from the outputs
def headline() -> dict:
    h = {}
    for aoi in ("sringeri", "sulya"):
        t = pd.read_csv(OUT / "sentinel2" / aoi / "tables" / "plantation_acreage.csv")
        row = t[t["map"].str.startswith("Final") & t["class"].eq("Arecanut")].iloc[0]
        h[f"{aoi}_ha"], h[f"{aoi}_pct"] = row.area_ha, row.pct_of_taluk
    m = pd.read_csv(OUT / "rainfall" / "models" / "model_metrics.csv")
    m = m[m.evaluation.eq("holdout")].set_index(["location", "model"])
    for loc in ("Sringeri", "Sulya"):
        h[f"rain_{loc}"] = m.loc[(loc, "RandomForest"), "mae"]
        h[f"naive_{loc}"] = m.loc[(loc, "seasonal_naive_12"), "mae"]
    a = pd.read_csv(OUT / "sentinel2" / "sringeri" / "tables" / "regression_metrics_gauge_ablation.csv")
    a = a.set_index(["features", "model"]).MAE
    h["ndre_rf"], h["ndre_rf_gauge"] = a["without_gauge_rainfall", "RandomForest"], a["with_gauge_rainfall", "RandomForest"]
    h["ndre_persist"] = a["without_gauge_rainfall", "Persistence"]
    c = pd.read_csv(OUT / "combined" / "sringeri" / "tables" / "classification_comparison.csv")
    c = c[c.model.eq("RandomForest")].set_index("variant")
    h["k_base"], h["k_fused"] = c.loc["satellite_baseline", "Kappa_mean"], c.loc["rainfall_fused", "Kappa_mean"]
    h["r_base"], h["r_fused"] = c.loc["satellite_baseline", "Recall_atrisk_mean"], c.loc["rainfall_fused", "Recall_atrisk_mean"]
    h["n_fused"] = int(c.loc["rainfall_fused", "n_points"])
    return h


def thumb(path: Path, width: int = 900):
    im = Image.open(path).convert("RGB")
    im.thumbnail((width, width * 2))
    return im


# ----------------------------------------------------------------------------- drawing helpers
def box(ax, x, y, w, h, title, body="", face="white", edge=MUTED, title_color=INK, fs=10.5, body_fs=8.6):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.008",
                                fc=face, ec=edge, lw=1.1, transform=ax.transAxes))
    ax.text(x + w / 2, y + h - 0.012, title, ha="center", va="top", fontsize=fs, fontweight="bold",
            color=title_color, transform=ax.transAxes)
    if body:
        ax.text(x + w / 2, y + h - 0.040, body, ha="center", va="top", fontsize=body_fs, color=INK2,
                linespacing=1.35, transform=ax.transAxes)


def arrow(ax, x0, y0, x1, y1, color=MUTED, style="-|>", lw=1.4, ls="-", rad=0.0):
    ax.add_patch(FancyArrowPatch((x0, y0), (x1, y1), transform=ax.transAxes, arrowstyle=style,
                                 mutation_scale=12, color=color, lw=lw, linestyle=ls,
                                 connectionstyle=f"arc3,rad={rad}"))


def lane(ax, y, h, label, folder, color, light):
    ax.add_patch(FancyBboxPatch((0.012, y), 0.976, h, boxstyle="round,pad=0.002,rounding_size=0.01",
                                fc=light, ec="none", transform=ax.transAxes))
    ax.text(0.022, y + h - 0.012, label, ha="left", va="top", fontsize=11.5, fontweight="bold", color=color,
            transform=ax.transAxes)
    ax.text(0.022, y + h - 0.040, folder.replace(" → ", " →\n"), ha="left", va="top", fontsize=7.8, color=INK2,
            family="monospace", linespacing=1.4, transform=ax.transAxes)


# ----------------------------------------------------------------------------- figure
def main() -> None:
    h = headline()
    fig = plt.figure(figsize=(16, 10.6), facecolor=SURFACE)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_axis_off()

    # Title band
    ax.add_patch(FancyBboxPatch((0.012, 0.905), 0.976, 0.083, boxstyle="round,pad=0.002,rounding_size=0.01",
                                fc=TEAL, ec="none", transform=ax.transAxes))
    ax.text(0.5, 0.962, "Spotting Yellow Leaf Disease from Space", ha="center", va="center", fontsize=24,
            fontweight="bold", color="white", transform=ax.transAxes)
    ax.text(0.5, 0.925, "Rainfall analytics + Sentinel-2 mapping + rainfall–satellite fusion for arecanut YLD risk "
                        "· Sringeri and Sulya taluks, Karnataka", ha="center", va="center", fontsize=12.5,
            color="#d6e6e8", transform=ax.transAxes)

    # Row 1: study area thumbnails
    ax.text(0.015, 0.885, "Study area: final land-cover and arecanut maps", fontsize=12, fontweight="bold",
            color=INK, va="top", transform=ax.transAxes)
    for i, (aoi, name) in enumerate((("sringeri", "Sringeri"), ("sulya", "Sulya"))):
        sub = fig.add_axes([0.012 + i * 0.205, 0.515, 0.2, 0.325])
        sub.imshow(thumb(OUT / "sentinel2" / aoi / "maps" / "map_11_landcover_final.png"))
        sub.set_axis_off()
        sub.set_anchor("N")
        sub.set_title(f"{name}: {h[f'{aoi}_ha']:,.0f} ha arecanut ({h[f'{aoi}_pct']:.1f}%)", fontsize=10,
                      color=INK2, pad=3)

    # Row 1: data sources
    x0 = 0.43
    ax.text(x0, 0.885, "Free data sources", fontsize=12, fontweight="bold", color=INK, va="top",
            transform=ax.transAxes)
    sources = [(RAIN, "Rain gauges", "Karnataka WRD-SMS monthly totals, 2021–2026 (KWRIS)"),
               (S2, "Sentinel-2 L2A", "10 m, SCL-masked, via Microsoft Planetary Computer"),
               (S2, "Ancillary rasters", "Sentinel-1 RTC, Copernicus DEM, ESA WorldCover"),
               (S2, "GEE point table", "100 Sringeri points × 36 months (from PDF export)"),
               (FUSE, "ERA5 reanalysis", "monthly weather at every point, via Open-Meteo"),
               (MUTED, "Boundaries & context", "geoBoundaries (or KGIS) taluks, OpenStreetMap")]
    for k, (c, name, desc) in enumerate(sources):
        yy = 0.835 - k * 0.052
        ax.add_patch(plt.Circle((x0 + 0.008, yy - 0.008), 0.0055, color=c, transform=ax.transAxes))
        ax.text(x0 + 0.02, yy, name, fontsize=10.2, fontweight="bold", color=INK, va="top", transform=ax.transAxes)
        ax.text(x0 + 0.02, yy - 0.022, desc, fontsize=8.8, color=INK2, va="top", transform=ax.transAxes)

    # Row 1: headline results
    x1 = 0.715
    ax.add_patch(FancyBboxPatch((x1, 0.515), 0.273, 0.37, boxstyle="round,pad=0.002,rounding_size=0.01",
                                fc="white", ec=GRID, lw=1, transform=ax.transAxes))
    ax.text(x1 + 0.012, 0.872, "Headline results", fontsize=12, fontweight="bold", color=INK, va="top",
            transform=ax.transAxes)
    results = [
        (S2, "Arecanut mapped", f"{h['sringeri_ha']:,.0f} ha Sringeri · {h['sulya_ha']:,.0f} ha Sulya\n"
                                "rule agreement κ 0.86–0.88"),
        (RAIN, "Rainfall forecast (12-mo hold-out)", f"RF MAE {h['rain_Sringeri']:.0f} mm Sringeri · "
                                                     f"{h['rain_Sulya']:.0f} mm Sulya\n"
                                                     f"(seasonal-naive {h['naive_Sringeri']:.0f} / {h['naive_Sulya']:.0f} mm)"),
        (S2, "Next-month NDRE (2025 hold-out)", f"RF MAE {h['ndre_rf']:.4f} vs persistence {h['ndre_persist']:.4f}\n"
                                                f"+ gauge features: {h['ndre_rf_gauge']:.4f} (no gain)"),
        (FUSE, "Fusion → YLD classifier (RF)", f"κ {h['k_base']:.2f} → {h['k_fused']:.2f} · at-risk recall "
                                               f"{h['r_base']:.2f} → {h['r_fused']:.2f}\n"
                                               f"no significant gain ({h['n_fused']} points, 5 spatial repeats)"),
    ]
    for k, (c, name, desc) in enumerate(results):
        yy = 0.832 - k * 0.074
        ax.add_patch(FancyBboxPatch((x1 + 0.012, yy - 0.058), 0.004, 0.058, boxstyle="square,pad=0", fc=c,
                                    ec="none", transform=ax.transAxes))
        ax.text(x1 + 0.024, yy, name, fontsize=10, fontweight="bold", color=INK, va="top", transform=ax.transAxes)
        ax.text(x1 + 0.024, yy - 0.021, desc, fontsize=8.6, color=INK2, va="top", linespacing=1.3,
                transform=ax.transAxes)
    ax.text(x1 + 0.012, 0.524, "YLD labels are proxies, not field diagnoses.", fontsize=8, color=MUTED,
            style="italic", transform=ax.transAxes)

    # Row 2: the merged pipeline in three lanes
    ax.text(0.015, 0.488, "One pipeline, three stages", fontsize=12, fontweight="bold", color=INK, va="top",
            transform=ax.transAxes)
    ax.text(0.205, 0.486, "python pipeline/run_pipeline.py  [--stage rainfall | sentinel | combined | animate]",
            fontsize=9, color=INK2, family="monospace", va="top", transform=ax.transAxes)

    bx, bw = 0.165, 0.128          # first box x, box width
    gap = (0.985 - bx - 6 * bw) / 5

    def col(i):
        return bx + i * (bw + gap)

    # Lane 1: rainfall
    y, lh = 0.335, 0.125
    lane(ax, y, lh, "1 · Rainfall", "rainfall/ → outputs/rainfall/", RAIN, RAIN_LIGHT)
    steps = [("WRD-SMS workbooks", "2 taluks, monthly\nmm, provisional"),
             ("Clean & audit", "gaps stay missing\nzeros kept, no imputation"),
             ("Calendar features", "lags 1–12, prior\n3/6-month sums"),
             ("RF / RBF-SVR", "expanding-window CV\n12-month hold-out"),
             ("Integration export", "gauge features per\nmonth (no look-ahead)")]
    for i, (t, b) in enumerate(steps):
        box(ax, col(i), y + 0.012, bw, lh - 0.024, t, b, edge=RAIN, title_color=RAIN)
        if i:
            arrow(ax, col(i - 1) + bw, y + lh / 2, col(i), y + lh / 2, color=RAIN)

    # Lane 2: Sentinel-2
    y2 = 0.185
    lane(ax, y2, lh, "2 · Sentinel-2", "sentinel2/ → outputs/sentinel2/<taluk>/", S2, S2_LIGHT)
    s2steps = [("1 Collect", "S2 L2A, S1, DEM,\nWorldCover, points"),
               ("2 Clean", "SCL mask, BOA offset\nmedian composites"),
               ("3 Measure", "15 vegetation\nindices"),
               ("4 Find", "arecanut map\nRF / SVM / AdaBoost"),
               ("5 Diagnose", "proxy YLD labels\nrisk on arecanut"),
               ("6 Track", "next-month NDRE\nforecast, ΔNDRE maps")]
    for i, (t, b) in enumerate(s2steps):
        box(ax, col(i), y2 + 0.012, bw, lh - 0.024, t, b, edge=S2, title_color="#13805a")
        if i:
            arrow(ax, col(i - 1) + bw, y2 + lh / 2, col(i), y2 + lh / 2, color=S2)

    # Lane 3: fusion
    y3 = 0.035
    lane(ax, y3, lh, "3 · Fusion", "pipeline/ → outputs/combined/sringeri/", FUSE, FUSE_LIGHT)
    fsteps = [("Monthly forecasts", "RF refit before each\nJan–Apr 2023/2024 month"),
              ("rain_cov features", "index × forecast\ncovariance (6 features)"),
              ("Paired spatial CV", "satellite-only vs\n+ rainfall, same folds"),
              ("Saved bundle", "both stages, predicts\nnew Sringeri points")]
    for i, (t, b) in enumerate(fsteps):
        box(ax, col(i), y3 + 0.012, bw, lh - 0.024, t, b, edge=FUSE, title_color="#b84a1d")
        if i:
            arrow(ax, col(i - 1) + bw, y3 + lh / 2, col(i), y3 + lh / 2, color=FUSE)
    box(ax, col(4), y3 + 0.012, 2 * bw + gap, lh - 0.024, "Deliverables",
        "maps (PNG 300 dpi) · tables · reports\nQGIS plugin layers · consolidated LaTeX report",
        face="white", edge=TEAL, title_color=TEAL)

    # Cross-lane links
    arrow(ax, col(4) + bw * 0.5, y + 0.012, col(5) + bw * 0.5, y2 + lh - 0.012, color=RAIN, ls="--", rad=0.15)
    ax.text(col(4) + bw * 1.05, y + 0.004, "gauge features,\norigin month only", fontsize=7.6, color=RAIN,
            va="top", transform=ax.transAxes)
    # Rainfall series -> monthly forecasts: routed down the left margin so it crosses no Sentinel-2 box.
    xm = col(0) - gap - 0.006
    ax.plot([col(0), xm, xm], [y + 0.035, y + 0.035, y3 + lh / 2], color=RAIN, lw=1.4, ls="--",
            transform=ax.transAxes)
    arrow(ax, xm, y3 + lh / 2, col(0), y3 + lh / 2, color=RAIN)
    ax.text(xm - 0.004, y2 + 0.022, "rainfall\nseries", fontsize=7.6, color=RAIN, ha="right", va="bottom",
            transform=ax.transAxes)
    arrow(ax, col(4) + bw * 0.5, y2 + 0.012, col(1) + bw * 0.6, y3 + lh - 0.012, color=S2, ls="--", rad=-0.08)
    ax.text(col(2) + bw * 0.2, y2 - 0.005, "monthly index histories + proxy labels", fontsize=7.6, color="#13805a",
            va="top", transform=ax.transAxes)

    DEST.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(DEST, dpi=150, facecolor=SURFACE)
    plt.close(fig)
    REPORT_COPY.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(DEST, REPORT_COPY)
    print(f"Wrote {DEST.relative_to(REPO)} and {REPORT_COPY.relative_to(REPO)}")


if __name__ == "__main__":
    main()
