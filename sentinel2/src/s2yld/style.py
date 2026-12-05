"""Shared matplotlib style: recessive chrome, thin marks, validated palette slots."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
MUTED = "#898781"
GRID = "#e1e0d9"
AXIS = "#c3c2b7"

# Categorical slots 1-3 (validated all-pairs in light mode) for the three model families.
MODEL_COLORS = {"RandomForest": "#2a78d6", "SVM": "#eb6834", "SVR": "#eb6834", "AdaBoost": "#1baf7a",
                "Logistic": "#8a63c9", "Persistence": MUTED}   # Logistic: the Phase F baseline (evaluation only)
MODEL_ORDER = ["RandomForest", "SVM", "SVR", "AdaBoost", "Logistic", "Persistence"]
SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]
BLUE_RAMP = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95", "#0d366b"]

# One fixed colour per sensor (multi-sensor extension), categorical slots in fixed order; validated with the
# dataviz palette validator on SURFACE (lightness, chroma, CVD and normal-vision separation pass; contrast < 3:1
# for aqua/yellow/magenta, so every sensor mark is direct-labelled or backed by a table). Rainfall is context,
# drawn in a neutral grey behind the sensor marks.
SENSOR_COLORS = {"S2": "#2a78d6", "S1": "#eb6834", "S3 SYN": "#1baf7a", "S3 LST": "#f2a600", "S3 LFR": "#ee7fac"}
SENSOR_ORDER = ["S2", "S1", "S3 SYN", "S3 LFR", "S3 LST"]
RAIN_CONTEXT = "#d6d5ce"
VARIANT_HATCH = {"baseline": "", "s1": "//", "s3opt": "\\\\", "lst": "..", "s1_lst": "xx", "all": "++",
                 "s2_only": "", "s1_only": "//", "s3opt_only": "\\\\"}

# Diverging: decline (red) <- gray -> gain (blue)
DIVERGING = LinearSegmentedColormap.from_list("decline_gain", ["#b5302f", "#e34948", "#f0efec", "#3987e5", "#1c5cab"])
SEQ_BLUE = LinearSegmentedColormap.from_list("seq_blue", BLUE_RAMP)
RISK = LinearSegmentedColormap.from_list("risk", ["#fbe3d9", "#f3a98a", "#eb6834", "#b5302f", "#7a1d1d"])


def apply() -> None:
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": AXIS, "axes.labelcolor": INK_2, "axes.titlecolor": INK,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.labelsize": 10, "axes.spines.top": False, "axes.spines.right": False,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "grid.linestyle": "-",
        "axes.axisbelow": True, "xtick.color": MUTED, "ytick.color": MUTED,
        "xtick.labelcolor": INK_2, "ytick.labelcolor": INK_2, "xtick.labelsize": 9, "ytick.labelsize": 9,
        "legend.frameon": False, "legend.fontsize": 9, "lines.linewidth": 2,
        "font.family": "sans-serif", "font.size": 10, "figure.dpi": 110, "savefig.dpi": 300,
        "savefig.bbox": "tight", "text.color": INK,
    })


def note(fig, text: str) -> None:
    fig.text(0.01, -0.01, text, fontsize=8, color=MUTED, ha="left", va="top")
