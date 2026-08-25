import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image


SKILL_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SKILL_ROOT / "scripts"))

from render_axis_orientation_guide import (  # noqa: E402
    AXIS_SEGMENTS,
    render_axis_orientation_guide,
)


class AxisGuideTests(unittest.TestCase):
    def test_guide_uses_the_exact_two_lower_hex_edges(self):
        self.assertEqual(
            AXIS_SEGMENTS,
            {
                "A": ((112, 720), (512, 920)),
                "B": ((512, 920), (912, 720)),
            },
        )

    def test_renders_fixed_rgba_reference_with_transparent_exterior(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "guide.png"
            returned = render_axis_orientation_guide(output)
            with Image.open(returned) as image:
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.size, (1024, 1024))
                axis_a = image.getpixel((312, 820))
                axis_b = image.getpixel((712, 820))
                self.assertGreater(axis_a[2], axis_a[0], "exact A edge must be blue")
                self.assertGreater(axis_b[0], axis_b[2], "exact B edge must be red")
                for point in ((0, 0), (1023, 0), (0, 1023), (1023, 1023)):
                    self.assertEqual(image.getpixel(point)[3], 0)


if __name__ == "__main__":
    unittest.main()
