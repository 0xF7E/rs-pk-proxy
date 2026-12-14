"""Stage only the files needed by the static reader, never the source art library."""

from dataclasses import asdict
import json
import shutil
from pathlib import Path

from PIL import Image

from proxy_calibration import InkTarget, damage_mark, ink_parts
from proxy_photocraft import owner_prefix
from web_crops import REVIEWED
from web_search import search_index

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "web/public"
SITE = ROOT / "web/.site"
LIBRARY = PUBLIC / "library"


def write(path, value):
    path.write_text(json.dumps(value, separators=(",", ":")))


def stage():
    crops = json.loads((ROOT / "data/web-crops.json").read_text())
    stars = json.loads((ROOT / "data/star-art.json").read_text())
    cards = json.loads((LIBRARY / "index.json").read_text())
    if SITE.exists():
        shutil.rmtree(SITE)
    library = SITE / "library"
    library.mkdir(parents=True)
    (SITE / ".nojekyll").touch()
    for folder in ("fonts", "dark", "layers"):
        shutil.copytree(PUBLIC / folder, SITE / folder)
    graphics = set()
    facts = search_index()
    for card in cards:
        card["facts"] = facts[card["id"]]
        if card.get("unsupported"):
            continue
        cid = card["id"]
        if cid != "ex10-?":
            width, height, left, top, right, bottom = crops[cid]
            if not (0 <= left < right <= width and 0 <= top < bottom <= height):
                raise ValueError(f"{cid} has a crop outside its scan")
            card["crop"] = crops[cid]
            if cid in stars:
                card["crop"] = [width, height, *stars[cid][0]]
            set_id, number = cid.split("-")
            if cid == "ex14-97" or (set_id == "ex10" and not number.isdigit()):
                # These scans are absent from TCGdex. Their registration is
                # specific to the PokémonTCG.io image.
                card["scan"] = f"https://images.pokemontcg.io/{set_id}/{number}_hires.png"
            else:
                series = "pop" if set_id.startswith("pop") else "ex"
                card["scan"] = f"https://assets.tcgdex.net/en/{series}/{set_id}/{number}/high.webp"
        # Registered scans already map both axes to the template. Fitting by
        # aspect ratio a second time moves the drawing relative to the frame.
        registered = "crop" in card and cid not in REVIEWED and cid not in stars
        if card.get("dark"):
            if registered:
                card.update(warp=[1257, 793], lanczos=True)
            for move in card["dark"]["moves"]:
                mark = damage_mark(move.get("damage") or "")
                if mark:
                    move["mark"] = mark
            thumb = PUBLIC / "cards" / f"{cid}-thumb.webp"
            card["thumb"] = thumb.stem
            shutil.copyfile(thumb, library / thumb.name)
            continue
        name = card["plan"] + ".json"
        plan = json.loads((LIBRARY / name).read_text())
        if plan["kind"] == "pokemon":
            plan["owner"] = owner_prefix(card["name"])
        if registered and plan["kind"] in ("pokemon", "trainer"):
            card.update(warp=plan["rect"][2:], lanczos=True)
        if plan["kind"] == "energy":
            # Energy templates rectify the scan to 2x template coordinates
            # before fitting it behind the translucent lower panel.
            card["warp"] = [1350, 1668 if plan.get("band") else 1196]
        # Keep the cached plan as a single damage box, like PhotoCraft's input.
        plan["lines"] = [asdict(part) for line in plan["lines"]
                         for part in ink_parts(InkTarget(**line))]
        graphics.update(key for key, *_ in plan["graphics"])
        art = plan.pop("art")
        if cid == "ex10-?":
            # Neither provider has Unown ?. Keep only its isolated illustration.
            card["scan"] = f"library/{art}.webp"
            graphics.add(art)
        if "spill" in plan:
            # Preserve the reviewed silhouette only. Its colour comes from
            # the same live scan as the illustration.
            key = plan["spill"][0]
            with Image.open(LIBRARY / f"{key}.webp") as src:
                mask = Image.new("RGBA", src.size)
                mask.putalpha(src.getchannel("A"))
                mask.save(library / f"{key}.webp", lossless=True)
        card["thumb"] = plan.pop("thumb")
        thumb = card["thumb"] + ".webp"
        if not (library / thumb).exists():
            with Image.open(LIBRARY / thumb) as src:
                src.save(library / thumb, quality=80, method=1)
        write(library / name, plan)
    for key in graphics:
        shutil.copyfile(LIBRARY / f"{key}.webp", library / f"{key}.webp")
    write(library / "index.json", cards)


if __name__ == "__main__":
    stage()
