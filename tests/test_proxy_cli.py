"""End-to-end checks for the PhotoCraft proxy CLI.

Run with:
    python3 -m unittest discover -s tests -v

The suite renders the real Arcanine ex printing twice, so it needs the
PhotoCraft CLI (or PHOTOCRAFT_CLI) and Pillow. It never writes into assets/.
"""

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
PROXY = ROOT / "scripts/proxy.py"
TEMPLATE = ROOT / "assets/templates/Pokemon.psd"
ENERGY_TEMPLATE = ROOT / "assets/templates/Energy.psd"
TRAINER_TEMPLATE = ROOT / "assets/templates/Trainer.psd"
TYPE_PROFILES = ROOT / "data/type-profiles.json"
MEASUREMENTS = ROOT / "data/print-measurements.json"
ART = ROOT / "assets/art/arcanine-ex-art.png"
PORTRAIT = ROOT / "assets/portraits/58.png"
CARD_DATA = ROOT / "data/rs-pk/sets/ex12.json"
SYMBOL_SHEET = ROOT / "assets/templates/Symbol Sheet.png"
from proxy_runtime import photocraft_path  # noqa: E402


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run_proxy(*args, timeout=180):
    return subprocess.run(
        [sys.executable, str(PROXY), *map(str, args)],
        cwd=ROOT,
        capture_output=True,
        encoding="utf-8",
        timeout=timeout,
    )


def inspect_layers(psd):
    result = subprocess.run(
        [photocraft_path(), "info", str(psd), "--compact"],
        capture_output=True,
        encoding="utf-8",
        timeout=120,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr or result.stdout)
    return json.loads(result.stdout)


def walk_layers(entries):
    for layer in entries:
        yield layer
        yield from walk_layers(layer.get("children") or [])


class ProxyCLITest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="pokemon-proxy-test-"))
        cls.sources = {
            "template": TEMPLATE,
            "energy template": ENERGY_TEMPLATE,
            "trainer template": TRAINER_TEMPLATE,
            "type profiles": TYPE_PROFILES,
            "measurements": MEASUREMENTS,
            "art": ART,
            "portrait": PORTRAIT,
            "card data": CARD_DATA,
            "symbol sheet": SYMBOL_SHEET,
        }
        cls.before = {name: sha256(path) for name, path in cls.sources.items()}
        cls.png = cls.tmp / "arcanine.png"
        cls.psd = cls.tmp / "arcanine.psd"
        cls.render = run_proxy(
            "Arcanine ex",
            "-o", cls.png,
            "--layered", cls.psd,
            "--force",
        )

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_01_lookup_resolves_printing(self):
        result = run_proxy("Arcanine ex", "--lookup")
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = json.loads(result.stdout)
        self.assertEqual(payload["card"]["id"], "ex12-83")
        self.assertEqual(payload["card"]["name"], "Arcanine ex")
        self.assertEqual(payload["set"]["id"], "ex12")

    def test_02_render_png_and_layered(self):
        self.assertEqual(self.render.returncode, 0, self.render.stderr)
        self.assertTrue(self.png.is_file(), self.render.stdout + self.render.stderr)
        self.assertTrue(self.psd.is_file(), self.render.stdout + self.render.stderr)

        with Image.open(self.png) as image:
            self.assertEqual(image.size, (1488, 2079))
            density = image.info.get("dpi", (0, 0))
            self.assertTrue(all(abs(ppi - 600) <= 0.05 for ppi in density), density)
        self.assertGreater(self.png.stat().st_size, 1_000_000)

        self.assertEqual(self.psd.read_bytes()[:4], b"8BPS")
        self.assertGreater(self.psd.stat().st_size, 10_000_000)

        document = inspect_layers(self.psd)
        self.assertEqual((document["width"], document["height"]), (1488, 2079))
        layers = list(walk_layers(document["layers"]))
        self.assertGreaterEqual(sum(layer["kind"] == "Type" for layer in layers), 10)
        names = {layer["name"] for layer in layers}
        self.assertIn("Name", names)
        self.assertIn("HP", names)
        self.assertNotIn("Card name", names)
        self.assertTrue(any(name == "art" for name in names), names)
        by_name = {layer["name"]: layer for layer in layers}
        self.assertEqual(by_name["Name"]["kind"], "Type")
        self.assertEqual(by_name["HP"]["kind"], "Type")
        self.assertEqual(by_name["HP"]["text"]["text"], "120 HP")
        visible_marks = [
            layer["name"] for layer in layers
            if layer["visible"] and layer["name"].casefold().startswith("metagross101")
        ]
        self.assertEqual(visible_marks, [], "template author mark must stay hidden on exports")

    def test_03_render_is_reproducible(self):
        self.assertEqual(self.render.returncode, 0, self.render.stderr)
        second = self.tmp / "arcanine-again.png"
        result = run_proxy("Arcanine ex", "-o", second, "--force")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sha256(self.png), sha256(second))

    def test_04_sources_are_unchanged(self):
        after = {name: sha256(path) for name, path in self.sources.items()}
        self.assertEqual(self.before, after)

    def test_custom_masters_reopen_with_editable_variants(self):
        def children(layer):
            return {child["name"]: child for child in layer["children"]}

        def roots(path):
            return {layer["name"]: layer for layer in inspect_layers(path)["layers"]}

        pokemon = roots(TEMPLATE)
        trainer = roots(TRAINER_TEMPLATE)
        energy = roots(ENERGY_TEMPLATE)
        for master in (pokemon, trainer):
            self.assertEqual(master["Name"]["kind"], "Type")
            self.assertEqual(master["Team Rocket R"]["kind"], "Smart Object")
        for family, element in (("Dual Dark", "Lightning"), ("Dual Metal", "Psychic")):
            group = children(pokemon["Textures"])[family]
            self.assertTrue(group["hasMask"])
            self.assertEqual(children(group)["Cloud saturation"]["kind"], "Adjustment")
            self.assertIn(element, children(group))
        for stage in ("STAGE 1", "STAGE 2"):
            bar = children(pokemon["Dark Stage Bars"])[stage]
            self.assertTrue(children(bar)["Stage 1 Gradient"]["hasMask"])
        self.assertEqual(pokemon["Holon capsule well"]["kind"], "Shape")
        self.assertEqual(energy["Energy wordmark"]["kind"], "Type")
        for name in ("Panel", "Light panel", "Footer band", "Capsule", "Plate"):
            self.assertEqual(energy[name]["kind"], "Shape")

    def test_05_invalid_inputs_fail(self):
        missing = run_proxy("No such card")
        self.assertNotEqual(missing.returncode, 0)
        self.assertIn("No RS–PK printing", missing.stderr)

        bad_dpi = run_proxy("Arcanine ex", "--dpi", "100", "-o", self.tmp / "bad.png", "--force")
        self.assertNotEqual(bad_dpi.returncode, 0)

        bad_suffix = run_proxy("Arcanine ex", "-o", self.tmp / "bad.jpg", "--force")
        self.assertNotEqual(bad_suffix.returncode, 0)

        before = sha256(ART)
        overwrite = run_proxy("Arcanine ex", "-o", ART, "--force")
        self.assertNotEqual(overwrite.returncode, 0)
        self.assertIn("cannot overwrite a source image", overwrite.stderr)
        self.assertEqual(before, sha256(ART))


if __name__ == "__main__":
    unittest.main()
