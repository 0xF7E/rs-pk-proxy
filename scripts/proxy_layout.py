"""General body-text layout for printings without scan measurements.

`pokemon_profile` and `trainer_profile` return a "virtual measurement": a
profile in the same format as an entry of data/print-measurements.json, but in
template pixels (size 747 x 1038, identity registration, baseline boxes).
`BodyCalibration` then renders it exactly like a measured printing.

The rules come from the Font Guide PSDs first. Scans only set the few
constants the guides leave open (panel region, gaps). Each constant below says
where it comes from. Template pixels throughout.
"""

import functools
import itertools
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from proxy_calibration import BodyCalibration
from proxy_runtime import font_source

CONDENSED_BOLD = Path(__file__).resolve().parents[1] / "assets/fonts/GillSans-CondensedBold.ttf"
TEMPLATE_SIZE = (747, 1038)
TOKEN = re.compile(r"\{[A-Za-z]+\}")
EM_SPACE = " "

# --- Effect text (Font Guide.psd, layer "Description of an attack ...") -------
# GillSansStd 31.9 px, leading 32.9, horizontal scale 0.96. The layer's own text:
# "Maximum size should be 32 pt. Spacing between lines is equal to font size +1."
EFFECT_SCALE = 0.92
# The standard rule paragraph is set tighter. Printed full lines fix the scale:
# "When you play this card, put it next to your Active" fills the 473 px ex1-ex7
# column only at scale <= 0.908, and "...each turn. When" must not fit (> 0.839);
# the ex10-ex16 column (507 px) needs <= 0.899.
RULE_SCALE = 0.89
MAX_SIZE = 32
LINE_EXTRA = 1
SIZE_STEP = 0.5
MIN_SIZE = 16
# Pokémon text column. The guide layer spans x 133-668 (rounded outward);
# justified lines on the 11 measured Pokémon span 133.9-665.5 (median).
TEXT_LEFT, TEXT_RIGHT = 133.5, 666

# --- Moves (Font Guide.psd, "MIddle Section") ---------------------------------
# Attack names: GillSansStd-BoldCondensed 45 px at 0.89 width, left edge x=192
# for 1-3 Energy, 234 for 4, 277 for 5. Damage: GillSansStd 45 px at 0.89,
# right-aligned at x=666; the +/x suffix layers end at x=680.
ATTACK_SIZE, NAME_SCALE = 45, 0.89
ATTACK_LEFT = {4: 234, 5: 277}
DAMAGE_RIGHT, DAMAGE_SUFFIX_RIGHT = 665.5, 679.5
# Poké-Power / Poké-Body names: 38.3 px at x=281 (Basic) or 316 (evolved).
ABILITY_SIZE = 38.3
ABILITY_LEFT = {"Basic": 281, "evolved": 316}
# The authored seam of the Pokémon text panel (HLPK Master, PSD_PANEL_SEAM).
PANEL_SEAM = 108
# Energy orbs: pitch is 35 scan px x 1.19 (README, research/print-oddities.md);
# diameter is the mean of the measured 28-30 scan px x 1.22.
ORB_PITCH, ORB_DIAMETER = 41.65, 36
# Measured on 12 attacks: orb centre sits 17.5 px above the name baseline.
ORB_ABOVE_BASELINE = 17.5
# Ability badge: median of the two measured badges (ex7-15, ex12-83), 164.5 x 39.5,
# 21 px left of the name, its bottom 10.7 px under the name baseline.
BADGE_SIZE, BADGE_GAP, BADGE_BELOW_BASELINE = (164.5, 39.5), 21, 10.7
# Gap from the name baseline to the top of the first effect line's ink: 13.1 px
# mean over 12 measured attacks; under an ability badge, 11 px below the badge.
ATTACK_TO_TEXT = 13
ABILITY_TO_TEXT = BADGE_BELOW_BASELINE + 11

# --- Vertical placement -------------------------------------------------------
# Moves form one block that sits centred in a region. The centre of the measured
# blocks is 697 on Basic and Stage 2 regular frames (6 printings), 738 on
# Arcanine ex and 720 on Rayquaza Star. The ex bottom is 896, not Arcanine's 906:
# on a TRR scan (Rocket's Sneasel ex) text at 906 touches the panel edge. The dense printings fill the region, which
# gives its height. Attack-only regular cards (Gastly, Aron) spread: their gap
# is 60-66 px, so gaps grow from GAP_MIN to GAP_MAX and the rest stays as margin.
REGIONS = {"regular": (535, 860), "ex Border": (568, 896), "Shining": (578, 866)}
# Cards with attacks only on the regular frame (research/print-oddities.md,
# "Attack-only body region"; 234 scans of ex5-ex16). The block is fitted to
# and centred in the first region, which reaches the panel's foot. When its
# text at that size is taller than the second region, it is fitted to the
# second region instead. 10 of the 11 scans whose block fills the first
# region print from y 576-579 (ex5-1, -6, -45, ex7-17, -19, ex8-8, -51,
# ex10-2, ex12-29, ex16-20); a size test (drop only below MAX_SIZE) is right
# on 4 of the 15 cards where the two tests differ, this one on 10. Emerald
# (ex9) uses REGIONS, which fits its 13 scans better. Cards with an ability
# keep REGIONS.
ATTACK_ONLY_SETS = ("ex5", "ex6", "ex7", "ex8", "ex10", "ex11", "ex12", "ex13", "ex14", "ex15", "ex16")
ATTACK_ONLY_REGIONS = {(set_id, "regular"): ((535, 896), (578, 896)) for set_id in ATTACK_ONLY_SETS}
# The regular text panel prints a column of grey circles at y 549.2 + k * 41.65.
# An attack-only card puts each attack's cost row on one of them: 84% of 612
# cost rows on 365 scans sit within 4 px of a circle, 79-100% per set
# (research/print-oddities.md, "Attacks sit on the panel circles").
PANEL_CIRCLES = (7.75, ORB_PITCH)  # y of the circle row k = 0, and the pitch
SNAP_SETS = ATTACK_ONLY_SETS + ("ex9",)
SNAP_GAP = 15      # least gap between a move's last line and the next name, after a snap
SNAP_TOP = 530     # the first move's top stays below the evolution line
SNAP_BOTTOM = 905  # the block stays above the panel's foot
# Dense gaps (last baseline to next name top) on ex7-15, ex12-83 and ex8-107:
# 18.6, 22.8, 30.9, 31.7 and one 45.4 px; median 27 (the card's 2nd, 3rd moves).
GAP_MIN = 27
GAP_MAX = 63

# --- Clearance from the Team Rocket R ---------------------------------------------
# The printer keeps body text off the R (ex7-102, ex7-103, ex7-84 scans). The R is
# a box in template px, (x0, y0, x1, y1), measured on scans; the caller passes it
# as `clear`. Rule: a line whose ink box, grown by CLEARANCE px on every side,
# overlaps that box ends CLEARANCE px left of the box. Line breaking comes
# before vertical placement, so the layout runs, finds the offending lines,
# caps their right limit, and runs again until no line overlaps.
# On a Trainer the R sits at the left, so the whole block stops CLEARANCE px
# above the box instead (the measured ex7-84 text ends 15 px above the R).
CLEARANCE = 10
DESCENT = 0.25

# --- Trainers (Trainer Master.psd, Trainer Font Guide.psd) ---------------------
# "Trainer Description Box" is x 79-667, y 552-928. The printed text column
# changes with the set (research/print-oddities.md, "Trainer text column by
# set"; round numbers from 97 scans). Effect size and pitch do not change.
TRAINER_BOX = (133, 613)  # fallback for a set not in the table
TRAINER_COLUMNS = {
    **{f"ex{i}": (134, 607) for i in range(1, 8)},   # A
    "ex8": (137, 611),                               # A2
    "ex9": (134, 619),                               # B (the rule paragraph starts at 134; the effect starts at 128, within noise)
    **{f"ex{i}": (120, 627) for i in range(10, 17)},  # C
}
# ex13 Trainers other than Fossils (ex13-85 to ex13-90) use the A2 column.
EX13_COLUMN = (137, 611)
# Holon-named Trainers of ex11 to ex15 print the Holon symbol; the rule
# paragraph then shrinks and sits in a narrower column.
HOLON_SETS = {f"ex{i}" for i in range(11, 16)}
# Size 22 at RULE_SCALE reproduces the printed breaks (line 1 about 441 px of 458;
# adding " you" gives about 475). The measured x-height 9 against 11 at size 25
# (20.5) is within scan noise of size 22 (x-height about 9.7).
HOLON_RULE = {"size": 22, "pitch": 23, "column": (145, 603)}


# POP Series printings share the frame of the EX set of their time. Each maps to
# the latest EX set released on or before it: pop1 -> ex6, pop2 -> ex10,
# pop3 -> ex12, pop4 -> ex14, pop5 -> ex16. Checked on Pokémon Fan Club (pop4-9),
# whose Trainer frame, column and footer match Crystal Guardians.
ERA_SERIES = ("pop",)


@functools.lru_cache(maxsize=1)
def _eras():
    index = json.loads((Path(__file__).resolve().parents[1] / "data/rs-pk/index.json").read_text(encoding="utf-8"))
    ex_sets = sorted((entry["releaseDate"], int(entry["id"][2:]), entry["id"])
                     for entry in index["sets"] if re.fullmatch(r"ex\d+", entry["id"]))
    eras = {}
    for entry in index["sets"]:
        if entry["id"].startswith(ERA_SERIES):
            earlier = [set_id for date, _, set_id in ex_sets if date <= entry["releaseDate"]]
            if earlier:
                eras[entry["id"]] = earlier[-1]
    return eras


def era_set(set_id):
    """The EX set whose frame a printing uses: its own set, or for a POP set the EX set of its time."""
    return _eras().get(set_id, set_id)


def trainer_column(card, kind):
    set_id = era_set(card["id"].split("-")[0])
    if set_id == "ex13" and kind != "Fossil":
        return EX13_COLUMN
    return TRAINER_COLUMNS.get(set_id, TRAINER_BOX)


def has_holon_symbol(card):
    return card["id"].split("-")[0] in HOLON_SETS and card["name"].startswith("Holon")
TRAINER_REGION = (564, 916)
# The standard rule paragraph (Supporter, Stadium, Pokémon Tool, Technical
# Machine, entry 0 of `rules`). Trainer Font Guide: 6.19 pt x 4.1667 = 25.8 px,
# leading 24.6 px. Measured pitch 24.2-25.6 (mean 24.9). 25 / 25 breaks lines
# like the print more often than 25.8 (62 of 88 against 59 of 88 line breaks).
RULE_SIZE, RULE_PITCH = 25, 25
RULE_KINDS = {"Supporter", "Stadium", "Pokémon Tool", "Technical Machine"}
# Last baseline to next first-line ink top between paragraphs: 33.0 and 33.2 on
# ex8-92 and ex9-84 (44.7 on ex7-87, 23.8 on ex5-84).
PARAGRAPH_GAP = 33
# Technical Machine attack row (ex5-84, the only measured Trainer with an
# attack): first orb centre x=134.3, name left x=235.7 for one Energy.
TRAINER_ORB_X, TRAINER_ATTACK_LEFT = 134.3, 235.7


class Face:
    """Pillow metrics for one font file, measured large and scaled linearly."""

    REFERENCE = 256

    def __init__(self, path, index=0):
        try:
            self.font = ImageFont.truetype(str(path), self.REFERENCE, index=index)
        except OSError as error:
            raise ValueError(f"Font required for text layout; could not load {path}.") from error
        self.bearings = {}

    def advance(self, text, size):
        return self.font.getlength(text) * size / self.REFERENCE

    def vertical(self, text, size):
        """Ink above and below the baseline."""
        _, top, _, bottom = self.font.getbbox(text, anchor="ls")
        return -top * size / self.REFERENCE, bottom * size / self.REFERENCE

    def bearing(self, char):
        """Left and right side bearing of one glyph, in reference pixels."""
        if char not in self.bearings:
            width = round(self.font.getlength(char))
            canvas = Image.new("L", (width + 2 * self.REFERENCE, 2 * self.REFERENCE))
            ImageDraw.Draw(canvas).text((self.REFERENCE, self.REFERENCE), char, font=self.font, fill=255, anchor="ls")
            box = canvas.getbbox()
            left, right = (box[0] - self.REFERENCE, self.REFERENCE + width - box[2]) if box else (0, 0)
            self.bearings[char] = (left, right)
        return self.bearings[char]

    def ink(self, text, size):
        """Ink width of text; leading and trailing em spaces carry no ink."""
        core = text.strip(EM_SPACE)
        if not core:
            return 0.0
        left, right = self.bearing(core[0])[0], self.bearing(core[-1])[1]
        return self.advance(core, size) - (left + right) * size / self.REFERENCE


_FACES = {}


def face(name):
    if name not in _FACES:
        path, index = (CONDENSED_BOLD, 0) if name == "name" else font_source(name)
        _FACES[name] = Face(path, index)
    return _FACES[name]


def display(text):
    return TOKEN.sub(EM_SPACE, text)


def line_width(words, italic, size, scale=EFFECT_SCALE):
    """Natural ink width of one line at `scale` (default EFFECT_SCALE), and the width of its leading Energy token."""
    runs = []
    for word, slanted in zip(words, italic):
        text = display(word)
        if runs and runs[-1][1] == slanted:
            runs[-1][0] += " " + text
        else:
            runs.append([text, slanted])
    regular, slant = face("regular"), face("italic")
    total = sum((slant if slanted else regular).advance(text, size) for text, slanted in runs)
    # The space between two runs of different style stays regular.
    total += (len(runs) - 1) * regular.advance(" ", size)
    first, last = runs[0][0], runs[-1][0]
    first_face = slant if runs[0][1] else regular
    last_face = slant if runs[-1][1] else regular
    lead = (len(first) - len(first.lstrip(EM_SPACE))) * size
    left = first_face.bearing(first.lstrip(EM_SPACE)[0])[0] if first.strip(EM_SPACE) else 0
    right = last_face.bearing(last.rstrip(EM_SPACE)[-1])[1] if last.strip(EM_SPACE) else 0
    trail = (len(last) - len(last.rstrip(EM_SPACE))) * size
    ink = total - lead - trail - (left + right) * size / Face.REFERENCE
    return ink * scale, lead * scale


def word_flags(text):
    """Split into words; mark italic words and where a line may not break."""
    words = text.split()
    spans = BodyCalibration.italic_spans(" ".join(words))
    italic, glued, position = [], [], 0
    for word in words:
        italic.append(any(begin <= position and position + len(word) <= end for begin, end in spans))
        position += len(word) + 1
    for i, word in enumerate(words):
        # An Energy symbol stays with the word after it ("{Fire} Energy"), and a
        # Star symbol with the name before it.
        next_word = words[i + 1] if i + 1 < len(words) else ""
        glued.append(bool(TOKEN.fullmatch(word)) or bool(TOKEN.fullmatch(next_word)))
    return words, italic, glued


def break_lines(text, size, left, right, caps=None, scale=EFFECT_SCALE):
    """Greedy fill. Returns [(first word, word count, natural width, lead)] per line.

    `caps` maps a line index to a shorter right limit for that line (see CLEARANCE).
    """
    words, italic, glued = word_flags(text)
    lines, start = [], 0
    caps = caps or {}
    while start < len(words):
        end, best = start, None
        limit = min(right, caps.get(len(lines), right))
        while end < len(words):
            end += 1
            if end < len(words) and glued[end - 1]:
                continue
            width, lead = line_width(words[start:end], italic[start:end], size, scale)
            if width + lead > limit - left and best is not None:
                break
            if width + lead > limit - left:
                raise ValueError(f"The word {words[start]!r} is wider than the {limit - left:.0f} px text column.")
            best = (end, width, lead)
        end, width, lead = best
        lines.append((start, end - start, width, lead))
        start = end
    return words, lines


def paragraph(text, size, pitch, left, right, caps=None, scale=EFFECT_SCALE):
    """Line breaks for one paragraph; coordinates are relative to the first line's top."""
    words, lines = break_lines(text, size, left, right, caps, scale)
    regular = face("regular")
    out = []
    for i, (start, count, width, lead) in enumerate(lines):
        ascent, _ = regular.vertical(display(" ".join(words[start:start + count])), size)
        out.append({"count": count, "ascent": ascent, "width": width, "lead": lead, "justify": i < len(lines) - 1,
                    "right": min(right, (caps or {}).get(i, right))})
    first = out[0]["ascent"] if out else 0
    for i, line in enumerate(out):
        line["baseline"] = first + i * pitch
    height = out[-1]["baseline"] if out else 0
    return {"lines": out, "height": height, "left": left, "right": right}


def place_lines(block, top):
    result = []
    for line in block["lines"]:
        left = block["left"] + line["lead"]
        right = line["right"] if line["justify"] else left + line["width"]
        baseline = top + line["baseline"]
        result.append([line["count"], round(left, 2), round(baseline - line["ascent"], 2),
                       round(right, 2), round(baseline, 2)])
    return result


def name_box(text, size, left, baseline, limit):
    """Ink box of a heading in GillSansStd-BoldCondensed's bundled equivalent."""
    font = face("name")
    ascent, descent = font.vertical(text, size)
    width = font.ink(text, size) * NAME_SCALE
    return [round(left, 2), round(baseline - ascent, 2), round(left + min(width, limit - left), 2),
            round(baseline + descent, 2)], ascent


def plan_move(move, ability, effect, size, stage, trainer, caps=None, column=TRAINER_BOX):
    """One move's geometry relative to the top of its name's ink."""
    name = move["name"]
    cost = move.get("cost", [])
    if ability:
        left = ABILITY_LEFT["Basic" if stage == "Basic" else "evolved"]
        heading = ABILITY_SIZE
    elif trainer:
        left = TRAINER_ATTACK_LEFT + (len(cost) - 1 if cost else 0) * ORB_PITCH
        heading = ATTACK_SIZE
    else:
        left = ATTACK_LEFT.get(len(cost), 192 if len(cost) < 4 else 277)
        heading = ATTACK_SIZE
    damage = move.get("damage")
    # A long name condenses rather than reach the damage (about 45 px wide, plus a 15 px gap).
    limit = DAMAGE_RIGHT - 60 if damage else TEXT_RIGHT
    _, ascent = name_box(name, heading, left, 0, limit)
    box_text = move.get("text", "")
    text = effect(box_text)
    block = paragraph(text, size, size + LINE_EXTRA, column[0] if trainer else TEXT_LEFT,
                      column[1] if trainer else TEXT_RIGHT, caps) if text.strip() else None
    gap = ABILITY_TO_TEXT if ability else ATTACK_TO_TEXT
    height = ascent + (gap + block["height"] if block else 0)
    return {"move": move, "ability": ability, "size": size, "left": left, "heading": heading, "ascent": ascent,
            "text": block, "gap": gap, "height": height, "cost": cost, "damage": damage, "limit": limit}


def place_move(plan, top, trainer):
    move = plan["move"]
    baseline = top + plan["ascent"]
    entry = {}
    entry["ink"] = name_box(move["name"], plan["heading"], plan["left"], baseline, plan["limit"])[0]
    if plan["ability"]:
        width, height = BADGE_SIZE
        right = plan["left"] - BADGE_GAP
        bottom = baseline + BADGE_BELOW_BASELINE
        entry["badge"] = [round(right - width, 2), round(bottom - height, 2), round(right, 2), round(bottom, 2)]
    if plan["cost"]:
        x = TRAINER_ORB_X if trainer else PANEL_SEAM - (ORB_PITCH if len(plan["cost"]) > 1 else 0)
        entry["orbs"] = [round(x, 2), round(baseline - ORB_ABOVE_BASELINE, 2), ORB_PITCH, ORB_DIAMETER]
    if plan["damage"]:
        text = plan["damage"]
        digits = text.rstrip("+×x-−")
        regular = face("regular")
        ascent, _ = regular.vertical(digits or text, ATTACK_SIZE)
        right = DAMAGE_RIGHT
        left = right - regular.ink(digits or text, ATTACK_SIZE) * NAME_SCALE
        if digits != text:
            right = DAMAGE_SUFFIX_RIGHT
        entry["damage"] = [round(left, 2), round(baseline - ascent, 2), round(right, 2), round(baseline, 2)]
    if plan["text"]:
        entry["lines"] = place_lines(plan["text"], baseline + plan["gap"])
    return entry


def fit_size(build, height):
    """The largest size, from MAX_SIZE down, at which build(size) fits `height`."""
    size = MAX_SIZE
    while size >= MIN_SIZE:
        result = build(size)
        if result[0] <= height:
            return size, result
        size -= SIZE_STEP
    raise ValueError("Card text does not fit the text panel, even at the smallest size.")


def spread(plans, region):
    """Top of each move block and the total, centred in the region with gaps in [GAP_MIN, GAP_MAX]."""
    total = sum(plan["height"] for plan in plans)
    gaps = max(0, len(plans) - 1)
    available = region[1] - region[0] - total
    gap = min(GAP_MAX, available / gaps) if gaps else 0
    extent = total + gap * gaps
    top = (region[0] + region[1]) / 2 - extent / 2
    tops = []
    for plan in plans:
        tops.append(top)
        top += plan["height"] + gap
    return tops


def snap_to_circles(plans, tops, highest=SNAP_TOP):
    """Tops that put each attack's cost row on a panel circle, or None.

    Each attack takes its nearest circle or the one above or below. Of the
    choices that keep the moves SNAP_GAP apart and the block inside
    `highest`..SNAP_BOTTOM, the one that moves the text least wins. A move
    without a cost keeps its place."""
    phase, pitch = PANEL_CIRCLES
    options = []
    for plan, top in zip(plans, tops):
        if not plan["cost"]:
            options.append([top])
            continue
        offset = plan["ascent"] - ORB_ABOVE_BASELINE
        row = round((top + offset - phase) / pitch)
        options.append([phase + (row + step) * pitch - offset for step in (0, -1, 1)])
    best = None
    for choice in itertools.product(*options):
        ends = [top + plan["height"] for top, plan in zip(choice, plans)]
        if choice[0] < highest or ends[-1] > SNAP_BOTTOM:
            continue
        if any(below < above + SNAP_GAP for above, below in zip(ends, choice[1:])):
            continue
        moved = sum(abs(a - b) for a, b in zip(choice, tops))
        if best is None or moved < best[0]:
            best = (moved, list(choice))
    return best[1] if best else None


def lines_in_the_way(plans, tops, box):
    """Per move, {line index: right limit} for each text line that touches the clearance box."""
    x0, y0, _, y1 = box
    caps = {}
    for plan, top in zip(plans, tops):
        block = plan["text"]
        if not block:
            continue
        first = top + plan["ascent"] + plan["gap"]
        for i, line in enumerate(block["lines"]):
            baseline = first + line["baseline"]
            ink_top, ink_bottom = baseline - line["ascent"], baseline + DESCENT * plan["size"]
            right = line["right"] if line["justify"] else block["left"] + line["lead"] + line["width"]
            if ink_bottom + CLEARANCE > y0 and ink_top - CLEARANCE < y1 and right + CLEARANCE > x0:
                caps.setdefault(plan["move"]["name"], {})[i] = x0 - CLEARANCE
    return caps


def pokemon_profile(card, frame, stage, effect, clear=None, boxed=False, bottom=None):
    """Virtual measurement for a Pokémon printing without scan measurements.

    `effect` turns a move's catalogue text into display text, as CardFace does.
    """
    moves = [(move, True) for move in card.get("abilities", [])]
    moves += [(move, False) for move in card.get("attacks", [])]
    region = REGIONS[frame]
    attack_only = ATTACK_ONLY_REGIONS.get((era_set(card["id"].split("-")[0]), frame))
    if attack_only and (boxed or bottom is not None or card.get("abilities")):
        attack_only = None
    if attack_only:
        region = attack_only[0]
    # Rocket's Pokémon print the R in the panel; their one scan in the sample
    # (Rocket's Wobbuffet, ex7-47) fills the first region from its top.
    drop = attack_only and not clear
    if boxed:
        # A rule box in the header strip (the Dual Type Template's "This Pokémon is both ..."
        # box) has the shape and place of the ex frame's "When Pokémon-ex ..." box, so the body
        # uses the ex region. Registered scans end their text at 897 (ex11-6), 889 (ex15-93,
        # an ex), 880 (ex7-4) and 876 (ex5-8): the boxed cards reach the ex bottom too.
        region = REGIONS["ex Border"]
    if bottom is not None:
        # A Holon's Pokémon prints its Energy rule box at the foot of the panel; the moves
        # stay above the box's capsule (proxy_holon.REGION_BOTTOM).
        region = (region[0], min(region[1], bottom))

    def build(size):
        caps = {}
        for _ in range(8):
            plans = [plan_move(move, ability, effect, size, stage, False, caps.get(move["name"]))
                     for move, ability in moves]
            if not clear:
                break
            wanted = lines_in_the_way(plans, spread(plans, region), clear)
            if all(caps.get(name, {}).get(i, 1e9) <= right for name, lines in wanted.items()
                   for i, right in lines.items()):
                break
            for name, lines in wanted.items():
                caps.setdefault(name, {}).update(lines)
        needed = sum(plan["height"] for plan in plans) + GAP_MIN * max(0, len(plans) - 1)
        return needed, plans

    def fit(area):
        nonlocal region
        region = area
        return fit_size(build, area[1] - area[0])

    try:
        size, (needed, plans) = fit(region)
    except ValueError as error:
        raise ValueError(f'{card["name"]} [{card["id"]}]: {error}') from error
    if drop and needed > attack_only[1][1] - attack_only[1][0]:
        full = (region, plans)
        try:
            size, (_, plans) = fit(attack_only[1])
        except ValueError:
            region, plans = full
    tops = spread(plans, region)
    if (era_set(card["id"].split("-")[0]) in SNAP_SETS and frame == "regular" and not boxed
            and bottom is None and not card.get("abilities") and not clear):
        # The block keeps its region's top within half a circle. When no
        # snap fits, the scans set the text smaller (ex5-14, ex7-19): step
        # the size down until one does.
        highest = max(SNAP_TOP, region[0] - PANEL_CIRCLES[1] / 2)
        snapped = snap_to_circles(plans, tops, highest)
        while snapped is None and size - SIZE_STEP >= MIN_SIZE:
            size -= SIZE_STEP
            _, trial = build(size)
            snapped = snap_to_circles(trial, spread(trial, region), highest)
            if snapped:
                plans = trial
        tops = snapped or tops
    return {"size": list(TEMPLATE_SIZE), "registration": [1, 1, 0, 0], "bodyBox": "baseline",
            "virtual": True, "panelSeam": PANEL_SEAM,
            "moves": {plan["move"]["name"]: place_move(plan, top, False) for plan, top in zip(plans, tops)}}


def trainer_profile(card, kind, rules, effect, clear=None):
    """Virtual measurement for a Trainer printing. `rules` are display-ready paragraphs."""
    attacks = card.get("attacks", [])
    small = [kind in RULE_KINDS and i == 0 for i in range(len(rules))]
    top, bottom = TRAINER_REGION
    if clear:
        bottom = min(bottom, clear[1] - CLEARANCE)
    left, right = column = trainer_column(card, kind)
    rule_left, rule_right = HOLON_RULE["column"] if has_holon_symbol(card) else (left, right)
    rule_size, rule_pitch = (HOLON_RULE["size"], HOLON_RULE["pitch"]) if has_holon_symbol(card) else (RULE_SIZE, RULE_PITCH)

    def build(size):
        paragraphs = [paragraph(text, rule_size if is_small else size, rule_pitch if is_small else size + LINE_EXTRA,
                                rule_left if is_small else left, rule_right if is_small else right,
                                scale=RULE_SCALE if is_small else EFFECT_SCALE)
                      for text, is_small in zip(rules, small)]
        plans = [plan_move(move, False, effect, size, "Basic", True, column=column) for move in attacks]
        total = sum(block["height"] for block in paragraphs) + sum(plan["height"] for plan in plans)
        total += PARAGRAPH_GAP * (len(paragraphs) + len(plans) - 1)
        return total, (paragraphs, plans)

    try:
        _, (total, (paragraphs, plans)) = fit_size(build, bottom - top)
    except ValueError as error:
        raise ValueError(f'{card["name"]} [{card["id"]}]: {error}') from error
    y = (top + bottom) / 2 - total / 2
    profile = {"size": list(TEMPLATE_SIZE), "registration": [1, 1, 0, 0], "bodyBox": "baseline",
               "virtual": True}
    profile["rules"] = []
    for block in paragraphs:
        profile["rules"].append(place_lines(block, y))
        y += block["height"] + PARAGRAPH_GAP
    if plans:
        profile["moves"] = {}
        for plan in plans:
            profile["moves"][plan["move"]["name"]] = place_move(plan, y, True)
            y += plan["height"] + PARAGRAPH_GAP
    return profile
