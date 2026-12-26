#!/usr/bin/env python3
"""Compute KDP paperback geometry: spine width, gutter, and cover size.

Usage:
    python3 kdp_geometry.py --pages 264 --paper cream --trim 5.06x7.81
    python3 kdp_geometry.py --pages 320 --paper white --trim 6x9 --json

Paper calipers (inches per page) and gutter minimums follow the values
published in the BookTemplatesPro KDP guides; always confirm against the
current KDP help pages before uploading, since Amazon can change specs.
"""

from __future__ import annotations

import argparse
import json
import sys

CALIPER_IN_PER_PAGE = {
    "cream": 0.0025,
    "white": 0.002252,
    "groundwood": 0.00235,
}

# (max pages in class, minimum gutter in inches, safe gutter range in mm)
GUTTER_CLASSES = [
    (150, 0.375, (16.0, 18.0)),
    (300, 0.500, (20.0, 23.0)),
    (500, 0.625, (23.0, 26.0)),
    (700, 0.750, (26.0, 29.0)),
    (828, 0.875, (29.0, 32.0)),
]

BLEED_IN = 0.125
MM_PER_IN = 25.4


def gutter_for_pages(pages: int) -> tuple[float, tuple[float, float]]:
    for max_pages, min_gutter_in, safe_mm in GUTTER_CLASSES:
        if pages <= max_pages:
            return min_gutter_in, safe_mm
    raise ValueError(f"page count {pages} exceeds the 828-page KDP paperback limit")


def compute(pages: int, paper: str, trim_w_in: float, trim_h_in: float) -> dict:
    if pages < 24:
        raise ValueError("KDP paperbacks need at least 24 pages")
    if trim_w_in <= 0 or trim_h_in <= 0:
        raise ValueError("trim dimensions must be positive")
    spine_in = pages * CALIPER_IN_PER_PAGE[paper]
    min_gutter_in, safe_gutter_mm = gutter_for_pages(pages)
    cover_w_in = 2 * BLEED_IN + 2 * trim_w_in + spine_in
    cover_h_in = 2 * BLEED_IN + trim_h_in
    return {
        "pages": pages,
        "paper": paper,
        "trim_in": [trim_w_in, trim_h_in],
        "spine_in": round(spine_in, 4),
        "spine_mm": round(spine_in * MM_PER_IN, 2),
        "min_gutter_in": min_gutter_in,
        "min_gutter_mm": round(min_gutter_in * MM_PER_IN, 1),
        "safe_gutter_mm": list(safe_gutter_mm),
        "bleed_in": BLEED_IN,
        "cover_in": [round(cover_w_in, 4), round(cover_h_in, 4)],
        "cover_mm": [round(cover_w_in * MM_PER_IN, 1), round(cover_h_in * MM_PER_IN, 1)],
    }


def latex_block(result: dict) -> str:
    trim_w_mm = result["trim_in"][0] * MM_PER_IN
    trim_h_mm = result["trim_in"][1] * MM_PER_IN
    inner_mm = result["safe_gutter_mm"][1]
    cover_w_mm, cover_h_mm = result["cover_mm"]
    return "\n".join(
        [
            f"% Interior: {result['pages']} pages, {result['paper']} paper, "
            f"spine {result['spine_mm']} mm",
            "\\usepackage{geometry}",
            "\\geometry{",
            f"  paperwidth={trim_w_mm:.1f}mm, paperheight={trim_h_mm:.1f}mm,",
            f"  inner={inner_mm:.1f}mm, outer=19mm, top=18mm, bottom=20mm,",
            "  footskip=11mm, headheight=0mm, headsep=0mm",
            "}",
            f"% Wraparound cover canvas (bleed + back + spine + front + bleed):",
            f"% \\usepackage[paperwidth={cover_w_mm}mm, "
            f"paperheight={cover_h_mm}mm, margin=0mm]{{geometry}}",
        ]
    )


def parse_trim(text: str) -> tuple[float, float]:
    try:
        width, height = text.lower().split("x", 1)
        return float(width), float(height)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"trim must look like 6x9 or 5.06x7.81 (inches), got {text!r}"
        )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, required=True, help="total page count")
    parser.add_argument(
        "--paper", choices=sorted(CALIPER_IN_PER_PAGE), default="cream"
    )
    parser.add_argument(
        "--trim",
        type=parse_trim,
        default=(6.0, 9.0),
        help="trim size in inches, WIDTHxHEIGHT (default 6x9)",
    )
    parser.add_argument("--json", action="store_true", help="print JSON only")
    args = parser.parse_args(argv)

    try:
        result = compute(args.pages, args.paper, args.trim[0], args.trim[1])
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(
            f"Spine: {result['spine_in']} in ({result['spine_mm']} mm)  "
            f"Min gutter: {result['min_gutter_in']} in "
            f"({result['min_gutter_mm']} mm), safe "
            f"{result['safe_gutter_mm'][0]:.0f}-{result['safe_gutter_mm'][1]:.0f} mm  "
            f"Cover: {result['cover_mm'][0]} x {result['cover_mm'][1]} mm"
        )
        print(latex_block(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
