"""EX-era Special and Basic Energy cards from the customized Energy.psd.

Basic Energy shares the Special Energy plate and capsule. It has no rules panel:
its art runs from the plate to a flat footer band in the scan's colour
(registered scans of ex1-109, ex9-102, ex13-109, ex16-105, ex16-106,
ex16-107). The band colour and the "ENERGY" ink are measured on the
scan by `crop_basic_from_scan`.


The master includes the border, texture, plate, capsule, panels, band and
wordmark. Only the colours, illustration, symbols and card text vary.

Two inputs come from outside, so the deck importer can supply them:

* an art PNG: the illustration inside the border, above the text panel;
* a symbol PNG: the provided-Energy symbol(s) of the capsule, with alpha.

`ENERGY_ART_BOX` and `ENERGY_SYMBOL_BOX` are the template-space boxes that
`crop_from_scan` cuts from a registered scan. All boxes are 747 x 1038 template
pixels, like the rest of the renderer.
"""

import argparse
import re
import statistics
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps, ImageStat

from proxy_calibration import BodyCalibration
from proxy_layout import paragraph, place_lines
from proxy_photocraft import (
    CARD_MM, INLINE_SYMBOL, TEMPLATE_SIZE, CardFace, PhotoCraft, command,
    ensure_guide_fonts, layer_paths, place, resize, save_layered, save_png, trainer_effect,
)

# Sets whose Special Energy layout was checked on a scan. The frame is the same
# on all seven (Holon Phantoms ex13-94 to -98, Dragon Frontiers ex15-88, Power
# Keepers ex16-88, -90, -91 checked); other EX sets are refused until someone
# checks one.
ENERGY_SETS = {"ex7", "ex9", "ex10", "ex12", "ex13", "ex15", "ex16"}
# Every EX set that prints Basic Energy.
BASIC_ENERGY_SETS = {"ex1", "ex9", "ex13", "ex16"}

# --- Geometry (template pixels) ------------------------------------------------
# The Yellow Border layer's window: content spans [33, 714) x [31, 1006).
BODY = (33, 31, 714, 1006)
# One pixel of overlap behind the yellow border, so no seam shows at its edge.
BLEED = 3
PLATE_FOOT = 107                  # the plate ends and the art begins
PANEL_TOP = 711                   # the art ends and the grey panel begins
FOOTER_TOP = 960
# The art as cropped from a scan: inset a few pixels from the plate foot, the
# panel edge, and the border so the crop holds illustration only.
ENERGY_ART_BOX = (36, 110, 711, 708)
# Basic Energy art runs to the footer band, which starts at FOOTER_TOP (template y
# 956-968 on the scans). The crop stops at y 944, above the e-Reader logo that
# ex1 prints at x 36-112, y 948-1002 (ex1-104 to ex1-109); like the Special Energy
# art behind its panel, the last rows continue under the band's fade. The band's
# colour is sampled in BAND_SAMPLE, between the footer's text runs; the letters of
# "ENERGY" are sampled in WORDMARK_BOX.
BASIC_ART_BOX = (36, 110, 711, 944)
BASIC_ART_BOTTOM = 947            # where the crop's last row is drawn (3 px inset, as for Special)
BAND_SAMPLE = (60, 972, 700, 998)
PLATE_SAMPLE = (335, 48, 425, 82)  # bare plate between the wordmark and the capsule
BAND_FADE = 10                    # template px over which the art fades into the band
FOOTER_DARK_INK = "#262422"       # footer text on a light band (five of six Basic scans)
# The capsule's right part. The symbol(s) end 15 px left of the plate edge. One
# orb centres at x 657; two orbs span x 566-691. The box is taller than the
# capsule so a 58 px orb on the capsule's centre line never touches its edge.
ENERGY_SYMBOL_BOX = (548, 24, 706, 102)
# Where the symbol is drawn: a fixed orb height, right edge, and centre line.
SYMBOL_HEIGHT, SYMBOL_RIGHT, SYMBOL_CENTER_Y = 58, 690, 63

# --- Plate wordmark -----------------------------------------------------------
# Stretch the pack’s heavy Frutiger to the printed wordmark’s ink box.
WORDMARK_FONT = ("Frutiger LT Std", "75 Black")
WORDMARK_BOX = (55, 43, 325, 87)
WORDMARK_STROKE = 0.55

# --- Panel text ---------------------------------------------------------------
TEXT_LEFT, TEXT_RIGHT = 85, 661
NAME_BASELINE = 755.5
NAME_SIZE = 36                    # Gill Sans Bold: matches the three names measured
SUBTITLE_SIZE = 27
# Body type: Gill Sans at 26.7 px (EFFECT_SCALE 0.92 puts the glyph width at 24.6,
# as measured on three cards), reduced by 0.5 until the text sets in at most six
# lines. The leading is not size + 1 here: it shrinks as the text grows, from
# 29.3 px up to 290 characters to a floor of 24.8 px, 0.15 px per character.
# The first baseline is the same on all six cards.
BODY_SIZE, BODY_LINES, BODY_STEP = 26.7, 6, 0.5
LEADING_MAX, LEADING_MIN, LEADING_FREE, LEADING_SLOPE = 29.3, 24.8, 290, 0.15
FIRST_BASELINE = 800
CREDIT_RIGHT, CREDIT_BASELINE, CREDIT_SIZE = 662, 947, 14

# --- Panel colours (the panel is translucent; see research/print-oddities.md) --
PANEL_BLUR = 30                   # blur radius of the art behind the panel, template px

# --- Light panel ----------------------------------------------------------------
# Metal Energy (ex10-97, ex16-88) prints its rules in dark ink on a light silver
# foil panel. The ten other Special Energy scans print light ink on a darker
# panel. The ink tells them apart: in INK_SAMPLE, more pixels lie INK_CONTRAST
# below the median than above it only on a light panel. The panel colour is the
# median of PANEL_SAMPLE, which the text barely moves.
PANEL_SAMPLE = (40, 716, 705, 955)
INK_SAMPLE = (85, 730, 661, 935)
INK_CONTRAST = 50
PANEL_DARK_INK = "#2b2a27"        # name, kind, body, credit, and footer on a light panel

# --- Footer -------------------------------------------------------------------
FOOTER_BASELINE = 984
COPYRIGHT_CENTER = 373
NUMBER_RIGHT = 644
RARITY_X = 654
SET_SYMBOL = (688, 979, 30)       # centre x, centre y, size
FOOTER_INK = "#e4e2dc"


def energy_kind(card, entry):
    """Return "Special" or "Basic" for a supported card; raise a clear error otherwise."""
    if card["category"] != "Energy":
        raise ValueError(f'{card["name"]} [{card["id"]}] is not an Energy card.')
    if "Basic" in card.get("subtypes", []):
        if entry["id"] not in BASIC_ENERGY_SETS:
            raise ValueError(f'No Basic Energy layout is checked for set {entry["id"]} '
                             f'({", ".join(sorted(BASIC_ENERGY_SETS))} are).')
        return "Basic"
    if "Special" not in card.get("subtypes", []):
        raise ValueError(f'Unknown Energy kind: {card["name"]} [{card["id"]}].')
    if entry["id"] not in ENERGY_SETS:
        raise ValueError(f'No Special Energy layout is checked for set {entry["id"]} '
                         f'({", ".join(sorted(ENERGY_SETS))} are).')
    if len(card.get("rules", [])) != 1:
        raise ValueError(f'Special Energy layout expects one rules paragraph: {card["name"]} [{card["id"]}].')
    return "Special"


# --- Scan registration and crops ----------------------------------------------

def _yellow(pixel):
    r, g, b = pixel[:3]
    return r > 200 and b < 115 and r - b > 110


def register_scan(scan):
    """Return (sx, sy, tx, ty), where template = s * scan + t, from the yellow border.

    The yellow border's inner edge sits at template x 33 and 714, y 31 and 1006.
    Each scan edge is the median of 40 scan lines across the card.
    """
    rgb = scan.convert("RGB")
    w, h = rgb.size
    px = rgb.load()

    def edge(points, scan_from, limit, direction):
        found = []
        for fixed in points:
            seen = False
            for step in range(scan_from, limit, direction):
                x, y = fixed(step)
                if _yellow(px[x, y]):
                    seen = True
                elif seen:
                    found.append(step if direction > 0 else step + 1)
                    break
        if len(found) < len(points) // 2:
            raise ValueError("Could not find the yellow border of the scan.")
        return statistics.median(found)

    rows = [int(h * (0.35 + 0.3 * i / 39)) for i in range(40)]
    cols = [int(w * (0.3 + 0.4 * i / 39)) for i in range(40)]
    left = edge([lambda s, y=y: (s, y) for y in rows], 0, w // 6, 1)
    right = edge([lambda s, y=y: (s, y) for y in rows], w - 1, w - w // 6, -1)
    top = edge([lambda s, x=x: (x, s) for x in cols], 0, h // 6, 1)
    bottom = edge([lambda s, x=x: (x, s) for x in cols], h - 1, h - h // 6, -1)
    sx = (BODY[2] - BODY[0]) / (right - left)
    sy = (BODY[3] - BODY[1]) / (bottom - top)
    return sx, sy, BODY[0] - sx * left, BODY[1] - sy * top


def template_view(scan, box, zoom, registration=None):
    """The scan, warped into template space, cut to `box` and sampled `zoom` times finer."""
    sx, sy, tx, ty = registration or register_scan(scan)
    x0, y0, x1, y1 = box
    size = (round((x1 - x0) * zoom), round((y1 - y0) * zoom))
    # output pixel (u, v) -> template (x0 + u / zoom, y0 + v / zoom) -> scan pixel
    data = (1 / (zoom * sx), 0, (x0 - tx) / sx, 0, 1 / (zoom * sy), (y0 - ty) / sy)
    return scan.convert("RGB").transform(size, Image.Transform.AFFINE, data, Image.Resampling.BICUBIC)


def isolate_symbol(view, clear_columns, zoom, center_y, orb_height=None):
    """Cut the capsule's symbol(s) out of an RGB crop of the capsule.

    The first `clear_columns` columns show only capsule. Each row's median there
    is the capsule colour; pixels far from it are symbol. Every Energy symbol is
    a round orb, so each blob wide enough to be an orb becomes a disc: the
    scan's rim highlights are as light as the capsule and would otherwise leave
    bites in the mask. Bits of the capsule's rim are too small to count.
    `orb_height` is the printed orb size in template px (default SYMBOL_HEIGHT,
    the Special Energy capsule's). Returns RGBA with an anti-aliased edge.
    """
    w, h = view.size
    px = view.load()
    background = [tuple(statistics.median(px[x, y][c] for x in range(clear_columns)) for c in range(3))
                  for y in range(h)]
    distance = Image.new("L", (w, h))
    out = distance.load()
    for y in range(h):
        bg = background[y]
        for x in range(w):
            out[x, y] = min(255, int(sum(abs(px[x, y][c] - bg[c]) for c in range(3))))
    mask = distance.point(lambda v: 255 if v > 60 else 0)
    size = max(3, round(zoom * 1.6)) | 1
    mask = mask.filter(ImageFilter.MinFilter(size)).filter(ImageFilter.MaxFilter(size))
    orb = (orb_height or SYMBOL_HEIGHT) * zoom
    discs = Image.new("L", (w * 4, h * 4), 0)
    draw = ImageDraw.Draw(discs)
    found = 0
    while True:
        box = mask.getbbox()
        if box is None:
            break
        # Take one connected blob: flood it on a copy, then clear it from the mask.
        seed = next((x, y) for y in range(box[1], box[3]) for x in range(box[0], box[2]) if mask.getpixel((x, y)))
        blob = mask.copy()
        ImageDraw.floodfill(blob, seed, 128, thresh=0)
        blob = blob.point(lambda v: 255 if v == 128 else 0)
        left, top, right, bottom = blob.getbbox()
        mask = ImageChops.subtract(mask, blob)
        if right - left < 0.55 * orb or bottom - top < 0.55 * orb:
            continue
        diameter = max(right - left, bottom - top)
        diameter = orb if 0.8 * orb <= diameter <= 1.15 * orb else min(diameter, 1.15 * orb)
        # All symbols sit on the capsule's centre line; ragged blobs would misplace them.
        cx, cy = (left + right) / 2, center_y
        draw.ellipse([(cx - diameter / 2) * 4, (cy - diameter / 2) * 4,
                      (cx + diameter / 2) * 4, (cy + diameter / 2) * 4], fill=255)
        found += 1
    if not found:
        raise ValueError("No Energy symbol found in the capsule.")
    alpha = discs.resize((w, h), Image.Resampling.LANCZOS)
    rgba = view.convert("RGBA")
    rgba.putalpha(alpha)
    return rgba


def crop_art(scan, zoom=2, registration=None):
    return template_view(scan, ENERGY_ART_BOX, zoom, registration)


def crop_symbol(scan, zoom=4, registration=None):
    """The provided-Energy symbol(s) of a registered scan, on transparency."""
    x0, y0, x1, y1 = ENERGY_SYMBOL_BOX
    clear = 70                       # template px of bare capsule left of the box
    view = template_view(scan, (x0 - clear, y0, x1, y1), zoom, registration)
    symbol = isolate_symbol(view, clear * zoom - 10, zoom, (SYMBOL_CENTER_Y - y0) * zoom)
    return symbol.crop((clear * zoom, 0, symbol.width, symbol.height))


def crop_from_scan(scan_path, art_out, symbol_out, zoom=2):
    """Cut the art and symbol PNGs for `render_energy` from a scan file."""
    with Image.open(scan_path) as source:
        scan = source.convert("RGB")
    registration = register_scan(scan)
    crop_art(scan, zoom, registration).save(art_out)
    crop_symbol(scan, zoom * 2, registration).save(symbol_out)
    return registration


def light_panel_color(panel, text):
    """The panel's colour when its text is dark (a light panel), else None.

    `panel` is a crop of PANEL_SAMPLE, `text` a crop of INK_SAMPLE.
    """
    tones = list(text.convert("L").getdata())
    middle = statistics.median(tones)
    dark = sum(tone < middle - INK_CONTRAST for tone in tones)
    bright = sum(tone > middle + INK_CONTRAST for tone in tones)
    if dark <= bright:
        return None
    pixels = list(panel.convert("RGB").getdata())
    return hex_color([statistics.median(p[c] for p in pixels) for c in range(3)])


def crop_special_from_scan(scan_path, art_out, symbol_out, zoom=2):
    """`crop_from_scan`, plus the panel colour when the panel is light.

    Returns (registration, colors): colors is {"panel": "#rrggbb"} for a light
    panel (Metal Energy) and {} for the usual dark one.
    """
    with Image.open(scan_path) as source:
        scan = source.convert("RGB")
    registration = register_scan(scan)
    crop_art(scan, zoom, registration).save(art_out)
    crop_symbol(scan, zoom * 2, registration).save(symbol_out)
    panel = light_panel_color(template_view(scan, PANEL_SAMPLE, 1, registration),
                              template_view(scan, INK_SAMPLE, 1, registration))
    return registration, ({"panel": panel} if panel else {})


def band_color(view):
    """The footer band's colour: the median of the sample box. Its text is a small minority."""
    pixels = list(view.getdata())
    return hex_color([statistics.median(p[c] for p in pixels) for c in range(3)])


def wordmark_ink(letters, plate):
    """The fill colour of the "ENERGY" letters: `letters` is a crop of WORDMARK_BOX,
    `plate` a crop of the bare plate beside it.

    The letters are the pixels far from the plate's colour. Of those, the most
    saturated quarter is the fill; the dark outline and the anti-aliased edge drop
    out. On six scans of four sets this reads the printed fill (ex1-109 yellow,
    ex16-105 blue, ex16-106 green, ex16-107 navy, ex13-109 purple, ex9-102 red).
    """
    bare = list(plate.getdata())
    reference = [statistics.median(p[c] for p in bare) for c in range(3)]
    ink = [p for p in letters.getdata() if sum(abs(p[c] - reference[c]) for c in range(3)) > 90]
    if len(ink) < 50:
        raise ValueError("No ENERGY letters found on the scan's plate.")
    ink.sort(key=lambda p: max(p) - min(p), reverse=True)
    fill = ink[:len(ink) // 4]
    return hex_color([statistics.median(p[c] for p in fill) for c in range(3)])


def crop_basic_from_scan(scan_path, art_out, symbol_out, zoom=2):
    """Cut a Basic Energy's art and symbol PNGs, and measure its band and ENERGY ink.

    Returns (registration, {"band": "#rrggbb", "ink": "#rrggbb"}).
    """
    with Image.open(scan_path) as source:
        scan = source.convert("RGB")
    registration = register_scan(scan)
    template_view(scan, BASIC_ART_BOX, zoom, registration).save(art_out)
    crop_symbol(scan, zoom * 2, registration).save(symbol_out)
    colors = {"band": band_color(template_view(scan, BAND_SAMPLE, 1, registration)),
              "ink": wordmark_ink(template_view(scan, WORDMARK_BOX, 2, registration),
                                  template_view(scan, PLATE_SAMPLE, 1, registration))}
    return registration, colors


# --- Rules text ---------------------------------------------------------------

def body_leading(text):
    """Line pitch for a rules paragraph: tighter as the text gets longer."""
    return max(LEADING_MIN, min(LEADING_MAX, LEADING_MAX - LEADING_SLOPE * (len(text) - LEADING_FREE)))


def body_profile(text, printed_length=None):
    """A virtual profile (template px, identity registration) for the rules paragraph.

    `printed_length` is the character count of the text without symbol markup.
    """
    pitch = body_leading(re.sub(r"[{}]", "", text) if printed_length is None else "x" * printed_length)
    size = BODY_SIZE
    while size >= 16:
        block = paragraph(text, size, pitch, TEXT_LEFT, TEXT_RIGHT)
        if len(block["lines"]) <= BODY_LINES:
            break
        size -= BODY_STEP
    else:
        raise ValueError("Card text does not fit the Special Energy panel.")
    top = FIRST_BASELINE - block["lines"][0]["ascent"]
    return {"size": list(TEMPLATE_SIZE), "registration": [1, 1, 0, 0], "bodyBox": "baseline",
            "virtual": True, "rules": [place_lines(block, top)]}, size


class EnergyCalibration(BodyCalibration):
    """BodyCalibration with a wider miss tolerance for justified lines.

    A line that mixes italic and upright runs, or holds an inline Energy
    symbol, can stay up to 2 template px short of its right edge after
    justification (seen on Dark Metal Energy line 2 and Multi Energy line 4).
    The scan is a rough check, so 2.5 template px is accepted here.
    """

    SLACK = 2.5

    def place(self, app, target, layer_id, tolerance):
        super().place(app, target, layer_id, max(tolerance, self.SLACK * max(self.face.scale)))


# --- Colours ------------------------------------------------------------------

def hex_color(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in rgb)


def wordmark_color(art):
    """Dark grey, tinted toward the art's mean colour: the print inks follow the art.

    The mean's chroma is raised by 60% and its brightness set to about 64 of 255.
    Dark Metal reads dark red, R Energy indigo, Darkness Energy teal; a balanced
    art such as Rainbow's stays neutral grey.
    """
    mean = ImageStat.Stat(art.convert("RGB")).mean
    grey = sum(mean) / 3
    tinted = [grey + 1.6 * (value - grey) for value in mean]
    scale = 64 / max(1.0, sum(tinted) / 3)
    return hex_color([max(20, v * scale) for v in tinted])


# --- Art ----------------------------------------------------------------------

def prepare_art(art_path, work, scale, bottom=PANEL_TOP):
    """Build the art layer: the illustration, then its continuation behind the panel.

    The crop fills x 33-714 from the plate foot to `bottom` (the panel top, or the
    footer band of a Basic Energy). Below that, its last rows are stretched to the
    card's foot and blurred, so a translucent panel above picks up the art's colour
    by construction.
    """
    width = BODY[2] - BODY[0]
    visible = bottom - PLATE_FOOT
    total = BODY[3] + BLEED - PLATE_FOOT
    sx, sy = scale
    size = (round(width * sx), round(total * sy))
    with Image.open(art_path) as source:
        art = ImageOps.fit(source.convert("RGB"), (size[0], round(visible * sy)),
                           method=Image.Resampling.LANCZOS)
    strip = art.crop((0, art.height - round(8 * sy), art.width, art.height))
    below = strip.resize((size[0], size[1] - art.height), Image.Resampling.BILINEAR)
    joined = Image.new("RGB", size)
    joined.paste(art, (0, 0))
    joined.paste(below, (0, art.height))
    blurred = joined.filter(ImageFilter.GaussianBlur(PANEL_BLUR * sx))
    joined.paste(blurred.crop((0, art.height, size[0], size[1])), (0, art.height))
    path = work / "energy-art.png"
    joined.save(path)
    return path, art


# --- Symbol -------------------------------------------------------------------

def place_symbol(face, symbol_path):
    with Image.open(symbol_path) as source:
        image = source.convert("RGBA")
    box = image.getbbox(alpha_only=True)
    if box is None:
        raise ValueError("The Energy symbol image is fully transparent.")
    image = image.crop(box)
    width = SYMBOL_HEIGHT * image.width / image.height
    face.graphic(image, SYMBOL_RIGHT - width / 2, SYMBOL_CENTER_Y, width, SYMBOL_HEIGHT, trim=False)


# --- Layers -------------------------------------------------------------------

def vertical(stops, opacity=None):
    """A top-to-bottom gradient fill for shape.create. Stops run 0 (top) to 1 (bottom)."""
    gradient = {"stops": [[t, c] for t, c in stops], "angle": 90, "style": "linear", "reverse": True}
    if opacity:
        gradient["opacityStops"] = [[t, a] for t, a in opacity]
    return {"gradient": gradient}


def fit_ink(app, layer, size, box, scale):
    """Set a type layer's size and horizontal scale so its ink fills `box`; return the box."""
    sx, sy = scale
    left, top, right, bottom = box[0] * sx, box[1] * sy, box[2] * sx, box[3] * sy
    hscale = 100.0
    for _ in range(4):
        x0, y0, x1, y1 = app.call("engine.execute", **command("type.info", layer=layer))["bounds"]
        grow = (bottom - top) / (y1 - y0)
        change = (right - left) / (x1 - x0)
        if abs(grow - 1) < 0.01 and abs(change - 1) < 0.01:
            break
        size *= grow
        hscale *= change / grow
        app.call("engine.execute", **command("type.setStyle", layer=layer, size=size, horizontalScale=hscale))
    x0, y0, x1, y1 = app.call("engine.execute", **command("type.info", layer=layer))["bounds"]
    app.call("engine.execute", **command("type.edit", layer=layer, move=[left - x0, top - y0]))


def select_frame(app, layers, band, panel):
    """Select a Basic band or a Special rules panel and tint it from the scan."""
    def layer(name):
        return layers[(name,)]["id"]

    variants = {"Footer band": bool(band), "Light panel": bool(panel),
                "Panel": not (band or panel), "Panel top edge": not band,
                "Footer": not band, "Header rule": not band}
    steps = [command("layer.setProps", layer=layer(name), visible=visible)
             for name, visible in variants.items()]
    if band:
        fade = BAND_FADE / (BODY[3] + BLEED - FOOTER_TOP + BAND_FADE)
        fill = vertical([(0, band), (1, band)], [(0, 0.0), (fade, 1.0), (1, 1.0)])
        steps.append(command("shape.edit", layer=layer("Footer band"), fill=fill))
    elif panel:
        fill = vertical([(0, lighter(panel, 1.12)), (0.25, panel), (1, darker(panel, 0.94))])
        steps.append(command("shape.edit", layer=layer("Light panel"), fill=fill))
    app.apply([*steps, command("layer.delete.hiddenLayers")])


def footer_steps(face, card, entry, details, set_symbol_path, ink=FOOTER_INK):
    face.text("Copyright", f'©{entry["releaseDate"][:4]} Pokémon/Nintendo', COPYRIGHT_CENTER, FOOTER_BASELINE,
              13.7, align="center", font="Futura Md BT", color=ink)
    face.text("Collector number", f'{card["number"]}/{entry["printedTotal"]}', NUMBER_RIGHT, FOOTER_BASELINE,
              14, style="italic", align="right", font="Futura Md BT", color=ink)
    face.rarity_mark(card.get("rarity"), RARITY_X, FOOTER_BASELINE - 5, 9.5, ink)
    x, y, size = SET_SYMBOL
    with Image.open(set_symbol_path) as image:
        face.graphic(image, x, y, size, size)


def luminance(color):
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b


def darker(color, factor):
    return hex_color([int(color[i:i + 2], 16) * factor for i in (1, 3, 5)])


def lighter(color, factor):
    """Scale the colour's distance from black by `factor`, toward white past 255."""
    return hex_color([min(255, int(color[i:i + 2], 16) * factor) for i in (1, 3, 5)])


def render_energy(cli, resources, work, card, entry, art, symbol, set_symbol, details, dpi, *,
                  layered=None, colors=None):
    """Render a Special or Basic Energy card. Returns (png path, layered path or None).

    `art` is the illustration PNG, `symbol` the provided-Energy symbol(s) on
    transparency, `set_symbol` the set's symbol. `details` is the card's entry
    from data/print-details.json: `rules` where the printed
    text differs from the catalogue. `colors` holds a Basic Energy's measured
    `band` and `ink` (see `crop_basic_from_scan`); without it they are taken
    from the art. For a Special Energy it may hold `panel`, the colour of a light
    panel (see `crop_special_from_scan`); without it the panel is the usual
    translucent grey with light text.
    """
    basic = energy_kind(card, entry) == "Basic"
    size = tuple(round(mm * dpi / 25.4) for mm in CARD_MM)
    scale = tuple(target / original for target, original in zip(size, TEMPLATE_SIZE))
    face = CardFace(resources, scale, dpi, True)
    colors = colors or {}
    panel = None if basic else colors.get("panel")
    face.text_color = PANEL_DARK_INK if panel else "#f6f5ef"
    calibration = None
    if not basic:
        rules = details.get("rules") or card["rules"]
        profile, _ = body_profile(trainer_effect(rules[0], card), len(rules[0]))
        calibration = EnergyCalibration(face, profile, INLINE_SYMBOL)
        calibration.rules([trainer_effect(text, card) for text in rules])

    art_path, visible_art = prepare_art(art, work, scale, bottom=BASIC_ART_BOTTOM if basic else PANEL_TOP)
    band = None
    footer_ink = FOOTER_INK
    if basic:
        bottom = visible_art.crop((0, visible_art.height * 29 // 30, visible_art.width, visible_art.height))
        band = colors.get("band") or band_color(bottom)
        tint = colors.get("ink") or wordmark_color(visible_art)
        # The printed footer text is dark on five scans and white on EM Fire's near-black band.
        footer_ink = FOOTER_DARK_INK if luminance(band) > 70 else FOOTER_INK
    else:
        tint = wordmark_color(visible_art)
        footer_ink = PANEL_DARK_INK if panel else FOOTER_INK
        # Panel heading: the name in Gill Sans Bold, the card kind in Regular, one baseline.
        face.text("Name", card["name"], TEXT_LEFT, NAME_BASELINE, NAME_SIZE, style="bold", width=100)
        face.text("Special Energy Card", "Special Energy Card", TEXT_RIGHT, NAME_BASELINE, SUBTITLE_SIZE,
                  align="right")
        if card.get("artist"):
            face.text("Illustrator", "Illus. " + card["artist"], CREDIT_RIGHT, CREDIT_BASELINE, CREDIT_SIZE,
                      style="italic", align="right", font="Futura Md BT", color=footer_ink)
    footer_steps(face, card, entry, details, set_symbol, ink=footer_ink)
    place_symbol(face, symbol)
    overlay = work / "symbols.png"

    with PhotoCraft(cli, resources, work) as app:
        app.call("doc.open", path="Energy.psd")
        document = app.call("doc.inspect")
        if (document["width"], document["height"]) != TEMPLATE_SIZE:
            raise ValueError("Unexpected canvas size in Energy.psd.")
        layers = layer_paths(document)
        select_frame(app, layers, band, panel)
        ensure_guide_fonts(app)
        sx, sy = scale
        center = ((BODY[0] + BODY[2]) / 2 * sx, (PLATE_FOOT + BODY[3] + BLEED) / 2 * sy)
        wordmark = layers[("Energy wordmark",)]["id"]
        app.apply([
            resize(size, dpi),
            command("layer.select", layer=layers[("Texture v2",)]["id"]),
            place(art_path, center),
            command("layer.select", layer=wordmark),
            command("type.setStyle", layer=wordmark, font=WORDMARK_FONT[0], fontStyle=WORDMARK_FONT[1],
                    size=60 * sy * 72 / dpi,
                    horizontalScale=100, color=tint),
        ])
        fit_ink(app, wordmark, 60 * scale[1] * 72 / dpi, WORDMARK_BOX, scale)
        # Basic Energy letters carry a darker outline of their own colour (scans of ex1-109, ex16-105).
        app.call("engine.execute", **command("layer.layerStyle.stroke", layer=wordmark,
                                             color=darker(tint, 0.55) if basic else tint,
                                             position="outside", size=WORDMARK_STROKE * scale[0]))
        if calibration:
            calibration.render(app)
        face.overlay.save(overlay)
        app.apply([place(overlay, (size[0] / 2, size[1] / 2)), *face.steps])
        layered_file = save_layered(app, work, layered.suffix) if layered else None
        return save_png(app, work, size, dpi), layered_file


def main(argv=None):
    parser = argparse.ArgumentParser(description="Cut the art and Energy symbol PNGs from a scan.")
    parser.add_argument("scan", type=Path)
    parser.add_argument("art_out", type=Path)
    parser.add_argument("symbol_out", type=Path)
    args = parser.parse_args(argv)
    sx, sy, tx, ty = crop_from_scan(args.scan, args.art_out, args.symbol_out)
    print(f"registration {sx:.4f} {sy:.4f} {tx:.2f} {ty:.2f}")


if __name__ == "__main__":
    sys.exit(main())
