#!/usr/bin/env python3
"""Split a transparent, evenly-columned ImageGen asset sheet into cutouts."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image


class AssetSheetError(ValueError):
    pass


def _visible_bbox(alpha: Image.Image, threshold: int = 8):
    visible = alpha.point(lambda value: 255 if value > threshold else 0)
    return visible.getbbox()


def split_asset_sheet(
    source: Path,
    outputs: list[Path],
    *,
    columns: int,
    padding: int = 12,
) -> list[dict[str, object]]:
    if columns < 2 or columns > 5:
        raise AssetSheetError("columns must be from 2 to 5")
    if len(outputs) != columns:
        raise AssetSheetError("the output count must equal columns")
    if padding < 0 or padding > 64:
        raise AssetSheetError("padding must be from 0 to 64")

    image = Image.open(source)
    if image.mode != "RGBA":
        raise AssetSheetError("asset sheet must be RGBA with genuine transparency")
    alpha = image.getchannel("A")
    pixel_count = image.width * image.height
    alpha_values = (
        alpha.get_flattened_data()
        if hasattr(alpha, "get_flattened_data")
        else alpha.getdata()
    )
    transparent = sum(value <= 2 for value in alpha_values)
    if transparent / pixel_count < 0.05:
        raise AssetSheetError("asset sheet is effectively opaque")

    slot_width = image.width / columns
    separator_half_width = max(4, round(slot_width * 0.025))
    for index in range(1, columns):
        center = round(index * slot_width)
        band = alpha.crop(
            (
                max(0, center - separator_half_width),
                0,
                min(image.width, center + separator_half_width),
                image.height,
            )
        )
        if _visible_bbox(band) is not None:
            raise AssetSheetError(
                f"alpha crosses separator {index}; regenerate with wider transparent gutters"
            )

    metadata: list[dict[str, object]] = []
    for index, output in enumerate(outputs):
        left = round(index * slot_width)
        right = round((index + 1) * slot_width)
        slot = image.crop((left, 0, right, image.height))
        bbox = _visible_bbox(slot.getchannel("A"))
        if bbox is None:
            raise AssetSheetError(f"slot {index + 1} is empty")
        x0 = max(0, bbox[0] - padding)
        y0 = max(0, bbox[1] - padding)
        x1 = min(slot.width, bbox[2] + padding)
        y1 = min(slot.height, bbox[3] + padding)
        cutout = slot.crop((x0, y0, x1, y1))
        output.parent.mkdir(parents=True, exist_ok=True)
        cutout.save(output)
        metadata.append(
            {
                "slot": index + 1,
                "output": str(output.resolve()),
                "size": list(cutout.size),
                "source_bbox": list(bbox),
            }
        )
    return metadata


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("outputs", nargs="+", type=Path)
    parser.add_argument("--columns", type=int, required=True)
    parser.add_argument("--padding", type=int, default=12)
    args = parser.parse_args()
    try:
        result = split_asset_sheet(
            args.source,
            args.outputs,
            columns=args.columns,
            padding=args.padding,
        )
    except (AssetSheetError, OSError) as exc:
        print(f"split_asset_sheet: {exc}", file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps({"assets": result}, ensure_ascii=False))


if __name__ == "__main__":
    main()
