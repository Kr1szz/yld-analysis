#!/usr/bin/env python3
"""Figures for the report chapter "Four Taluks, 2018-2026", drawn from the pipeline outputs.

    sentinel2/.venv/bin/python docs/report/make_four_taluk_figures.py

Writes into docs/report/figures/:
  four_decline_timeseries.png   persistent YLD-like decline, % of arecanut, Dec 2020 - Nov 2026, four taluks
  four_landcover.jpg            the four final land-cover maps, 2 x 2
  four_monitor_sringeri.jpg     November 2026 monitor status map, Sringeri
  four_ndre_trend_sringeri.jpg  per-pixel NDRE trend 2018-2026 on arecanut, Sringeri
  four_rain_yearly_sringeri.png yearly YLD-like index against monsoon rainfall, Sringeri
  four_s1_monsoon_fcc_sringeri.jpg, four_s3_fcc_sringeri.jpg   Sentinel-1 and Sentinel-3 false colour, Sringeri
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
OUT = REPO / "outputs"
DEST = Path(__file__).resolve().parent / "figures"
TALUKS = [("sringeri", "Sringeri"), ("sulya", "Sulya"), ("koppa", "Koppa"), ("thirthahalli", "Tirthahalli")]
# categorical slots 1-4 of the validated reference palette (fixed order, one hue per taluk)
COLOURS = ["#257de0", "#f47230", "#00b894", "#f2a600"]
TEXT, MUTED, GRID = "#1F2A3C", "#5A6577", "#E1E5EC"


def decline_timeseries() -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.2), dpi=200)
    ends = []
    for (key, name), c in zip(TALUKS, COLOURS):
        d = pd.read_csv(OUT / "sentinel2" / key / "tables" / "monthly_raster_summary.csv", parse_dates=["date"])
        s = d.set_index("date").pct_persistent.loc["2020-12-01":]
        s = s.asfreq("MS")                      # months without a clear composite stay as gaps
        ax.plot(s.index, s.values, color=c, lw=2, solid_capstyle="round", label=name)
        last = s.dropna()
        ends.append((last.values[-1], name, last.index[-1]))
    # direct labels at the right end, at least 0.2 percentage points apart so they do not overlap
    ends.sort()
    placed = []
    for v, name, x in ends:
        y = max([v] + [p + 0.2 for p in placed])
        placed.append(y)
        ax.annotate(f"{name} {v:.1f}%", xy=(x, v), xytext=(x + pd.Timedelta(days=25), y), va="center",
                    fontsize=9, color=TEXT, arrowprops=dict(arrowstyle="-", color="#9AA3B2", lw=0.6))
    ax.set_ylabel("Persistent decline, % of arecanut", color=TEXT, fontsize=10)
    ax.set_ylim(0, 5)
    ax.grid(axis="y", color=GRID, lw=0.8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color("#9AA3B2")
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.legend(loc="upper left", frameon=False, fontsize=9, ncol=4)
    ax.set_xlim(pd.Timestamp("2020-11-01"), pd.Timestamp("2027-06-01"))
    fig.tight_layout()
    out = DEST / "four_decline_timeseries.png"
    fig.savefig(out)
    plt.close(fig)
    return out


def landcover_grid() -> Path:
    tiles = [Image.open(OUT / "sentinel2" / k / "maps" / "map_11_landcover_final.png").convert("RGB") for k, _ in TALUKS]
    w = 1200
    tiles = [t.resize((w, round(t.height * w / t.width))) for t in tiles]
    rows = [max(tiles[0].height, tiles[1].height), max(tiles[2].height, tiles[3].height)]   # each row its own height
    sheet = Image.new("RGB", (2 * w + 20, sum(rows) + 20), "white")
    for i, t in enumerate(tiles):
        sheet.paste(t, ((i % 2) * (w + 20), 0 if i < 2 else rows[0] + 20))
    out = DEST / "four_landcover.jpg"
    sheet.save(out, quality=88)
    return out


def jpg(src: Path, name: str, width: int = 2400) -> Path:
    im = Image.open(src).convert("RGB")
    if im.width > width:
        im = im.resize((width, round(im.height * width / im.width)))
    out = DEST / name
    im.save(out, quality=88)
    return out


def main() -> None:
    DEST.mkdir(exist_ok=True)
    made = [decline_timeseries(), landcover_grid(),
            jpg(OUT / "monitoring" / "sringeri" / "2026-11" / "maps" / "map_25_monitor_status.png", "four_monitor_sringeri.jpg"),
            jpg(OUT / "rain_yld" / "sringeri" / "maps" / "map_ndre_trend_2018_2026.png", "four_ndre_trend_sringeri.jpg"),
            jpg(OUT / "sentinel1" / "sringeri" / "maps" / "s1_map_02_fcc_monsoon_3yr.png", "four_s1_monsoon_fcc_sringeri.jpg"),
            jpg(OUT / "sentinel3" / "sringeri" / "maps" / "s3_map_02_fcc_3yr.png", "four_s3_fcc_sringeri.jpg")]
    src = OUT / "rain_yld" / "sringeri" / "figures" / "yearly_index_vs_rain.png"
    (DEST / "four_rain_yearly_sringeri.png").write_bytes(src.read_bytes())
    made.append(DEST / "four_rain_yearly_sringeri.png")
    for p in made:
        print(p.relative_to(REPO))


if __name__ == "__main__":
    main()
