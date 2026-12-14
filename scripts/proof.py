#!/usr/bin/env python3
"""Render the reference printings and rebuild their comparison sheet."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from statistics import median

from PIL import Image, ImageDraw, ImageFont, ImageOps

from deck import PORTRAIT_BOX, crop, frame_registration, illustration_crop
from proxy_energy import crop_basic_from_scan, crop_special_from_scan
from proxy_holon import crop_symbol as crop_holon_symbol, holon_rule
from proxy import ASSETS, ROOT
from proxy_runtime import font_source

EXAMPLES = (
    ("Arcanine ex", "Arcanine ex", "ex12-83"),
    ("Dark dragonite", "Dark Dragonite", "ex7-15"),
    ("Rayquaza (DX 107)", "Rayquaza Star", "ex8-107"),
    ("Geodude (LM 53)", "Geodude", "ex12-53"),
    ("Bellsprout (LM 49)", "Bellsprout", "ex12-49"),
    ("Magnemite (LM 59)", "Magnemite", "ex12-59"),
    ("Aron (LM 48)", "Aron", "ex12-48"),
    ("Gastly (LM 52)", "Gastly", "ex12-52"),
    ("Spheal (LM 65)", "Spheal", "ex12-65"),
    ("Rocket’s Poké Ball (TRR 89)", "Rocket's Poké Ball", "ex7-89"),
    ("Scott (EM 84)", "Scott", "ex9-84"),
    ("Rocket's Hideout (TRR 87)", "Rocket's Hideout", "ex7-87"),
    ("Strength Charm (DX 92)", "Strength Charm", "ex8-92"),
    ("Ancient Technical Machine [Ice] (HL 84)", "Ancient Technical Machine [Ice]", "ex5-84"),
    ("Pokémon Retriever (TRR 84)", "Pokémon Retriever", "ex7-84"),
    ("Mysterious Fossil (LM 79)", "Mysterious Fossil", "ex12-79"),
)
# The first set has measured body boxes. These exercise the generated layouts
# with independent scan crops, even when the checkout has personal overrides.
FRAME_EXAMPLES = (
    ("Lapras ex (RS 99)", "Lapras ex", "ex1-99"),
    ("ex2-5", "Flareon", "ex2-5"),
    ("ex3-10", "Salamence", "ex3-10"),
    ("ex4-9", "Team Magma's Groudon", "ex4-9"),
    ("Gengar ex (RG 108)", "Gengar ex", "ex6-108"),
    ("pop5-16", "Espeon Star", "pop5-16"),
    ("pop5-17", "Umbreon Star", "pop5-17"),
    ("Latias (DX 105)", "Latias Star", "ex8-105"),
    ("Dark Electrode (TRR 4)", "Dark Electrode", "ex7-4"),
    ("Dark Hypno (TRR 6)", "Dark Hypno", "ex7-6"),
    ("Dark Steelix (TRR 10)", "Dark Steelix", "ex7-10"),
    ("Gardevoir δ (DS 6)", "Gardevoir (Delta Species)", "ex11-6"),
    ("Holon's Voltorb (DS 71)", "Holon's Voltorb", "ex11-71"),
    ("Darkness Energy (UF 96)", "Darkness Energy", "ex10-96"),
    ("Grass Energy (RS 104)", "Grass Energy", "ex1-104"),
)
OUTPUT = ROOT / "examples/photocraft"


TEMPLATE_SIZE = (747, 1038)


def registered_scan(card_id, measurement, size):
    """Warp the scan into template space, resampled to a template-proportional size.

    The area the scan does not cover stays fully transparent.
    """
    sx, sy, tx, ty = measurement["registration"]
    scale = size[0] / TEMPLATE_SIZE[0]
    # Inverse mapping: output pixel -> template pixel -> scan pixel.
    coefficients = (1 / (scale * sx), 0, -tx / sx, 0, 1 / (scale * sy), -ty / sy)
    with Image.open(ASSETS / "reference" / (card_id + measurement.get("extension", ".png"))) as source:
        rgb = source.convert("RGB")
    coverage = Image.new("L", rgb.size, 255)
    warped = rgb.transform(size, Image.Transform.AFFINE, coefficients, Image.Resampling.BICUBIC)
    alpha = coverage.transform(size, Image.Transform.AFFINE, coefficients, Image.Resampling.BICUBIC)
    warped.putalpha(alpha)
    return warped


def verify_panel_divider(card_id, measurement):
    seam = measurement.get("panelSeam")
    if seam is None:
        return
    sx, sy, tx, ty = measurement["registration"]
    expected = seam * sx + tx
    first_row, last_row = round(510 * sy + ty), round(718 * sy + ty)
    centre = round(expected)
    with Image.open(OUTPUT / f"{card_id}-600dpi.png") as source:
        proxy = source.convert("RGB").resize(TEMPLATE_SIZE, Image.Resampling.LANCZOS)
    images = (
        (f"scan {card_id}", registered_scan(card_id, measurement, TEMPLATE_SIZE).convert("RGB")),
        (str(OUTPUT / f"{card_id}-600dpi.png"), proxy),
    )
    for path, image in images:
        pixels = image.load()
        # Find the full-height transition, ignoring local accents such as
        # Energy orbs and print noise by taking the median down the panel.
        gradients = [
            (median(sum(abs(a - b) for a, b in zip(pixels[x + 1, y], pixels[x - 1, y]))
                    for y in range(first_row, last_row)), x)
            for x in range(centre - 8, centre + 17)
        ]
        _, actual = max(gradients)
        if abs(actual - expected) > 2.5:
            raise ValueError(f"{path}: panel divider at x={actual}, expected x={expected:.1f}.")


def frame_inputs(card, work):
    cid = card["id"]
    path = ASSETS / "reference" / f"{cid}.webp"
    art, symbol = work / "art.png", work / "symbol.png"
    args = ["--art", str(art)]
    if card["category"] == "Energy":
        cut = crop_basic_from_scan if "Basic" in card["subtypes"] else crop_special_from_scan
        registration, colors = cut(path, art, symbol)
        args.extend(["--energy-symbol", str(symbol)])
        for key, value in colors.items():
            if value:
                args.extend(["--energy-" + key, value])
    else:
        with Image.open(path) as source:
            scan = source.convert("RGB")
        registration = frame_registration(scan, "Pokemon", cid)
        if "Star" in card.get("subtypes", []):
            # Use the registered art and foreground, as in the browser.
            args = []
        else:
            illustration_crop(scan, registration, card).save(art)
        if card.get("evolvesFrom"):
            portrait = work / "portrait.png"
            crop(scan, registration, PORTRAIT_BOX).save(portrait)
            args.extend(["--portrait", str(portrait)])
        if holon_rule(card):
            crop_holon_symbol(scan, registration).save(symbol)
            args.extend(["--energy-symbol", str(symbol)])
    return args, {"registration": registration, "extension": ".webp"}


def render_examples(work):
    measurements = json.loads((ROOT / "data/print-measurements.json").read_text(encoding="utf-8"))
    frame_ids = {item[2] for item in FRAME_EXAMPLES}
    for query, _, expected in EXAMPLES + FRAME_EXAMPLES:
        cli = [sys.executable, str(ROOT / "scripts/proxy.py"), query]
        result = subprocess.run([*cli, "--lookup"], check=True, capture_output=True, encoding="utf-8")
        card = json.loads(result.stdout)["card"]
        resolved = card["id"]
        if resolved != expected:
            raise ValueError(f"{query!r} resolved to {resolved}; expected {expected}.")
        extra = []
        if expected in frame_ids:
            extra, scan = frame_inputs(card, work)
            measurements[expected] = {**scan, **measurements.get(expected, {})}
        if expected not in frame_ids or "bodyBox" in measurements[expected]:
            extra.append("--require-measured-body")
        if expected == "ex12-83":
            extra.extend(["--layered", str(OUTPUT / f"{expected}-600dpi.psd")])
        subprocess.run([*cli, "-o", str(OUTPUT / f"{expected}-600dpi.png"),
                        "--force", *extra], check=True)
        verify_panel_divider(expected, measurements[expected])
    return measurements


def comparison(card_ids, filename, measurements, *, columns, max_size):
    paper = "#ddd4c8"
    cell_width = max_size[0] + 36
    cell_height = max_size[1] + 47
    rows = (len(card_ids) * 2 + columns - 1) // columns
    sheet = Image.new("RGB", (columns * cell_width + 24, rows * cell_height + 24), paper)
    draw = ImageDraw.Draw(sheet)
    path, index = font_source("regular")
    font = ImageFont.truetype(path, 19, index=index)
    names = {card_id: name for _, name, card_id in EXAMPLES + FRAME_EXAMPLES}
    scans = [(None, card_id, "scan (registered)") for card_id in card_ids]
    proxies = [(OUTPUT / f"{card_id}-600dpi.png", card_id, "proxy") for card_id in card_ids]
    for index, (path, card_id, label) in enumerate(scans + proxies):
        row, column = divmod(index, columns)
        x, y = 18 + column * cell_width, 16 + row * cell_height
        draw.text((x, y), f"{names[card_id]} / {label}", font=font, fill="#182122")
        draw.line((x, y + 25, x + max_size[0], y + 25), fill="#555555")
        if path is None:
            full = registered_scan(card_id, measurements[card_id], (TEMPLATE_SIZE[0] * 2, TEMPLATE_SIZE[1] * 2))
            thumbnail = ImageOps.contain(full, max_size, Image.Resampling.LANCZOS)
        else:
            with Image.open(path) as source:
                thumbnail = ImageOps.contain(source.convert("RGBA"), max_size)
        sheet.paste(thumbnail, (x + (max_size[0] - thumbnail.width) // 2, y + 34), thumbnail)
    sheet.save(OUTPUT / filename)


def header_comparison(card_id, measurement):
    """Stack the registered scan's top strip above the proxy's, in template space at 2x."""
    scale = 2
    size = (TEMPLATE_SIZE[0] * scale, TEMPLATE_SIZE[1] * scale)
    strip = (175 if not measurement.get("hpInk") else 130) * scale
    label_height, separator = 28, 6
    paper = "#ddd4c8"
    path, index = font_source("regular")
    font = ImageFont.truetype(path, 19, index=index)
    scan = registered_scan(card_id, measurement, size).crop((0, 0, size[0], strip))
    with Image.open(OUTPUT / f"{card_id}-600dpi.png") as source:
        proxy = source.convert("RGBA").resize(size, Image.Resampling.LANCZOS).crop((0, 0, size[0], strip))
    sheet = Image.new("RGB", (size[0], 2 * (label_height + strip) + separator), paper)
    draw = ImageDraw.Draw(sheet)
    for index, (label, image) in enumerate((("scan (registered)", scan), ("proxy", proxy))):
        top = index * (label_height + strip + separator)
        draw.text((6, top + 3), label, font=font, fill="#182122")
        sheet.paste(image, (0, top + label_height), image)
    sheet.save(OUTPUT / f"{card_id}-header-comparison.png")


if __name__ == "__main__":
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        measurements = render_examples(Path(work))
    comparison([card_id for _, _, card_id in EXAMPLES[:3]], "comparison.png", measurements, columns=3, max_size=(390, 410))
    for _, _, card_id in EXAMPLES + FRAME_EXAMPLES:
        comparison([card_id], f"{card_id}-comparison.png", measurements, columns=2, max_size=(448, 625))
    for _, _, card_id in EXAMPLES + FRAME_EXAMPLES:
        header_comparison(card_id, measurements[card_id])
    print(f"Scan and render pairs: {OUTPUT}")
