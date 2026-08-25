#!/usr/bin/env python3
"""Compose manifest-defined wall and floor layers into the fixed hex room."""

from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from compose_hex_room import (
    BASE_SIZE,
    RoomMaterials,
    RoomPalette,
    _binary_alpha,
    _effectively_opaque,
    _load_foreground,
    _outline_layer,
    _polygon_mask,
    _rgba,
    floor_mask,
    geometry_for_size,
    outer_room_mask,
    place_foreground,
    prepare_foreground,
    render_contact_shadow,
    render_room_structure,
    render_room_shell,
    shell_outer_mask,
    support_band_mask,
)


AXIS_VECTORS: Mapping[str, tuple[int, int]] = {"A": (2, 1), "B": (2, -1)}


class LayerManifestError(ValueError):
    """Raised when a layered-room manifest or asset violates the room contract."""


@dataclass(frozen=True)
class WallLayerSpec:
    path: Path
    wall: str
    top_left: tuple[int, int]
    width: int
    height: int


@dataclass(frozen=True)
class FloorLayerSpec:
    path: Path
    anchor: tuple[int, int]
    max_size: tuple[int, int]
    source_axis: str
    target_axis: str
    axis_slopes: tuple[float, float] | None


@dataclass(frozen=True)
class LayerManifest:
    palette: RoomPalette
    materials: RoomMaterials
    wall_layers: tuple[WallLayerSpec, ...]
    floor_layers: tuple[FloorLayerSpec, ...]


@dataclass(frozen=True)
class WallLayerMetadata:
    name: str
    wall: str
    alpha_outside_wall: tuple[int, int, int, int] | None


@dataclass(frozen=True)
class FloorLayerMetadata:
    name: str
    anchor: tuple[int, int]
    source_axis: str
    target_axis: str
    axis_slopes: tuple[float, float] | None
    support_outside_floor: tuple[int, int, int, int] | None
    paste_position: tuple[int, int]
    foreground_size: tuple[int, int]
    scale: float


@dataclass(frozen=True)
class LayeredCompositionResult:
    image: Image.Image
    output_path: Path | None
    wall_layers: tuple[WallLayerMetadata, ...]
    floor_layers: tuple[FloorLayerMetadata, ...]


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


def left_wall_mask(size: int = BASE_SIZE, *, supersample: int = 4) -> Image.Image:
    """Return the fixed left-wall mask."""
    return _polygon_mask(size, _left_wall_points, supersample=supersample)


def right_wall_mask(size: int = BASE_SIZE, *, supersample: int = 4) -> Image.Image:
    """Return the fixed right-wall mask."""
    return _polygon_mask(size, _right_wall_points, supersample=supersample)


def _validate_axis(axis: str, field: str) -> None:
    if axis not in AXIS_VECTORS:
        raise LayerManifestError(f"{field} must be 'A' or 'B'; got {axis!r}")


def orient_floor_asset(
    source: Image.Image | str | Path,
    *,
    source_axis: str,
    target_axis: str,
) -> Image.Image:
    """Mirror a floor cutout exactly when changing between legal room axes."""
    _validate_axis(source_axis, "source_axis")
    _validate_axis(target_axis, "target_axis")
    image = _load_foreground(source)
    if source_axis == target_axis:
        return image.copy()
    return ImageOps.mirror(image)


def rectification_coefficients(
    slope_a: float,
    slope_b: float,
) -> tuple[float, float]:
    """Return `(shear, vertical_scale)` mapping measured axes to ±0.5."""
    values = (slope_a, slope_b)
    if any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        for value in values
    ):
        raise LayerManifestError("axis slopes must be finite numbers")
    slope_a = float(slope_a)
    slope_b = float(slope_b)
    if not 0.25 <= slope_a <= 0.85 or not -0.85 <= slope_b <= -0.25:
        raise LayerManifestError(
            "axis rectification is only a minor repair: A must be 0.25..0.85 and B -0.85..-0.25"
        )
    gap = slope_a - slope_b
    if gap <= 0.5:
        raise LayerManifestError("axis slope witnesses are too close for safe rectification")
    vertical_scale = 1.0 / gap
    shear = 0.5 - vertical_scale * slope_a
    if not 0.75 <= vertical_scale <= 1.25 or abs(shear) > 0.20:
        raise LayerManifestError(
            "axis correction would distort the asset too strongly; regenerate it against the guide"
        )
    return (shear, vertical_scale)


def rectify_floor_asset(
    source: Image.Image | str | Path,
    *,
    slope_a: float,
    slope_b: float,
) -> Image.Image:
    """Apply a bounded affine repair so measured floor axes become exactly ±0.5."""
    shear, vertical_scale = rectification_coefficients(slope_a, slope_b)
    image = _load_foreground(source)
    if _effectively_opaque(image):
        raise LayerManifestError(
            "floor layer is effectively opaque before rectification; remove the baked background or fake checkerboard"
        )
    bbox = _binary_alpha(image, 8).getbbox()
    if bbox is None:
        raise LayerManifestError("floor layer alpha is empty")
    image = image.crop(bbox)
    width, height = image.size

    corners = (
        (0, 0),
        (width - 1, 0),
        (0, height - 1),
        (width - 1, height - 1),
    )
    transformed_y = [shear * x + vertical_scale * y for x, y in corners]
    minimum_y = math.floor(min(transformed_y))
    maximum_y = math.ceil(max(transformed_y))
    padding = 2
    translation = -minimum_y + padding
    output_height = maximum_y - minimum_y + 1 + 2 * padding
    inverse = (
        1,
        0,
        0,
        -shear / vertical_scale,
        1 / vertical_scale,
        -translation / vertical_scale,
    )
    rectified = image.transform(
        (width, output_height),
        Image.Transform.AFFINE,
        inverse,
        resample=Image.Resampling.BICUBIC,
    )
    if _binary_alpha(rectified, 8).getbbox() is None:
        raise LayerManifestError("axis rectification produced an empty floor layer")
    return rectified


def wall_quad(
    wall: str,
    *,
    top_left: tuple[int, int],
    width: int,
    height: int,
) -> tuple[tuple[int, int], tuple[int, int], tuple[int, int], tuple[int, int]]:
    """Return a wall asset's projected quadrilateral in room coordinates."""
    if wall not in {"left", "right"}:
        raise LayerManifestError(f"wall must be 'left' or 'right'; got {wall!r}")
    if width <= 0 or height <= 0:
        raise LayerManifestError("wall layer width and height must be positive")
    if width % 2:
        raise LayerManifestError("wall layer width must be even for the exact 2:1 slope")
    x, y = top_left
    half = width // 2
    if wall == "left":
        return ((x, y), (x + width, y - half), (x + width, y + height - half), (x, y + height))
    return ((x, y), (x + width, y + half), (x + width, y + height + half), (x, y + height))


def _projection_inside_wall(
    quad: tuple[tuple[int, int], ...],
    wall: str,
    size: int,
) -> bool:
    if any(x < 0 or y < 0 or x >= size or y >= size for x, y in quad):
        return False
    geometry = geometry_for_size(size)
    wall_points = _left_wall_points(geometry) if wall == "left" else _right_wall_points(geometry)
    wall_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(wall_mask).polygon(wall_points, fill=255)
    quad_mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(quad_mask).polygon(quad, fill=255)
    return ImageChops.subtract(quad_mask, wall_mask).getbbox() is None


def project_wall_asset(
    source: Image.Image | str | Path,
    *,
    wall: str,
    top_left: tuple[int, int],
    width: int,
    height: int,
    size: int = BASE_SIZE,
) -> Image.Image:
    """Shear a flat transparent asset onto one exact fixed wall plane."""
    quad = wall_quad(wall, top_left=top_left, width=width, height=height)
    if not _projection_inside_wall(quad, wall, size):
        raise LayerManifestError(f"projected {wall} wall layer leaves its wall plane")

    image = _load_foreground(source)
    if _effectively_opaque(image):
        raise LayerManifestError(
            "wall layer is effectively opaque; remove the baked background or fake checkerboard"
        )
    alpha_bbox = _binary_alpha(image, 8).getbbox()
    if alpha_bbox is None:
        raise LayerManifestError("wall layer alpha is empty")
    image = image.crop(alpha_bbox).resize((width, height), Image.Resampling.LANCZOS)

    half = width // 2
    projected = image.transform(
        (width, height + half),
        Image.Transform.AFFINE,
        (1, 0, 0, 0.5, 1, -half) if wall == "left" else (1, 0, 0, -0.5, 1, 0),
        resample=Image.Resampling.BICUBIC,
    )
    layer = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    paste = (top_left[0], top_left[1] - half) if wall == "left" else top_left
    layer.alpha_composite(projected, dest=paste)

    raw_mask = (
        left_wall_mask(size, supersample=1)
        if wall == "left"
        else right_wall_mask(size, supersample=1)
    )
    tolerant_raw_mask = raw_mask.filter(ImageFilter.MaxFilter(3))
    raw_outside = ImageChops.subtract(
        _binary_alpha(layer, 8), tolerant_raw_mask
    ).getbbox()
    if raw_outside is not None:
        raise LayerManifestError(
            f"projected {wall} wall layer alpha leaves its wall plane at {raw_outside}"
        )

    mask = left_wall_mask(size) if wall == "left" else right_wall_mask(size)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    if _binary_alpha(layer, 8).getbbox() is None:
        raise LayerManifestError("projected wall layer has no visible pixels")
    return layer


def _pair(value: object, field: str) -> tuple[int, int]:
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(isinstance(item, int) and not isinstance(item, bool) for item in value)
    ):
        raise LayerManifestError(f"{field} must be a two-integer array")
    return (value[0], value[1])


def _mapping(value: object, field: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise LayerManifestError(f"{field} must be an object")
    return value


def _asset_path(base: Path, raw: object, field: str) -> Path:
    if not isinstance(raw, str) or not raw.strip():
        raise LayerManifestError(f"{field} must be a non-empty path string")
    path = Path(raw)
    if not path.is_absolute():
        path = base / path
    path = path.absolute()
    if not path.is_file():
        raise LayerManifestError(f"asset does not exist: {path}")
    return path


def _validate_palette(palette: RoomPalette) -> None:
    if not isinstance(palette, RoomPalette):
        raise LayerManifestError("palette must be a RoomPalette")
    for field in ("left_wall", "right_wall", "floor", "outline", "seam"):
        value = getattr(palette, field)
        try:
            rgba = _rgba(value)
        except (TypeError, ValueError) as error:
            raise LayerManifestError(
                f"palette.{field} is not a valid color: {value!r}"
            ) from error
        if rgba[3] != 255:
            raise LayerManifestError(f"palette.{field} must be fully opaque")


def validate_layer_manifest(spec: LayerManifest) -> LayerManifest:
    """Apply the fixed-room contract to parsed and programmatic manifests alike."""
    if not isinstance(spec, LayerManifest):
        raise LayerManifestError("manifest must be a LayerManifest")
    _validate_palette(spec.palette)
    if not isinstance(spec.materials, RoomMaterials):
        raise LayerManifestError("materials must be a RoomMaterials")

    if not 2 <= len(spec.wall_layers) <= 4:
        raise LayerManifestError("the fixed room requires 2 to 4 wall layers")
    if not 4 <= len(spec.floor_layers) <= 6:
        raise LayerManifestError(
            "the fixed room requires one primary plus 3 to 5 additional floor layers"
        )

    wall_sides: set[str] = set()
    for index, item in enumerate(spec.wall_layers):
        if not isinstance(item, WallLayerSpec) or not item.path.is_file():
            raise LayerManifestError(f"wall_layers[{index}] is not a valid existing asset")
        wall_sides.add(item.wall)
        quad = wall_quad(
            item.wall,
            top_left=item.top_left,
            width=item.width,
            height=item.height,
        )
        if not _projection_inside_wall(quad, item.wall, BASE_SIZE):
            raise LayerManifestError(
                f"projected {item.wall} wall layer leaves its wall plane"
            )
    if wall_sides != {"left", "right"}:
        raise LayerManifestError("the fixed room requires at least one layer on each wall")

    raw_floor = floor_mask(BASE_SIZE, supersample=1)
    for index, item in enumerate(spec.floor_layers):
        if not isinstance(item, FloorLayerSpec) or not item.path.is_file():
            raise LayerManifestError(f"floor_layers[{index}] is not a valid existing asset")
        if min(item.max_size) <= 0 or max(item.max_size) > BASE_SIZE:
            raise LayerManifestError(
                f"floor_layers[{index}].max_size must be positive and no larger than {BASE_SIZE}"
            )
        _validate_axis(item.source_axis, f"floor_layers[{index}].source_axis")
        _validate_axis(item.target_axis, f"floor_layers[{index}].target_axis")
        if item.axis_slopes is not None:
            rectification_coefficients(*item.axis_slopes)
        if not (0 <= item.anchor[0] < BASE_SIZE and 0 <= item.anchor[1] < BASE_SIZE):
            raise LayerManifestError(f"floor_layers[{index}].anchor leaves the canvas")
        if raw_floor.getpixel(item.anchor) == 0:
            raise LayerManifestError(f"floor_layers[{index}].anchor must lie on the floor")
    return spec


def load_manifest(path: str | Path) -> LayerManifest:
    """Load and strictly validate a layered-room JSON manifest."""
    manifest_path = Path(path).absolute()
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise LayerManifestError(f"cannot read manifest {manifest_path}: {error}") from error
    root = _mapping(data, "manifest")
    allowed_root_keys = {"palette", "materials", "wall_layers", "floor_layers"}
    unknown_root_keys = set(root) - allowed_root_keys
    if unknown_root_keys:
        raise LayerManifestError(f"unknown manifest keys: {sorted(unknown_root_keys)}")
    base = manifest_path.parent

    raw_palette = _mapping(root.get("palette", {}), "palette")
    allowed_palette = {"left_wall", "right_wall", "floor", "outline", "seam"}
    unknown_palette = set(raw_palette) - allowed_palette
    if unknown_palette:
        raise LayerManifestError(f"unknown palette keys: {sorted(unknown_palette)}")
    defaults = RoomPalette()
    palette_values = {
        name: raw_palette.get(name, getattr(defaults, name)) for name in allowed_palette
    }
    if not all(isinstance(value, str) for value in palette_values.values()):
        raise LayerManifestError("all palette values must be color strings")
    palette = RoomPalette(**palette_values)

    raw_materials = _mapping(root.get("materials", {}), "materials")
    allowed_materials = {
        "wall_thickness",
        "wall_texture",
        "floor_texture",
        "texture_strength",
    }
    unknown_materials = set(raw_materials) - allowed_materials
    if unknown_materials:
        raise LayerManifestError(
            f"unknown materials keys: {sorted(unknown_materials)}"
        )
    material_defaults = RoomMaterials()
    material_values = {
        name: raw_materials.get(name, getattr(material_defaults, name))
        for name in allowed_materials
    }
    try:
        materials = RoomMaterials(**material_values)
    except (TypeError, ValueError) as error:
        raise LayerManifestError(f"invalid materials: {error}") from error

    raw_walls = root.get("wall_layers", [])
    raw_floors = root.get("floor_layers", [])
    if not isinstance(raw_walls, list) or not isinstance(raw_floors, list):
        raise LayerManifestError("wall_layers and floor_layers must be arrays")

    walls: list[WallLayerSpec] = []
    for index, item in enumerate(raw_walls):
        layer = _mapping(item, f"wall_layers[{index}]")
        allowed_wall_keys = {"path", "wall", "top_left", "width", "height"}
        unknown_wall_keys = set(layer) - allowed_wall_keys
        if unknown_wall_keys:
            raise LayerManifestError(
                f"unknown wall_layers[{index}] keys: {sorted(unknown_wall_keys)}"
            )
        wall = layer.get("wall")
        if wall not in {"left", "right"}:
            raise LayerManifestError(f"wall_layers[{index}].wall must be 'left' or 'right'")
        width = layer.get("width")
        height = layer.get("height")
        if not isinstance(width, int) or isinstance(width, bool):
            raise LayerManifestError(f"wall_layers[{index}].width must be an integer")
        if not isinstance(height, int) or isinstance(height, bool):
            raise LayerManifestError(f"wall_layers[{index}].height must be an integer")
        top_left = _pair(layer.get("top_left"), f"wall_layers[{index}].top_left")
        wall_quad(wall, top_left=top_left, width=width, height=height)
        walls.append(
            WallLayerSpec(
                path=_asset_path(base, layer.get("path"), f"wall_layers[{index}].path"),
                wall=wall,
                top_left=top_left,
                width=width,
                height=height,
            )
        )

    floors: list[FloorLayerSpec] = []
    raw_floor = floor_mask(BASE_SIZE, supersample=1)
    for index, item in enumerate(raw_floors):
        layer = _mapping(item, f"floor_layers[{index}]")
        allowed_floor_keys = {
            "path",
            "anchor",
            "max_size",
            "source_axis",
            "target_axis",
            "axis_slopes",
        }
        unknown_floor_keys = set(layer) - allowed_floor_keys
        if unknown_floor_keys:
            raise LayerManifestError(
                f"unknown floor_layers[{index}] keys: {sorted(unknown_floor_keys)}"
            )
        anchor = _pair(layer.get("anchor"), f"floor_layers[{index}].anchor")
        max_size = _pair(layer.get("max_size"), f"floor_layers[{index}].max_size")
        if min(max_size) <= 0:
            raise LayerManifestError(f"floor_layers[{index}].max_size must be positive")
        source_axis = layer.get("source_axis")
        target_axis = layer.get("target_axis")
        if not isinstance(source_axis, str) or not isinstance(target_axis, str):
            raise LayerManifestError(f"floor_layers[{index}] axes must be strings")
        _validate_axis(source_axis, f"floor_layers[{index}].source_axis")
        _validate_axis(target_axis, f"floor_layers[{index}].target_axis")
        raw_slopes = layer.get("axis_slopes")
        axis_slopes: tuple[float, float] | None = None
        if raw_slopes is not None:
            slopes = _mapping(raw_slopes, f"floor_layers[{index}].axis_slopes")
            if set(slopes) != {"A", "B"}:
                raise LayerManifestError(
                    f"floor_layers[{index}].axis_slopes must contain exactly A and B"
                )
            slope_a = slopes["A"]
            slope_b = slopes["B"]
            rectification_coefficients(slope_a, slope_b)
            axis_slopes = (float(slope_a), float(slope_b))
        if not (0 <= anchor[0] < BASE_SIZE and 0 <= anchor[1] < BASE_SIZE):
            raise LayerManifestError(f"floor_layers[{index}].anchor leaves the canvas")
        if raw_floor.getpixel(anchor) == 0:
            raise LayerManifestError(f"floor_layers[{index}].anchor must lie on the floor")
        floors.append(
            FloorLayerSpec(
                path=_asset_path(base, layer.get("path"), f"floor_layers[{index}].path"),
                anchor=anchor,
                max_size=max_size,
                source_axis=source_axis,
                target_axis=target_axis,
                axis_slopes=axis_slopes,
            )
        )

    return validate_layer_manifest(
        LayerManifest(
            palette=palette,
            materials=materials,
            wall_layers=tuple(walls),
            floor_layers=tuple(floors),
        )
    )


def render_internal_seams(
    *,
    size: int = BASE_SIZE,
    palette: RoomPalette = RoomPalette(),
    supersample: int = 4,
    seam_width: int = 5,
) -> Image.Image:
    """Render structural seams above wall art so plane boundaries stay explicit."""
    large_size = size * supersample
    geometry = geometry_for_size(large_size)
    layer = Image.new("RGBA", (large_size, large_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    width = max(1, seam_width * supersample)
    color = _rgba(palette.seam)
    inner_seam_top = (
        geometry["top"][0],
        geometry["top"][1] + (width + 1) // 2,
    )
    draw.line([inner_seam_top, geometry["junction"]], fill=color, width=width)
    draw.line(
        [geometry["lower_left"], geometry["junction"], geometry["lower_right"]],
        fill=color,
        width=width,
        joint="curve",
    )
    if supersample > 1:
        layer = layer.resize((size, size), Image.Resampling.LANCZOS)
    return layer


def compose_layered_hex_room(
    manifest: LayerManifest | str | Path,
    output_path: str | Path | None = None,
) -> LayeredCompositionResult:
    """Compose wall decorations and independently grounded A/B floor layers."""
    spec = (
        load_manifest(manifest)
        if not isinstance(manifest, LayerManifest)
        else validate_layer_manifest(manifest)
    )
    size = BASE_SIZE
    result = render_room_shell(
        size=size,
        palette=spec.palette,
        materials=spec.materials,
        include_structure=False,
        include_outline=False,
    )

    wall_metadata: list[WallLayerMetadata] = []
    for item in spec.wall_layers:
        layer = project_wall_asset(
            item.path,
            wall=item.wall,
            top_left=item.top_left,
            width=item.width,
            height=item.height,
            size=size,
        )
        wall_mask = left_wall_mask(size) if item.wall == "left" else right_wall_mask(size)
        outside = ImageChops.subtract(layer.getchannel("A"), wall_mask).getbbox()
        result.alpha_composite(layer)
        wall_metadata.append(
            WallLayerMetadata(
                name=item.path.stem,
                wall=item.wall,
                alpha_outside_wall=outside,
            )
        )

    result.alpha_composite(
        render_room_structure(
            size=size,
            palette=spec.palette,
            materials=spec.materials,
        )
    )

    raw_floor = floor_mask(size, supersample=1)
    antialiased_floor = floor_mask(size)
    raw_outer = outer_room_mask(size, supersample=1)
    floor_metadata: list[FloorLayerMetadata] = []
    for item in sorted(spec.floor_layers, key=lambda layer: layer.anchor[1]):
        source: Image.Image | Path = item.path
        if item.axis_slopes is not None:
            source = rectify_floor_asset(
                source,
                slope_a=item.axis_slopes[0],
                slope_b=item.axis_slopes[1],
            )
        oriented = orient_floor_asset(
            source,
            source_axis=item.source_axis,
            target_axis=item.target_axis,
        )
        prepared = prepare_foreground(oriented, max_size=item.max_size)
        placed = place_foreground(
            prepared,
            canvas_size=size,
            anchor=item.anchor,
            floor=raw_floor,
            outer=raw_outer,
        )
        shadow_width = max(48, round(placed.foreground_size[0] * 0.74))
        result.alpha_composite(
            render_contact_shadow(
                size=size,
                anchor=item.anchor,
                footprint_width=shadow_width,
                floor=antialiased_floor,
                opacity=52,
                blur_radius=10,
            )
        )
        result.alpha_composite(placed.layer)
        support_outside = ImageChops.subtract(
            support_band_mask(placed.layer), raw_floor
        ).getbbox()
        floor_metadata.append(
            FloorLayerMetadata(
                name=item.path.stem,
                anchor=item.anchor,
                source_axis=item.source_axis,
                target_axis=item.target_axis,
                axis_slopes=item.axis_slopes,
                support_outside_floor=support_outside,
                paste_position=placed.paste_position,
                foreground_size=placed.foreground_size,
                scale=placed.scale,
            )
        )

    result.alpha_composite(
        _outline_layer(
            size,
            color=spec.palette.outline,
            width=7,
            supersample=4,
            materials=spec.materials,
        )
    )
    result.putalpha(
        ImageChops.multiply(
            result.getchannel("A"),
            shell_outer_mask(size, materials=spec.materials),
        )
    )

    saved_path: Path | None = None
    if output_path is not None:
        saved_path = Path(output_path)
        saved_path.parent.mkdir(parents=True, exist_ok=True)
        result.save(saved_path, format="PNG", optimize=True)

    return LayeredCompositionResult(
        image=result,
        output_path=saved_path,
        wall_layers=tuple(wall_metadata),
        floor_layers=tuple(floor_metadata),
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Compose manifest-defined wall and floor layers into a fixed 2.5D hex room."
    )
    parser.add_argument("manifest", type=Path, help="Layer manifest JSON")
    parser.add_argument("output", type=Path, help="Destination 1024x1024 RGBA PNG")
    return parser


def main() -> None:
    args = _parser().parse_args()
    result = compose_layered_hex_room(args.manifest, args.output)
    print(
        json.dumps(
            {
                "output": str(result.output_path),
                "wall_layers": [layer.__dict__ for layer in result.wall_layers],
                "floor_layers": [layer.__dict__ for layer in result.floor_layers],
            },
            ensure_ascii=False,
            default=list,
        )
    )


if __name__ == "__main__":
    main()
