#!/usr/bin/env python
"""Inspect one real Sentinel-3 item per collection and write docs/references/s3_product_inspection.md.

Lists asset names, file sizes, and for the small NetCDF files (flags, geolocation, products under 60 MB) the
variables, dimensions, data types, scale/offset/fill values and flag masks/meanings. The Sentinel-3 readers in
s2yld.s3 are written against this record rather than against assumptions. Metadata reads only (HTTP range
requests through fsspec + h5netcdf); nothing is downloaded in full.

    sentinel2/.venv/bin/python sentinel2/scripts/inspect_s3.py [--date 2024-02]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from s2yld import config as C  # noqa: E402

BBOX = [75.15, 13.33, 75.36, 13.52]  # Sringeri
MAX_MB = 60
WANT = {  # assets opened per collection (others are only listed)
    C.S3_SYN_COLLECTION: ["syn-flags", "geolocation", "syn-oa17-reflectance", "syn-s5n-reflectance", "time"],
    C.S3_LFR_COLLECTION: ["otci", "gifapar", "lqsf", "geo-coordinates", "time-coordinates"],
    C.S3_LST_COLLECTION: ["lst-in", "slstr-flags-in", "slstr-geodetic-in", "slstr-time-in"],
}


def describe(url: str) -> list[str]:
    import fsspec
    import h5netcdf
    out = []
    with fsspec.open(url, "rb", block_size=2 ** 20) as fh, h5netcdf.File(fh, "r") as nc:
        for name, var in nc.variables.items():
            a = {k: v for k, v in var.attrs.items() if k in ("scale_factor", "add_offset", "_FillValue", "units",
                                                                 "valid_min", "valid_max", "long_name")}
            out.append(f"- `{name}` {tuple(var.dimensions)} {var.shape} {var.dtype} {a}")
            if "flag_masks" in var.attrs or "flag_meanings" in var.attrs:
                masks = list(var.attrs.get("flag_masks", []))
                means = str(var.attrs.get("flag_meanings", "")).split()
                pairs = ", ".join(f"{m}={k}" for m, k in zip(means, masks)) if masks else " ".join(means)
                out.append(f"  - flags: {pairs}")
    return out


def main(argv=None):
    import pystac_client
    import requests

    from s2yld.imagery import _collection_token
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--date", default="2024-02", help="month searched (YYYY-MM)")
    args = ap.parse_args(argv)
    cat = pystac_client.Client.open(C.STAC_URL)
    lines = ["# Sentinel-3 products on Planetary Computer: inspection record", "",
             f"One item per collection over Sringeri ({BBOX}), {args.date}. Written by "
             "`sentinel2/scripts/inspect_s3.py`; the readers in `s2yld/s3.py` follow these names.", ""]
    for coll, wanted in WANT.items():
        items = list(cat.search(collections=[coll], bbox=BBOX, datetime=args.date, max_items=20).items())
        items.sort(key=lambda it: it.properties.get("eo:cloud_cover", 100))
        if not items:
            lines += [f"## {coll}", "", "No item found.", ""]
            continue
        it = items[0]
        token = _collection_token(coll)
        lines += [f"## {coll}", "", f"Item `{it.id}` ({it.datetime:%Y-%m-%d %H:%M} UTC), "
                  f"orbit {it.properties.get('sat:orbit_state')}, platform {it.properties.get('platform')}, "
                  f"cloud {it.properties.get('eo:cloud_cover')}", "", "| asset | file | MB |", "|---|---|---:|"]
        for key, a in sorted(it.assets.items()):
            size = a.extra_fields.get("file:size")
            lines.append(f"| `{key}` | {a.href.split('/')[-1].split('?')[0]} | "
                         f"{size / 1e6:.1f} |" if size else f"| `{key}` | {a.href.split('/')[-1]} | |")
        lines.append("")
        for key in wanted:
            a = it.assets.get(key)
            if a is None:
                lines += [f"### `{key}`: not present in this item", ""]
                continue
            size = a.extra_fields.get("file:size") or int(requests.head(f"{a.href}?{token}", timeout=60)
                                                         .headers.get("Content-Length", 0))
            lines += [f"### `{key}` ({size / 1e6:.1f} MB)", ""]
            if size > MAX_MB * 1e6:
                lines += ["Too large to inspect here; read by chunk windows only.", ""]
                continue
            try:
                lines += describe(f"{a.href}?{token}") + [""]
            except Exception as exc:  # noqa: BLE001 - record, don't fail the inspection
                lines += [f"Could not open: {exc!s:.200}", ""]
        print(f"inspected {coll}: {it.id}", flush=True)
    out = ROOT.parent / "docs" / "references" / "s3_product_inspection.md"
    out.write_text("\n".join(lines) + "\n")
    print(f"wrote {out.relative_to(ROOT.parent)}")


if __name__ == "__main__":
    main()
