"""System architecture figure for the papers (vector PDF + PNG preview).

    .venv/bin/python docs/figures/make_system_overview.py  ->  docs/figures/system_overview.png (README)

Grid layout: three lanes (rainfall, fusion and tests, Sentinel-2) x five stages, connectors only
horizontal within a lane or vertical within a column, so no line crosses a box. No result numbers:
those live in the tables and cannot go stale here.
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).resolve().parent

plt.rcParams.update({"font.family": "Liberation Sans", "pdf.fonttype": 42, "svg.fonttype": "none"})

INK, MUTED, RULE = "#1f2933", "#52606d", "#9aa5b1"
LANES = {  # name: (edge colour, fill)
    "rain": ("#2b6cb0", "#eef4fb"),
    "fusion": ("#c05621", "#fdf2ea"),
    "s2": ("#2f855a", "#edf7f1"),
}

W, H = 7.16, 3.22                    # IEEE \textwidth; scales to the Elsevier text width
LEFT, COLW, GAP = 0.98, 1.17, 0.07    # lane-label column, box column, gap between boxes
BOXW = COLW - 2 * GAP
ROWS = {"rain": 2.43, "fusion": 1.45, "s2": 0.47}   # box centre y
BOXH = 0.62


def cx(col):
    return LEFT + col * COLW + COLW / 2


def box(ax, lane, col, title, body):
    edge, fill = LANES[lane]
    x, y = cx(col) - BOXW / 2, ROWS[lane] - BOXH / 2
    ax.add_patch(FancyBboxPatch((x, y), BOXW, BOXH, boxstyle="round,pad=0,rounding_size=0.06",
                                fc="white", ec=edge, lw=0.9, zorder=3))
    ax.text(cx(col), y + BOXH - 0.155, title, ha="center", va="baseline", fontsize=6.6,
            fontweight="bold", color=INK, zorder=4, linespacing=1.05)
    ax.text(cx(col), y + BOXH - 0.225, body, ha="center", va="top",
            fontsize=5.7, color=MUTED, zorder=4, linespacing=1.18)


def harrow(ax, lane, c0, c1):
    y = ROWS[lane]
    ax.add_patch(FancyArrowPatch((cx(c0) + BOXW / 2, y), (cx(c1) - BOXW / 2, y), arrowstyle="-|>",
                                 mutation_scale=6, lw=0.8, color=LANES[lane][0], zorder=2,
                                 shrinkA=0, shrinkB=0))


def varrow(ax, col, src, dst, label, side="right"):
    y0 = ROWS[src] + (-1 if ROWS[src] > ROWS[dst] else 1) * BOXH / 2
    y1 = ROWS[dst] + (1 if ROWS[src] > ROWS[dst] else -1) * BOXH / 2
    ax.add_patch(FancyArrowPatch((cx(col), y0), (cx(col), y1), arrowstyle="-|>", mutation_scale=6,
                                 lw=0.8, color=LANES[src][0], zorder=2, shrinkA=0, shrinkB=0))
    dx = 0.05 if side == "right" else -0.05
    ax.text(cx(col) + dx, (y0 + y1) / 2, label, ha="left" if side == "right" else "right",
            va="center", fontsize=5.4, style="italic", color=MUTED, linespacing=1.1)


def lane(ax, key, title, sub):
    edge, fill = LANES[key]
    y = ROWS[key]
    ax.add_patch(FancyBboxPatch((0.06, y - BOXH / 2 - 0.10), W - 0.12, BOXH + 0.20,
                                boxstyle="round,pad=0,rounding_size=0.08", fc=fill, ec="none", zorder=0))
    ax.add_patch(plt.Rectangle((0.06, y - BOXH / 2 - 0.10), 0.045, BOXH + 0.20, fc=edge, ec="none", zorder=1))
    ax.text(0.18, y + 0.10, title, ha="left", va="center", fontsize=7.4, fontweight="bold", color=INK)
    ax.text(0.18, y - 0.13, sub, ha="left", va="center", fontsize=5.6, color=MUTED, linespacing=1.15)


def main():
    OUT.mkdir(exist_ok=True)
    fig = plt.figure(figsize=(W, H))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")

    # stage headers
    for col, name in enumerate(["Data", "Preparation", "Modelling", "Evaluation", "Monitoring, tests"]):
        ax.text(cx(col), H - 0.07, name.upper(), ha="center", va="top", fontsize=6.0,
                fontweight="bold", color=MUTED)
    ax.plot([LEFT + GAP, W - 0.06], [H - 0.23, H - 0.23], color=RULE, lw=0.5)

    lane(ax, "rain", "Rainfall", "Sringeri, Sulya\n2021–2026")
    lane(ax, "fusion", "Fusion and\ntests", "does rainfall add\ninformation?")
    lane(ax, "s2", "Sentinel-2", "four taluks\n2018–2026")

    # rainfall lane
    box(ax, "rain", 0, "Rain gauges", "WRD-SMS monthly\ntotals (KWRIS)")
    box(ax, "rain", 1, "Cleaning, features", "gaps kept missing\ncalendar-aligned lags,\n3- and 6-month sums")
    box(ax, "rain", 2, "Forecasting", "Random Forest, RBF-SVR\nexpanding-window CV")
    box(ax, "rain", 3, "Hold-out test", "last 12 months, in order\nvs seasonal-naive\nand persistence")
    for a in range(3):
        harrow(ax, "rain", a, a + 1)

    # fusion lane
    box(ax, "fusion", 2, "Rolling forecasts", "refit before each\nJan–Apr month,\nearlier data only")
    box(ax, "fusion", 3, "Fusion experiment", "rain_cov features; paired\nspatial CV, bootstrap,\nMcNemar, shuffled rain")
    box(ax, "fusion", 4, "Association tests", "CHIRPS monsoon vs\ndecline; 170 tests,\nBenjamini–Hochberg")
    harrow(ax, "fusion", 2, 3)

    # Sentinel-2 lane
    box(ax, "s2", 0, "Imagery and points", "Sentinel-2 L2A (+S1, S3)\nDEM, WorldCover\n100 GEE points, ERA5")
    box(ax, "s2", 1, "Composites, indices", "SCL cloud mask, offset\nseasonal and monthly\nmedians; 15 indices")
    box(ax, "s2", 2, "Plantation map", "weak labels; RF, SVM,\nAdaBoost; confidence\ngrades, acreage")
    box(ax, "s2", 3, "YLD risk", "weather-adjusted ΔNDRE\nproxy labels; blocked\nspatial CV")
    box(ax, "s2", 4, "Decline monitor", "monthly robust z;\npersistent decline;\nranked garden visits")
    for a in range(4):
        harrow(ax, "s2", a, a + 1)

    varrow(ax, 2, "rain", "fusion", "forecasts")
    varrow(ax, 3, "s2", "fusion", "labels,\nindex histories")
    varrow(ax, 4, "s2", "fusion", "yearly decline")

    fig.savefig(OUT / "system_overview.png", dpi=300)
    print("wrote", OUT / "system_overview.png")


if __name__ == "__main__":
    main()
