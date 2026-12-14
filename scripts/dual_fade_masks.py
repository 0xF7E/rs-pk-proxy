"""Build the two-type frame crossfade masks from registered scans.

A two-type card prints its frame as a crossfade between two type frames: the
first type's colour at the outer edge, the other frame toward the middle. The
masks hold the weight of the coloured type (white = coloured type, black =
the base frame), in the 747 x 1038 template space.

Families (one mask each):
  dark   TRR Dark Pokémon with two types. Base: the Dark frame.
  metal  every other two-type Pokémon (Metal is always the second type). Base: Metal.
Darkness-and-Metal pairs are left out of the average: both frames are grey.

Method, per scan: register it into template space (scan_registration), take
the chroma max(R,G,B) - min(R,G,B), and scale it so the scan's 10th and 95th
percentiles inside the frame read 0 and 1. The family mask is the per-pixel
median over its scans (text and icons of single cards drop out).

The text panel and the frame around it are smoothed apart, so no colour
crosses the panel's edge: on the scans the coloured type runs up to the edge
and the panel's pale rim starts there. The panel's shape is the alpha of the
HLPK Master's `Middle Section/Layer 71`, exported with PhotoCraft. Per side,
the EXCLUDE areas and a band of EDGE px along the panel's edge are not
measured; a FILL_SIGMA average of that side fills them. Each side is then
smoothed by a Gaussian of SIGMA template px (normalized convolution, art
window left out). The two sides are joined at the panel's edge: inside it,
the outside value keeps RIM_START of its weight and fades out over RIM px.
The map is stretched so its own LOW and HIGH percentiles inside the frame
read 0 and 1.

Usage: python3 scripts/dual_fade_masks.py   (needs the scans in images/scans/
and the PhotoCraft CLI)
"""

import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from proxy import photocraft_path
from proxy_photocraft import PhotoCraft, command, layer_paths
from scan_registration import estimate_registration

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets/masks"
SIGMA = 12
FILL_SIGMA = 48  # fills the areas left out, where SIGMA reaches too little data
EDGE = 6  # px on each side of the panel's edge left out: its rim and scan misregistration
# The coloured type reaches RIM px under the panel's edge, starting at
# RIM_START of its outside weight and fading out. The panel's light rim (30%
# fill) over it gives the pale, near-white line the scans show at the edge
# (Dark Electrode, ex7-4: chroma 39 at 2 px inside vs 96 outside).
RIM, RIM_START = 10, 0.6
PANEL = ("Middle Section", "Layer 71")
LOW, HIGH = 5, 97
W, H = 747, 1038
# Inside the yellow border, outside the art window (template px).
FRAME = (36, 34, 711, 1003)
ART = (58, 96, 689, 492)
# Printed content at the same place on every card of a family. Its colour is
# not frame colour, so it is left out and filled from the frame around it:
# the header type orb, the evolution circle, and the band with the stage bar,
# the dual-type box and the first ability badge and name.
EXCLUDE = ((636, 34, 711, 100), (24, 455, 160, 565), (106, 495, 711, 612))


def families():
    cards = {}
    for path in sorted((ROOT / "data/rs-pk/sets").glob("*.json")):
        for card in json.loads(path.read_text(encoding="utf-8"))["cards"]:
            types = card.get("types") or []
            scan = ROOT / "images/scans" / f'{card["id"]}.webp'
            if len(types) == 2 and scan.is_file() and set(types) != {"Darkness", "Metal"} \
                    and not card["id"].startswith("ex4"):
                cards[card["id"]] = card["name"].startswith("Dark ")
    return {"dark": sorted(i for i, dark in cards.items() if dark),
            "metal": sorted(i for i, dark in cards.items() if not dark)}


def box(x0, y0, x1, y1):
    y, x = np.mgrid[0:H, 0:W]
    return (x >= x0) & (x < x1) & (y >= y0) & (y < y1)


def panel_alpha():
    """The text panel's coverage (0-1), from the template's `Layer 71` alone."""
    with tempfile.TemporaryDirectory() as work:
        work = Path(work)
        with PhotoCraft(photocraft_path(None), ROOT / "assets/templates", work) as app:
            app.call("doc.open", path="Pokemon.psd")
            layers = layer_paths(app.call("doc.inspect"))
            panel = layers[PANEL]["id"]
            # Hide every top-level layer but the panel's group, and the
            # group's other layers.
            others = [path for path in layers if len(path) == 1 and path != PANEL[:1]
                      or len(path) == 2 and path[0] == PANEL[0] and path != PANEL]
            hide = [layers[path]["id"] for path in others if layers[path]["visible"]]
            app.apply([*(command("layer.hideLayers", layer=layer) for layer in hide),
                       command("layer.layerStyle.blendingOptions", layer=panel, fillOpacity=100),
                       command("layer.layerStyle.clear", layer=panel)])
            app.call("doc.save", path=str(work / "panel.png"))
        with Image.open(work / "panel.png") as image:
            if image.size != (W, H):
                raise ValueError(f"Unexpected panel export size: {image.size}")
            return np.asarray(image.convert("RGBA"), dtype=np.float32)[..., 3] / 255


def regions(panel):
    """The frame area, and per side of the panel's edge the part that is measured."""
    frame = box(*FRAME) & ~box(*ART)
    measured = frame.copy()
    for area in EXCLUDE:
        measured &= ~box(*area)
    inside = panel > 0.5
    # Within EDGE px of the panel's edge: a box of that radius holds both sides.
    share = box_mean(inside.astype(np.float32), EDGE)
    measured &= (share < 1e-3) | (share > 1 - 1e-3)
    return frame, {"inside": (frame & inside, measured & inside),
                   "outside": (frame & ~inside, measured & ~inside)}


def weight(card_id, frame):
    scan = Image.open(ROOT / "images/scans" / f"{card_id}.webp").convert("RGB")
    sx, sy, tx, ty = estimate_registration(scan, "Pokemon")
    warped = scan.transform((W, H), Image.AFFINE, (1 / sx, 0, -tx / sx, 0, 1 / sy, -ty / sy), Image.BICUBIC)
    rgb = np.asarray(warped, dtype=np.float32)
    chroma = rgb.max(-1) - rgb.min(-1)
    low, high = np.percentile(chroma[frame], (10, 95))
    return np.clip((chroma - low) / (high - low), 0, 1)


def box_mean(array, radius):
    """Mean over a (2 radius + 1) px square, edges padded with the nearest value."""
    kernel = np.full(2 * radius + 1, 1 / (2 * radius + 1))
    padded = np.pad(array, radius, mode="edge")
    rows = np.apply_along_axis(np.convolve, 1, padded, kernel, mode="valid")
    return np.apply_along_axis(np.convolve, 0, rows, kernel, mode="valid")


def blur(array, sigma=SIGMA):
    """Separable Gaussian blur, edges padded with the nearest value."""
    radius = 3 * sigma
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    kernel /= kernel.sum()
    padded = np.pad(array, radius, mode="edge")
    rows = np.apply_along_axis(np.convolve, 1, padded, kernel, mode="valid")
    return np.apply_along_axis(np.convolve, 0, rows, kernel, mode="valid")


def spread(values, where, sigma):
    """Normalized convolution: the Gaussian average of `values` over `where` only."""
    known = where.astype(np.float32)
    return blur(values * known, sigma) / np.maximum(blur(known, sigma), 1e-6)


def build(card_ids, frame, sides, panel):
    median = np.median([weight(card_id, frame) for card_id in card_ids], axis=0)
    smooth = {}
    for name, (area, measured) in sides.items():
        # Fill what is not measured from a wide average of the same side.
        filled = np.where(measured, median, spread(median, measured, FILL_SIGMA))
        smooth[name] = spread(filled, area, SIGMA)
    inside = panel > 0.5
    depth = np.clip(2 * box_mean(inside.astype(np.float32), RIM) - 1, 0, 1)  # 0 at the edge, 1 at RIM px in
    outer = np.where(inside, RIM_START * (1 - depth), 1)
    joined = outer * smooth["outside"] + (1 - outer) * smooth["inside"]
    low, high = np.percentile(joined[frame], (LOW, HIGH))
    return np.clip((joined - low) / (high - low), 0, 1)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    panel = panel_alpha()
    frame, sides = regions(panel)
    record = {"sigma": SIGMA, "fill_sigma": FILL_SIGMA, "edge": EDGE, "rim": [RIM, RIM_START], "percentiles": [LOW, HIGH],
              "frame": FRAME, "art": ART, "exclude": EXCLUDE, "panel": " / ".join(PANEL), "scans": {}}
    for name, card_ids in families().items():
        mask = build(card_ids, frame, sides, panel)
        Image.fromarray((mask * 255).round().astype(np.uint8)).save(OUT / f"dual-fade-{name}.png")
        record["scans"][name] = card_ids
        print(f"{name}: {len(card_ids)} scans -> {OUT / f'dual-fade-{name}.png'}")
    (OUT / "dual-fade.json").write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
