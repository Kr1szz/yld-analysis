"""Month-by-month animations: NDVI, NDRE, false-colour (FCC), relative YLD decline and rainfall.

Monthly Sentinel-2 composites (SCL cloud-masked median, 40 m) are built with
:func:`s2yld.imagery.build_monthly_indices` and cached under ``data/imagery/<aoi>/monthly/``.
Each animation is a GIF of 900 x 720 px frames: a map on the left, legend on the right and a
monthly timeline strip (Jan 2018 - Dec 2025) at the bottom that highlights the current month, so the trend stays
readable through monsoon months that have no clear-sky imagery.

YLD "spread" is a proxy, not a diagnosis. For arecanut pixels, dNDRE = NDRE(month) - NDRE(same month
of 2018, the reference year: the first usable Sentinel-2 L2A year here). Each month it is turned into a robust z-score within the taluk, (dNDRE - median) / (1.4826 MAD),
so a taluk-wide weather shift cancels, and classified with the label thresholds of ``labels.py``:
Stressed z <= -0.5, Suspected decline z <= -1.5. A pixel is *persistent decline* while it has been Suspected
in at least half of its clear months within a rolling 24-month window ending that month (minimum three;
reported from the first month the window is full, December 2020;
``PERSIST_WINDOW_MONTHS``, the same rule as the monitor): the persistent share rises where decline repeats and
falls again where a garden records clear months without decline, and decline from years ago drops out.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

START, END = "2018-01-01", f"{C.LAST_MONTH}-01"   # every taluk; 2018 is the reference year
BASELINE_YEAR = 2018
PERSIST_WINDOW_MONTHS = 24   # persistence looks at the clear months of the last 24 calendar months (monitor too)


def persist_full_from() -> pd.Timestamp:
    """First month whose persistence window is full (Dec 2020 for the 2018 reference). Before it the window holds
    only a few clear months, so 3 Suspected among them is a much weaker test: persistence is not reported."""
    return pd.Timestamp(BASELINE_YEAR + 1, 1, 1) + pd.DateOffset(months=PERSIST_WINDOW_MONTHS - 1)
MIN_ARECA_PIXELS = 1000          # fewer valid arecanut pixels => the month has no decline map
PERSIST_MIN_MONTHS = 3
PERSIST_MIN_SHARE = 0.5
FRAME_MS, LAST_FRAME_MS = 700, 2200
DECLINE = {0: "No data", 1: "Healthy", 2: "Stressed", 3: "Suspected decline", 4: "Persistent decline"}
DECLINE_COLORS = {1: "#b9dcb9", 2: "#fab219", 3: "#d03b3b", 4: "#6b1414"}
CLOUD = "#d4d3ce"
INDEX_STYLE = {"NDVI": ("Greens", (0.2, 0.9)), "NDRE": ("Greens", (0.15, 0.65))}  # as maps.index_maps


# Preview (run(preview=True)): months whose composite is not on disk yet, drawn as "not downloaded yet"
PENDING: frozenset = frozenset()
PREVIEW_NOTE = ""


def pending_months(dates) -> frozenset:
    """Months with neither a readable NDVI composite nor a no-scenes marker: the download has not reached them
    (Sentinel-2 months download in parallel, so date order says nothing). A file still being written fails to
    read and counts as pending too, never as cloud."""
    import rasterio

    from .imagery import monthly_paths
    out = []
    for d in dates:
        p = monthly_paths(d.year, d.month)
        if p["empty"].exists():
            continue
        try:
            for k in ("NDVI", "NDRE", "FCC"):
                with rasterio.open(p[k]) as src:
                    src.read(1)
        except Exception:  # noqa: BLE001 - missing or partly written
            out.append(d)
    return frozenset(out)


def _no_data(d, text: str) -> str:
    return "Not downloaded yet\n(preview: download running)" if d in PENDING else text


def months(start: str | None = None, end: str = END) -> list[pd.Timestamp]:
    start = start or START
    return list(pd.date_range(start, end, freq="MS"))


# ----------------------------------------------------------------------------- monthly composites
def _inside_fn(taluk_utm):
    from rasterio.features import geometry_mask
    geoms = list(taluk_utm.geometry)

    def inside(meta):
        return geometry_mask(geoms, out_shape=meta["shape"], transform=meta["transform"], invert=True)
    return inside


def study_bounds() -> tuple[float, float, float, float]:
    """The plantation-map extent (taluk + sample points + buffer), so monthly and yearly maps align."""
    import rasterio
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        b = src.bounds
    return (b.left, b.bottom, b.right, b.top)


def _build_month(aoi: str, year: int, month: int, bounds, taluk_utm) -> dict:
    """One month in a worker process (retries transient network / SAS errors with backoff)."""
    import warnings
    warnings.filterwarnings("ignore")
    from .imagery import build_monthly_indices
    C.set_aoi(aoi)
    import time
    for attempt in range(4):
        try:
            return build_monthly_indices(year, month, bounds, _inside_fn(taluk_utm))
        except Exception as exc:
            if attempt == 3:
                return {"year": year, "month": month, "error": f"{exc!s:.200}"}
            time.sleep(20 * 2 ** attempt)   # 20, 40, 80 s: outages of the STAC API come in bursts
    raise AssertionError


def ensure_monthly(L_utm: dict, log=print, dates: list[pd.Timestamp] | None = None,
                   workers: int = 4) -> pd.DataFrame:
    """Build (or reuse) every monthly composite, ``workers`` months at a time; one status row per month.

    A month that still fails after three attempts is reported and left without files, so a rerun
    retries only that month.
    """
    from concurrent.futures import ProcessPoolExecutor, as_completed
    bounds, taluk, rows = study_bounds(), L_utm["taluk"][["geometry"]], []
    dates = dates or months()
    with ProcessPoolExecutor(max_workers=max(1, workers)) as ex:
        futs = {ex.submit(_build_month, C.AOI, d.year, d.month, bounds, taluk): d for d in dates}
        for f in as_completed(futs):
            d, r = futs[f], f.result()
            if "error" in r:
                log(f"  {d:%Y-%m}: FAILED ({r['error']})")
                continue
            rows.append({"date": d, "empty": r["empty"], "n_dates": r.get("n_dates", 0),
                         "valid_fraction": r.get("valid_fraction", 0.0)})
            log(f"  {d:%Y-%m}: " + ("no clear data" if r["empty"] else
                                    f"{r['n_dates']} dates, {100 * r['valid_fraction']:.0f}% clear"))
    return pd.DataFrame(rows, columns=["date", "empty", "n_dates", "valid_fraction"]).sort_values("date",
                                                                                                  ignore_index=True)


# ----------------------------------------------------------------------------- reading the monthly stack
@dataclass
class Grid:
    transform: object
    crs: object
    shape: tuple[int, int]

    @property
    def extent(self) -> list[float]:          # [left, right, bottom, top] for imshow
        h, w = self.shape
        t = self.transform
        return [t.c, t.c + t.a * w, t.f + t.e * h, t.f]

    @property
    def bounds(self) -> tuple[float, float, float, float]:   # (minx, miny, maxx, maxy) for draw_borders
        e = self.extent
        return (e[0], e[2], e[1], e[3])


def read_month(d: pd.Timestamp, kind: str):
    """(array, Grid) of a monthly raster, or None for a month without clear data. FCC is (3, H, W) reflectance."""
    import rasterio

    from .imagery import NODATA, monthly_paths
    p = monthly_paths(d.year, d.month)["FCC" if kind == "FCC" else kind]
    if d in PENDING or not p.exists():
        return None
    with rasterio.open(p) as src:
        arr = src.read().astype("float32")
        grid = Grid(src.transform, src.crs, (src.height, src.width))
    if kind == "FCC":
        arr[arr == NODATA] = np.nan
        return arr / C.QUANTIFICATION, grid
    return arr[0], grid


def arecanut_mask(grid: Grid) -> np.ndarray:
    """Arecanut pixels of the final plantation map, resampled (mode) to the monthly grid."""
    import rasterio
    from rasterio.warp import Resampling, reproject
    out = np.zeros(grid.shape, "uint8")
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        reproject(rasterio.band(src, 1), out, dst_transform=grid.transform, dst_crs=grid.crs,
                  resampling=Resampling.mode)
    return out == 1


# ----------------------------------------------------------------------------- YLD decline proxy
def robust_z(delta: np.ndarray, mask: np.ndarray, min_pixels: int = MIN_ARECA_PIXELS) -> np.ndarray | None:
    """(delta - median) / (1.4826 MAD) over ``mask`` & finite pixels; NaN elsewhere; None if too few pixels."""
    ok = mask & np.isfinite(delta)
    if ok.sum() < min_pixels:
        return None
    v = delta[ok]
    med = float(np.median(v))
    mad = 1.4826 * float(np.median(np.abs(v - med)))
    if not np.isfinite(mad) or mad <= 0:
        return None
    z = np.full(delta.shape, np.nan, "float32")
    z[ok] = (v - med) / mad
    return z


def classify_decline(z: np.ndarray) -> np.ndarray:
    """0 no data, 1 Healthy, 2 Stressed (z <= -0.5), 3 Suspected decline (z <= -1.5): labels.py thresholds."""
    cls = np.zeros(z.shape, "uint8")
    fin = np.isfinite(z)
    cls[fin] = 1
    cls[fin & (z <= C.Z_STRESSED)] = 2
    cls[fin & (z <= C.Z_SUSPECTED)] = 3
    return cls


class Persistence:
    """Per-pixel clear and Suspected months within a rolling window of ``window`` calendar months (the month
    itself and the ``window - 1`` before it); persistent = Suspected in >= half (min. 3) of the clear ones."""

    def __init__(self, shape, window: int | None = None):
        self.shape, self.window = shape, window or PERSIST_WINDOW_MONTHS
        self.hist: list[tuple[pd.Timestamp, np.ndarray, np.ndarray]] = []

    def update(self, d: pd.Timestamp, cls: np.ndarray | None) -> np.ndarray:
        if cls is not None:
            self.hist.append((d, cls > 0, cls == 3))
        start = d - pd.DateOffset(months=self.window - 1)
        self.hist = [h for h in self.hist if h[0] >= start]
        clear = np.zeros(self.shape, "uint16")
        suspected = np.zeros(self.shape, "uint16")
        for _, c, s in self.hist:
            clear += c
            suspected += s
        return (suspected >= PERSIST_MIN_MONTHS) & (suspected >= PERSIST_MIN_SHARE * clear)


CONTAM_NDVI = 0.5   # arecanut median NDVI below this: cloud the SCL mask missed (clear canopy is ~0.75 dry, >= 0.56 wet)


def cloud_missed(d: pd.Timestamp, areca: np.ndarray) -> float | None:
    """Arecanut median NDVI of month ``d`` when it is below CONTAM_NDVI (the composite is cloud-contaminated even
    after SCL masking: Sulya Jul/Aug 2019 read as 86 %/54 % clear with NDVI 0.15/0.01), else None."""
    r = read_month(d, "NDVI")
    v = r[0][areca] if r is not None and r[0].shape == areca.shape else np.array([])
    v = v[np.isfinite(v)]
    m = float(np.median(v)) if len(v) else None
    return m if m is not None and m < CONTAM_NDVI else None


def decline_frames(dates, areca: np.ndarray):
    """Yield (date, class map 0-4 or None, persistent mask, stats) for every month after the baseline year. A
    month whose composite or reference composite is cloud-contaminated (``cloud_missed``) gets no classes."""
    persist = None
    for d in dates:
        if d.year == BASELINE_YEAR:
            continue
        ref = pd.Timestamp(BASELINE_YEAR, d.month, 1)
        cur, base = read_month(d, "NDRE"), read_month(ref, "NDRE")
        contam = None
        if cur is not None and base is not None:
            bad = [(x, v) for x in (d, ref) if (v := cloud_missed(x, areca)) is not None]
            if bad:
                contam = "; ".join(f"cloud missed by SCL in {x:%Y-%m} (arecanut NDVI {v:.2f})" for x, v in bad)
                cur = None
        cls = None
        if cur is not None and base is not None:
            z = robust_z(cur[0] - base[0], areca)
            cls = classify_decline(z) if z is not None else None
        if persist is None:
            persist = Persistence(areca.shape)
        pers = persist.update(d, cls) & areca
        if d < persist_full_from():
            pers = np.zeros_like(pers)         # window still filling: monthly classes only
        out = None if cls is None else cls.copy()
        if out is not None:
            out[pers] = 4
        n_valid = int((cls > 0).sum()) if cls is not None else 0
        n_areca = int(areca.sum())
        stats = {"pct_stressed": 100 * float((cls == 2).sum()) / n_valid if n_valid else np.nan,
                 "pct_suspected": 100 * float((cls == 3).sum()) / n_valid if n_valid else np.nan,
                 "pct_persistent": 100 * float(pers.sum()) / n_areca if n_areca else np.nan,
                 "decline_valid_pixels": n_valid,
                 "decline_note": "" if cls is not None else "not downloaded yet" if (d in PENDING or ref in PENDING)
                 else contam if contam else (f"no {BASELINE_YEAR} reference" if base is None and cur is not None
                                             else "no clear data")}
        yield d, out, pers, stats


def write_decline(d: pd.Timestamp, cls: np.ndarray, grid: Grid) -> Path:
    import rasterio

    from .imagery import monthly_paths
    p = monthly_paths(d.year, d.month)["NDVI"].with_name(f"s2_{d.year}_{d.month:02d}_decline.tif")
    with rasterio.open(p, "w", driver="GTiff", height=cls.shape[0], width=cls.shape[1], count=1, dtype="uint8",
                       crs=grid.crs, transform=grid.transform, nodata=0, compress="deflate", tiled=True,
                       blockxsize=512, blockysize=512) as dst:
        dst.write(cls, 1)
        dst.update_tags(**{f"class_{k}": v for k, v in DECLINE.items()},
                        method=f"robust z of NDRE(month) - NDRE(same month {BASELINE_YEAR}) on arecanut pixels; "
                               "proxy only")
    return p


# ----------------------------------------------------------------------------- rainfall
def fill_gauge_gaps(gauge: pd.Series, era5: pd.Series) -> pd.DataFrame:
    """Gauge total where observed, else ERA5 (labelled); a gauge value is never replaced."""
    idx = gauge.index.union(era5.index)
    g, e = gauge.reindex(idx), era5.reindex(idx)
    mm = g.where(g.notna(), e)
    src = np.where(g.notna(), "gauge", np.where(e.notna(), "ERA5", "missing"))
    return pd.DataFrame({"rain_mm": mm, "rain_source": src}, index=idx)


def rainfall_series(dates) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Monthly taluk rainfall (gauge, ERA5-filled) and ERA5 cell values (date, lon, lat, mm)."""
    from .weather import require_rainfall_outputs
    gauge_p = C.OUT.parent / "rainfall" / "data" / "cleaned_rainfall.csv"
    require_rainfall_outputs(gauge_p)
    g = pd.read_csv(gauge_p, parse_dates=["date"])
    g = g[g.location.str.lower().eq(C.AOI)].set_index("date")["rainfall"]
    comp = pd.read_csv(C.TABLES / "monthly_rainfall_complete.csv", parse_dates=["date"]).set_index("date")["era5_mm"]
    series = fill_gauge_gaps(g, comp).reindex(pd.DatetimeIndex(dates))
    series["rain_source"] = series["rain_source"].fillna("missing")
    cells_p = C.RAW / f"era5_monthly_{C.AOI}.csv"
    cells = pd.DataFrame(columns=["date", "lon", "lat", "mm"])
    if cells_p.exists():
        e = pd.read_csv(cells_p, parse_dates=["date"])
        cells = (e.groupby(["date", "era5_lon", "era5_lat"], as_index=False)["era5_precip_mm"].mean()
                 .rename(columns={"era5_lon": "lon", "era5_lat": "lat", "era5_precip_mm": "mm"}))
    return series, cells


# ----------------------------------------------------------------------------- figure pieces
def frame_figure(title: str, subtitle: str):
    import matplotlib.pyplot as plt

    from . import style as S
    S.apply()
    fig = plt.figure(figsize=(9, 7.2), dpi=100)
    ax = fig.add_axes([0.02, 0.255, 0.65, 0.64])
    ax.set_axis_off()
    lax = fig.add_axes([0.70, 0.255, 0.28, 0.64])
    lax.set_axis_off()
    tax = fig.add_axes([0.11, 0.055, 0.865, 0.135])
    fig.text(0.02, 0.975, title, fontsize=15, weight="bold", color=S.INK, va="top")
    fig.text(0.02, 0.928, subtitle, fontsize=9.5, color=S.INK_2, va="top")
    if PREVIEW_NOTE:
        fig.text(0.70, 0.262, PREVIEW_NOTE.replace(": ", ":\n", 1), fontsize=8.5, color="#b5302f", va="bottom",
                 ha="left", weight="bold")     # bottom of the legend column: never over a title
    return fig, ax, lax, tax


def base_map(ax, L: dict, grid: Grid, no_data_fill: bool = True):
    """Neighbouring taluks faint; the taluk itself in cloud grey, so NaN pixels read as 'no clear data'."""
    from shapely.geometry import box
    ext = box(*grid.bounds)
    L["taluks"].clip(ext).plot(ax=ax, facecolor="#f3f2ee", edgecolor="none", zorder=0)
    if no_data_fill:
        L["taluk"].plot(ax=ax, facecolor=CLOUD, edgecolor="none", zorder=0.5)


def finish_map(ax, L: dict, grid: Grid):
    from . import maps as M
    M.draw_borders(ax, L, grid.bounds, label_taluks=False)
    M.add_north_arrow(ax)
    M.add_scalebar(ax)
    ax.set_aspect("equal")
    ax.set_axis_off()


def placeholder(ax, text: str):
    ax.text(0.5, 0.5, text, transform=ax.transAxes, ha="center", va="center", fontsize=13, color="#52514e",
            weight="bold", zorder=12, bbox=dict(boxstyle="round,pad=0.5", fc="white", ec="#c3c2b7", alpha=0.92))


def timeline(tax, dates, values, current, *, color, ylabel, kind="bar", colors=None, fmt="{:.0f}"):
    """Monthly strip: bars (or a line) with the current month highlighted; months without clear data marked 'x',
    months not downloaded yet (preview) shaded."""
    from . import style as S
    x = np.arange(len(dates))
    v = np.asarray(values, dtype=float)
    cur = list(dates).index(current) if current in list(dates) else None
    if kind == "bar":
        cols = list(colors) if colors is not None else [color] * len(x)
        alphas = [1.0 if i == cur else 0.35 for i in x]
        for i in x:
            if np.isfinite(v[i]):
                tax.bar(i, v[i], color=cols[i], alpha=alphas[i], width=0.8, edgecolor="none")
    else:
        tax.plot(x, v, color=color, linewidth=1.6, marker="o", markersize=3, alpha=0.8)
        if cur is not None and np.isfinite(v[cur]):
            tax.plot(cur, v[cur], marker="o", markersize=9, color=color, markeredgecolor="white", zorder=5)
    pend = np.array([d in PENDING for d in dates], bool)
    for i in np.flatnonzero(pend):
        tax.axvspan(i - 0.5, i + 0.5, color="#f2c9c0", alpha=0.7, lw=0, zorder=0)
    if pend.any():
        tax.text(1.0, 1.04, "shaded: not downloaded yet", transform=tax.transAxes, ha="right", va="bottom",
                 fontsize=7.5, color="#b5302f")
    miss = ~np.isfinite(v) & ~pend
    if miss.any():
        ylim = tax.get_ylim()
        y0 = ylim[0] if kind != "bar" else 0
        tax.scatter(x[miss], np.full(miss.sum(), y0), marker="x", s=14, color=S.MUTED, zorder=4, clip_on=False)
    if cur is not None:
        tax.axvline(cur, color=S.INK, linewidth=1, alpha=0.6, zorder=1)
        if np.isfinite(v[cur]):
            tax.annotate(fmt.format(v[cur]), (cur, v[cur]), xytext=(0, 6), textcoords="offset points",
                         ha="center", fontsize=8.5, weight="bold", color=S.INK)
    years = sorted({d.year for d in dates})
    ticks = [i for i, d in enumerate(dates) if d.month == 1]
    tax.set_xticks(ticks, [str(y) for y in years][:len(ticks)])
    tax.set_xticks(x, minor=True)
    tax.tick_params(axis="x", which="minor", length=2)
    tax.set_xlim(-0.7, len(x) - 0.3)
    tax.set_ylabel(ylabel, fontsize=8.5)
    tax.tick_params(labelsize=8)
    tax.grid(axis="x", visible=False)


def to_image(fig):
    from PIL import Image
    import matplotlib.pyplot as plt
    fig.canvas.draw()
    img = Image.fromarray(np.asarray(fig.canvas.buffer_rgba())[..., :3].copy())
    plt.close(fig)
    return img


def write_gif(frames: list, path: Path, frame_ms: int = FRAME_MS, last_ms: int = LAST_FRAME_MS,
              colors: int = 192) -> Path:
    """Animated GIF (looping); each frame gets its own adaptive palette, the last frame is held longer."""
    from PIL import Image
    if not frames:
        raise ValueError("no frames")
    path.parent.mkdir(parents=True, exist_ok=True)
    pal = [f.convert("RGB").quantize(colors=colors, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
           for f in frames]
    durations = [frame_ms] * (len(pal) - 1) + [last_ms]
    pal[0].save(path, save_all=True, append_images=pal[1:], duration=durations, loop=0, optimize=True,
                disposal=1)
    return path


def contact_sheet(frames: list, dates: list, path: Path, months_shown=(1, 4, 7, 10), cols: int = 4,
                  width: int = 450) -> Path:
    """Static grid of selected months (January, April, July, October by default) for reports."""
    from PIL import Image
    pick = [f for f, d in zip(frames, dates) if d.month in months_shown] or frames[:cols]
    h = round(frames[0].height * width / frames[0].width)
    rows = -(-len(pick) // cols)
    sheet = Image.new("RGB", (cols * width, rows * h), "white")
    for i, f in enumerate(pick):
        sheet.paste(f.convert("RGB").resize((width, h), Image.LANCZOS), ((i % cols) * width, (i // cols) * h))
    sheet.save(path)
    return path


def write_mp4(gif: Path) -> Path | None:
    """H.264 copy of a GIF when ffmpeg is available (smaller, and plays in slides)."""
    import shutil
    import subprocess
    if not shutil.which("ffmpeg"):
        return None
    out = gif.with_suffix(".mp4")
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(gif), "-movflags", "+faststart",
                        "-pix_fmt", "yuv420p", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", str(out)],
                       capture_output=True)
    return out if r.returncode == 0 else None


# ----------------------------------------------------------------------------- the five animations
def _legend(lax, handles, y=0.62, title=None):
    lax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0, y), alignment="left", fontsize=8.5,
               title=title, title_fontsize=9, frameon=False)


def _colorbar(fig, lax, mappable, label, y=0.88):
    cax = lax.inset_axes([0.04, y, 0.86, 0.05])
    fig.colorbar(mappable, cax=cax, orientation="horizontal", label=label)


def _cloud_handle(label="No clear-sky data (cloud)"):
    from matplotlib.patches import Patch
    return Patch(facecolor=CLOUD, edgecolor="none", label=label)


def _month(d) -> str:
    return d.strftime("%B %Y")


def render_index(kind: str, dates, L, grid: Grid, inside: np.ndarray, summary: pd.DataFrame) -> list:
    from . import maps as M
    cmap, (vmin, vmax) = INDEX_STYLE[kind]
    desc = {"NDVI": "greenness / canopy density", "NDRE": "red-edge chlorophyll (early YLD signal)"}[kind]
    frames = []
    for d in dates:
        fig, ax, lax, tax = frame_figure(f"{kind}, {C.TALUK_NAME} taluk: {_month(d)}",
                                         f"{desc}. Sentinel-2 monthly cloud-masked median, 40 m")
        base_map(ax, L, grid)
        r = read_month(d, kind)
        im = None
        if r is not None:
            arr = r[0].copy()
            arr[~inside] = np.nan
            im = ax.imshow(arr, extent=grid.extent, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest",
                           zorder=1)
        else:
            placeholder(ax, _no_data(d, "No clear-sky Sentinel-2 data\n(monsoon cloud)"))
        finish_map(ax, L, grid)
        if im is None:
            import matplotlib as mpl
            im = mpl.cm.ScalarMappable(norm=mpl.colors.Normalize(vmin, vmax), cmap=cmap)
        _colorbar(fig, lax, im, kind)
        _legend(lax, M.boundary_legend_handles() + [_cloud_handle()])
        timeline(tax, dates, summary[f"{kind.lower()}_areca_median"].to_numpy(), d, color="#157f3b",
                 ylabel=f"{kind} median\n(arecanut)", kind="line", fmt="{:.2f}")
        frames.append(to_image(fig))
    return frames


def fcc_limits(dates, inside: np.ndarray, sample: int = 200_000, seed: int = C.SEED) -> np.ndarray:
    """Per-band (2, 98) percentiles pooled over every clear month, so all frames share one stretch."""
    rng = np.random.default_rng(seed)
    vals = []
    for d in dates:
        r = read_month(d, "FCC")
        if r is None:
            continue
        px = r[0][:, inside].T
        px = px[np.isfinite(px).all(axis=1)]
        if len(px):
            vals.append(px[rng.choice(len(px), min(len(px), sample // 10), replace=False)])
    if not vals:
        return np.array([[0, 0.5]] * 3)
    v = np.concatenate(vals)
    return np.stack([np.percentile(v, 2, axis=0), np.percentile(v, 98, axis=0)], axis=1)


def render_fcc(dates, L, grid: Grid, inside: np.ndarray, summary: pd.DataFrame) -> list:
    from . import maps as M
    lim = fcc_limits(dates, inside)
    frames = []
    for d in dates:
        fig, ax, lax, tax = frame_figure(f"False colour (NIR, red, green), {C.TALUK_NAME}: {_month(d)}",
                                         "Sentinel-2 B8/B4/B3 monthly median; healthy canopy is bright red. "
                                         "One stretch for all months")
        base_map(ax, L, grid)
        r = read_month(d, "FCC")
        if r is not None:
            rgb = np.moveaxis(r[0], 0, -1)
            rgb = np.clip((rgb - lim[:, 0]) / (lim[:, 1] - lim[:, 0]), 0, 1) ** 0.85
            rgba = np.dstack([rgb, np.isfinite(rgb).all(axis=-1).astype("float32")])
            rgba[~np.isfinite(rgba)] = 0
            rgba[~inside, :3] = rgba[~inside, :3] * 0.45 + 0.55     # fade outside the taluk, as the FCC maps
            ax.imshow(rgba, extent=grid.extent, interpolation="nearest", zorder=1)
        else:
            placeholder(ax, _no_data(d, "No clear-sky Sentinel-2 data\n(monsoon cloud)"))
        finish_map(ax, L, grid)
        _legend(lax, M.boundary_legend_handles() + [_cloud_handle("Cloud / no data")], y=0.95)
        timeline(tax, dates, 100 * summary["valid_fraction"].to_numpy(), d, color="#3987e5",
                 ylabel="clear sky\n(% of taluk)")
        frames.append(to_image(fig))
    return frames


def render_decline(decl: list, dates_all, L, grid: Grid, inside: np.ndarray, areca: np.ndarray,
                   summary: pd.DataFrame) -> list:
    from matplotlib.colors import ListedColormap
    from matplotlib.patches import Patch

    from . import maps as M
    cmap = ListedColormap(["#00000000"] + [DECLINE_COLORS[k] for k in (1, 2, 3, 4)])
    frames = []
    dates = [d for d, *_ in decl]
    pct = summary.set_index("date").reindex(dates)
    for d, cls, pers, st in decl:
        fig, ax, lax, tax = frame_figure(f"YLD-like decline on arecanut, {C.TALUK_NAME}: {_month(d)}",
                                         f"Proxy: NDRE drop vs the same month of {BASELINE_YEAR}, relative to the taluk "
                                         "(robust z). Not a field diagnosis")
        base_map(ax, L, grid, no_data_fill=False)
        areca_bg = np.where(areca & inside, 1.0, np.nan)
        ax.imshow(areca_bg, extent=grid.extent, cmap=ListedColormap([CLOUD]), interpolation="nearest", zorder=0.8)
        if cls is not None:
            show = np.where(inside, cls, 0)
        else:
            show = np.where(pers & inside, 4, 0).astype("uint8")
            placeholder(ax, "Not downloaded yet\n(preview: download running)" if st["decline_note"] == "not downloaded yet"
                        else "No clear-sky data this month\n(persistent decline still shown)"
                        if st["decline_note"] == "no clear data"
                        else "Cloud the scene mask missed:\nmonth excluded (persistent\ndecline still shown)"
                        if st["decline_note"].startswith("cloud missed")
                        else f"No {BASELINE_YEAR} reference for this month")
        ax.imshow(np.ma.masked_equal(show, 0), extent=grid.extent, cmap=cmap, vmin=-0.5, vmax=4.5,
                  interpolation="nearest", zorder=1)
        finish_map(ax, L, grid)
        handles = [Patch(facecolor=DECLINE_COLORS[k], label=DECLINE[k]) for k in (4, 3, 2, 1)]
        handles.append(_cloud_handle("Arecanut, no clear data"))
        _legend(lax, handles, y=0.98, title="Arecanut pixels")
        _legend_note(lax, f"Persistent: Suspected in >= {int(PERSIST_MIN_SHARE * 100)}% of clear months "
                          f"in the last {PERSIST_WINDOW_MONTHS} months (min. {PERSIST_MIN_MONTHS}); "
                          f"from {persist_full_from():%b %Y}, the first full window")
        lax.add_artist(lax.legend_)
        lax.legend(handles=M.boundary_legend_handles(), loc="upper left", bbox_to_anchor=(0, 0.42), fontsize=8.5,
                   frameon=False)
        timeline(tax, dates, pct["pct_persistent"].to_numpy(), d, color=DECLINE_COLORS[4],
                 ylabel="persistent\n(% arecanut)", fmt="{:.1f}%")
        frames.append(to_image(fig))
    return frames


def _legend_note(lax, text):
    lax.text(0.0, 0.50, text, transform=lax.transAxes, fontsize=7.8, color="#52514e", va="top", wrap=True)


def render_rainfall(dates, L, grid: Grid, rain: pd.DataFrame, cells: pd.DataFrame) -> list:
    import matplotlib as mpl
    from matplotlib.patches import Patch
    from pyproj import Transformer

    from . import maps as M
    from . import style as S
    vmax = float(np.nanmax(rain["rain_mm"])) if rain["rain_mm"].notna().any() else 1.0
    norm, cmap = mpl.colors.Normalize(0, vmax), mpl.colormaps["Blues"]
    to_utm = Transformer.from_crs(C.WGS84, C.UTM, always_xy=True)
    b = grid.bounds
    frames = []
    for d in dates:
        mm, src = rain.loc[d, "rain_mm"], rain.loc[d, "rain_source"]
        fig, ax, lax, tax = frame_figure(f"Rainfall, {C.TALUK_NAME} taluk: {_month(d)}",
                                         "Monthly total: WRD-SMS gauge; ERA5 reanalysis where the gauge record "
                                         "has no value (before 2021, Apr-Dec 2023)")
        base_map(ax, L, grid, no_data_fill=False)
        face = cmap(norm(mm)) if np.isfinite(mm) else CLOUD
        L["taluk"].plot(ax=ax, facecolor=face, edgecolor="none", zorder=0.6, alpha=0.95)
        for _, c in cells[cells.date.eq(d)].iterrows():
            x, y = to_utm.transform(c.lon, c.lat)
            if b[0] <= x <= b[2] and b[1] <= y <= b[3]:
                ax.plot(x, y, marker="s", markersize=7, color="white", markeredgecolor=S.INK, zorder=7)
                ax.annotate(f"ERA5 {c.mm:.0f}", (x, y), xytext=(6, 4), textcoords="offset points", fontsize=8,
                            zorder=8, bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
        label = "no data" if not np.isfinite(mm) else f"{mm:,.0f} mm"
        how = {"gauge": "gauge (WRD-SMS)", "ERA5": "ERA5 (gauge gap)"}.get(src, "")
        ax.text(0.03, 0.95, label, transform=ax.transAxes, fontsize=20, weight="bold", color=S.INK, va="top",
                zorder=12, bbox=dict(boxstyle="round,pad=0.3", fc="white", ec="none", alpha=0.9))
        if how:
            ax.text(0.03, 0.84, how, transform=ax.transAxes, fontsize=9.5, color=S.INK_2, va="top", zorder=12,
                    bbox=dict(boxstyle="round,pad=0.25", fc="white", ec="none", alpha=0.9))
        finish_map(ax, L, grid)
        _colorbar(fig, lax, mpl.cm.ScalarMappable(norm=norm, cmap=cmap), "monthly rainfall (mm)")
        _legend(lax, M.boundary_legend_handles() + [
            Patch(facecolor=S.SERIES[0], label="gauge month"), Patch(facecolor=S.SERIES[1], label="ERA5-filled month")])
        colors = [S.SERIES[1] if s == "ERA5" else S.SERIES[0] for s in rain["rain_source"]]
        timeline(tax, dates, rain["rain_mm"].to_numpy(), d, color=S.SERIES[0], colors=colors, ylabel="mm / month",
                 fmt="{:,.0f}")
        frames.append(to_image(fig))
    return frames


# ----------------------------------------------------------------------------- entry point
def run(L_utm: dict, log=print, workers: int = 3, dates: list[pd.Timestamp] | None = None,
        download: bool = True, anim_dir: Path | None = None, table_dir: Path | None = None,
        only: tuple[str, ...] | None = None, preview: bool = False) -> dict:
    """Build the monthly composites (unless ``download=False``), the decline rasters, five GIFs and a summary.

    Outputs go to ``outputs/sentinel2/<aoi>/animations/`` and ``.../tables/monthly_raster_summary.csv`` unless
    ``anim_dir`` / ``table_dir`` are given; ``only`` restricts which GIFs are rendered.

    ``preview``: render from the cache while downloads run (no download, nothing written to the published
    folders, no decline rasters). Months not on disk yet are drawn as "not downloaded yet", never as cloud;
    GIFs and the summary go to ``animations_preview/``. Persistence in a preview counts only the months present.
    """
    global PENDING, PREVIEW_NOTE
    if preview:
        dates0 = dates or months()
        refs = {pd.Timestamp(BASELINE_YEAR, d.month, 1) for d in dates0}
        PENDING = pending_months(sorted(set(dates0) | refs))
        n = sum(d in PENDING for d in dates0)
        PREVIEW_NOTE = f"PREVIEW: {n} of {len(dates0)} months not downloaded yet"
        log(f"  preview: {len(dates0) - n} of {len(dates0)} months on disk")
        anim_dir = anim_dir or C.OUT / C.AOI / "animations_preview"
        table_dir = table_dir or anim_dir
        try:
            return run(L_utm, log, workers, dates0, False, anim_dir, table_dir, only, preview=False)
        finally:
            PENDING, PREVIEW_NOTE = frozenset(), ""
    dates = dates or months()
    status = ensure_monthly(L_utm, log, dates, workers) if download else None
    if download:
        # a month that failed to download must never be drawn as cloud: stop, so a rerun fetches only those
        refs = {pd.Timestamp(BASELINE_YEAR, d.month, 1) for d in dates}
        missing = sorted(pending_months(sorted(set(dates) | refs)))
        if missing:
            raise RuntimeError(f"{len(missing)} monthly composites failed to download "
                               f"({', '.join(f'{d:%Y-%m}' for d in missing)}); rerun the step to fetch them")
    first = next((r for d in dates if (r := read_month(d, "NDVI")) is not None), None)
    if first is None:
        raise RuntimeError(f"No monthly composites for {C.AOI}; run with download=True")
    grid = first[1]
    inside = _inside_fn(L_utm["taluk"])({"shape": grid.shape, "transform": grid.transform})
    areca = arecanut_mask(grid) & inside
    rain, cells = rainfall_series(dates)

    rows = []
    for d in dates:
        row = {"date": d}
        for kind in ("NDVI", "NDRE"):
            r = read_month(d, kind)
            v = r[0][areca] if r is not None else np.array([])
            v = v[np.isfinite(v)]
            row[f"{kind.lower()}_areca_median"] = float(np.median(v)) if len(v) else np.nan
        r = read_month(d, "NDVI")
        row["valid_fraction"] = float(np.isfinite(r[0][inside]).mean()) if r is not None else 0.0
        row.update(rain.loc[d, ["rain_mm", "rain_source"]].to_dict())
        rows.append(row)
    summary = pd.DataFrame(rows)

    decl = []
    for d, cls, pers, st in decline_frames(dates, areca):
        if cls is not None and not PREVIEW_NOTE:     # a preview never overwrites the cached decline rasters
            write_decline(d, cls, grid)
        decl.append((d, cls, pers, st))
    dstats = pd.DataFrame([{"date": d, **st} for d, _, _, st in decl])
    summary = summary.merge(dstats, on="date", how="left")
    summary.insert(1, "clear_data", summary["valid_fraction"] >= 0.05)
    if status is not None and len(status):
        summary = summary.merge(status[["date", "n_dates"]], on="date", how="left")

    out = anim_dir or C.OUT / C.AOI / "animations"
    gifs = {}
    decl_dates = [d for d, *_ in decl]
    for name, render in (("ndvi", lambda: render_index("NDVI", dates, L_utm, grid, inside, summary)),
                         ("ndre", lambda: render_index("NDRE", dates, L_utm, grid, inside, summary)),
                         ("fcc", lambda: render_fcc(dates, L_utm, grid, inside, summary)),
                         ("yld_spread", lambda: render_decline(decl, dates, L_utm, grid, inside, areca, summary)),
                         ("rainfall", lambda: render_rainfall(dates, L_utm, grid, rain, cells))):
        if only and name not in only:
            continue
        frames = render()
        gifs[name] = write_gif(frames, out / f"{name}.gif", colors=112 if name == "fcc" else 192)
        write_mp4(gifs[name])
        contact_sheet(frames, decl_dates if name == "yld_spread" else dates, out / f"{name}_sheet.png")
        log(f"  {name}: {len(frames)} frames, {gifs[name].stat().st_size / 1e6:.1f} MB")
    table_dir = table_dir or C.TABLES
    table_dir.mkdir(parents=True, exist_ok=True)
    summary_p = table_dir / "monthly_raster_summary.csv"
    summary.assign(date=summary["date"].dt.strftime("%Y-%m-%d")).to_csv(summary_p, index=False,
                                                                        float_format="%.4f")
    return {"gifs": gifs, "summary": summary_p, "table": summary}
