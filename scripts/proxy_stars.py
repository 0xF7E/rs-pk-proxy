"""Register the illustration and its transparent foreground to the same Gold Star window."""

import json

from PIL import Image, ImageDraw
from proxy_runtime import ROOT

ASSETS = ROOT / "assets"

MASK_FILE = ROOT / "data/star-art.json"
MASKS = json.loads(MASK_FILE.read_text())


def scan_path(cid):
    reference = ASSETS / "reference" / (cid + ".webp")
    return reference if reference.exists() else ROOT / "images/scans" / (cid + ".webp")


def sources(cid):
    if cid == "ex8-107":
        return (
            ASSETS / "art/rayquaza-star-art.png",
            ASSETS / "art/rayquaza-star-overhang.png",
        )
    if cid not in MASKS:
        raise ValueError(f"No Star outline for {cid}")
    return (scan_path(cid),)


def artwork(cid):
    paths = sources(cid)
    if len(paths) == 2:
        with Image.open(paths[0]) as source:
            art = source.convert("RGB")
        with Image.open(paths[1]) as source:
            return art, source.convert("RGBA"), -37, 106

    box, *outlines = MASKS[cid]
    with Image.open(paths[0]) as source:
        if source.size != (600, 825):
            raise ValueError(f"{cid} needs the 600 × 825 English scan for its mask")
        scan = source.convert("RGB")
    # Trace just the exposed parts plus a small overlap inside the art window.
    # Supersample the alpha edge to avoid stair steps at print resolution.
    mask = Image.new("L", (2400, 3300))
    draw = ImageDraw.Draw(mask)
    for outline in outlines:
        draw.polygon([n * 4 for n in outline], fill=255)
    mask = mask.resize(scan.size, Image.Resampling.BOX)
    bounds = mask.getbbox()
    foreground = scan.crop(bounds)
    foreground.putalpha(mask.crop(bounds))
    return scan.crop(box), foreground, bounds[0] - box[0], bounds[1] - box[1]
