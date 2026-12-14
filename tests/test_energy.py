"""Checks for the Energy renderer (scripts/proxy_energy.py).

Run with:
    python3 -m unittest discover -s tests -v

The scan helpers run on a synthetic card, so no download is needed. One test
renders React Energy through the CLI with synthetic art and symbol images; it
needs the PhotoCraft CLI (or PHOTOCRAFT_CLI).
"""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import proxy_energy as energy  # noqa: E402

PROXY = ROOT / "scripts/proxy.py"
from proxy_runtime import photocraft_path  # noqa: E402


def synthetic_scan():
    """A 600 x 825 card: yellow border, silver plate, capsule with one orb, dark art."""
    scan = Image.new("RGB", (600, 825), (245, 224, 40))
    draw = ImageDraw.Draw(scan)
    draw.rectangle((28, 24, 571, 800), fill=(60, 80, 90))
    draw.rectangle((28, 24, 571, 92), fill=(236, 227, 210))
    draw.rounded_rectangle((330, 28, 560, 80), radius=24, fill=(236, 232, 218))
    draw.ellipse((487, 29, 538, 80), fill=(90, 90, 92))
    return scan


class EnergyTests(unittest.TestCase):
    def test_register_scan_finds_the_border(self):
        sx, sy, tx, ty = energy.register_scan(synthetic_scan())
        # The body spans scan x 28-572 and y 24-801 here.
        self.assertAlmostEqual(sx * 28 + tx, energy.BODY[0], delta=1.5)
        self.assertAlmostEqual(sx * 572 + tx, energy.BODY[2], delta=1.5)
        self.assertAlmostEqual(sy * 24 + ty, energy.BODY[1], delta=1.5)

    def test_crops_have_the_documented_boxes(self):
        scan = synthetic_scan()
        art = energy.crop_art(scan, zoom=1)
        x0, y0, x1, y1 = energy.ENERGY_ART_BOX
        self.assertEqual(art.size, (x1 - x0, y1 - y0))
        symbol = energy.crop_symbol(scan, zoom=4)
        x0, y0, x1, y1 = energy.ENERGY_SYMBOL_BOX
        self.assertEqual(symbol.size, ((x1 - x0) * 4, (y1 - y0) * 4))
        self.assertEqual(symbol.mode, "RGBA")
        box = symbol.getchannel("A").getbbox()
        self.assertIsNotNone(box)
        self.assertAlmostEqual((box[2] - box[0]) / 4, energy.SYMBOL_HEIGHT, delta=6)

    def test_body_leading_shrinks_with_length(self):
        self.assertEqual(energy.body_leading("x" * 200), energy.LEADING_MAX)
        self.assertEqual(energy.body_leading("x" * 400), energy.LEADING_MIN)
        self.assertGreater(energy.body_leading("x" * 300), energy.body_leading("x" * 320))

    def test_energy_kinds_and_unchecked_sets(self):
        entry = {"id": "ex7"}
        basic = {"category": "Energy", "subtypes": ["Basic"], "name": "Fire Energy", "id": "x"}
        for set_id in ("ex1", "ex9", "ex13", "ex16"):
            self.assertEqual(energy.energy_kind(basic, {"id": set_id}), "Basic")
        with self.assertRaisesRegex(ValueError, "No Basic Energy layout"):
            energy.energy_kind(basic, entry)
        with self.assertRaisesRegex(ValueError, "not an Energy"):
            energy.energy_kind({"category": "Trainer", "subtypes": [], "name": "T", "id": "x"}, entry)
        card = {"category": "Energy", "subtypes": ["Special"], "name": "E", "id": "x", "rules": ["r"]}
        with self.assertRaisesRegex(ValueError, "No Special Energy layout"):
            energy.energy_kind(card, {"id": "ex1"})
        self.assertEqual(energy.energy_kind(card, entry), "Special")
        for set_id in ("ex15", "ex16"):  # Dragon Frontiers and Power Keepers were checked on scans
            self.assertEqual(energy.energy_kind(card, {"id": set_id}), "Special")

    def test_light_panel_is_told_by_its_ink(self):
        """Dark text on the panel means a light panel in the panel's colour; light text means none."""
        panel = Image.new("RGB", (60, 30), (126, 120, 102))
        dark_text = panel.copy()
        ImageDraw.Draw(dark_text).rectangle((5, 10, 40, 14), fill=(40, 40, 38))
        self.assertEqual(energy.light_panel_color(panel, dark_text), "#7e7866")
        grey = Image.new("RGB", (60, 30), (110, 98, 96))
        light_text = grey.copy()
        ImageDraw.Draw(light_text).rectangle((5, 10, 40, 14), fill=(240, 240, 235))
        self.assertIsNone(energy.light_panel_color(grey, light_text))

    def test_crop_special_measures_a_light_panel(self):
        scan = synthetic_scan()
        draw = ImageDraw.Draw(scan)
        # Synthetic scan px = (template - t) / s: the panel runs from about scan y 570 to 790.
        draw.rectangle((28, 575, 571, 790), fill=(142, 133, 104))
        for y in range(610, 740, 22):
            draw.rectangle((70, y, 520, y + 6), fill=(45, 44, 40))
        with tempfile.TemporaryDirectory() as directory:
            art, symbol = Path(directory) / "art.png", Path(directory) / "symbol.png"
            source = Path(directory) / "scan.png"
            scan.save(source)
            _, colors = energy.crop_special_from_scan(source, art, symbol)
            self.assertEqual(colors, {"panel": "#8e8568"})
            _, colors = energy.crop_special_from_scan(self._dark_scan(directory), art, symbol)
            self.assertEqual(colors, {})

    @staticmethod
    def _dark_scan(directory):
        scan = synthetic_scan()
        draw = ImageDraw.Draw(scan)
        for y in range(610, 740, 22):
            draw.rectangle((70, y, 520, y + 6), fill=(240, 240, 235))
        path = Path(directory) / "dark.png"
        scan.save(path)
        return path

    def test_basic_energy_colours(self):
        """The band is the box's median; the ENERGY ink is the letters' fill, not their outline."""
        band = Image.new("RGB", (40, 10), (137, 58, 122))
        ImageDraw.Draw(band).rectangle((5, 3, 9, 6), fill=(20, 20, 20))  # a bit of footer text
        self.assertEqual(energy.band_color(band), "#893a7a")
        plate = Image.new("RGB", (20, 20), (190, 192, 186))
        letters = Image.new("RGB", (60, 30), (190, 192, 186))
        draw = ImageDraw.Draw(letters)
        draw.rectangle((0, 0, 59, 29), outline=(70, 60, 20), width=6)   # dark outline: most of the ink
        draw.rectangle((10, 10, 49, 19), fill=(230, 200, 40))           # bright fill
        self.assertEqual(energy.wordmark_ink(letters, plate), "#e6c828")

    def test_cli_renders_react_energy(self):
        try:
            cli = photocraft_path()
        except ValueError as error:
            self.skipTest(str(error))
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            scan = synthetic_scan()
            energy.crop_art(scan).save(work / "art.png")
            symbol = Image.new("RGBA", (200, 200))
            ImageDraw.Draw(symbol).ellipse((10, 10, 190, 190), fill=(80, 80, 85, 255))
            symbol.save(work / "symbol.png")
            out = work / "react.png"
            result = subprocess.run(
                [sys.executable, str(PROXY), "ex12-82", "--art", str(work / "art.png"),
                 "--energy-symbol", str(work / "symbol.png"), "-o", str(out), "--dpi", "300",
                 "--photocraft", cli],
                capture_output=True, encoding="utf-8")
            self.assertEqual(result.returncode, 0, result.stderr)
            with Image.open(out) as image:
                self.assertEqual(image.size, (744, 1039))
                self.assertAlmostEqual(image.info["dpi"][0], 300, delta=0.1)


if __name__ == "__main__":
    unittest.main()
