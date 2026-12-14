"""Offline checks for decklist parsing and card naming in scripts/deck.py.

Run: python3 -m unittest tests/test_deck.py -v
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deck  # noqa: E402


class RegistrationTest(unittest.TestCase):
    def test_early_footer_outlier_preserves_art_top_and_recovers_portrait(self):
        scan = mock.Mock(width=600, height=825)
        # Approximate ex2-3, whose bottom frame was originally detected at 375.
        original = (1.194, 1.287, 14, 8.8)
        with mock.patch.object(deck, "estimate_registration", return_value=original):
            sx, sy, tx, ty = deck.frame_registration(scan, "Pokemon", "ex2-3")
            self.assertEqual((sx, tx), (original[0], original[2]))
            self.assertAlmostEqual((96 - ty) / sy, (96 - original[3]) / original[1])
            self.assertAlmostEqual((492 - ty) / sy, 391, delta=2)
            self.assertEqual(deck.frame_registration(scan, "Pokemon", "ex5-3"), original)
            self.assertEqual(deck.frame_registration(scan, "Trainer", "ex2-90"), original)


class DecklistTest(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "list.txt"
            path.write_text(text, encoding="utf-8")
            return deck.parse(path)

    def test_three_line_forms_and_headers(self):
        lines = self.parse(
            "Pokémon: 3\n"
            "4 Rocket's Sneasel ex TRR 103\n"
            " 2 Stantler (UF 32)\n"
            "1x Dark Dragonite (ex7) 15\n"
            "\n# a comment\n"
            "Trainer: 1\n"
            "1 Energy Removal 2 PK 74\n"
            "Total Cards: 8\n"
        )
        self.assertEqual(
            [(line["count"], line["name"], line["set"], line["number"]) for line in lines],
            [(4, "Rocket's Sneasel ex", "TRR", "103"), (2, "Stantler", "UF", "32"),
             (1, "Dark Dragonite", "ex7", "15"), (1, "Energy Removal 2", "PK", "74")],
        )

    def test_unreadable_line_is_kept_as_a_failure(self):
        lines = self.parse("3 something without a set\n")
        self.assertEqual(lines[0]["count"], 3)
        self.assertIn("cannot read", lines[0]["unreadable"])
        item = deck.prepare_or_fail(lines[0], Path(tempfile.gettempdir()))
        self.assertEqual(item["status"], "failed")

    def test_set_codes_map_to_catalogue_ids(self):
        self.assertEqual(deck.catalogue_set("TRR"), "ex7")
        self.assertEqual(deck.catalogue_set("df"), "ex15")
        self.assertEqual(deck.catalogue_set("ex7"), "ex7")
        self.assertEqual(deck.catalogue_set("PR-NP"), "np")

    def test_names_match_star_and_delta(self):
        card, _, note = deck.resolve({"name": "Mew Star", "set": "DF", "number": "101"})
        self.assertEqual((card["id"], note), ("ex15-101", None))
        card, _, note = deck.resolve({"name": "Unown", "set": "UF", "number": "E28"})
        self.assertEqual((card["id"], note), ("ex10-E", None))

    def test_delta_and_two_type_layouts_are_accepted(self):
        from proxy import lookup
        from proxy_photocraft import delta_species, template_variant
        cases = {"ex13-77": ("Basic", "regular", "Lightning", None),       # Pidgey δ
                 "ex15-93": ("Stage 2", "ex Border", "Fire", None),        # Gardevoir ex δ
                 "ex15-101": ("Basic", "Shining", "Water", None),          # Mew ★ δ
                 "ex11-6": ("Stage 2", "regular", "Psychic", "Metal"),     # Gardevoir δ, two types
                 "ex5-8": ("Basic", "regular", "Psychic", "Metal")}        # Jirachi, two types
        for cid, variant in cases.items():
            card, entry = lookup(cid)
            self.assertEqual(template_variant(card, entry), variant, cid)
            self.assertEqual(delta_species(card), "δ" in card["name"], cid)

    def test_windows_filenames(self):
        with mock.patch.object(sys, "platform", "win32"):
            self.assertEqual(deck.image_id("ex10-?"), "ex10-question")
            self.assertEqual(deck.card_file({"name": "Unown ?", "category": "Pokemon",
                                             "printing": "Unown ? (UF ?)", "count": 1}),
                             "1x Unown - (UF -).png")

    def test_card_file_and_merge(self):
        items = deck.merge([
            {"id": "ex7-103", "count": 2, "printing": "Rocket's Sneasel ex (TRR 103)", "category": "Pokemon"},
            {"id": "ex7-103", "count": 2, "printing": "Rocket's Sneasel ex (TRR 103)", "category": "Pokemon"},
        ])
        self.assertEqual(len(items), 1)
        self.assertEqual(deck.card_file(items[0]), "4x Rocket's Sneasel ex (TRR 103).png")


class ImagePoolTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.images = Path(folder.name) / "images"
        for sub in ("scans", "raw", "upscaled"):
            (self.images / sub).mkdir(parents=True)
        patch = mock.patch.object(deck, "IMAGES", self.images)
        patch.start()
        self.addCleanup(patch.stop)

    def touch(self, *parts):
        path = self.images.joinpath(*parts)
        path.write_bytes(b"png")
        return str(path)

    def test_basic_energy_overrides_are_optional(self):
        for number in range(104, 110):
            cid = f"ex1-{number}"
            with self.subTest(card_id=cid):
                raw = {"id": cid, "art": "crop.png", "energy_symbol": "symbol.png"}
                keys = ("art", "energy_symbol")
                self.assertEqual(deck.use_supplied(raw.copy(), keys), raw)
                art = self.touch("upscaled", cid + ".png")
                symbol = self.touch("upscaled", cid + "-symbol.png")
                item = deck.use_supplied(raw.copy(), keys)
                self.assertEqual((item["art"], item["energy_symbol"]), (art, symbol))
                self.assertEqual(item["supplied"], list(keys))

    def test_upscaled_file_used_when_present(self):
        upscaled = self.touch("upscaled", "ex11-97.png")
        item = deck.use_supplied({"id": "ex11-97", "art": "raw.png"}, ("art",))
        self.assertEqual(item["art"], upscaled)
        self.assertEqual(item["supplied"], ["art"])

    def test_nothing_recorded_when_absent(self):
        item = deck.use_supplied({"id": "ex11-97", "art": "crop.png"}, ("art", "portrait", "energy_symbol"))
        self.assertEqual(item, {"id": "ex11-97", "art": "crop.png"})

    def test_symbol_and_portrait_names(self):
        symbol = self.touch("upscaled", "ex11-97-symbol.png")
        portrait = self.touch("upscaled", "ex11-97-portrait.png")
        self.touch("upscaled", "ex11-97.png")  # the art file must not serve as the portrait
        item = deck.use_supplied({"id": "ex11-97"}, ("energy_symbol", "portrait"))
        self.assertEqual((item["energy_symbol"], item["portrait"]), (symbol, portrait))
        self.assertEqual(item["supplied"], ["energy_symbol", "portrait"])

    def test_registered_star_uses_mask_unless_art_is_supplied(self):
        import shutil
        cid = "pop5-16"
        shutil.copyfile(deck.ASSETS / "reference/pop5-16.webp", self.images / "scans/pop5-16.webp")
        line = {"name": "Espeon Star", "set": "pop5", "number": "16", "count": 1}
        remote = {"name": "Espeon Star", "image": "https://example.invalid/x"}
        with mock.patch.object(deck, "tcgdex_record", return_value=remote):
            self.assertNotIn("art", deck.prepare(line, self.images))
            override = self.touch("upscaled", cid + ".png")
            self.assertEqual(deck.prepare(line, self.images)["art"], override)

    def test_upscaled_overrides_bundled_art(self):
        bundled = next(name for name in deck.ART if (deck.ASSETS / "art" / deck.ART[name]).is_file())
        upscaled = self.touch("upscaled", f"{bundled}.png")
        item = deck.use_supplied({"id": bundled}, ("art",))
        self.assertEqual(item["art"], upscaled)

    def test_bundled_art_is_copied_to_raw(self):
        from PIL import Image
        cid = next(name for name in deck.ART if (deck.ASSETS / "art" / deck.ART[name]).is_file())
        card = {"id": cid, "name": "X", "number": "1", "category": "Pokemon"}
        scan = self.images / "scans" / f"{cid}.webp"
        Image.new("RGB", (600, 825)).save(scan, "WEBP")
        remote = {"name": "X", "image": "https://example.invalid/x"}
        with mock.patch.object(deck, "resolve", return_value=(card, {"id": "s"}, None)), \
                mock.patch.object(deck, "tcgdex_record", return_value=remote), \
                mock.patch.object(deck, "compare", return_value=[]), \
                mock.patch.object(deck, "estimate_registration", return_value=(1, 1, 0, 0)), \
                mock.patch.object(deck, "holon_rule", return_value=False):
            item = deck.prepare({"count": 1, "name": "X", "set": "s", "number": "1"}, Path("unused"))
        copy = self.images / "raw" / f"{deck.image_id(cid)}.png"
        self.assertEqual(copy.read_bytes(), (deck.ASSETS / "art" / deck.ART[cid]).read_bytes())
        self.assertNotIn("art", item)  # the renderer uses the bundled file

    def test_existing_scan_is_not_downloaded_again(self):
        scan = Path(self.touch("scans", "ex11-97.webp"))
        with mock.patch.object(deck, "urlopen", side_effect=AssertionError("network")):
            self.assertEqual(deck.fetch("https://example.invalid/high.webp", scan), scan)
        record = Path(self.touch("scans", "ex11-97.json"))
        record.write_text('{"name": "X"}')
        with mock.patch.object(deck, "urlopen", side_effect=AssertionError("network")):
            self.assertEqual(deck.tcgdex_record("ex11-97"), {"name": "X"})

    def test_holo_basic_energy_uses_regular_scan_and_merges_with_regular_printing(self):
        regular_scan = self.touch("scans", "ex1-106.webp")
        self.touch("scans", "ex16-105.webp")
        remote = {"name": "Water Energy", "image": "https://example.invalid/water"}
        colors = {"band": "#28425c", "ink": "#305b90"}
        with mock.patch.object(deck, "tcgdex_record", return_value=remote), \
                mock.patch.object(deck, "crop_basic_from_scan", return_value=((1, 1, 0, 0), colors)):
            holo = deck.prepare({"count": 2, "name": "Water Energy", "set": "PK", "number": "105"}, Path("unused"))
            regular = deck.prepare({"count": 3, "name": "Water Energy", "set": "RS", "number": "106"}, Path("unused"))
        self.assertEqual((holo["id"], holo["scan"], holo["art"]),
                         ("ex1-106", regular_scan, str(self.images / "raw" / "ex1-106.png")))
        self.assertIn("ex16-105", holo["correction"])
        self.assertIsNone(regular["correction"])
        [merged] = deck.merge([regular, holo])
        self.assertEqual(deck.card_file(merged), "5x Water Energy (RS 106).png")
        self.assertEqual(merged["correction"], holo["correction"])


class SharedArtTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.images = Path(folder.name)
        for name in ("scans", "raw", "upscaled"):
            (self.images / name).mkdir()
        for patch in (mock.patch.object(deck, "IMAGES", self.images),
                      mock.patch.object(deck, "SHARED", {"ex15-75": "ex11-93", "ex11-93": "ex11-93"})):
            patch.start()
            self.addCleanup(patch.stop)

    def test_group_member_reads_upscale_under_first_id(self):
        upscaled = self.images / "upscaled" / "ex11-93.png"
        upscaled.write_bytes(b"png")
        (self.images / "upscaled" / "ex15-75.png").write_bytes(b"png")  # own name is ignored
        item = deck.use_supplied({"id": "ex15-75"}, ("art",))
        self.assertEqual(item["art"], str(upscaled))
        self.assertEqual(item["image_id"], "ex11-93")

    def test_printing_in_no_group_uses_own_id(self):
        upscaled = self.images / "upscaled" / "ex2-1.png"
        upscaled.write_bytes(b"png")
        item = deck.use_supplied({"id": "ex2-1"}, ("art",))
        self.assertEqual(item["art"], str(upscaled))
        self.assertNotIn("image_id", item)

    def test_raw_crops_use_first_id(self):
        from PIL import Image
        card = {"id": "ex15-75", "name": "X", "number": "75", "category": "Pokemon"}
        Image.new("RGB", (747, 1038)).save(self.images / "scans" / "ex15-75.webp", "WEBP")
        remote = {"name": "X", "image": "https://example.invalid/x"}
        with mock.patch.object(deck, "resolve", return_value=(card, {"id": "s"}, None)), \
                mock.patch.object(deck, "tcgdex_record", return_value=remote), \
                mock.patch.object(deck, "compare", return_value=[]), \
                mock.patch.object(deck, "estimate_registration", return_value=(1, 1, 0, 0)), \
                mock.patch.object(deck, "holon_rule", return_value=False), \
                mock.patch.dict(deck.ART, clear=True):
            item = deck.prepare({"count": 1, "name": "X", "set": "s", "number": "75"}, Path("unused"))
        self.assertTrue((self.images / "raw" / "ex11-93.png").is_file())
        self.assertFalse((self.images / "raw" / "ex15-75.png").exists())
        self.assertEqual(item["image_id"], "ex11-93")


class SharedArtDataTest(unittest.TestCase):
    def setUp(self):
        self.groups = json.loads((ROOT / "data" / "shared-art.json").read_text(encoding="utf-8"))["groups"]
        self.dates, self.order = {}, {}
        for path in sorted((ROOT / "data" / "rs-pk" / "sets").glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            for card in data["cards"]:
                self.dates[card["id"]] = data["set"]["releaseDate"]
                self.order[card["id"]] = len(self.order)

    def test_every_id_is_in_the_catalogue_and_one_group(self):
        seen = [cid for group in self.groups for cid in group["ids"]]
        self.assertEqual([cid for cid in seen if cid not in self.dates], [])
        self.assertEqual(len(seen), len(set(seen)))
        self.assertTrue(all(len(group["ids"]) > 1 for group in self.groups))

    def test_ids_are_in_release_order(self):
        for group in self.groups:
            keys = [(self.dates[cid], self.order[cid]) for cid in group["ids"]]
            self.assertEqual(keys, sorted(keys), group["name"])

    def test_loaded_map_names_the_first_id(self):
        self.assertEqual(deck.image_id("ex15-75"), "ex11-93")
        self.assertEqual(deck.image_id("ex11-93"), "ex11-93")
        self.assertEqual(deck.image_id("ex9-87"), "ex9-87")  # in no group


# Not tested: a crop from a real scan and a download, because both need the network.

if __name__ == "__main__":
    unittest.main()
