"""Check the browser PNG exports against the PhotoCraft proof run."""

import json
from pathlib import Path

import numpy as np
from PIL import Image

def check_gengar_damage(image):
    """Check actual ink. A stretched plus barely changes the full-card score."""
    for attack, y in (("Poltergeist", 1149), ("Prize Count", 1480)):
        crop = image.crop((1237, y, 1362, y + 76)).convert("RGB")
        ink = np.asarray(crop).max(axis=2) < 90
        edges = np.flatnonzero(np.diff(np.r_[False, ink.any(axis=0), False]))
        assert len(edges) == 6, f"{attack}: expected two digits and a separate plus"
        left, _, _, end, start, right = edges
        digits = np.where(ink[:, left:end])[0]
        plus = np.where(ink[:, start:right])[0]
        height = np.ptp(digits) + 1
        assert 6 <= digits.min() <= 11, f"{attack}: damage row offset"
        assert 3 <= start - end <= 8, f"{attack}: plus spacing"
        assert end - left >= 70, f"{attack}: compressed digits"
        # Compare whole pixels. For 60px digits the lower bound is 19.2px.
        low, high = round(0.32 * height), round(0.46 * height)
        assert low <= np.ptp(plus) + 1 <= high, f"{attack}: plus height"
        assert low <= right - start <= high, f"{attack}: plus width"
        assert abs(plus.max() - digits.max()) <= 2, f"{attack}: plus baseline"


def check_registered_art(image, card):
    """Check the central illustration against the provider, independently of PhotoCraft."""
    cid = card["id"]
    ext = "png" if card["scan"].endswith(".png") else "webp"
    scan_path = ROOT.parent / f"images/scans/{cid}.{ext}"
    x, y = (card["x"], card["y"]) if card.get("dark") else json.loads(
        (ROOT / f"dist/library/{card['plan']}.json").read_text()
    )["rect"][:2]
    width, height = card["warp"]
    _, _, left, top, right, bottom = card["crop"]
    with Image.open(scan_path) as scan:
        expected = scan.convert("RGB").resize(
            (width, height), Image.Resampling.LANCZOS, box=(left, top, right, bottom)
        )
    # Exclude bevels, portraits and frame edges from the pixel comparison.
    inset = (width // 10, height // 10, width * 9 // 10, height * 9 // 10)
    actual = image.crop((x, y, x + width, y + height)).convert("RGB")
    difference = np.asarray(actual.crop(inset), dtype=np.int16) - np.asarray(expected.crop(inset))
    assert np.abs(difference).mean() < 4, f"{cid}: artwork has shifted or softened"


def check_layouts(cards):
    """Validate the compiled geometry even for cards outside the print proofs."""
    modified, registered = set(), set()
    for cid, card in cards.items():
        if card.get("unsupported"):
            continue
        if card.get("dark"):
            size = [1257, 793]
            for move in card["dark"]["moves"]:
                damage = move.get("damage") or ""
                if damage and not damage.isdigit():
                    mark = move["mark"]
                    assert damage[:-1].isdigit() and mark["symbol"] == damage[-1].translate(
                        str.maketrans("x−", "×-")), cid
                    assert 0 < mark["width"] < mark["reserve"] - mark["inset"], cid
                    assert 0 < mark["height"] <= 1 - mark["lift"], cid
                    modified.add(cid)
        else:
            plan = json.loads((ROOT / f"dist/library/{card['plan']}.json").read_text())
            size = plan["rect"][2:]
            for i, line in enumerate(plan["lines"]):
                if line["label"].endswith(" damage"):
                    assert line["text"].isdigit(), cid
                if not line["label"].endswith(" damage modifier"):
                    continue
                digits = plan["lines"][i - 1]
                assert i and digits["label"] + " modifier" == line["label"], cid
                left, top, end, bottom = digits["box"]
                x, y, right, base = line["box"]
                assert left < end < x < right and top <= y < base <= bottom, cid
                if line["text"] == "+":
                    assert x - end >= 0.04 * (bottom - top) and base == bottom, cid
                modified.add(cid)
        if card.get("lanczos"):
            assert card["warp"] == size, cid
            registered.add(cid)
    assert registered and modified
    print(len(registered), "registered layouts,", len(modified), "cards with damage modifiers")


ROOT = Path(__file__).resolve().parent
cards = {c["id"]: c for c in json.loads((ROOT / "dist/library/index.json").read_text())}
check_layouts(cards)
sample = json.loads((ROOT / "proof.json").read_text())
for cid in sample:
    actual = Image.open(ROOT / f"dist-test/{cid}.png")
    # For bundled desktop illustrations, web_proof.py renders the same
    # printing with the independently cropped TCGdex art through PhotoCraft.
    reference = ROOT / f"dist-test/photocraft/{cid}-600dpi.png"
    if not reference.exists():
        reference = ROOT.parent / f"examples/photocraft/{cid}-600dpi.png"
    expected = Image.open(reference)
    assert actual.size == expected.size == (1488, 2079)
    assert all(abs(n - 600) < 0.05 for n in actual.info["dpi"])

    if cid == "ex6-108":
        check_gengar_damage(actual)
        check_gengar_damage(expected)
    if cards[cid].get("lanczos"):
        check_registered_art(actual, cards[cid])

    # Compare visible pixels over white, ignoring RGB hidden under transparent corners.
    def print_pixels(image):
        return np.asarray(
            Image.alpha_composite(
                Image.new("RGBA", image.size, "white"), image.convert("RGBA")
            ),
            dtype=np.int16,
        )

    diff = np.abs(print_pixels(actual) - print_pixels(expected)).max(axis=2)
    print(
        cid,
        "mean absolute max-channel difference",
        round(float(diff.mean()), 2),
        "fraction above 20",
        round(float((diff > 20).mean()), 3),
    )
    # Bound broad regressions while allowing for Canvas kerning and rasterization.
    assert diff.mean() < 9 and (diff > 20).mean() < 0.11, cid
    assert diff[350:880, 205:1290].mean() < 6, cid
