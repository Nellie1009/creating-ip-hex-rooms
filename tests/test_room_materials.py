import sys
import unittest
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw


SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from compose_hex_room import (  # noqa: E402
    RoomMaterials,
    RoomPalette,
    _shell_outer_points,
    floor_mask,
    geometry_for_size,
    left_wall_mask,
    outer_room_mask,
    render_floor_texture,
    render_room_shell,
    render_room_structure,
    render_wall_texture,
    right_wall_mask,
    wood_floor_segments,
)


class MaterialGeometryTests(unittest.TestCase):
    def setUp(self):
        self.palette = RoomPalette(
            left_wall="#FFF2AE",
            right_wall="#DDF3C8",
            floor="#E6C58D",
            outline="#312A20",
            seam="#695941",
        )

    def test_wall_and_floor_textures_are_visible_and_clipped_to_their_planes(self):
        materials = RoomMaterials(
            wall_texture="plaster",
            floor_texture="wood",
            texture_strength=40,
        )
        wall = render_wall_texture(
            size=1024, palette=self.palette, materials=materials, supersample=1
        )
        floor = render_floor_texture(
            size=1024, palette=self.palette, materials=materials, supersample=1
        )

        walls = ImageChops.lighter(
            left_wall_mask(1024, supersample=1),
            right_wall_mask(1024, supersample=1),
        )
        self.assertIsNotNone(wall.getchannel("A").getbbox())
        self.assertIsNotNone(floor.getchannel("A").getbbox())
        self.assertIsNone(ImageChops.subtract(wall.getchannel("A"), walls).getbbox())
        self.assertIsNone(
            ImageChops.subtract(
                floor.getchannel("A"), floor_mask(1024, supersample=1)
            ).getbbox()
        )
        self.assertLessEqual(max(wall.getchannel("A").getextrema()), 40)
        self.assertLessEqual(max(floor.getchannel("A").getextrema()), 40)

    def test_wood_floor_segments_use_both_and_only_legal_isometric_axes(self):
        segments = wood_floor_segments(1024)
        self.assertGreater(len(segments), 10)

        signs = set()
        for start, end in segments:
            dx = end[0] - start[0]
            dy = end[1] - start[1]
            self.assertNotEqual(dx, 0)
            self.assertEqual(abs(dx), 2 * abs(dy))
            signs.add(1 if dx * dy > 0 else -1)
        self.assertEqual(signs, {-1, 1})

    def test_thick_structure_extrudes_real_shell_surfaces_outside_inner_room(self):
        materials = RoomMaterials(
            wall_thickness=20,
            wall_texture="none",
            floor_texture="none",
            texture_strength=0,
        )
        structure = render_room_structure(
            size=1024,
            palette=self.palette,
            materials=materials,
            supersample=1,
        )
        alpha = structure.getchannel("A")

        self.assertGreater(alpha.getpixel((300, 168)), 0, "external top wall section is missing")
        self.assertGreater(alpha.getpixel((102, 400)), 0, "external side wall section is missing")
        self.assertGreater(alpha.getpixel((300, 824)), 0, "extruded floor fascia is missing")
        self.assertEqual(alpha.getpixel((300, 614)), 0, "a baseboard is not wall thickness")
        self.assertEqual(alpha.getpixel((504, 300)), 0, "the inner corner must not become a post")
        self.assertGreater(alpha.getpixel((512, 300)), 0, "the thin inner corner seam is missing")

        expected_shell = Image.new("L", (1024, 1024), 0)
        ImageDraw.Draw(expected_shell).polygon(
            [(512, 52), (932, 262), (932, 730), (512, 940), (92, 730), (92, 262)],
            fill=255,
        )
        self.assertIsNone(
            ImageChops.subtract(
                alpha, expected_shell
            ).getbbox()
        )
        self.assertIsNotNone(
            ImageChops.subtract(
                alpha, outer_room_mask(1024, supersample=1)
            ).getbbox(),
            "real thickness must extend beyond the inner room silhouette",
        )

    def test_center_seam_starts_inside_the_room_below_the_top_cap(self):
        palette = RoomPalette(
            left_wall="#111111",
            right_wall="#222222",
            floor="#333333",
            outline="#444444",
            seam="#FF00FF",
        )
        structure = render_room_structure(
            size=1024,
            palette=palette,
            materials=RoomMaterials(
                wall_thickness=20,
                wall_texture="none",
                floor_texture="none",
                texture_strength=0,
            ),
            supersample=1,
        )
        seam = (255, 0, 255, 255)

        self.assertNotEqual(
            structure.getpixel((512, 72)),
            seam,
            "the center seam must not enter the outer top cap",
        )
        self.assertEqual(
            structure.getpixel((512, 76)),
            seam,
            "the center seam must remain visible immediately inside the room",
        )

    def test_floor_fascia_and_wall_cap_share_one_shell_depth(self):
        geometry = geometry_for_size(1024)
        for requested in range(1, 33):
            outer_top, _, _, outer_bottom, _, _ = _shell_outer_points(
                geometry, requested
            )
            self.assertEqual(
                geometry["top"][1] - outer_top[1],
                outer_bottom[1] - geometry["bottom"][1],
                f"requested thickness {requested} split wall and floor depth",
            )

    def test_outer_shell_keeps_exact_isometric_hex_edges(self):
        geometry = geometry_for_size(1024)
        for thickness in range(33):
            vertices = _shell_outer_points(geometry, thickness)
            for start, end in zip(vertices, vertices[1:] + vertices[:1]):
                dx = abs(end[0] - start[0])
                dy = abs(end[1] - start[1])
                if dx:
                    self.assertEqual(
                        dx,
                        2 * dy,
                        f"thickness {thickness} broke an isometric shell edge",
                    )

    def test_default_material_shell_is_deterministic_and_keeps_transparent_exterior(self):
        first = render_room_shell(
            size=1024, palette=self.palette, include_outline=False
        )
        second = render_room_shell(
            size=1024, palette=self.palette, include_outline=False
        )

        self.assertIsNone(ImageChops.difference(first, second).getbbox())
        self.assertEqual(floor_mask(1024, supersample=1).getbbox(), (112, 520, 913, 921))
        for point in ((0, 0), (1023, 0), (0, 1023), (1023, 1023)):
            self.assertEqual(first.getpixel(point)[3], 0)


if __name__ == "__main__":
    unittest.main()
