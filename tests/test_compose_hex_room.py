import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw


SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from compose_hex_room import (  # noqa: E402
    CANONICAL_GEOMETRY,
    ForegroundValidationError,
    RoomPalette,
    compose_hex_room,
    floor_mask,
    place_foreground,
    prepare_foreground,
    render_contact_shadow,
    render_room_shell,
    support_band_mask,
)


class GeometryTests(unittest.TestCase):
    def test_floor_is_exact_two_to_one_isometric_parallelogram(self):
        junction = CANONICAL_GEOMETRY["junction"]
        lower_left = CANONICAL_GEOMETRY["lower_left"]
        lower_right = CANONICAL_GEOMETRY["lower_right"]
        bottom = CANONICAL_GEOMETRY["bottom"]

        self.assertEqual(
            (junction[0] + bottom[0], junction[1] + bottom[1]),
            (lower_left[0] + lower_right[0], lower_left[1] + lower_right[1]),
        )
        for start, end in (
            (junction, lower_left),
            (junction, lower_right),
            (lower_left, bottom),
            (lower_right, bottom),
        ):
            dx = abs(end[0] - start[0])
            dy = abs(end[1] - start[1])
            self.assertEqual(dx, 2 * dy)

    def test_floor_mask_has_fixed_bounds_and_membership(self):
        mask = floor_mask(1024, supersample=1)

        self.assertEqual(mask.getbbox(), (112, 520, 913, 921))
        for point in ((512, 520), (112, 720), (512, 760), (512, 920)):
            self.assertEqual(mask.getpixel(point), 255)
        for point in ((512, 519), (111, 720), (913, 720), (512, 921), (100, 100)):
            self.assertEqual(mask.getpixel(point), 0)

    def test_shell_owns_three_independent_planes_and_transparent_exterior(self):
        palette = RoomPalette(
            left_wall="#112233",
            right_wall="#445566",
            floor="#778899",
            outline="#000000",
            seam="#000000",
        )
        shell = render_room_shell(size=1024, palette=palette, supersample=1)

        self.assertEqual(shell.getpixel((260, 400)), (17, 34, 51, 255))
        self.assertEqual(shell.getpixel((764, 400)), (68, 85, 102, 255))
        self.assertEqual(shell.getpixel((512, 760)), (119, 136, 153, 255))
        for point in ((0, 0), (1023, 0), (0, 1023), (1023, 1023)):
            self.assertEqual(shell.getpixel(point)[3], 0)


class ForegroundTests(unittest.TestCase):
    def test_rejects_empty_and_fully_opaque_foregrounds(self):
        empty = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        opaque = Image.new("RGBA", (64, 64), (20, 30, 40, 255))
        visually_opaque = Image.new("RGBA", (64, 64), (20, 30, 40, 249))

        with self.assertRaises(ForegroundValidationError):
            prepare_foreground(empty)
        with self.assertRaises(ForegroundValidationError):
            prepare_foreground(opaque)
        with self.assertRaises(ForegroundValidationError):
            prepare_foreground(visually_opaque)

    def test_trims_transparent_padding_and_preserves_aspect_ratio(self):
        source = Image.new("RGBA", (240, 180), (0, 0, 0, 0))
        ImageDraw.Draw(source).rectangle((40, 50, 159, 109), fill=(220, 80, 70, 255))

        prepared = prepare_foreground(source, max_size=(60, 60))

        self.assertEqual(prepared.source_bbox, (40, 50, 160, 110))
        self.assertEqual(prepared.image.size, (60, 30))
        self.assertAlmostEqual(prepared.scale, 0.5, places=3)

    def test_rejects_unbounded_prepared_foreground_dimensions_before_resizing(self):
        source = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
        ImageDraw.Draw(source).ellipse((10, 10, 89, 89), fill=(220, 80, 70, 255))

        with self.assertRaises(ValueError):
            prepare_foreground(source, max_size=(100000, 100000))

    def test_visible_contact_lands_on_fixed_anchor_despite_source_padding(self):
        source = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
        ImageDraw.Draw(source).rounded_rectangle(
            (90, 40, 209, 199), radius=20, fill=(250, 100, 130, 255)
        )
        prepared = prepare_foreground(source, max_size=(240, 320))

        placed = place_foreground(prepared, canvas_size=1024, anchor=(512, 760))
        visible_bbox = placed.layer.getchannel("A").point(
            lambda value: 255 if value >= 8 else 0
        ).getbbox()

        self.assertEqual(placed.contact, (512, 760))
        self.assertIsNotNone(visible_bbox)
        self.assertEqual(visible_bbox[3] - 1, 760)

    def test_support_band_is_contained_by_floor(self):
        source = Image.new("RGBA", (620, 300), (0, 0, 0, 0))
        ImageDraw.Draw(source).rounded_rectangle(
            (10, 10, 609, 289), radius=35, fill=(100, 170, 230, 255)
        )
        prepared = prepare_foreground(source, max_size=(600, 500))
        placed = place_foreground(prepared, canvas_size=1024, anchor=(512, 760))

        support = support_band_mask(placed.layer, threshold=8)
        outside = ImageChops.subtract(support, floor_mask(1024, supersample=1))
        self.assertIsNone(outside.getbbox())

    def test_contact_shadow_is_clipped_to_floor(self):
        floor = floor_mask(1024, supersample=1)
        shadow = render_contact_shadow(
            size=1024,
            anchor=(512, 760),
            footprint_width=520,
            floor=floor,
        )

        outside = ImageChops.subtract(shadow.getchannel("A"), floor)
        self.assertIsNone(outside.getbbox())
        self.assertGreater(shadow.getchannel("A").getpixel((512, 770)), 0)


class CompositionTests(unittest.TestCase):
    def test_composition_exports_fixed_rgba_png(self):
        foreground = Image.new("RGBA", (200, 260), (0, 0, 0, 0))
        ImageDraw.Draw(foreground).ellipse((30, 10, 169, 249), fill=(245, 245, 240, 255))

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "room.png"
            result = compose_hex_room(foreground, output_path=output)
            saved = Image.open(output)

            self.assertEqual(saved.mode, "RGBA")
            self.assertEqual(saved.size, (1024, 1024))
            self.assertEqual(result.contact, (512, 760))
            for point in ((0, 0), (1023, 0), (0, 1023), (1023, 1023)):
                self.assertEqual(saved.getpixel(point)[3], 0)


if __name__ == "__main__":
    unittest.main()
