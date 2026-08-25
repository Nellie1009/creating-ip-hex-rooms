#!/usr/bin/env python3
"""Compose a transparent IP foreground onto a deterministic 2.5D room shell."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFilter, ImageOps


BASE_SIZE = 1024
MAX_PREPARED_DIMENSION = BASE_SIZE * 4
CANONICAL_GEOMETRY: Mapping[str, tuple[int, int]] = {
    "top": (512, 72),
    "upper_left": (112, 272),
    "lower_left": (112, 720),
    "junction": (512, 520),
    "lower_right": (912, 720),
    "upper_right": (912, 272),
    "bottom": (512, 920),
}


class ForegroundValidationError(ValueError):
    """Raised when an image is not a usable transparent foreground layer."""


@dataclass(frozen=True)
class RoomPalette:
    left_wall: str = "#F5DDE3"
    right_wall: str = "#EACBD6"
    floor: str = "#E7B9A8"
    outline: str = "#40383B"
    seam: str = "#6D575D"


@dataclass(frozen=True)
class RoomMaterials:
    """Deterministic shell depth and low-contrast surface finishes."""

    wall_thickness: int = 20
    wall_texture: str = "plaster"
    floor_texture: str = "wood"
    texture_strength: int = 30

    def __post_init__(self) -> None:
        if (
            not isinstance(self.wall_thickness, int)
            or isinstance(self.wall_thickness, bool)
            or not 0 <= self.wall_thickness <= 32
        ):
            raise ValueError("wall_thickness must be an integer from 0 to 32")
        if self.wall_texture not in {"none", "plaster"}:
            raise ValueError("wall_texture must be 'none' or 'plaster'")
        if self.floor_texture not in {"none", "wood"}:
            raise ValueError("floor_texture must be 'none' or 'wood'")
        if (
            not isinstance(self.texture_strength, int)
            or isinstance(self.texture_strength, bool)
            or not 0 <= self.texture_strength <= 64
        ):
            raise ValueError("texture_strength must be an integer from 0 to 64")


@dataclass(frozen=True)
class PreparedForeground:
    image: Image.Image
    source_bbox: tuple[int, int, int, int]
    scale: float
    contact_point: tuple[int, int]


@dataclass(frozen=True)
class PlacedForeground:
    layer: Image.Image
    contact: tuple[int, int]
    paste_position: tuple[int, int]
    scale: float
    source_bbox: tuple[int, int, int, int]
    foreground_size: tuple[int, int]


@dataclass(frozen=True)
class CompositionResult:
    image: Image.Image
    output_path: Path | None
    contact: tuple[int, int]
    paste_position: tuple[int, int]
    scale: float
    source_bbox: tuple[int, int, int, int]
    foreground_size: tuple[int, int]


def _rgba(value: str) -> tuple[int, int, int, int]:
    return ImageColor.getcolor(value, "RGBA")


def geometry_for_size(size: int) -> dict[str, tuple[int, int]]:
    if size < 64:
        raise ValueError("size must be at least 64 pixels")
    return {
        name: (round(x * size / BASE_SIZE), round(y * size / BASE_SIZE))
        for name, (x, y) in CANONICAL_GEOMETRY.items()
    }


def _outer_points(geometry: Mapping[str, tuple[int, int]]) -> list[tuple[int, int]]:
    return [
        geometry["top"],
        geometry["upper_right"],
        geometry["lower_right"],
        geometry["bottom"],
        geometry["lower_left"],
        geometry["upper_left"],
    ]


def _shell_outer_points(
    geometry: Mapping[str, tuple[int, int]],
    thickness: int,
) -> list[tuple[int, int]]:
    """Return the six vertices of a real shell around the fixed inner room."""
    # A 2:1 pixel slope needs an even horizontal offset. Round an odd requested
    # thickness outward by one pixel instead of introducing a near-isometric edge.
    thickness += thickness % 2
    top = geometry["top"]
    upper_right = geometry["upper_right"]
    lower_right = geometry["lower_right"]
    bottom = geometry["bottom"]
    lower_left = geometry["lower_left"]
    upper_left = geometry["upper_left"]
    half = thickness // 2
    return [
        (top[0], top[1] - thickness),
        (upper_right[0] + thickness, upper_right[1] - half),
        (lower_right[0] + thickness, lower_right[1] + half),
        (bottom[0], bottom[1] + thickness),
        (lower_left[0] - thickness, lower_left[1] + half),
        (upper_left[0] - thickness, upper_left[1] - half),
    ]


def _floor_points(geometry: Mapping[str, tuple[int, int]]) -> list[tuple[int, int]]:
    return [
        geometry["junction"],
        geometry["lower_right"],
        geometry["bottom"],
        geometry["lower_left"],
    ]


def _left_wall_points(
    geometry: Mapping[str, tuple[int, int]],
) -> list[tuple[int, int]]:
    return [
        geometry["top"],
        geometry["upper_left"],
        geometry["lower_left"],
        geometry["junction"],
    ]


def _right_wall_points(
    geometry: Mapping[str, tuple[int, int]],
) -> list[tuple[int, int]]:
    return [
        geometry["top"],
        geometry["junction"],
        geometry["lower_right"],
        geometry["upper_right"],
    ]


def _polygon_mask(
    size: int,
    points_getter,
    *,
    supersample: int = 4,
) -> Image.Image:
    if supersample < 1:
        raise ValueError("supersample must be at least 1")
    large_size = size * supersample
    geometry = geometry_for_size(large_size)
    mask = Image.new("L", (large_size, large_size), 0)
    ImageDraw.Draw(mask).polygon(points_getter(geometry), fill=255)
    if supersample == 1:
        return mask
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def floor_mask(size: int = BASE_SIZE, *, supersample: int = 4) -> Image.Image:
    """Return the fixed isometric-rhombus floor mask."""
    return _polygon_mask(size, _floor_points, supersample=supersample)


def left_wall_mask(size: int = BASE_SIZE, *, supersample: int = 4) -> Image.Image:
    """Return the fixed left rear-wall mask."""
    return _polygon_mask(size, _left_wall_points, supersample=supersample)


def right_wall_mask(size: int = BASE_SIZE, *, supersample: int = 4) -> Image.Image:
    """Return the fixed right rear-wall mask."""
    return _polygon_mask(size, _right_wall_points, supersample=supersample)


def outer_room_mask(size: int = BASE_SIZE, *, supersample: int = 4) -> Image.Image:
    """Return the fixed inner room silhouette used to constrain furniture."""
    return _polygon_mask(size, _outer_points, supersample=supersample)


def shell_outer_mask(
    size: int = BASE_SIZE,
    *,
    materials: RoomMaterials = RoomMaterials(),
    supersample: int = 4,
) -> Image.Image:
    """Return the outer silhouette including physical wall and floor thickness."""
    if supersample < 1:
        raise ValueError("supersample must be at least 1")
    large_size = size * supersample
    geometry = geometry_for_size(large_size)
    thickness = round(materials.wall_thickness * large_size / BASE_SIZE)
    mask = Image.new("L", (large_size, large_size), 0)
    ImageDraw.Draw(mask).polygon(
        _shell_outer_points(geometry, thickness),
        fill=255,
    )
    if supersample == 1:
        return mask
    return mask.resize((size, size), Image.Resampling.LANCZOS)


def _mixed_color(
    source: str,
    target: str,
    amount: float,
    *,
    alpha: int = 255,
) -> tuple[int, int, int, int]:
    source_rgba = _rgba(source)
    target_rgba = _rgba(target)
    rgb = tuple(
        round(source_rgba[index] * (1 - amount) + target_rgba[index] * amount)
        for index in range(3)
    )
    return (rgb[0], rgb[1], rgb[2], alpha)


def wood_floor_segments(
    size: int = BASE_SIZE,
) -> tuple[tuple[tuple[int, int], tuple[int, int]], ...]:
    """Return sparse plank seams using only the exact A/B slope families."""
    if size < 64:
        raise ValueError("size must be at least 64 pixels")
    scale = size / BASE_SIZE
    row_step = max(2, round(56 * scale))
    if row_step % 2:
        row_step += 1
    rows = list(
        range(
            round(280 * scale),
            round(670 * scale),
            row_step,
        )
    )
    segments: list[tuple[tuple[int, int], tuple[int, int]]] = []
    long_start_x = -size // 2
    long_end_x = long_start_x + 2 * size
    for intercept in rows:
        segments.append(
            (
                (long_start_x, intercept),
                (long_end_x, intercept + size),
            )
        )

    joint_stride = max(row_step * 3, round(170 * scale))
    for row_index, intercept in enumerate(rows[1:], start=1):
        stagger = (row_index % 3) * (joint_stride // 3)
        for x in range(round(90 * scale) + stagger, size, joint_stride):
            start_y = x // 2 + intercept
            segments.append(
                (
                    (x, start_y),
                    (x + row_step, start_y - row_step // 2),
                )
            )
    return tuple(segments)


def _clipped_texture_layer(
    layer: Image.Image,
    mask: Image.Image,
    *,
    size: int,
    supersample: int,
) -> Image.Image:
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    if supersample > 1:
        return layer.resize((size, size), Image.Resampling.LANCZOS)
    return layer


def render_wall_texture(
    *,
    size: int = BASE_SIZE,
    palette: RoomPalette = RoomPalette(),
    materials: RoomMaterials = RoomMaterials(),
    supersample: int = 1,
) -> Image.Image:
    """Render deterministic plaster marks clipped independently to both walls."""
    if supersample < 1:
        raise ValueError("supersample must be at least 1")
    large_size = size * supersample
    combined = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
    if materials.wall_texture == "none" or materials.texture_strength == 0:
        return combined.resize((size, size)) if supersample > 1 else combined

    scale = large_size / BASE_SIZE
    spacing = max(12, round(38 * scale))
    mark_length = max(4, round(8 * scale))
    mark_width = max(1, round(1.2 * scale))
    radius = max(1, round(1.1 * scale))
    wall_specs = (
        (left_wall_mask(large_size, supersample=1), palette.left_wall, -1, 17),
        (right_wall_mask(large_size, supersample=1), palette.right_wall, 1, 43),
    )
    for mask, base_color, slope_sign, seed_offset in wall_specs:
        plane = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(plane)
        color = _mixed_color(
            base_color,
            palette.seam,
            0.28,
            alpha=materials.texture_strength,
        )
        for grid_y in range(round(104 * scale), round(720 * scale), spacing):
            for grid_x in range(round(128 * scale), round(912 * scale), spacing):
                seed = (grid_x * 73856093) ^ (grid_y * 19349663) ^ seed_offset
                jitter_x = ((seed >> 3) % max(1, spacing // 2)) - spacing // 4
                jitter_y = ((seed >> 11) % max(1, spacing // 2)) - spacing // 4
                x = grid_x + jitter_x
                y = grid_y + jitter_y
                if seed % 4 == 0:
                    draw.ellipse(
                        (x - radius, y - radius, x + radius, y + radius),
                        fill=color,
                    )
                else:
                    draw.line(
                        (
                            (x, y),
                            (x + mark_length, y + slope_sign * mark_length // 2),
                        ),
                        fill=color,
                        width=mark_width,
                    )
        plane.putalpha(ImageChops.multiply(plane.getchannel("A"), mask))
        combined.alpha_composite(plane)
    if supersample > 1:
        combined = combined.resize((size, size), Image.Resampling.LANCZOS)
    return combined


def render_floor_texture(
    *,
    size: int = BASE_SIZE,
    palette: RoomPalette = RoomPalette(),
    materials: RoomMaterials = RoomMaterials(),
    supersample: int = 1,
) -> Image.Image:
    """Render sparse A/B-only wood seams clipped to the fixed floor."""
    if supersample < 1:
        raise ValueError("supersample must be at least 1")
    large_size = size * supersample
    layer = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
    if materials.floor_texture == "none" or materials.texture_strength == 0:
        return layer.resize((size, size)) if supersample > 1 else layer
    draw = ImageDraw.Draw(layer)
    color = _mixed_color(
        palette.floor,
        palette.seam,
        0.34,
        alpha=materials.texture_strength,
    )
    line_width = max(1, round(1.4 * supersample))
    for start, end in wood_floor_segments(large_size):
        draw.line((start, end), fill=color, width=line_width)
    return _clipped_texture_layer(
        layer,
        floor_mask(large_size, supersample=1),
        size=size,
        supersample=supersample,
    )


def render_room_structure(
    *,
    size: int = BASE_SIZE,
    palette: RoomPalette = RoomPalette(),
    materials: RoomMaterials = RoomMaterials(),
    supersample: int = 1,
    seam_width: int = 5,
) -> Image.Image:
    """Render a physical outer shell plus thin inner structural seams."""
    if supersample < 1:
        raise ValueError("supersample must be at least 1")
    large_size = size * supersample
    geometry = geometry_for_size(large_size)
    top = geometry["top"]
    upper_left = geometry["upper_left"]
    lower_left = geometry["lower_left"]
    junction = geometry["junction"]
    lower_right = geometry["lower_right"]
    upper_right = geometry["upper_right"]
    bottom = geometry["bottom"]
    thickness = round(materials.wall_thickness * large_size / BASE_SIZE)

    result = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
    if thickness:
        outer_top, outer_ur, outer_lr, outer_bottom, outer_ll, outer_ul = (
            _shell_outer_points(geometry, thickness)
        )
        shell = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(shell)
        left_cap = _mixed_color(palette.left_wall, "#FFFFFF", 0.62)
        right_cap = _mixed_color(palette.right_wall, "#FFFFFF", 0.56)
        left_return = _mixed_color(palette.left_wall, palette.seam, 0.10)
        right_return = _mixed_color(palette.right_wall, palette.seam, 0.14)
        left_fascia = _mixed_color(palette.floor, palette.seam, 0.24)
        right_fascia = _mixed_color(palette.floor, palette.seam, 0.31)

        draw.polygon([outer_top, outer_ul, upper_left, top], fill=left_cap)
        draw.polygon([outer_top, top, upper_right, outer_ur], fill=right_cap)
        draw.polygon([outer_ul, outer_ll, lower_left, upper_left], fill=left_return)
        draw.polygon([upper_right, lower_right, outer_lr, outer_ur], fill=right_return)
        draw.polygon([lower_left, bottom, outer_bottom, outer_ll], fill=left_fascia)
        draw.polygon([bottom, lower_right, outer_lr, outer_bottom], fill=right_fascia)

        rim = _mixed_color(palette.seam, "#FFFFFF", 0.40)
        edge_width = max(1, round(2 * large_size / BASE_SIZE))
        draw.line([upper_left, top, upper_right], fill=rim, width=edge_width, joint="curve")
        draw.line([upper_left, lower_left], fill=rim, width=edge_width)
        draw.line([upper_right, lower_right], fill=rim, width=edge_width)
        draw.line([lower_left, bottom, lower_right], fill=rim, width=edge_width, joint="curve")
        shell.putalpha(
            ImageChops.multiply(
                shell.getchannel("A"),
                shell_outer_mask(
                    large_size,
                    materials=materials,
                    supersample=1,
                ),
            )
        )
        result.alpha_composite(shell)

    seam_layer = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
    seam_draw = ImageDraw.Draw(seam_layer)
    line_width = max(1, seam_width * supersample)
    seam_color = _rgba(palette.seam)
    # Leave the outer top cap uninterrupted: the center seam starts one
    # half-stroke inside the inner room instead of bleeding into the cap.
    inner_seam_top = (top[0], top[1] + (line_width + 1) // 2)
    seam_draw.line((inner_seam_top, junction), fill=seam_color, width=line_width)
    seam_draw.line(
        (lower_left, junction, lower_right),
        fill=seam_color,
        width=line_width,
        joint="curve",
    )
    result.alpha_composite(seam_layer)
    result.putalpha(
        ImageChops.multiply(
            result.getchannel("A"),
            shell_outer_mask(
                large_size,
                materials=materials,
                supersample=1,
            ),
        )
    )
    if supersample > 1:
        result = result.resize((size, size), Image.Resampling.LANCZOS)
    return result


def _outline_layer(
    size: int,
    *,
    color: str,
    width: int,
    supersample: int,
    materials: RoomMaterials = RoomMaterials(),
) -> Image.Image:
    large_size = size * supersample
    geometry = geometry_for_size(large_size)
    thickness = round(materials.wall_thickness * large_size / BASE_SIZE)
    points = _shell_outer_points(geometry, thickness)
    layer = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
    ImageDraw.Draw(layer).line(
        points + [points[0]],
        fill=_rgba(color),
        width=max(1, width * supersample),
        joint="curve",
    )
    clip = shell_outer_mask(
        large_size,
        materials=materials,
        supersample=1,
    )
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), clip))
    if supersample == 1:
        return layer
    return layer.resize((size, size), Image.Resampling.LANCZOS)


def render_room_shell(
    *,
    size: int = BASE_SIZE,
    palette: RoomPalette = RoomPalette(),
    materials: RoomMaterials = RoomMaterials(),
    supersample: int = 1,
    seam_width: int = 5,
    outline_width: int = 7,
    include_structure: bool = True,
    include_outline: bool = True,
) -> Image.Image:
    """Render fixed planes, deterministic materials, and optional structural trim."""
    if supersample < 1:
        raise ValueError("supersample must be at least 1")
    large_size = size * supersample
    geometry = geometry_for_size(large_size)
    top = geometry["top"]
    upper_left = geometry["upper_left"]
    lower_left = geometry["lower_left"]
    junction = geometry["junction"]
    lower_right = geometry["lower_right"]
    upper_right = geometry["upper_right"]
    bottom = geometry["bottom"]

    shell = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(shell)
    draw.polygon(
        [top, upper_left, lower_left, junction], fill=_rgba(palette.left_wall)
    )
    draw.polygon(
        [top, junction, lower_right, upper_right], fill=_rgba(palette.right_wall)
    )
    draw.polygon(
        [junction, lower_right, bottom, lower_left], fill=_rgba(palette.floor)
    )
    if supersample > 1:
        shell = shell.resize((size, size), Image.Resampling.LANCZOS)
    shell.alpha_composite(
        render_wall_texture(
            size=size,
            palette=palette,
            materials=materials,
            supersample=1,
        )
    )
    shell.alpha_composite(
        render_floor_texture(
            size=size,
            palette=palette,
            materials=materials,
            supersample=1,
        )
    )
    if include_structure:
        shell.alpha_composite(
            render_room_structure(
                size=size,
                palette=palette,
                materials=materials,
                supersample=1,
                seam_width=seam_width,
            )
        )
    if include_outline and outline_width > 0:
        shell.alpha_composite(
            _outline_layer(
                size,
                color=palette.outline,
                width=outline_width,
                supersample=max(4, supersample),
                materials=materials,
            )
        )
    return shell


def _load_foreground(source: Image.Image | str | Path) -> Image.Image:
    if isinstance(source, Image.Image):
        return source.convert("RGBA")
    path = Path(source)
    if not path.is_file():
        raise FileNotFoundError(f"foreground image not found: {path}")
    with Image.open(path) as opened:
        return ImageOps.exif_transpose(opened).convert("RGBA")


def _binary_alpha(image: Image.Image, threshold: int) -> Image.Image:
    return image.getchannel("A").point(
        lambda value: 255 if value >= threshold else 0
    )


def _effectively_opaque(
    image: Image.Image,
    *,
    alpha_threshold: int = 8,
    fraction_limit: float = 0.995,
) -> bool:
    """Return whether nearly the entire canvas is visibly covered."""
    histogram = image.convert("RGBA").getchannel("A").histogram()
    pixel_count = image.width * image.height
    visible_fraction = sum(histogram[alpha_threshold:]) / pixel_count
    return visible_fraction >= fraction_limit


def support_band_mask(
    image: Image.Image,
    *,
    threshold: int = 8,
    band_height: int | None = None,
) -> Image.Image:
    """Return visible pixels in the foreground's lowest contact band."""
    binary = _binary_alpha(image.convert("RGBA"), threshold)
    bbox = binary.getbbox()
    result = Image.new("L", image.size, 0)
    if bbox is None:
        return result
    visible_height = bbox[3] - bbox[1]
    height = band_height or max(4, round(visible_height * 0.03))
    top = max(bbox[1], bbox[3] - height)
    selector = Image.new("L", image.size, 0)
    ImageDraw.Draw(selector).rectangle(
        (bbox[0], top, bbox[2] - 1, bbox[3] - 1), fill=255
    )
    return ImageChops.multiply(binary, selector)


def _weighted_median_x(image: Image.Image, band: Image.Image) -> int:
    alpha = image.getchannel("A")
    bbox = band.getbbox()
    if bbox is None:
        raise ForegroundValidationError("foreground has no visible contact band")
    weights: list[int] = []
    for x in range(bbox[0], bbox[2]):
        weight = 0
        for y in range(bbox[1], bbox[3]):
            if band.getpixel((x, y)):
                weight += alpha.getpixel((x, y))
        weights.append(weight)
    halfway = sum(weights) / 2
    running = 0
    for offset, weight in enumerate(weights):
        running += weight
        if running >= halfway:
            return bbox[0] + offset
    return (bbox[0] + bbox[2] - 1) // 2


def _contact_point(image: Image.Image, threshold: int) -> tuple[int, int]:
    band = support_band_mask(image, threshold=threshold)
    bbox = band.getbbox()
    if bbox is None:
        raise ForegroundValidationError("foreground has no visible contact point")
    return (_weighted_median_x(image, band), bbox[3] - 1)


def prepare_foreground(
    source: Image.Image | str | Path,
    *,
    max_size: tuple[int, int] = (560, 520),
    alpha_threshold: int = 8,
    opaque_fraction_limit: float = 0.995,
) -> PreparedForeground:
    """Validate, alpha-trim, and aspect-fit a generated foreground cluster."""
    if not 1 <= alpha_threshold <= 255:
        raise ValueError("alpha_threshold must be between 1 and 255")
    if min(max_size) < 1:
        raise ValueError("max_size dimensions must be positive")
    if max(max_size) > MAX_PREPARED_DIMENSION:
        raise ValueError(
            f"max_size dimensions cannot exceed {MAX_PREPARED_DIMENSION} pixels"
        )

    image = _load_foreground(source)
    if _effectively_opaque(
        image,
        alpha_threshold=alpha_threshold,
        fraction_limit=opaque_fraction_limit,
    ):
        raise ForegroundValidationError(
            "foreground is effectively opaque; generate a transparent cutout without a room or background"
        )

    binary = _binary_alpha(image, alpha_threshold)
    source_bbox = binary.getbbox()
    if source_bbox is None:
        raise ForegroundValidationError("foreground alpha is empty")

    trimmed = image.crop(source_bbox)
    scale = min(max_size[0] / trimmed.width, max_size[1] / trimmed.height)
    target_size = (
        max(1, round(trimmed.width * scale)),
        max(1, round(trimmed.height * scale)),
    )
    if target_size != trimmed.size:
        trimmed = trimmed.resize(target_size, Image.Resampling.LANCZOS)
    contact = _contact_point(trimmed, alpha_threshold)
    return PreparedForeground(
        image=trimmed,
        source_bbox=source_bbox,
        scale=scale,
        contact_point=contact,
    )


def _resize_prepared(
    prepared: PreparedForeground,
    factor: float,
    threshold: int,
) -> PreparedForeground:
    target_size = (
        max(1, round(prepared.image.width * factor)),
        max(1, round(prepared.image.height * factor)),
    )
    resized = prepared.image.resize(target_size, Image.Resampling.LANCZOS)
    return PreparedForeground(
        image=resized,
        source_bbox=prepared.source_bbox,
        scale=prepared.scale * factor,
        contact_point=_contact_point(resized, threshold),
    )


def _place_once(
    prepared: PreparedForeground,
    *,
    canvas_size: int,
    anchor: tuple[int, int],
) -> tuple[Image.Image, tuple[int, int]]:
    paste = (
        anchor[0] - prepared.contact_point[0],
        anchor[1] - prepared.contact_point[1],
    )
    if (
        paste[0] < 0
        or paste[1] < 0
        or paste[0] + prepared.image.width > canvas_size
        or paste[1] + prepared.image.height > canvas_size
    ):
        raise ForegroundValidationError("foreground would be cropped by the output canvas")
    layer = Image.new("RGBA", (canvas_size, canvas_size), (0, 0, 0, 0))
    layer.alpha_composite(prepared.image, dest=paste)
    return layer, paste


def place_foreground(
    prepared: PreparedForeground,
    *,
    canvas_size: int = BASE_SIZE,
    anchor: tuple[int, int] = (512, 760),
    threshold: int = 8,
    floor: Image.Image | None = None,
    outer: Image.Image | None = None,
) -> PlacedForeground:
    """Place a foreground at a fixed contact point, shrinking only if safety requires."""
    if floor is None:
        floor = floor_mask(canvas_size, supersample=1)
    if outer is None:
        outer = outer_room_mask(canvas_size, supersample=1)
    if floor.size != (canvas_size, canvas_size) or outer.size != (canvas_size, canvas_size):
        raise ValueError("floor and outer masks must match canvas_size")

    current = prepared
    for _ in range(16):
        try:
            layer, paste = _place_once(current, canvas_size=canvas_size, anchor=anchor)
        except ForegroundValidationError:
            current = _resize_prepared(current, 0.9, threshold)
            continue

        support = support_band_mask(layer, threshold=threshold)
        visible = _binary_alpha(layer, threshold)
        support_outside = ImageChops.subtract(support, floor).getbbox()
        silhouette_outside = ImageChops.subtract(visible, outer).getbbox()
        if support_outside is None and silhouette_outside is None:
            return PlacedForeground(
                layer=layer,
                contact=anchor,
                paste_position=paste,
                scale=current.scale,
                source_bbox=current.source_bbox,
                foreground_size=current.image.size,
            )
        current = _resize_prepared(current, 0.9, threshold)

    raise ForegroundValidationError(
        "foreground cannot fit the fixed room while keeping its contact point on the floor"
    )


def render_contact_shadow(
    *,
    size: int = BASE_SIZE,
    anchor: tuple[int, int] = (512, 760),
    footprint_width: int = 320,
    floor: Image.Image | None = None,
    color: str = "#51454A",
    opacity: int = 72,
    blur_radius: int = 14,
) -> Image.Image:
    """Render a soft grounding shadow whose alpha cannot leave the floor plane."""
    if floor is None:
        floor = floor_mask(size)
    if floor.size != (size, size):
        raise ValueError("floor mask must match size")
    width = max(48, min(footprint_width, round(size * 0.62)))
    height = max(18, min(round(width * 0.12), round(size * 0.07)))
    left = anchor[0] - width // 2
    top = anchor[1] - height // 3
    right = left + width
    bottom = top + height

    shadow_alpha = Image.new("L", (size, size), 0)
    ImageDraw.Draw(shadow_alpha).ellipse((left, top, right, bottom), fill=opacity)
    shadow_alpha = shadow_alpha.filter(ImageFilter.GaussianBlur(blur_radius))
    shadow_alpha = ImageChops.multiply(shadow_alpha, floor)
    rgb = _rgba(color)
    shadow = Image.new("RGBA", (size, size), (rgb[0], rgb[1], rgb[2], 0))
    shadow.putalpha(shadow_alpha)
    return shadow


def compose_hex_room(
    foreground: Image.Image | str | Path,
    output_path: str | Path | None = None,
    *,
    size: int = BASE_SIZE,
    palette: RoomPalette = RoomPalette(),
    materials: RoomMaterials = RoomMaterials(),
    anchor: tuple[int, int] | None = None,
    max_foreground_size: tuple[int, int] | None = None,
) -> CompositionResult:
    """Build the final fixed-shell room and optionally save it as an RGBA PNG."""
    scale_ratio = size / BASE_SIZE
    fixed_anchor = anchor or (round(512 * scale_ratio), round(760 * scale_ratio))
    max_size = max_foreground_size or (
        round(560 * scale_ratio),
        round(520 * scale_ratio),
    )
    prepared = prepare_foreground(foreground, max_size=max_size)
    floor = floor_mask(size)
    placed = place_foreground(
        prepared,
        canvas_size=size,
        anchor=fixed_anchor,
        floor=floor_mask(size, supersample=1),
        outer=outer_room_mask(size, supersample=1),
    )

    result = render_room_shell(
        size=size,
        palette=palette,
        materials=materials,
        include_outline=False,
    )
    shadow_width = max(96, round(placed.foreground_size[0] * 0.78))
    result.alpha_composite(
        render_contact_shadow(
            size=size,
            anchor=fixed_anchor,
            footprint_width=shadow_width,
            floor=floor,
        )
    )
    result.alpha_composite(placed.layer)
    result.alpha_composite(
        _outline_layer(
            size,
            color=palette.outline,
            width=max(1, round(7 * scale_ratio)),
            supersample=4,
            materials=materials,
        )
    )

    clip = shell_outer_mask(size, materials=materials)
    result.putalpha(ImageChops.multiply(result.getchannel("A"), clip))

    saved_path: Path | None = None
    if output_path is not None:
        saved_path = Path(output_path)
        saved_path.parent.mkdir(parents=True, exist_ok=True)
        result.save(saved_path, format="PNG", optimize=True)

    return CompositionResult(
        image=result,
        output_path=saved_path,
        contact=placed.contact,
        paste_position=placed.paste_position,
        scale=placed.scale,
        source_bbox=placed.source_bbox,
        foreground_size=placed.foreground_size,
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Ground a transparent IP foreground on a fixed 2.5D hex room."
    )
    parser.add_argument("foreground", type=Path, help="Transparent IP/prop cluster PNG")
    parser.add_argument("output", type=Path, help="Destination RGBA PNG")
    parser.add_argument("--left-wall", default=RoomPalette.left_wall)
    parser.add_argument("--right-wall", default=RoomPalette.right_wall)
    parser.add_argument("--floor", default=RoomPalette.floor)
    parser.add_argument("--outline", default=RoomPalette.outline)
    parser.add_argument("--seam", default=RoomPalette.seam)
    return parser


def main() -> None:
    args = _parser().parse_args()
    palette = RoomPalette(
        left_wall=args.left_wall,
        right_wall=args.right_wall,
        floor=args.floor,
        outline=args.outline,
        seam=args.seam,
    )
    result = compose_hex_room(args.foreground, args.output, palette=palette)
    print(
        json.dumps(
            {
                "output": str(result.output_path),
                "contact": result.contact,
                "paste_position": result.paste_position,
                "foreground_size": result.foreground_size,
                "scale": round(result.scale, 6),
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
