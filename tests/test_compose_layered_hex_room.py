import json
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw


SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from compose_layered_hex_room import (  # noqa: E402
    AXIS_VECTORS,
    LayerManifest,
    LayerManifestError,
    compose_layered_hex_room,
    left_wall_mask,
    load_manifest,
    orient_floor_asset,
    project_wall_asset,
    rectification_coefficients,
    rectify_floor_asset,
    right_wall_mask,
    wall_quad,
)
from compose_hex_room import RoomMaterials, RoomPalette  # noqa: E402


def transparent_fixture(
    color: tuple[int, int, int, int], size: tuple[int, int] = (80, 80)
) -> Image.Image:
    image = Image.new("RGBA", size, (0, 0, 0, 0))
    ImageDraw.Draw(image).rounded_rectangle(
        (10, 8, size[0] - 11, size[1] - 9), radius=8, fill=color
    )
    return image


class AxisTests(unittest.TestCase):
    def test_exposes_only_the_two_floor_edge_vectors(self):
        self.assertEqual(AXIS_VECTORS, {"A": (2, 1), "B": (2, -1)})

    def test_orient_floor_asset_mirrors_only_when_axes_differ(self):
        source = Image.new("RGBA", (40, 20), (0, 0, 0, 0))
        draw = ImageDraw.Draw(source)
        draw.rectangle((2, 4, 9, 15), fill=(255, 0, 0, 255))
        draw.rectangle((30, 4, 37, 15), fill=(0, 0, 255, 255))

        unchanged = orient_floor_asset(source, source_axis="A", target_axis="A")
        mirrored = orient_floor_asset(source, source_axis="A", target_axis="B")

        self.assertEqual(unchanged.getpixel((4, 10)), (255, 0, 0, 255))
        self.assertEqual(mirrored.getpixel((4, 10)), (0, 0, 255, 255))
        self.assertEqual(mirrored.getpixel((35, 10)), (255, 0, 0, 255))

    def test_rejects_any_axis_other_than_a_or_b(self):
        source = transparent_fixture((255, 0, 0, 255))
        with self.assertRaises(LayerManifestError):
            orient_floor_asset(source, source_axis="front", target_axis="A")
        with self.assertRaises(LayerManifestError):
            orient_floor_asset(source, source_axis="A", target_axis="free")

    def test_rectification_maps_measured_slopes_to_exact_a_and_b(self):
        shear, vertical_scale = rectification_coefficients(0.60, -0.57)

        self.assertAlmostEqual(shear + vertical_scale * 0.60, 0.50, places=9)
        self.assertAlmostEqual(shear + vertical_scale * -0.57, -0.50, places=9)

    def test_rectification_preserves_verticals_and_transparent_alpha(self):
        source = Image.new("RGBA", (80, 100), (0, 0, 0, 0))
        ImageDraw.Draw(source).rectangle((30, 10, 40, 90), fill=(255, 0, 0, 255))

        rectified = rectify_floor_asset(source, slope_a=0.60, slope_b=-0.57)

        self.assertEqual(rectified.mode, "RGBA")
        self.assertIsNotNone(rectified.getchannel("A").getbbox())
        red_bbox = rectified.getchannel("R").getbbox()
        self.assertIsNotNone(red_bbox)
        self.assertLessEqual(red_bbox[2] - red_bbox[0], 13, "a vertical source edge must remain vertical")

    def test_rectification_changes_actual_raster_lines_to_exact_slopes(self):
        source = Image.new("RGBA", (240, 180), (0, 0, 0, 0))
        draw = ImageDraw.Draw(source)
        draw.line((20, 20, 220, 140), fill=(255, 0, 0, 255), width=3)
        draw.line((20, 150, 220, 36), fill=(0, 0, 255, 255), width=3)

        rectified = rectify_floor_asset(source, slope_a=0.60, slope_b=-0.57)

        def measured_slope(channel: int) -> float:
            points = []
            for y in range(rectified.height):
                for x in range(rectified.width):
                    pixel = rectified.getpixel((x, y))
                    if pixel[channel] > 180 and pixel[2 - channel] < 80:
                        points.append((x, y))
            mean_x = sum(x for x, _ in points) / len(points)
            mean_y = sum(y for _, y in points) / len(points)
            return sum((x - mean_x) * (y - mean_y) for x, y in points) / sum(
                (x - mean_x) ** 2 for x, _ in points
            )

        self.assertAlmostEqual(measured_slope(0), 0.50, delta=0.02)
        self.assertAlmostEqual(measured_slope(2), -0.50, delta=0.02)

    def test_rejects_unsafe_or_non_isometric_rectification_witnesses(self):
        source = transparent_fixture((255, 0, 0, 255))
        with self.assertRaises(LayerManifestError):
            rectification_coefficients(float("nan"), -0.50)
        with self.assertRaises(LayerManifestError):
            rectification_coefficients(0.50, float("inf"))
        with self.assertRaises(LayerManifestError):
            rectification_coefficients(0.50, 0.40)
        with self.assertRaises(LayerManifestError):
            rectify_floor_asset(source, slope_a=2.0, slope_b=-0.1)

    def test_rectification_cannot_make_an_opaque_floor_asset_look_transparent(self):
        opaque = Image.new("RGBA", (100, 100), (255, 255, 255, 255))
        visually_opaque = Image.new("RGBA", (100, 100), (255, 255, 255, 249))
        visually_empty = Image.new("RGBA", (100, 100), (255, 255, 255, 7))
        with self.assertRaises(LayerManifestError):
            rectify_floor_asset(opaque, slope_a=0.60, slope_b=-0.57)
        with self.assertRaises(LayerManifestError):
            rectify_floor_asset(visually_opaque, slope_a=0.60, slope_b=-0.57)
        with self.assertRaises(LayerManifestError):
            rectify_floor_asset(visually_empty, slope_a=0.60, slope_b=-0.57)


class WallProjectionTests(unittest.TestCase):
    def test_wall_quads_use_exact_room_plane_slopes(self):
        left = wall_quad("left", top_left=(180, 400), width=120, height=100)
        right = wall_quad("right", top_left=(610, 250), width=120, height=100)

        self.assertEqual(left, ((180, 400), (300, 340), (300, 440), (180, 500)))
        self.assertEqual(right, ((610, 250), (730, 310), (730, 410), (610, 350)))
        self.assertEqual(left[1][1] - left[0][1], -(left[1][0] - left[0][0]) // 2)
        self.assertEqual(right[1][1] - right[0][1], (right[1][0] - right[0][0]) // 2)
        self.assertEqual(left[2][0], left[1][0])
        self.assertEqual(right[3][0], right[0][0])

    def test_projected_wall_assets_are_contained_by_selected_wall(self):
        source = transparent_fixture((210, 70, 80, 255), (120, 80))
        left = project_wall_asset(
            source,
            wall="left",
            top_left=(180, 400),
            width=120,
            height=100,
            size=1024,
        )
        right = project_wall_asset(
            source,
            wall="right",
            top_left=(610, 250),
            width=120,
            height=100,
            size=1024,
        )

        left_outside = ImageChops.subtract(left.getchannel("A"), left_wall_mask(1024))
        right_outside = ImageChops.subtract(right.getchannel("A"), right_wall_mask(1024))
        self.assertIsNone(left_outside.getbbox())
        self.assertIsNone(right_outside.getbbox())
        self.assertIsNotNone(left.getchannel("A").getbbox())
        self.assertIsNotNone(right.getchannel("A").getbbox())

    def test_rejects_wrong_wall_and_projection_outside_wall(self):
        source = transparent_fixture((210, 70, 80, 255), (120, 80))
        with self.assertRaises(LayerManifestError):
            wall_quad("ceiling", top_left=(100, 100), width=100, height=80)
        with self.assertRaises(LayerManifestError):
            project_wall_asset(
                source,
                wall="left",
                top_left=(20, 100),
                width=300,
                height=200,
                size=1024,
            )

    def test_rejects_effectively_opaque_wall_assets(self):
        opaque = Image.new("RGBA", (120, 80), (210, 70, 80, 255))
        visually_opaque = Image.new("RGBA", (120, 80), (210, 70, 80, 249))
        visually_empty = Image.new("RGBA", (120, 80), (210, 70, 80, 7))
        with self.assertRaises(LayerManifestError):
            project_wall_asset(
                opaque,
                wall="left",
                top_left=(180, 400),
                width=120,
                height=100,
                size=1024,
            )
        with self.assertRaises(LayerManifestError):
            project_wall_asset(
                visually_opaque,
                wall="left",
                top_left=(180, 400),
                width=120,
                height=100,
                size=1024,
            )
        with self.assertRaises(LayerManifestError):
            project_wall_asset(
                visually_empty,
                wall="left",
                top_left=(180, 400),
                width=120,
                height=100,
                size=1024,
            )


class ManifestCompositionTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.work = Path(self.temp_dir.name)
        self.output = self.work / "layered-room.png"

        self.red_path = self.work / "red.png"
        self.blue_path = self.work / "blue.png"
        self.green_path = self.work / "green.png"
        self.yellow_path = self.work / "yellow.png"
        self.left_wall_path = self.work / "left-wall.png"
        self.right_wall_path = self.work / "right-wall.png"
        transparent_fixture((230, 60, 70, 255)).save(self.red_path)
        transparent_fixture((50, 90, 230, 255)).save(self.blue_path)
        transparent_fixture((40, 180, 90, 255)).save(self.green_path)
        transparent_fixture((245, 205, 40, 255)).save(self.yellow_path)
        transparent_fixture((150, 80, 55, 255), (120, 80)).save(self.left_wall_path)
        transparent_fixture((245, 205, 40, 255), (120, 80)).save(self.right_wall_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_manifest(self, *, bad_axis: bool = False, with_rectification: bool = False) -> Path:
        manifest = {
            "palette": {
                "left_wall": "#FFF2AE",
                "right_wall": "#DDF3C8",
                "floor": "#E6C58D",
                "outline": "#312A20",
                "seam": "#695941",
            },
            "wall_layers": [
                {
                    "path": self.left_wall_path.name,
                    "wall": "left",
                    "top_left": [180, 400],
                    "width": 120,
                    "height": 100,
                },
                {
                    "path": self.right_wall_path.name,
                    "wall": "right",
                    "top_left": [610, 250],
                    "width": 120,
                    "height": 100,
                },
            ],
            "floor_layers": [
                {
                    "path": self.red_path.name,
                    "anchor": [512, 770],
                    "max_size": [100, 100],
                    "source_axis": "A",
                    "target_axis": "A",
                    **({"axis_slopes": {"A": 0.60, "B": -0.57}} if with_rectification else {}),
                },
                {
                    "path": self.blue_path.name,
                    "anchor": [512, 800],
                    "max_size": [100, 100],
                    "source_axis": "A",
                    "target_axis": "free" if bad_axis else "B",
                },
                {
                    "path": self.green_path.name,
                    "anchor": [420, 690],
                    "max_size": [80, 80],
                    "source_axis": "A",
                    "target_axis": "A",
                },
                {
                    "path": self.yellow_path.name,
                    "anchor": [600, 720],
                    "max_size": [80, 80],
                    "source_axis": "B",
                    "target_axis": "B",
                },
            ],
        }
        path = self.work / ("bad.json" if bad_axis else "manifest.json")
        path.write_text(json.dumps(manifest), encoding="utf-8")
        return path

    def test_load_manifest_resolves_paths_and_rejects_bad_axis(self):
        loaded = load_manifest(self._write_manifest(with_rectification=True))
        self.assertEqual(loaded.floor_layers[0].path, self.red_path)
        self.assertEqual(loaded.floor_layers[0].axis_slopes, (0.60, -0.57))
        self.assertEqual(loaded.wall_layers[1].path, self.right_wall_path)
        with self.assertRaises(LayerManifestError):
            load_manifest(self._write_manifest(bad_axis=True))

    def test_load_manifest_accepts_bounded_material_controls_and_rejects_typos(self):
        manifest_path = self._write_manifest()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["materials"] = {
            "wall_thickness": 24,
            "wall_texture": "plaster",
            "floor_texture": "wood",
            "texture_strength": 36,
        }
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        loaded = load_manifest(manifest_path)

        self.assertEqual(loaded.materials.wall_thickness, 24)
        self.assertEqual(loaded.materials.wall_texture, "plaster")
        self.assertEqual(loaded.materials.floor_texture, "wood")
        self.assertEqual(loaded.materials.texture_strength, 36)

        manifest["materials"]["floor_pattern"] = "horizontal"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

        manifest["materials"].pop("floor_pattern")
        manifest["materials"]["wall_thickness"] = 80
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

    def test_rejects_bare_walls_thin_floor_budget_and_unknown_keys(self):
        manifest_path = self._write_manifest()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))

        bare = dict(manifest)
        bare["wall_layers"] = []
        manifest_path.write_text(json.dumps(bare), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

        manifest_path = self._write_manifest()
        unsafe_size = json.loads(manifest_path.read_text(encoding="utf-8"))
        unsafe_size["floor_layers"][0]["max_size"] = [100000, 100000]
        manifest_path.write_text(json.dumps(unsafe_size), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

        manifest_path = self._write_manifest()
        thin = json.loads(manifest_path.read_text(encoding="utf-8"))
        thin["floor_layers"] = thin["floor_layers"][:2]
        manifest_path.write_text(json.dumps(thin), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

        manifest_path = self._write_manifest()
        typo = json.loads(manifest_path.read_text(encoding="utf-8"))
        typo["floor_layers"][0]["axis_slope"] = {"A": 0.5, "B": -0.5}
        manifest_path.write_text(json.dumps(typo), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

        manifest_path = self._write_manifest()
        root_typo = json.loads(manifest_path.read_text(encoding="utf-8"))
        root_typo["pallete"] = root_typo["palette"]
        manifest_path.write_text(json.dumps(root_typo), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

    def test_rejects_invalid_or_transparent_shell_palette_at_load_time(self):
        manifest_path = self._write_manifest()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["palette"]["floor"] = "not-a-color"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

        manifest["palette"]["floor"] = "#00000000"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        with self.assertRaises(LayerManifestError):
            load_manifest(manifest_path)

    def test_direct_layer_manifest_cannot_bypass_required_layer_budget(self):
        empty = LayerManifest(
            palette=RoomPalette(),
            materials=RoomMaterials(),
            wall_layers=(),
            floor_layers=(),
        )
        with self.assertRaises(LayerManifestError):
            compose_layered_hex_room(empty, self.output)

    def test_composes_wall_first_and_floor_layers_in_anchor_depth_order(self):
        result = compose_layered_hex_room(self._write_manifest(), self.output)

        self.assertEqual([layer.anchor[1] for layer in result.floor_layers], [690, 720, 770, 800])
        self.assertEqual(result.floor_layers[-2].name, "red")
        self.assertEqual(result.floor_layers[-1].name, "blue")
        self.assertTrue(all(layer.support_outside_floor is None for layer in result.floor_layers))
        self.assertTrue(all(layer.alpha_outside_wall is None for layer in result.wall_layers))

        overlap = result.image.getpixel((512, 750))
        self.assertGreater(overlap[2], overlap[0], "front blue layer must paint over red")

    def test_exports_fixed_rgba_room_with_transparent_corners(self):
        result = compose_layered_hex_room(self._write_manifest(), self.output)
        saved = Image.open(self.output)

        self.assertEqual(saved.mode, "RGBA")
        self.assertEqual(saved.size, (1024, 1024))
        self.assertEqual(result.image.size, (1024, 1024))
        for point in ((0, 0), (1023, 0), (0, 1023), (1023, 1023)):
            self.assertEqual(saved.getpixel(point)[3], 0)

    def test_equal_depth_floor_layers_keep_manifest_order(self):
        manifest_path = self._write_manifest()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["floor_layers"][0]["anchor"] = [600, 780]
        manifest["floor_layers"][1]["anchor"] = [400, 780]
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        result = compose_layered_hex_room(manifest_path, self.output)

        self.assertEqual(
            [layer.name for layer in result.floor_layers],
            ["green", "yellow", "red", "blue"],
        )

    def test_internal_wall_floor_seam_is_redrawn_above_wall_art(self):
        manifest_path = self._write_manifest()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["wall_layers"][0].update(
            {"top_left": [112, 272], "width": 400, "height": 448}
        )
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        result = compose_layered_hex_room(manifest_path, self.output)

        seam_pixel = result.image.getpixel((300, 626))[:3]
        self.assertLessEqual(
            max(abs(actual - expected) for actual, expected in zip(seam_pixel, (105, 89, 65))),
            1,
        )
        former_baseboard_pixel = result.image.getpixel((300, 614))[:3]
        self.assertLess(
            former_baseboard_pixel[1],
            150,
            "wall thickness must not be simulated by a baseboard over wall artwork",
        )


if __name__ == "__main__":
    unittest.main()
