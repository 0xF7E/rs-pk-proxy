"""Holon's Pokémon: the Energy rule box and its capsule, drawn on a normal Pokémon frame.

A Holon's Pokémon (ex11 to ex15) can be attached as a Special Energy card. Its
card is a normal Pokémon card with one addition at the foot of the text panel:
a light rule box with the "You may attach this as an Energy card ..." text,
and a white capsule at the box's top right that holds the provided Energy
symbol(s). The box and capsule are shape layers in Pokemon.psd.

Geometry is in 747 x 1038 template pixels, read on five registered scans:
ex11-21, ex11-22, ex11-70, ex11-71, ex13-44 (see research/print-oddities.md,
"Holon's Pokémon").
"""

import functools

from PIL import Image, ImageFont

from proxy_layout import display
from proxy_runtime import font_source

RULE_START = "You may attach this as an Energy card from your hand"

# The rule box: left edge with rounded corners, right edge slanted.
BOX_LEFT, BOX_TOP, BOX_BOTTOM = 93, 783, 911
BOX_RIGHT_TOP, BOX_RIGHT_BOTTOM = 690, 659
# Provided Energy symbols: right-aligned in the capsule, on its centre line.
SYMBOL_HEIGHT, SYMBOL_RIGHT, SYMBOL_CENTER_Y = 41, 689, 777
# Template box cut from a scan: inside the capsule's white well (x 511-697,
# y 753-801), so the capsule rim never joins a symbol; 50 px tall fits a 47 px disc.
SYMBOL_SCAN_BOX = (520, 752, 694, 802)
SYMBOL_CLEAR = 45                          # template px of bare capsule at the box's left
# Rule text: Futura Bold, narrowed, ragged right, centred in the box under the capsule.
# The print sets it in a heavy Futura (single-storey a and g, joined tt): on ex11-71 the
# ink of Futura Bold fitted to the same box covers 0.88 of the scan's ink, Futura Heavy
# 0.81, Futura Medium 0.62. Measured on the scans: ex11-71 (3 lines) size about 20,
# pitch 26.5, horizontal scale 0.84; ex11-21 and ex13-44 (5 lines) size about 16.5,
# pitch 19.2, scale 0.77. Blocks are centred near y 852.
# The pack registers this bold cut as a standalone family, style Regular.
TEXT_FONT, TEXT_STYLE = "Futura-Bold", "regular"
TEXT_LEFT = 105
TEXT_TOP, TEXT_BOTTOM, TEXT_CENTER = 806, 902, 852
SIZE_MAX, SIZE_MIN, SIZE_STEP = 20, 13, 0.5
SCALES = (0.853, 0.817, 0.781)           # tried in turn at each size before a smaller size
LEADING_MAX, LEADING_MIN = 1.33, 1.12  # pitch per size
ASCENT, DESCENT = 0.83, 0.25           # Futura Bold ascender and descender per em
EDGE_MARGIN = 15                       # text stays this far inside the slanted right edge
# The moves sit above the capsule.
REGION_BOTTOM = 742


def holon_rule(card):
    """The card's Energy rule if it is a Holon's Pokémon, else None."""
    rules = card.get("rules", [])
    if card.get("category") == "Pokemon" and len(rules) == 1 and rules[0].startswith(RULE_START):
        return rules[0]
    return None


@functools.lru_cache(maxsize=2)
def _font():
    path, index = font_source("holon")
    return ImageFont.truetype(path, 1000, index=index)


def _right_limit(baseline):
    """The rightmost ink x for a line: inside the box's slanted right edge."""
    slope = (BOX_RIGHT_TOP - BOX_RIGHT_BOTTOM) / (BOX_BOTTOM - BOX_TOP)
    return BOX_RIGHT_TOP - (baseline - BOX_TOP) * slope - EDGE_MARGIN


def _width(words, size, scale):
    """Ink width of a line of words in Futura Bold, in template px.

    Italic runs are the Bold face slanted (BodyCalibration.ITALIC_RUN), so they
    keep the Bold widths.
    """
    bold = _font()
    return bold.getlength(display(" ".join(words))) * size / 1000 * scale


def _layout(words, size, scale):
    """Greedy line breaks and baselines at one size and scale, or None when the block is too tall."""
    estimate = TEXT_TOP + ASCENT * size
    lines, current = [], []
    for word in words:
        trial = current + [word]
        baseline = estimate + len(lines) * LEADING_MAX * size
        if current and TEXT_LEFT + _width(trial, size, scale) > _right_limit(baseline):
            lines.append(current)
            current = [word]
        else:
            current = trial
    lines.append(current)
    n = len(lines)
    room = TEXT_BOTTOM - TEXT_TOP - (ASCENT + DESCENT) * size
    pitch = LEADING_MAX * size if n == 1 else min(LEADING_MAX * size, room / (n - 1))
    if pitch < LEADING_MIN * size or room < 0:
        return None
    height = (n - 1) * pitch + (ASCENT + DESCENT) * size
    first = TEXT_CENTER - height / 2 + ASCENT * size
    first = max(first, TEXT_TOP + ASCENT * size)
    first = min(first, TEXT_BOTTOM - DESCENT * size - (n - 1) * pitch)
    return [(line, first + i * pitch) for i, line in enumerate(lines)]


def rule_lines(text):
    """Line boxes [words, left, ink top, right, baseline] for the rule, and its size.

    The largest size up to SIZE_MAX at which the rule fits the box, trying the
    SCALES in turn at each size. The printed lines are ragged right (ex11-21,
    ex11-71), so each box is its line's own width.
    """
    words = text.split()
    size = SIZE_MAX
    while size >= SIZE_MIN:
        for scale in SCALES:
            placed = _layout(words, size, scale)
            if placed and all(TEXT_LEFT + _width(line, size, scale) <= _right_limit(base) + 1
                              for line, base in placed):
                bold = _font()
                boxes = []
                for line, baseline in placed:
                    top = bold.getbbox(display(" ".join(line)), anchor="ls")[1]
                    boxes.append([len(line), TEXT_LEFT, round(baseline + top * size / 1000, 2),
                                  round(TEXT_LEFT + _width(line, size, scale), 2), round(baseline, 2)])
                return boxes, size
        size -= SIZE_STEP
    raise ValueError("The Holon Energy rule does not fit its box, even at the smallest size.")


def crop_symbol(scan, registration, zoom=4):
    """The provided-Energy symbol(s) from a registered Pokémon scan, on transparency."""
    from proxy_energy import isolate_symbol, template_view
    x0, y0, x1, y1 = SYMBOL_SCAN_BOX
    view = template_view(scan, SYMBOL_SCAN_BOX, zoom, registration)
    symbol = isolate_symbol(view, SYMBOL_CLEAR * zoom - 6, zoom, (SYMBOL_CENTER_Y - y0) * zoom,
                            orb_height=SYMBOL_HEIGHT)
    box = symbol.getbbox(alpha_only=True)
    return symbol.crop(box)


def place_symbol(face_, symbol_path):
    with Image.open(symbol_path) as source:
        image = source.convert("RGBA")
    box = image.getbbox(alpha_only=True)
    if box is None:
        raise ValueError("The Holon Energy symbol image is fully transparent.")
    image = image.crop(box)
    width = SYMBOL_HEIGHT * image.width / image.height
    face_.graphic(image, SYMBOL_RIGHT - width / 2, SYMBOL_CENTER_Y, width, SYMBOL_HEIGHT, trim=False)
