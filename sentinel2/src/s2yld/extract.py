"""Extract the GEE point table embedded in Sringeri_3Y_Dataset.pdf into a tidy CSV."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pdfplumber

from . import config as C
from .indices import ndmi, ndre, ndvi

NUM = r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?"
# The header order in the GEE export (alphabetical after system:index).
NUMERIC_COLS = ["B11", "B2", "B3", "B4", "B5", "B8", "Dewpoint_Mean_C", "NDMI", "NDRE", "NDVI",
                "Precip_Total_mm", "Relative_Humidity_Pct", "Temp_Mean_C"]
ROW_RE = re.compile(
    r"^(?P<sid>\d+_\d+_\d+)\s+(?P<nums>(?:" + NUM + r"\s+){12}" + NUM + r")\s*"
    r"(?P<date>\d{4}-\d{2})\s*\{.*?\"coordinates\":\[(?P<lon>" + NUM + r"),(?P<lat>" + NUM + r")\]"
)


def file_sha256(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def parse_lines(lines) -> pd.DataFrame:
    rows, rejected = [], []
    for line in lines:
        line = line.strip()
        if not re.match(r"^\d+_\d+_\d+\s", line):
            continue
        m = ROW_RE.match(line)
        if not m:
            rejected.append(line)
            continue
        vals = [float(v) for v in m["nums"].split()]
        rec = dict(zip(NUMERIC_COLS, vals))
        rec.update(system_index=m["sid"], date=m["date"], lon=float(m["lon"]), lat=float(m["lat"]))
        rows.append(rec)
    if rejected:
        raise ValueError(f"{len(rejected)} data rows could not be parsed, e.g. {rejected[0][:160]!r}")
    return pd.DataFrame(rows)


def assign_point_ids(df: pd.DataFrame, decimals: int = C.COORD_DECIMALS) -> pd.DataFrame:
    """Stable point IDs from rounded coordinates (system:index positions shift between months)."""
    key = df["lon"].round(decimals).astype(str) + "," + df["lat"].round(decimals).astype(str)
    order = (df.assign(_k=key).groupby("_k")[["lon", "lat"]].first()
             .sort_values(["lat", "lon"], ascending=[False, True]))
    ids = {k: f"P{i + 1:03d}" for i, k in enumerate(order.index)}
    out = df.copy()
    out["point_id"] = key.map(ids)
    return out


def tidy(df: pd.DataFrame) -> pd.DataFrame:
    df = assign_point_ids(df)
    df["date"] = pd.to_datetime(df["date"] + "-01")
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    df["month_index"] = df["system_index"].str.split("_").str[0].astype(int)
    cols = (["point_id", "date", "year", "month", "lon", "lat"] + C.POINT_BANDS + C.PDF_INDEX_COLS
            + C.WEATHER_COLS + ["system_index", "month_index"])
    return df[cols].sort_values(["point_id", "date"]).reset_index(drop=True)


def validate(df: pd.DataFrame) -> dict:
    report: dict = {}
    report["rows"] = int(len(df))
    report["points"] = int(df["point_id"].nunique())
    dup = df.duplicated(["point_id", "date"]).sum()
    report["duplicate_point_months"] = int(dup)
    recomputed = {
        "NDVI": ndvi(df.B8, df.B4), "NDRE": ndre(df.B8, df.B5), "NDMI": ndmi(df.B8, df.B11)}
    report["index_max_abs_diff_vs_pdf"] = {k: float(np.abs(v - df[k]).max()) for k, v in recomputed.items()}
    by_month = df.groupby(df["date"].dt.strftime("%Y-%m")).size()
    full = pd.date_range(df.date.min(), df.date.max(), freq="MS").strftime("%Y-%m")
    by_month = by_month.reindex(full, fill_value=0)
    report["rows_by_month"] = {k: int(v) for k, v in by_month.items()}
    report["months_without_data"] = [k for k, v in by_month.items() if v == 0]
    report["obs_per_point"] = df.groupby("point_id").size().describe().round(2).to_dict()
    report["bbox_lonlat"] = [float(df.lon.min()), float(df.lat.min()), float(df.lon.max()), float(df.lat.max())]
    report["negative_reflectance_rows"] = int((df[C.POINT_BANDS] < 0).any(axis=1).sum())

    problems = []
    if report["rows"] != C.EXPECTED_ROWS:
        problems.append(f"expected {C.EXPECTED_ROWS} rows, got {report['rows']}")
    if report["points"] != C.EXPECTED_POINTS:
        problems.append(f"expected {C.EXPECTED_POINTS} points, got {report['points']}")
    if dup:
        problems.append(f"{dup} duplicate point-month rows")
    bad = {k: v for k, v in report["index_max_abs_diff_vs_pdf"].items() if v > 1e-4}
    if bad:
        problems.append(f"index mismatch vs PDF: {bad}")
    report["problems"] = problems
    return report


def extract(pdf_path: Path = C.SOURCE_PDF, out_csv: Path = C.POINTS_CSV) -> tuple[pd.DataFrame, dict]:
    C.ensure_dirs()
    with pdfplumber.open(pdf_path) as pdf:
        lines = [ln for page in pdf.pages for ln in (page.extract_text() or "").splitlines()]
    df = tidy(parse_lines(lines))
    report = validate(df)
    report["source_pdf"] = str(Path(pdf_path).name)
    report["source_sha256"] = file_sha256(pdf_path)
    if report["problems"]:
        raise ValueError("PDF extraction failed validation: " + "; ".join(report["problems"]))
    df.to_csv(out_csv, index=False)
    (C.TABLES / "data_quality.json").write_text(json.dumps(report, indent=2))
    return df, report


def load_points(path: Path = C.POINTS_CSV) -> pd.DataFrame:
    if not Path(path).exists():
        extract()
    return pd.read_csv(path, parse_dates=["date"])
