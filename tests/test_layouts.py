"""Offline checks for the layout rules added for the test decklists.

Holon's Pokémon, POP Series Trainers, lettered Unown, and the TCGDex fallback.
Nothing here starts PhotoCraft or downloads a file.

Run: python3 -m unittest tests/test_layouts.py -v
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import deck  # noqa: E402
from proxy_calibration import InkTarget, ink_parts  # noqa: E402
import proxy_holon as holon  # noqa: E402
from proxy import lookup  # noqa: E402
from proxy_layout import era_set  # noqa: E402
from proxy_photocraft import display_text, printed_total, template_variant, trainer_kind  # noqa: E402

HOLON_POKEMON = ("ex11-21", "ex11-22", "ex11-70", "ex11-71", "ex13-44")


class DamageTest(unittest.TestCase):
    def test_modifiers_leave_the_digits_in_their_column(self):
        for suffix in ("+", "×", "x", "-", "−"):
            with self.subTest(suffix=suffix):
                line = InkTarget("Attack damage", "40" + suffix, (627, 568, 679.5, 599), "regular", None)
                number, mark = ink_parts(line)
                self.assertEqual(number.text, "40")
                self.assertAlmostEqual(number.box[2], 665.5, delta=0.1)
                self.assertGreater(mark.box[0], number.box[2])
                self.assertLessEqual(mark.box[2], line.box[2])
                if suffix in ("-", "−"):
                    self.assertLess(mark.box[3] - mark.box[1], 5)
                    self.assertLess(mark.box[3], 594)
                else:
                    self.assertEqual(mark.box[3], 599)
                    self.assertLess(mark.box[3] - mark.box[1], 14)

    def test_numbers_and_body_text_stay_intact(self):
        for label, text in (("Tackle damage", "100"), ("Effect line 1", "40+")):
            line = InkTarget(label, text, (10, 10, 80, 40), "regular", None)
            self.assertEqual(list(ink_parts(line)), [line])


class EarlySetTest(unittest.TestCase):
    def test_shared_pokemon_frames(self):
        for cid, expected in {
            "ex1-99": ("Basic", "ex Border", "Water", None),
            "ex2-5": ("Stage 1", "regular", "Fire", None),
            "ex3-10": ("Stage 2", "regular", "Colorless", None),
            "ex4-9": ("Basic", "regular", "Fighting", "Darkness"),
        }.items():
            with self.subTest(cid=cid):
                self.assertEqual(template_variant(*lookup(cid)), expected)


class HolonTest(unittest.TestCase):
    def test_every_holon_pokemon_is_accepted(self):
        for cid in HOLON_POKEMON:
            card, entry = lookup(cid)
            self.assertTrue(holon.holon_rule(card), cid)
            template_variant(card, entry)  # raises when refused

    def test_other_pokemon_have_no_holon_rule(self):
        for cid in ("ex7-4", "ex15-93", "ex10-E"):
            card, _ = lookup(cid)
            self.assertIsNone(holon.holon_rule(card), cid)

    def test_short_rule_breaks_as_printed(self):
        """ex11-71 prints three lines of 14, 10 and 5 words, at about size 20."""
        card, _ = lookup("ex11-71")
        lines, size = holon.rule_lines(display_text(card["rules"][0], card))
        self.assertEqual([line[0] for line in lines], [14, 10, 5])
        self.assertEqual(size, 20)

    def test_rule_lines_stay_in_the_box(self):
        for cid in HOLON_POKEMON:
            card, _ = lookup(cid)
            lines, size = holon.rule_lines(display_text(card["rules"][0], card))
            for count, left, top, right, baseline in lines:
                self.assertGreaterEqual(top, holon.TEXT_TOP - 1, cid)
                self.assertLessEqual(baseline + holon.DESCENT * size, holon.TEXT_BOTTOM + 0.5, cid)
                self.assertLessEqual(right, holon._right_limit(baseline) + 1, cid)


class SetRulesTest(unittest.TestCase):
    def test_pop_sets_use_the_ex_set_of_their_time(self):
        self.assertEqual({s: era_set(s) for s in ("pop1", "pop2", "pop3", "pop4", "pop5")},
                         {"pop1": "ex6", "pop2": "ex10", "pop3": "ex12", "pop4": "ex14", "pop5": "ex16"})
        self.assertEqual(era_set("ex7"), "ex7")

    def test_pop_star_layout_is_limited_to_verified_printings(self):
        for cid, element in (("pop5-16", "Psychic"), ("pop5-17", "Darkness")):
            self.assertEqual(template_variant(*lookup(cid)), ("Basic", "Shining", element, None))
        with self.assertRaises(ValueError):
            template_variant(*lookup("pop5-15"))

    def test_all_catalogue_stars_have_registered_art(self):
        from proxy_stars import MASKS, artwork
        from proxy import CACHE, read_json
        stars = {card["id"] for entry in read_json(CACHE / "index.json")["sets"]
                 for card in read_json(CACHE / entry["file"])["cards"] if "Star" in card.get("subtypes", [])}
        self.assertEqual(stars, set(MASKS) | {"ex8-107"})
        for cid in ("pop5-16", "pop5-17", "ex8-105", "ex8-107"):
            art, layer, x, y = artwork(cid)
            self.assertTrue(x < 0 or y < 0 or x + layer.width > art.width or y + layer.height > art.height)
            self.assertEqual(layer.getchannel("A").getextrema(), (0, 255))

    def test_pop_trainer_is_accepted(self):
        card, entry = lookup("pop4-9")
        self.assertEqual(trainer_kind(card, entry, {}), "Supporter")

    def test_lettered_unown_prints_its_own_total(self):
        card, entry = lookup("ex10-E")
        self.assertEqual(printed_total(card, entry), 28)
        card, entry = lookup("ex10-32")
        self.assertEqual(printed_total(card, entry), entry["printedTotal"])


class TcgdexFallbackTest(unittest.TestCase):
    def test_404_means_no_record(self):
        missing = HTTPError("https://api.tcgdex.net/v2/en/cards/ex10-E", 404, "Not Found", {}, None)

        def fail(url, target):
            raise ValueError(f"Could not download {url}: {missing}") from missing

        with mock.patch.object(deck, "fetch", fail):
            self.assertIsNone(deck.tcgdex_record("ex10-E"))

    def test_other_errors_still_fail(self):
        broken = HTTPError("https://api.tcgdex.net/v2/en/cards/ex7-4", 500, "Server Error", {}, None)

        def fail(url, target):
            raise ValueError(f"Could not download {url}: {broken}") from broken

        with mock.patch.object(deck, "fetch", fail):
            with self.assertRaises(ValueError):
                deck.tcgdex_record("ex7-4")


if __name__ == "__main__":
    unittest.main()
