#!/usr/bin/env python3
"""Render the canonical A/B-only floor-orientation reference image."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from compose_hex_room import BASE_SIZE, RoomMaterials, RoomPalette, render_room_shell


AXIS_SEGMENTS = {
    "A": ((112, 720), (512, 920)),
    "B": ((512, 920), (912, 720)),
}


def _font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "DejaVuSans-Bold.ttf",
    )
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _arrow(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    *,
    color: str,
    width: int,
) -> None:
    draw.line((start, end), fill=color, width=width)
    dx = end[0] - start[0]
    dy = end[1] - start[1]
    length = (dx * dx + dy * dy) ** 0.5
    ux, uy = dx / length, dy / length
    px, py = -uy, ux
    head = 34
    wing = 18
    points = [
        end,
        (round(end[0] - ux * head + px * wing), round(end[1] - uy * head + py * wing)),
        (round(end[0] - ux * head - px * wing), round(end[1] - uy * head - py * wing)),
    ]
    draw.polygon(points, fill=color)


def render_axis_orientation_guide(
    output_path: str | Path,
    *,
    size: int = BASE_SIZE,
) -> Path:
    """Render the exact room shell with its only two legal floor edge axes."""
    if size != BASE_SIZE:
        raise ValueError("the orientation guide is fixed at 1024x1024")
    palette = RoomPalette(
        left_wall="#F3F5F7",
        right_wall="#E7EBEF",
        floor="#F8EBD5",
        outline="#25282C",
        seam="#6A7077",
    )
    image = render_room_shell(
        size=size,
        palette=palette,
        materials=RoomMaterials(
            wall_thickness=0,
            wall_texture="none",
            floor_texture="none",
            texture_strength=0,
        ),
        include_outline=True,
    )
    draw = ImageDraw.Draw(image)

    _arrow(draw, *AXIS_SEGMENTS["A"], color="#1677FF", width=20)
    _arrow(draw, *AXIS_SEGMENTS["B"], color="#E5484D", width=20)

    label_font = _font(62)
    small_font = _font(28)
    draw.rounded_rectangle((190, 680, 310, 770), radius=24, fill="#FFFFFFF2", outline="#1677FF", width=5)
    draw.text((228, 688), "A", font=label_font, fill="#1677FF")
    draw.rounded_rectangle((714, 680, 834, 770), radius=24, fill="#FFFFFFF2", outline="#E5484D", width=5)
    draw.text((752, 688), "B", font=label_font, fill="#E5484D")

    draw.rounded_rectangle((258, 558, 766, 652), radius=28, fill="#FFFFFFF2", outline="#363A40", width=4)
    title = "ONLY A / B FLOOR AXES"
    title_box = draw.textbbox((0, 0), title, font=small_font)
    title_width = title_box[2] - title_box[0]
    draw.text(((size - title_width) // 2, 587), title, font=small_font, fill="#25282C")

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Render the fixed A/B floor-axis guide.")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    print(render_axis_orientation_guide(args.output))


if __name__ == "__main__":
    main()
