import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image


SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from normalize_hex_room import normalize_image  # noqa: E402


class NormalizeHexRoomTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.work = Path(self.temp_dir.name)
        self.source = self.work / "source.png"
        self.output = self.work / "output.png"
        Image.new("RGB", (640, 480), (220, 40, 60)).save(self.source)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_exports_exact_size_with_transparent_exterior(self):
        normalize_image(self.source, self.output)

        result = Image.open(self.output).convert("RGBA")
        self.assertEqual(result.size, (1024, 1024))
        self.assertEqual(result.getpixel((0, 0))[3], 0)
        self.assertEqual(result.getpixel((1023, 1023))[3], 0)
        self.assertGreater(result.getpixel((512, 512))[3], 0)

    def test_preserves_image_color_in_hex_interior(self):
        normalize_image(self.source, self.output, outline=None)

        center = Image.open(self.output).convert("RGBA").getpixel((512, 512))
        self.assertEqual(center, (220, 40, 60, 255))

    def test_supports_opaque_exterior_color(self):
        normalize_image(
            self.source,
            self.output,
            size=128,
            exterior="#F6F2EA",
            outline=None,
        )

        result = Image.open(self.output).convert("RGBA")
        self.assertEqual(result.size, (128, 128))
        self.assertEqual(result.getpixel((0, 0)), (246, 242, 234, 255))
        self.assertEqual(result.getpixel((64, 64)), (220, 40, 60, 255))

    def test_draws_requested_outline_on_hex_edge(self):
        normalize_image(
            self.source,
            self.output,
            outline="#1F2933",
            outline_width=10,
        )

        result = Image.open(self.output).convert("RGBA")
        edge_patch = [
            result.getpixel((x, y))
            for x in range(504, 521)
            for y in range(58, 76)
        ]
        self.assertTrue(any(pixel[:3] == (31, 41, 51) and pixel[3] > 0 for pixel in edge_patch))


if __name__ == "__main__":
    unittest.main()
