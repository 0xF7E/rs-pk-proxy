"""Fit editable PhotoCraft text and independent symbols to measured scan geometry."""

import json
import statistics
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional

# Parenthetical phrases that print in italics, checked on scans. Every other
# parenthetical prints upright. See research/print-oddities.md.
ITALIC_PHRASES = tuple(item["text"] for item in json.loads(
    (Path(__file__).resolve().parents[1] / "data/reminder-text.json").read_text(encoding="utf-8"))["italic"])


@dataclass
class InkTarget:
    label: str
    text: str
    box: tuple
    style: str
    color: Optional[str]
    # Character ranges of the display text set in italics.
    italic: tuple = ()
    # True when the measured box stops at the baseline, not at the descenders.
    baseline: bool = False
    font: str = "Gill Sans"
    # Lines of one paragraph share a size and a horizontal scale.
    paragraph: Optional[str] = None
    # A virtual (unmeasured) paragraph's last line has a predicted natural
    # width. Its right edge follows the shared horizontal scale, not the box.
    natural: bool = False


# Fractions of digit height, measured from the English scans. The 14-unit
# suffix column follows 31-unit digits. Plus and times sit on the baseline,
# while the short dash sits about a third of the way up.
DAMAGE_MARKS = {
    "+": (0.39, 0.39, 0.0),
    "×": (0.43, 0.43, 0.0),
    "-": (0.24, 0.11, 0.28),
}


def damage_mark(text):
    if not text[:-1].isdigit():
        return None
    symbol = {"x": "×", "−": "-"}.get(text[-1], text[-1])
    if symbol not in DAMAGE_MARKS:
        return None
    width, height, lift = DAMAGE_MARKS[symbol]
    # Gengar ex has a two-pixel gap at 600 × 825. Put the spare width
    # before the plus, keeping its outer edge on the guide.
    return dict(symbol=symbol, reserve=0.45, width=width, height=height, lift=lift,
                bold=symbol == "+", inset=0 if symbol == "+" else (0.45 - width) / 2)


def ink_parts(target):
    """Fit the digits and the modifier independently inside the damage box."""
    mark = damage_mark(target.text) if target.label.endswith(" damage") else None
    if not mark:
        yield target
        return
    left, top, right, bottom = target.box
    h = bottom - top
    end = right - h * mark["reserve"]
    x = right - h * (mark["inset"] + mark["width"])
    y = bottom - h * mark["lift"]
    yield replace(target, text=target.text[:-1], box=(left, top, end, bottom))
    yield replace(target, label=target.label + " modifier", text=mark["symbol"],
                  style="bold" if mark["bold"] else target.style,
                  box=(x, y - h * mark["height"], x + h * mark["width"], y))


def registration(profile):
    """Return the reviewed scan-to-template affine as (sx, sy, tx, ty).

    Reference scans are cropped tighter than the 747 x 1038 PSD card, so a
    plain resize misplaces everything by several template pixels. Each
    measured printing records the affine that aligns its scan with the
    author's flattened blank: template = s * scan + t.
    """
    if "registration" not in profile:
        raise ValueError("Measured printing has no scan registration.")
    sx, sy, tx, ty = profile["registration"]
    return sx, sy, tx, ty


def scan_to_template(profile, x, y):
    sx, sy, tx, ty = registration(profile)
    return x * sx + tx, y * sy + ty


def scan_box_to_template(profile, box):
    left, top, right, bottom = box
    return (*scan_to_template(profile, left, top), *scan_to_template(profile, right, bottom))


class BodyCalibration:
    # Slant the standalone Holon face without switching weight or changing advances.
    ITALIC_RUN = {("Futura-Bold", "regular"): {"fauxItalic": True}}

    def __init__(self, face, profile, inline_symbol):
        self.face = face
        self.reference_width, self.reference_height = profile["size"]
        self.profile = profile
        self.registration = registration(profile)
        self.inline_symbol = inline_symbol
        self.targets = []

    def point(self, x, y):
        """Map a scan pixel to an output pixel through the template."""
        tx, ty = scan_to_template(self.profile, x, y)
        return tx * self.face.scale[0], ty * self.face.scale[1]

    def extent(self, width, height):
        """Map a scan-pixel length to an output-pixel length (no offset)."""
        sx, sy, _, _ = self.registration
        return width * sx * self.face.scale[0], height * sy * self.face.scale[1]

    def graphics(self, image, x, y, width, height):
        sx, sy = self.face.scale
        cx, cy = self.point(x, y)
        w, h = self.extent(width, height)
        self.face.graphic(image, cx / sx, cy / sy, w / sx, h / sy)

    def ink(self, label, text, box, style="regular", color=None, italic=(), *,
            baseline=False, font="Gill Sans", paragraph=None, natural=False):
        left, top, right, bottom = box
        if not (0 <= left < right <= self.reference_width and 0 <= top < bottom <= self.reference_height):
            raise ValueError(f"Invalid reference ink box for {label}: {box}.")
        rect = (*self.point(left, top), *self.point(right, bottom))
        self.targets.append(InkTarget(label, text, rect, style, color, tuple(italic), baseline, font,
                                      paragraph, natural))

    @staticmethod
    def italic_spans(text):
        """Character ranges of the italic reminder phrases in a paragraph."""
        spans = []
        for phrase in ITALIC_PHRASES:
            begin = text.find(phrase)
            while begin != -1:
                spans.append((begin, begin + len(phrase)))
                begin = text.find(phrase, begin + len(phrase))
        return spans

    def italic_ranges(self, line, offset, spans):
        """Clip the paragraph's italic spans to one line, in display positions."""
        def display(position):
            shift = sum(len(m.group()) - 1 for m in self.inline_symbol.finditer(line) if m.end() <= position)
            return position - shift
        ranges = []
        for begin, end in spans:
            lo, hi = max(begin - offset, 0), min(end - offset, len(line))
            if lo < hi:
                ranges.append((display(lo), display(hi)))
        return ranges

    def lines(self, label, text, lines, *, style="regular", font="Gill Sans"):
        # Body boxes were measured two ways: to the bottom of the descenders
        # ("ink") or to the baseline ("baseline"). Each printing records which.
        kind = self.profile.get("bodyBox")
        if lines and kind not in {"ink", "baseline"}:
            raise ValueError(f"Measured body lines need bodyBox \"ink\" or \"baseline\" ({label}).")
        words = text.split()
        spans = self.italic_spans(" ".join(words))
        start = offset = 0
        for i, (count, *box) in enumerate(lines, start=1):
            end = start + count
            if count < 1 or end > len(words):
                raise ValueError(f"Measured line {i} exceeds the card text for {label}.")
            line = " ".join(words[start:end])
            self.ink(f"{label} line {i}", line, box, style, italic=self.italic_ranges(line, offset, spans),
                     baseline=kind == "baseline", paragraph=label, font=font,
                     natural=bool(self.profile.get("virtual")) and i == len(lines))
            offset += len(line) + 1
            start = end
        if start != len(words):
            raise ValueError(f"Measured line breaks cover {start} of {len(words)} words for {label}.")

    def moves(self, moves, effect_text, ability_color):
        measurements = self.profile.get("moves", {})
        if set(measurements) != {move["name"] for move in moves}:
            raise ValueError("Measured moves do not match the card data.")
        for move in moves:
            name = move["name"]
            measured = measurements[name]
            # Attack and ability names use the Font Guide's Attack face,
            # GillSansStd-BoldCondensed, through its bundled equivalent.
            self.ink(f"{name} heading", name, measured["ink"], "bold", ability_color(move.get("type")),
                     font="Gill Sans Condensed")
            if move.get("type"):
                left, top, right, bottom = measured["badge"]
                self.graphics(self.face.badges[move["type"]], (left + right) / 2, (top + bottom) / 2,
                              right - left, bottom - top)
            if move.get("cost"):
                x, y, pitch, diameter = measured["orbs"]
                seam = self.profile.get("panelSeam")
                if seam is not None:
                    anchored = seam - (pitch if len(move["cost"]) > 1 else 0)
                    if abs(anchored - x) > 3:
                        raise ValueError(f"{name} has no measured Energy center on the panel divider.")
                    x = anchored
                for i, element in enumerate(move["cost"]):
                    self.graphics(self.face.icons[element], x + i * pitch, y, diameter, diameter)
            if move.get("damage"):
                self.ink(f"{name} damage", move["damage"], measured["damage"])
            self.lines(name, effect_text(move.get("text", "")), measured.get("lines", []))

    def rules(self, texts, *, label="Trainer rule", style="regular", font="Gill Sans"):
        measurements = self.profile.get("rules", [])
        if len(texts) != len(measurements):
            raise ValueError("Measured rule paragraphs do not match the card data.")
        for i, (text, lines) in enumerate(zip(texts, measurements), start=1):
            self.lines(f"{label} {i}", text, lines, style=style, font=font)

    def display_text(self, text):
        display = ""
        inline = []
        for part in self.inline_symbol.split(text):
            if self.inline_symbol.fullmatch(part):
                inline.append((len(display), part[1:-1]))
                display += "\u2003"
            else:
                display += part
        return display, inline

    def render(self, app):
        tolerance = max(2, self.extent(1.5, 0)[0])
        fitted = [(target, *self.fit(app, target, tolerance)) for line in self.targets
                  for target in ink_parts(line)]
        # A printed paragraph has one size and one horizontal scale. Justified
        # lines reach the right margin by wider word spaces, not wider
        # letters. The least-stretched line shows the natural setting.
        paragraphs = {}
        for item in fitted:
            if item[0].paragraph:
                paragraphs.setdefault(item[0].paragraph, []).append(item)
        for items in paragraphs.values():
            if len(items) < 2:
                continue
            size = statistics.median(size for _, _, size, _ in items)
            # Width grows with size times horizontal scale, so compare each
            # line's scale at the shared size before taking the least.
            scale_x = min(scale * line_size / size for _, _, line_size, scale in items)
            for target, layer_id, _, _ in items:
                self.justify(app, target, layer_id, size, scale_x)
        for target, layer_id, _, _ in fitted:
            self.place(app, target, layer_id, tolerance)

    def fit(self, app, target, tolerance):
        """Create one line and fit its size and horizontal scale to its box."""
        # A normal line tolerance can absorb a quarter of a small mark.
        # Fit it to one output pixel so repeated signs have the same weight.
        if target.label.endswith(" damage modifier"):
            tolerance = min(tolerance, 1)
        display, _ = self.display_text(target.text)
        left, top, right, bottom = target.box
        sx, sy = self.face.scale
        w, h = right - left, bottom - top
        # Seed the type tool with a size near the target. The final scale
        # comes from the engine's actual glyph bounds, not this seed.
        step = self.face.text_command(target.label, display, left / sx, bottom / sy, h / sy * 1.4,
                                      style=target.style, color=target.color, width=100,
                                      font=target.font)
        layer_id = app.call("engine.execute", **step)["layer"]
        if target.italic:
            slant = self.ITALIC_RUN.get((target.font, target.style), {"italic": True})
            runs = [{"start": start, "end": end, **slant} for start, end in target.italic]
            app.call("engine.execute", command="type.edit", params={"layer": layer_id, "runs": runs})
        # Glyph proportions stay as designed: vertical scale is never
        # changed. Font size matches the box height and horizontal scale
        # matches its width, as the guide's own layers are set.
        size = step["params"]["size"]
        scale_x = 100
        for _ in range(4):
            x0, y0, x1, y1, base = self.ink_extent(app, layer_id)
            current_w = x1 - x0
            current_h = (base - y0) if target.baseline else (y1 - y0)
            if abs(current_w - w) <= tolerance and abs(current_h - h) <= tolerance:
                break
            if current_w <= 0 or current_h <= 0:
                raise ValueError(f"No glyph bounds for {target.label}.")
            grow = h / current_h
            size *= grow
            scale_x *= w / current_w / grow
            app.call("engine.execute", command="type.setStyle", params={
                "layer": layer_id, "size": size, "horizontalScale": scale_x,
            })
        return layer_id, size, scale_x

    def justify(self, app, target, layer_id, size, scale_x):
        """Set the paragraph's size and scale, then fill the width with word spaces."""
        display, _ = self.display_text(target.text)
        spaces = [i for i, char in enumerate(display) if char == " "]
        app.call("engine.execute", command="type.setStyle", params={
            "layer": layer_id, "size": size, "horizontalScale": scale_x,
        })
        if not spaces:
            return
        info = app.call("engine.execute", command="type.info", params={"layer": layer_id})
        em = size * info["pxPerPt"]
        tracking = 0.0
        # Condensed lines with inline symbols can need more than two passes
        # because PhotoCraft also scales the space tracking horizontally.
        for _ in range(5):
            x0, _, x1, _, _ = self.ink_extent(app, layer_id)
            extra = (target.box[2] - target.box[0]) - (x1 - x0)
            if abs(extra) < 0.5:
                break
            tracking += extra / len(spaces) / em * 1000
            for i in spaces:
                app.call("engine.execute", command="type.setStyle", params={
                    "layer": layer_id, "range": [i, i + 1], "tracking": tracking,
                })

    def place(self, app, target, layer_id, tolerance):
        """Move the line onto its box, verify it, and place inline symbols."""
        _, inline = self.display_text(target.text)
        left, top, right, bottom = target.box
        sx, sy = self.face.scale
        h = bottom - top
        x0, y0, x1, y1, base = self.ink_extent(app, layer_id)
        # Center vertically. A line set at its paragraph's shared size can be
        # a little taller or shorter than its own box; centering splits that.
        lower = base if target.baseline else y1
        app.call("engine.execute", command="type.edit", params={
            "layer": layer_id, "move": [left - x0, (top + bottom - y0 - lower) / 2],
        })
        x0, y0, x1, y1, base = self.ink_extent(app, layer_id)
        actual = (x0, y0, x1, base if target.baseline else y1)
        edges = [(edge, goal) for i, (edge, goal) in enumerate(zip(actual, target.box))
                 if not (target.natural and i == 2)]
        if any(abs(edge - goal) > tolerance for edge, goal in edges):
            kind = "baseline box" if target.baseline else "ink box"
            raise ValueError(f"{target.label} missed its measured {kind}: "
                             f"{[round(v, 1) for v in actual]} vs {target.box}.")
        for offset, element in inline:
            start = self.caret_x(app, layer_id, offset)
            end = self.caret_x(app, layer_id, offset + 1)
            x = (start + end) / (2 * sx)
            y = (top + bottom) / (2 * sy)
            diameter = min((end - start) / sx, h / sy * 1.2)
            if element == "Star":
                self.face.ink_star(x, y, diameter, target.color or self.face.text_color)
            else:
                self.face.graphic(self.face.icons[element], x, y, diameter, diameter)

    @staticmethod
    def ink_extent(app, layer):
        """Ink bounds plus the first line's baseline, in document pixels."""
        info = app.call("engine.execute", command="type.info", params={"layer": layer})
        a, b, c, d, e, f = info["transform"]
        return (*info["bounds"], f + d * info["lines"][0]["baseline"])

    @staticmethod
    def caret_x(app, layer, offset):
        caret = app.call("engine.execute", command="type.caret", params={"layer": layer, "index": offset})
        return caret["segment"][0][0]
