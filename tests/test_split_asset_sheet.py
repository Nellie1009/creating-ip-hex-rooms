import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw


SKILL_DIR = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_DIR / "scripts" / "split_asset_sheet.py"


class SplitAssetSheetTests(unittest.TestCase):
    def test_splits_three_transparent_slots_into_independent_trimmed_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            sheet = Image.new("RGBA", (300, 120), (0, 0, 0, 0))
            draw = ImageDraw.Draw(sheet)
            draw.rectangle((25, 20, 75, 90), fill=(255, 0, 0, 255))
            draw.rectangle((125, 25, 175, 95), fill=(0, 255, 0, 255))
            draw.rectangle((225, 15, 275, 85), fill=(0, 0, 255, 255))
            source = work / "sheet.png"
            outputs = [work / f"asset-{i}.png" for i in range(3)]
            sheet.save(source)

            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPT),
                    str(source),
                    *(str(path) for path in outputs),
                    "--columns",
                    "3",
                    "--padding",
                    "4",
                ],
                capture_output=True,
                text=True,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("DeprecationWarning", result.stderr)
            for path in outputs:
                image = Image.open(path)
                self.assertEqual(image.mode, "RGBA")
                self.assertIsNotNone(image.getchannel("A").getbbox())
                self.assertLess(image.width, 100)

    def test_rejects_effectively_opaque_sheet(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            source = work / "opaque.png"
            Image.new("RGBA", (200, 100), (20, 20, 20, 255)).save(source)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(work / "a.png"), str(work / "b.png"), "--columns", "2"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("opaque", result.stderr.lower())

    def test_rejects_alpha_crossing_a_slot_separator(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            sheet = Image.new("RGBA", (200, 100), (0, 0, 0, 0))
            draw = ImageDraw.Draw(sheet)
            draw.rectangle((25, 20, 75, 80), fill=(255, 0, 0, 255))
            draw.rectangle((95, 40, 105, 60), fill=(255, 255, 255, 255))
            draw.rectangle((125, 20, 175, 80), fill=(0, 0, 255, 255))
            source = work / "crossing.png"
            sheet.save(source)
            result = subprocess.run(
                [sys.executable, str(SCRIPT), str(source), str(work / "a.png"), str(work / "b.png"), "--columns", "2"],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("separator", result.stderr.lower())


if __name__ == "__main__":
    unittest.main()
