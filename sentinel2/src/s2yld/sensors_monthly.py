"""Monthly imagery from all three sensors, monsoon included: Sentinel-2 | Sentinel-1 | Sentinel-3 side by side.

Why this exists: the multi-sensor stage built Sentinel-1 and Sentinel-3 as *seasonal* composites (dry, monsoon,
post-monsoon: three a year), while Sentinel-2 has monthly composites for the animations. That hides the main
reason to use radar here: in June-September Sentinel-2 sees almost nothing through the monsoon cloud, while
Sentinel-1 (C-band radar) images every month regardless of cloud. Sentinel-3 is optical too, but it passes daily
(two satellites), so a month offers ~60 chances of a clear 300 m cell instead of ~6 for Sentinel-2.

Products (cached, resumable):
- Sentinel-1 RTC monthly median (linear median, then dB; VV, VH, VH/VV, RVI), descending passes, 40 m (the
  Sentinel-2 animation grid): ``data/imagery/<aoi>/monthly_s1/s1_<YYYY>_<MM>.tif``.
- Sentinel-3 SYN monthly median of the clearest ``S3_MONTHLY_SCENES`` scenes, 300 m:
  ``data/imagery/<aoi>/s3_syn_<YYYY>_m<MM>.tif``.
- Sentinel-2: the existing monthly composites (``monthly/``), plus the monsoon-recovered ones when built.

Sentinel-3 monthly is opt-in (``S3_MONTHLY``): at ~2.5 MB/s each month costs ~40 min per taluk, so by default
Sentinel-3 stays seasonal (``s3.py``) and the monthly products show Sentinel-2 and Sentinel-1.

Outputs: ``outputs/comparison/<aoi>/animation/monthly_s2_s1.gif`` (``monthly_s2_s1_s3.gif`` with S3_MONTHLY;
+ mp4 and a contact sheet),
``tables/monthly_sensor_coverage.csv``, ``figures/monthly_sensor_coverage.png`` and ``report_monthly_sensors.md``.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C

S1_MONTHLY_RES = 40          # m; the Sentinel-2 animation grid
S3_MONTHLY_SCENES = 8        # clearest SYN scenes per month (each read costs ~30 s)
S3_MONTHLY = False           # monthly Sentinel-3 (opt-in; seasonal S3 composites are built by step s3)
SENSORS = ("Sentinel-2", "Sentinel-1", "Sentinel-3")
SENSOR_COLORS = {"Sentinel-2": "#2a78d6", "Sentinel-1": "#eb6834", "Sentinel-3": "#1baf7a"}


def monthly_sensors() -> tuple[str, ...]:
    """The sensors of the monthly products: S2 and S1, plus S3 when ``S3_MONTHLY``."""
    return SENSORS if S3_MONTHLY else SENSORS[:2]


def out_dir(kind: str | None = None) -> Path:
    return C.CMP_OUT / kind if kind else C.CMP_OUT


def s1_path(year: int, month: int) -> Path:
    return C.IMAGERY / "monthly_s1" / f"s1_{year}_{month:02d}.tif"


def s3_path(year: int, month: int) -> Path:
    from .s3 import composite_path
    return composite_path("syn", year, f"m{month:02d}")


def _grid10() -> dict:
    import rasterio
    with rasterio.open(C.IMAGERY / "landcover_final.tif") as src:
        b = src.bounds
        return {"transform": src.transform, "crs": src.crs, "shape": (src.height, src.width),
                "bounds": (b.left, b.bottom, b.right, b.top)}


# ----------------------------------------------------------------------------- downloads
def build_s1_monthly(dates, log=print) -> list[Path | None]:
    """One Sentinel-1 median per month (cached). Months without a pass return None."""
    from .ancillary import build_s1
    from .s1 import _with_retries, coarse_grid
    grid = coarse_grid(_grid10(), S1_MONTHLY_RES)
    (C.IMAGERY / "monthly_s1").mkdir(parents=True, exist_ok=True)
    out = []
    for d in dates:
        p = s1_path(d.year, d.month)
        had = p.exists()
        r = _with_retries(lambda: build_s1(grid, p, year=d.year, months=(d.month,), orbit_state=C.S1_ORBIT_STATE,
                                           with_rvi=True, tag=f"month {d:%Y-%m}"), log)
        if not had:
            log(f"  S1 monthly {d:%Y-%m}: {'built' if r else 'no scenes'}")
        out.append(r)
    return out


def build_s3_monthly(dates, log=print) -> list[Path | None]:
    """One Sentinel-3 SYN median per month from the clearest S3_MONTHLY_SCENES scenes (cached)."""
    from .imagery import _utm_to_lonlat_bbox
    from .s3 import build_composite, study_bounds
    bounds = study_bounds()
    bbox = _utm_to_lonlat_bbox(bounds)
    out = []
    for d in dates:
        p, _ = build_composite("syn", d.year, f"m{d.month:02d}", bounds, bbox, log=log, cap=S3_MONTHLY_SCENES)
        out.append(p)
    return out


# ----------------------------------------------------------------------------- reading
def _read(path: Path, bands: list[str] | None = None):
    import rasterio

    from .animate import Grid
    with rasterio.open(path) as src:
        names = list(src.descriptions)
        idx = [names.index(b) + 1 for b in bands] if bands else list(range(1, src.count + 1))
        arr = src.read(idx).astype("float32")
        nod = src.nodata
        grid = Grid(src.transform, src.crs, (src.height, src.width))
        tags = src.tags()
    if nod is not None and np.isfinite(nod):
        arr[arr == nod] = np.nan
    return arr, grid, tags


def read_s1(d) -> tuple | None:
    p = s1_path(d.year, d.month)
    if not p.exists():
        return None
    arr, grid, tags = _read(p, ["s1_vv_db", "s1_vh_db"])
    return arr, grid, tags


def read_s3(d) -> tuple | None:
    p = s3_path(d.year, d.month)
    if not p.exists():
        return None
    arr, grid, tags = _read(p, ["Oa17", "Oa08", "Oa06"])     # NIR 865, red 665, green 560 nm
    return arr, grid, tags


def read_s2(d, recovered: bool = True) -> tuple | None:
    """Sentinel-2 monthly FCC (B8, B4, B3 reflectance); the monsoon-recovered composite when it exists."""
    import rasterio

    from .animate import Grid
    from .imagery import NODATA, monthly_paths
    paths = []
    if recovered:
        from .monsoon import recovered_dir
        paths.append(monthly_paths(d.year, d.month, recovered_dir())["FCC"])
    paths.append(monthly_paths(d.year, d.month)["FCC"])
    for p in paths:
        if p.exists():
            with rasterio.open(p) as src:
                arr = src.read().astype("float32")
                grid = Grid(src.transform, src.crs, (src.height, src.width))
                tags = src.tags()
            arr[arr == NODATA] = np.nan
            return arr / C.QUANTIFICATION, grid, {**tags, "file": p.parent.name}
    return None


def s1_bands(arr: np.ndarray) -> np.ndarray:
    """Dual-pol radar colour channels in dB: VV, VH, VV - VH."""
    vv, vh = arr[0], arr[1]
    return np.stack([vv, vh, vv - vh])


def s1_rgb(arr: np.ndarray, lim: np.ndarray | None = None) -> np.ndarray:
    """Standard dual-pol radar colour: R = VV, G = VH, B = VV - VH. ``lim`` (3 x 2, dB) should be one stretch
    for every month (``fixed_limits`` over all months), so brightness is comparable; the default is a generic
    -20..0 / -27..-7 / 0..15 dB range."""
    lim = np.array([[-20.0, 0.0], [-27.0, -7.0], [0.0, 15.0]]) if lim is None else lim
    return stretch(np.moveaxis(s1_bands(arr), 0, -1), lim, gamma=1.0)


def stretch(rgb: np.ndarray, lim: np.ndarray, gamma: float = 0.85) -> np.ndarray:
    return np.clip((rgb - lim[:, 0]) / (lim[:, 1] - lim[:, 0]), 0, 1) ** gamma


def fixed_limits(arrays: list[np.ndarray], lo: float = 2, hi: float = 98) -> np.ndarray:
    """Per-band percentiles over all months together, so brightness is comparable from month to month."""
    vals = [a.reshape(a.shape[0], -1) for a in arrays if a is not None]
    if not vals:
        return np.array([[0.0, 0.3]] * 3)
    v = np.concatenate(vals, axis=1)
    return np.array([np.nanpercentile(b[np.isfinite(b)], (lo, hi)) if np.isfinite(b).any() else (0.0, 0.3)
                     for b in v])


def clear_share(arr: np.ndarray, inside: np.ndarray) -> float:
    ok = np.isfinite(arr).all(axis=0)
    return float(ok[inside].mean()) if inside.any() else np.nan


# ----------------------------------------------------------------------------- coverage
def coverage_table(dates, inside_fn) -> pd.DataFrame:
    """Share of the taluk with a usable observation, per month and sensor (0 when the month has no product)."""
    rows = []
    for d in dates:
        readers = {"Sentinel-2": read_s2, "Sentinel-1": read_s1, "Sentinel-3": read_s3}
        for sensor in monthly_sensors():
            reader = readers[sensor]
            r = reader(d)
            share, n = 0.0, 0
            if r is not None:
                arr, grid, tags = r
                inside = inside_fn({"shape": grid.shape, "transform": grid.transform})
                share = clear_share(arr, inside)
                n = int(tags.get("n_dates", tags.get("n_scenes", 0)) or 0)
            rows.append({"date": d, "year": d.year, "month": d.month, "sensor": sensor, "clear_share": share,
                         "n_acquisitions": n, "monsoon": d.month in C.MONSOON_MONTHS})
    return pd.DataFrame(rows)


def chirps_rain(dates) -> pd.DataFrame | None:
    """Monthly CHIRPS taluk rainfall from the rain-YLD stage (one source for 2018 onwards), or None if not run.

    The gauge series used elsewhere starts in 2023, so the coverage figure's rainfall strip uses CHIRPS."""
    p = C.OUTPUTS / "rain_yld" / C.AOI / "tables" / "rain_source_agreement.csv"
    if not p.exists():
        return None
    t = pd.read_csv(p, parse_dates=["date"]).set_index("date")["chirps_mm"]
    out = t.reindex(pd.DatetimeIndex(dates)).rename("rain_mm").to_frame()
    return out if out["rain_mm"].notna().any() else None


def coverage_figure(cov: pd.DataFrame, rain: pd.DataFrame | None, rain_label: str = "rainfall (mm)") -> Path:
    """Two aligned panels (no dual axis): clear-sky share per sensor, and monthly rainfall.

    A radar month with no acquisition at all (no pass in the catalogue for the orbit used) is drawn as a gap with
    a cross at zero, not as 0% coverage: it is a hole in the archive, not cloud."""
    import matplotlib.pyplot as plt

    from . import style as S
    S.apply()
    sensors = monthly_sensors()
    piv = cov.pivot(index="date", columns="sensor", values="clear_share")[list(sensors)] * 100
    nacq = cov.pivot(index="date", columns="sensor", values="n_acquisitions")[list(sensors)]
    n = 2 if rain is not None else 1
    fig, axes = plt.subplots(n, 1, figsize=(10, 5.6 if n == 2 else 3.6), sharex=True,
                             gridspec_kw={"height_ratios": [2, 1] if n == 2 else [1]})
    axes = np.atleast_1d(axes)
    ax = axes[0]
    for m in piv.index[piv.index.month.isin(C.MONSOON_MONTHS)]:
        for a in axes:
            a.axvspan(m - pd.Timedelta(days=15), m + pd.Timedelta(days=15), color="#efeeea", zorder=0, lw=0)
    for s in sensors:
        y = piv[s].copy()
        if s == "Sentinel-1":
            none = nacq[s].fillna(0).eq(0)
            y[none] = np.nan
            if none.any():
                ax.plot(piv.index[none], np.zeros(int(none.sum())), ls="none", marker="x", ms=7, mew=1.8,
                        color=SENSOR_COLORS[s], label="no Sentinel-1 scene", zorder=4)
        ax.plot(piv.index, y, marker="o", ms=3.5, lw=1.8, color=SENSOR_COLORS[s], label=s)
    ax.set_ylabel("taluk with a usable\nobservation (%)")
    ax.set_ylim(-5, 103)
    handles, labels = ax.get_legend_handles_labels()
    order = [labels.index(k) for k in (*sensors, "no Sentinel-1 scene") if k in labels]
    ax.legend([handles[i] for i in order], [labels[i] for i in order], loc="lower right", bbox_to_anchor=(1, 1),
              ncol=3, frameon=False, fontsize=9)
    ax.set_title(f"Monthly coverage by sensor, {C.TALUK_NAME}", loc="left", fontsize=12, weight="bold")
    if rain is not None:
        axes[1].bar(rain.index, rain["rain_mm"], width=20, color="#6da7ec")
        axes[1].set_ylabel(rain_label)
    optical = ("Sentinel-2 10 m optical (5-day revisit) and Sentinel-3 300 m optical (daily) need"
               if "Sentinel-3" in sensors else "Sentinel-2 10 m optical (5-day revisit) needs")
    S.note(fig, f"Shaded: June-September. {optical} clear sky; Sentinel-1 C-band radar images through cloud "
                "(6-day revisit with Sentinel-1A and 1B to 2021,\n12-day with 1A alone 2022-2025, 6-day with 1A and "
                "1D from 2026). Crosses: months with no descending Sentinel-1 scene in the archive.")
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    p = out_dir("figures") / "monthly_sensor_coverage.png"
    p.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(p, dpi=300)
    plt.close(fig)
    return p


# ----------------------------------------------------------------------------- animation
def render_frames(dates, L, cov: pd.DataFrame, rain: pd.DataFrame | None, pending=frozenset()) -> list:
    """One frame per month. ``pending`` holds (sensor, date) pairs not downloaded yet: drawn as "download in
    progress" and left out of the timeline, so a preview never shows a missing download as cloud."""
    import matplotlib.pyplot as plt

    from . import animate as A
    from . import style as S
    S.apply()
    s2 = {d: read_s2(d) for d in dates}
    s1 = {d: read_s1(d) for d in dates}
    sensors = monthly_sensors()
    s3 = {d: read_s3(d) if "Sentinel-3" in sensors else None for d in dates}
    s2_lim = fixed_limits([r[0] for r in s2.values() if r is not None])
    s1_lim = fixed_limits([s1_bands(r[0]) for r in s1.values() if r is not None])
    s3_lim = fixed_limits([r[0] for r in s3.values() if r is not None])
    inside_fn = A._inside_fn(L["taluk"][["geometry"]])
    piv = cov.pivot(index="date", columns="sensor", values="clear_share")
    frames = []
    for d in dates:
        fig = plt.figure(figsize=(13.5, 7.0), dpi=90)
        n_s = len(sensors)
        fig.text(0.015, 0.975, f"{'Three' if n_s == 3 else 'Two'} sensors, one month: {C.TALUK_NAME}, {d:%B %Y}",
                 fontsize=15, weight="bold", color=S.INK, va="top")
        fig.text(0.015, 0.925, "Grey = no usable observation (cloud). Radar sees through the monsoon cloud; "
                               f"the optical sensor{'s do' if n_s == 3 else ' does'} not.",
                 fontsize=9.5, color=S.INK_2, va="top")
        panels = (("Sentinel-2 (10 m, shown at 40 m)\nfalse colour NIR-red-green", s2[d], "s2"),
                  ("Sentinel-1 radar (40 m)\nVV, VH, VV-VH", s1[d], "s1"),
                  ("Sentinel-3 OLCI (300 m)\nfalse colour NIR-red-green", s3[d], "s3"))[:n_s]
        w = 0.99 / n_s
        for i, (title, r, kind) in enumerate(panels):
            ax = fig.add_axes([0.01 + i * w, 0.27, w - 0.01, 0.52])
            ax.set_axis_off()
            sensor = SENSORS[i]
            share = piv.loc[d, sensor] if d in piv.index else 0.0
            waiting = (sensor, d) in pending
            usable = "not downloaded yet" if waiting else f"{share:.0%} of the taluk usable"
            ax.set_title(f"{title}\n{usable}", fontsize=9.5, loc="left", color=S.INK)
            if r is None:
                grid = next((x[d][1] for x in (s2, s1, s3) if x[d] is not None), None)
                if grid is not None:
                    A.base_map(ax, L, grid)
                    A.finish_map(ax, L, grid)
                A.placeholder(ax, "Download in progress" if waiting else "No usable data\nthis month")
                continue
            arr, grid, _ = r
            A.base_map(ax, L, grid)
            rgb = s1_rgb(arr, s1_lim) if kind == "s1" else stretch(np.moveaxis(arr, 0, -1), s2_lim if kind == "s2" else s3_lim)
            ok = np.isfinite(rgb).all(axis=-1)
            rgba = np.dstack([np.nan_to_num(rgb), ok.astype("float32")])
            inside = inside_fn({"shape": grid.shape, "transform": grid.transform})
            rgba[~inside, :3] = rgba[~inside, :3] * 0.45 + 0.55
            ax.imshow(rgba, extent=grid.extent, interpolation="nearest", zorder=1)
            A.finish_map(ax, L, grid)
        tax = fig.add_axes([0.07, 0.06, 0.9, 0.15])
        x = np.arange(len(dates))
        cur = list(dates).index(d)
        for s in sensors:
            v = 100 * piv.reindex(dates)[s].to_numpy()
            v[[(s, dd) in pending for dd in dates]] = np.nan
            tax.plot(x, v, color=SENSOR_COLORS[s], lw=1.6, marker="o", ms=2.5, label=s)
            tax.plot(cur, v[cur], marker="o", ms=8, color=SENSOR_COLORS[s], mec="white", zorder=5)
        for i, dd in enumerate(dates):
            if dd.month in C.MONSOON_MONTHS:
                tax.axvspan(i - 0.5, i + 0.5, color="#efeeea", zorder=0, lw=0)
        tax.axvline(cur, color=S.INK, lw=1, alpha=0.6)
        ticks = [i for i, dd in enumerate(dates) if dd.month == 1]
        tax.set_xticks(ticks, [str(dates[i].year) for i in ticks])
        tax.set_xlim(-0.7, len(x) - 0.3)
        tax.set_ylim(-5, 105)
        tax.set_ylabel("usable (%)", fontsize=8.5)
        tax.tick_params(labelsize=8)
        tax.legend(loc="upper left", bbox_to_anchor=(0, 1.45), ncol=n_s, frameon=False, fontsize=8.5)
        if rain is not None and d in rain.index and np.isfinite(rain.loc[d, "rain_mm"]):
            fig.text(0.985, 0.235, f"rainfall this month: {rain.loc[d, 'rain_mm']:.0f} mm", ha="right",
                     fontsize=9.5, color=S.INK_2)
        frames.append(A.to_image(fig))
    return frames


def write_report(cov: pd.DataFrame, paths: dict) -> Path:
    m = cov[cov.monsoon].groupby("sensor").clear_share.mean()
    d = cov[~cov.monsoon].groupby("sensor").clear_share.mean()
    months_any = cov[cov.monsoon & cov.clear_share.gt(0.25)].groupby("sensor").size()
    n_monsoon = cov[cov.monsoon].date.nunique()
    sensors = monthly_sensors()
    if "Sentinel-3" in sensors:
        intro = ("Sentinel-1 and Sentinel-3 were first built as seasonal composites (three a year), Sentinel-2 as "
                 "monthly composites, so there were far fewer S1/S3 images. This stage builds all three monthly, "
                 "monsoon months included.")
    else:
        intro = ("Sentinel-1 was first built as seasonal composites (three a year), Sentinel-2 as monthly "
                 "composites. This stage builds Sentinel-1 monthly too, monsoon months included. Sentinel-3 "
                 "stays seasonal (dry, monsoon, post-monsoon; `s3/`): at 300 m a cell mixes many gardens, and a "
                 "monthly series would cost ~40 min of download per month per taluk.")
    lines = [f"# Monthly imagery from {'three' if len(sensors) == 3 else 'two'} sensors, {C.TALUK_NAME}", "",
             intro, "",
             "| Sensor | Mean usable share, Jun-Sep | Mean usable share, other months | Monsoon months > 25 % usable |",
             "|---|---|---|---|"]
    for s in sensors:
        lines.append(f"| {s} | {m.get(s, 0):.0%} | {d.get(s, 0):.0%} | {int(months_any.get(s, 0))} of {n_monsoon} |")
    lines += ["", "Sentinel-1 is C-band radar: clouds and rain are transparent to it, so it is the only sensor that "
              "images the gardens every monsoon month. It measures structure and moisture (backscatter), not "
              "leaf colour, so it complements rather than replaces the optical indices."
              + (" Sentinel-3 passes daily, which gives it more clear chances than Sentinel-2's 5-day revisit, but "
                 "at 300 m a cell mixes many gardens." if "Sentinel-3" in sensors else ""), "",
              f"- Animation: `{paths['gif'].relative_to(C.OUTPUTS)}`",
              f"- Coverage figure: `{paths['figure'].relative_to(C.OUTPUTS)}`",
              f"- Table: `{paths['table'].relative_to(C.OUTPUTS)}`", ""]
    p = out_dir() / "report_monthly_sensors.md"
    p.write_text("\n".join(lines))
    return p


def not_downloaded(dates) -> frozenset:
    """(sensor, date) pairs after the last month built so far: the builders go in date order, so a missing file
    before that month means no scenes, after it means the download has not got there yet."""
    out = []
    for sensor, path in (("Sentinel-1", s1_path), ("Sentinel-3", s3_path)):
        if sensor not in monthly_sensors():
            continue
        have = [i for i, d in enumerate(dates) if path(d.year, d.month).exists()]
        last = max(have) if have else -1
        out += [(sensor, d) for i, d in enumerate(dates) if i > last]
    return frozenset(out)


def run(L_utm: dict, log=print, download: bool = True) -> dict:
    """Build (``download``) and render. Without ``download``, S1/S3 months with no composite on disk are treated
    as not downloaded yet (a preview while the downloads run), not as cloud."""
    from . import animate as A
    dates = A.months()   # 2018-2025, as the Sentinel-2 frames
    if download:
        build_s1_monthly(dates, log)
        if S3_MONTHLY:
            build_s3_monthly(dates, log)
    pending = frozenset() if download else not_downloaded(dates)
    for k in ("tables", "figures", "animation"):
        out_dir(k).mkdir(parents=True, exist_ok=True)
    cov = coverage_table(dates, A._inside_fn(L_utm["taluk"][["geometry"]]))
    tp = out_dir("tables") / "monthly_sensor_coverage.csv"
    cov.to_csv(tp, index=False)
    rain = None
    try:
        rain, _ = A.rainfall_series(dates)
    except Exception as exc:  # noqa: BLE001 - the rainfall strip is optional
        log(f"  rainfall strip skipped ({exc!s:.80})")
    chirps = chirps_rain(dates)
    fig = (coverage_figure(cov, chirps, "rainfall, CHIRPS (mm)") if chirps is not None
           else coverage_figure(cov, rain))
    frames = render_frames(dates, L_utm, cov, rain, pending)
    stem = "monthly_s2_s1_s3" if S3_MONTHLY else "monthly_s2_s1"
    gif = A.write_gif(frames, out_dir("animation") / f"{stem}.gif", colors=160)
    A.write_mp4(gif)
    A.contact_sheet(frames, dates, out_dir("animation") / f"{stem}_contact_sheet.png",
                    months_shown=(1, 4, 7, 8), width=675)
    paths = {"gif": gif, "figure": fig, "table": tp}
    paths["report"] = write_report(cov, paths)
    log(f"  monthly sensors: {len(frames)} frames, {gif.stat().st_size / 1e6:.1f} MB")
    return {"coverage": cov, "paths": paths}
