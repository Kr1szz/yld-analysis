"""Methodology flowchart for the papers and reports (vector PDF + PNG preview).

    .venv/bin/python docs/figures/make_methodology.py  ->  docs/figures/methodology_flowchart.png (README)

Three columns (plantation mapping, YLD risk and decline, rainfall and fusion) below shared inputs and
pre-processing. Connectors run straight down a column or straight across a row, so no line crosses a
box. Shapes: slanted = data input, white = process, dashed = validation, tinted = product.
Same palette and type as make_overview.py.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Polygon

OUT = Path(__file__).resolve().parent
plt.rcParams.update({"font.family": "Liberation Sans", "pdf.fonttype": 42})

INK, MUTED, RULE = "#1f2933", "#52606d", "#9aa5b1"
COL = {  # edge, tint
    "plant": ("#2f855a", "#e6f4ec"),
    "yld": ("#6b46c1", "#efeafa"),
    "rain": ("#2b6cb0", "#e8f0fa"),
    "fus": ("#c05621", "#fcefe5"),
    "shared": ("#3e4c59", "#eef1f4"),
}

W, H = 7.16, 5.30
XC = [1.27, 3.58, 5.89]          # column centres
BW = 2.02                        # box width
BH = 0.44                        # box height
PITCH = 0.585
Y0 = H - 0.62                    # first row centre


def ry(r):
    return Y0 - r * PITCH


def span(c0, c1):
    """x-centre and width of a box spanning columns c0..c1."""
    left, right = XC[c0] - BW / 2, XC[c1] + BW / 2
    return (left + right) / 2, right - left


def node(ax, r, c0, c1, title, body, kind="process", key="shared"):
    x, w = span(c0, c1)
    y = ry(r)
    edge, tint = COL[key]
    if kind == "input":
        s = 0.07
        pts = [(x - w / 2 + s, y + BH / 2), (x + w / 2 + s, y + BH / 2),
               (x + w / 2 - s, y - BH / 2), (x - w / 2 - s, y - BH / 2)]
        ax.add_patch(Polygon(pts, closed=True, fc="#f4f5f7", ec=MUTED, lw=0.7, zorder=3))
    else:
        ax.add_patch(FancyBboxPatch((x - w / 2, y - BH / 2), w, BH, boxstyle="round,pad=0,rounding_size=0.05",
                                    fc=tint if kind == "product" else "white", ec=edge,
                                    lw=1.1 if kind == "product" else 0.85,
                                    ls=(0, (3, 1.6)) if kind == "check" else "-", zorder=3))
    ax.text(x, y + BH / 2 - 0.135, title, ha="center", va="baseline", fontsize=6.5,
            fontweight="bold", color=INK, zorder=4)
    ax.text(x, y + BH / 2 - 0.18, body, ha="center", va="top", fontsize=5.5, color=MUTED,
            zorder=4, linespacing=1.15)


def down(ax, c, r0, r1, key="shared", x=None, label=None):
    x = XC[c] if x is None else x
    ax.add_patch(FancyArrowPatch((x, ry(r0) - BH / 2), (x, ry(r1) + BH / 2), arrowstyle="-|>",
                                 mutation_scale=6, lw=0.8, color=COL[key][0], zorder=2,
                                 shrinkA=0, shrinkB=0.5))
    if label:
        ax.text(x + 0.04, (ry(r0) + ry(r1)) / 2, label, fontsize=5.1, style="italic", color=MUTED,
                ha="left", va="center")


def across(ax, r, x0, x1, key="shared", label=None):
    y = ry(r)
    ax.add_patch(FancyArrowPatch((x0, y), (x1, y), arrowstyle="-|>", mutation_scale=6, lw=0.8,
                                 color=COL[key][0], zorder=2, shrinkA=0, shrinkB=0.5))
    if label:
        ax.text((x0 + x1) / 2, y + 0.035, label, fontsize=5.1, style="italic", color=MUTED,
                ha="center", va="bottom")


def main():
    OUT.mkdir(exist_ok=True)
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")

    for c, (name, key) in enumerate([("PLANTATION MAPPING", "plant"), ("YLD RISK AND DECLINE", "yld"),
                                     ("RAINFALL AND FUSION", "rain")]):
        ax.text(XC[c], H - 0.10, name, ha="center", va="top", fontsize=6.3, fontweight="bold",
                color=COL[key][0])
    ax.plot([XC[0] - BW / 2, XC[2] + BW / 2], [H - 0.27, H - 0.27], color=RULE, lw=0.5)

    B = BW / 2
    # row 0: inputs
    node(ax, 0, 0, 0, "Sentinel-2 L2A, 2018–2026", "+ Sentinel-1, Sentinel-3,\nDEM, WorldCover", "input")
    node(ax, 0, 1, 1, "100 GEE sample points", "2,624 point-months (2023–2025),\nERA5 daily weather", "input")
    node(ax, 0, 2, 2, "Rainfall records", "WRD-SMS gauges 2021–2026,\nCHIRPS v3 1991–2026", "input")
    # rows 1–2: shared satellite pre-processing; rainfall preparation
    node(ax, 1, 0, 1, "Pre-processing",
         "SCL cloud, shadow and cirrus mask;  offset ρ = (DN − 1000)/10⁴;\n"
         "dry-season (Jan–Apr) and monthly medians;  calibration against GEE values")
    node(ax, 1, 2, 2, "Gauge cleaning", "gaps kept missing;\ncalendar-aligned lags and sums", key="rain")
    node(ax, 2, 0, 1, "Spectral indices",
         "15 indices: NDVI, NDRE, CIre, MTCI, IRECI, PSRI, NDMI, MSI, …\n"
         "sampled at the points; per pixel on the composites")
    node(ax, 2, 2, 2, "Rainfall forecasting", "RF, RBF-SVR; expanding-window CV;\n12-month chronological hold-out",
         kind="check", key="rain")
    for c in (0, 1):
        down(ax, c, 0, 1)
        down(ax, c, 1, 2)
    down(ax, 2, 0, 1, "rain")
    down(ax, 2, 1, 2, "rain")

    # row 3: column-specific first steps
    node(ax, 3, 0, 0, "Weak labels", "WorldCover tree cover, valley\nposition, slope, NDVI rules", key="plant")
    node(ax, 3, 1, 1, "Weather adjustment", "NDRE ~ month + ERA5 weather (OLS);\nresidual change 2023 → 2025", key="yld")
    node(ax, 3, 2, 2, "Rolling forecasts", "refit before each Jan–Apr month\nof 2023–2024, earlier data only", key="fus")
    down(ax, 0, 2, 3, "plant")
    down(ax, 1, 2, 3, "yld")
    down(ax, 2, 2, 3, "fus")

    # row 4
    node(ax, 4, 0, 0, "Classifiers", "RF, calibrated SVM, AdaBoost;\nterrain inputs excluded", key="plant")
    node(ax, 4, 1, 1, "Proxy YLD labels", "z ≤ −0.5 Stressed, z ≤ −1.5 Suspected;\nNDMI drought check", key="yld")
    node(ax, 4, 2, 2, "Fusion features", "rain_cov: covariance of NDRE,\nNDMI, NDVI with forecasts", key="fus")
    down(ax, 0, 3, 4, "plant")
    down(ax, 1, 3, 4, "yld")
    down(ax, 2, 3, 4, "fus")

    # row 5: validation
    node(ax, 5, 0, 0, "Spatial validation", "GroupKFold over 1 km blocks;\nagreement with weak labels (κ)",
         "check", "plant")
    node(ax, 5, 1, 1, "Risk classifiers", "RF, SVM, AdaBoost; 15 k-means blocks,\n5 folds × 5 distinct repeats",
         "check", "yld")
    node(ax, 5, 2, 2, "Paired comparison", "same points, folds and grids; bootstrap,\nMcNemar, shuffled-rain control",
         "check", "fus")
    down(ax, 0, 4, 5, "plant")
    down(ax, 1, 4, 5, "yld")
    down(ax, 2, 4, 5, "fus")
    across(ax, 5, XC[1] + B, XC[2] - B, "yld")

    # row 6: products
    node(ax, 6, 0, 0, "Arecanut map", "high / moderate / low confidence;\nacreage, stratified sample",
         "product", "plant")
    node(ax, 6, 1, 1, "Decline layer", "monthly robust z of ΔNDRE vs 2018;\npersistent: ≥ ½ of clear months in 24",
         key="yld")
    node(ax, 6, 2, 2, "Association tests", "CHIRPS monsoon vs decline;\nBenjamini–Hochberg FDR",
         "check", "rain")
    down(ax, 0, 5, 6, "plant")
    across(ax, 6, XC[0] + B, XC[1] - B, "plant", "mask")
    across(ax, 6, XC[1] + B, XC[2] - B, "yld", "yearly")
    down(ax, 1, 5, 6, "yld", label="same z thresholds")

    # row 7: final products
    node(ax, 7, 0, 0, "Risk-priority map", "Random Forest risk on arecanut,\nwithin-taluk percentile ranks",
         "product", "yld")
    node(ax, 7, 1, 1, "Monthly monitor", "garden units ranked by persistent\nshare; georeferenced visit lists",
         "product", "yld")
    node(ax, 7, 2, 2, "Field verification", "visit lists → confirmed labels\n→ retrain (--yld-labels-file)",
         "check", "shared")
    down(ax, 1, 6, 7, "yld")
    down(ax, 0, 6, 7, "plant", label="RF risk model")
    across(ax, 7, XC[1] + B, XC[2] - B, "yld")

    # legend
    ly = 0.13
    items = [("input", "Data input"), ("process", "Process"), ("check", "Validation / test"), ("product", "Product")]
    x = XC[0] - BW / 2
    for kind, label in items:
        if kind == "input":
            ax.add_patch(Polygon([(x + 0.04, ly + 0.06), (x + 0.26, ly + 0.06), (x + 0.22, ly - 0.06),
                                  (x, ly - 0.06)], fc="#f4f5f7", ec=MUTED, lw=0.7))
        else:
            ax.add_patch(FancyBboxPatch((x, ly - 0.06), 0.26, 0.12, boxstyle="round,pad=0,rounding_size=0.03",
                                        fc=COL["shared"][1] if kind == "product" else "white", ec=COL["shared"][0],
                                        lw=0.8, ls=(0, (3, 1.6)) if kind == "check" else "-"))
        ax.text(x + 0.33, ly, label, fontsize=5.6, color=MUTED, va="center")
        x += 1.25

    fig.savefig(OUT / "methodology_flowchart.png", dpi=300)
    print("wrote", OUT / "methodology_flowchart.png")


if __name__ == "__main__":
    main()
