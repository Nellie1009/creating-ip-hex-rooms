#!/usr/bin/env python3
"""Normalize a generated room image to the skill's fixed hex-room contract."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageOps


CANONICAL_POINTS = (
    (0.50, 0.06),
    (0.90, 0.27),
    (0.90, 0.73),
    (0.50, 0.94),
    (0.10, 0.73),
    (0.10, 0.27),
)


def _rgba(value: str) -> tuple[int, int, int, int]:
    if value.lower() in {"transparent", "none"}:
        return (0, 0, 0, 0)
    return ImageColor.getcolor(value, "RGBA")


def _scaled_points(size: int, scale: int) -> list[tuple[int, int]]:
    return [
        (round(x * size * scale), round(y * size * scale))
        for x, y in CANONICAL_POINTS
    ]


def _hex_mask(size: int, supersample: int = 4) -> Image.Image:
    large_size = size * supersample
    mask = Image.new("L", (large_size, large_size), 0)
    ImageDraw.Draw(mask).polygon(_scaled_points(size, supersample), fill=255)
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def normalize_image(
    input_path: str | Path,
    output_path: str | Path,
    *,
    size: int = 1024,
    exterior: str = "transparent",
    outline: str | None = "#1F2933",
    outline_width: int = 6,
) -> Path:
    """Resize, hex-mask, optionally outline, and save a PNG.

    The source is center-cropped only when its aspect ratio is not square.
    Generated drafts should already be square so no compositional crop occurs.
    """
    if size < 64:
        raise ValueError("size must be at least 64 pixels")
    if outline_width < 0:
        raise ValueError("outline_width cannot be negative")

    source_path = Path(input_path)
    target_path = Path(output_path)
    if not source_path.is_file():
        raise FileNotFoundError(f"input image not found: {source_path}")

    with Image.open(source_path) as opened:
        source = ImageOps.exif_transpose(opened).convert("RGBA")
        fitted = ImageOps.fit(
            source,
            (size, size),
            method=Image.Resampling.LANCZOS,
            centering=(0.5, 0.5),
        )

    mask = _hex_mask(size)
    interior = fitted.copy()
    interior.putalpha(ImageChops.multiply(interior.getchannel("A"), mask))
    result = Image.new("RGBA", (size, size), _rgba(exterior))
    result.alpha_composite(interior)

    if outline and outline_width > 0:
        supersample = 4
        large_size = size * supersample
        line_layer = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
        points = _scaled_points(size, supersample)
        ImageDraw.Draw(line_layer).line(
            points + [points[0]],
            fill=_rgba(outline),
            width=outline_width * supersample,
            joint="curve",
        )
        line_layer = line_layer.resize((size, size), Image.Resampling.LANCZOS)
        clipped_alpha = ImageChops.multiply(line_layer.getchannel("A"), mask)
        line_layer.putalpha(clipped_alpha)
        result.alpha_composite(line_layer)

    target_path.parent.mkdir(parents=True, exist_ok=True)
    result.save(target_path, format="PNG", optimize=True)
    return target_path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Normalize an image to a fixed point-up hexagonal PNG canvas."
    )
    parser.add_argument("input", type=Path, help="Source image")
    parser.add_argument("output", type=Path, help="Destination PNG")
    parser.add_argument("--size", type=int, default=1024, help="Square pixel size")
    parser.add_argument(
        "--exterior",
        default="transparent",
        help="Outside color, or 'transparent' (default)",
    )
    parser.add_argument(
        "--outline",
        default="#1F2933",
        help="Hex edge color, or 'none'",
    )
    parser.add_argument("--outline-width", type=int, default=6)
    return parser


def main() -> None:
    args = _parser().parse_args()
    outline = None if args.outline.lower() == "none" else args.outline
    normalize_image(
        args.input,
        args.output,
        size=args.size,
        exterior=args.exterior,
        outline=outline,
        outline_width=args.outline_width,
    )


if __name__ == "__main__":
    main()
