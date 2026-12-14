"""Fill the layered metagross101 HLPK template with a resolved card."""

import functools
import json
import math
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps

from proxy_runtime import font_environment, settings
from proxy_calibration import BodyCalibration, scan_box_to_template
from proxy_holon import REGION_BOTTOM as HOLON_REGION_BOTTOM, holon_rule
from proxy_holon import TEXT_FONT as HOLON_FONT, TEXT_STYLE as HOLON_STYLE
from proxy_holon import place_symbol as place_holon_symbol, rule_lines as holon_lines
from proxy_layout import PANEL_SEAM, era_set, has_holon_symbol, pokemon_profile, trainer_profile

TEMPLATE_SIZE = (747, 1038)
CARD_MM = (63, 88)
# The resource pack's Font Guide uses GillSansStd for copy, its condensed
# bold face for headings, and FuturaStd for credits and footer. Use the
# pack’s internal names so PhotoCraft can resolve these faces on every platform.
GUIDE_FONT_FACES = {
    "Gill Sans": {"GillSans", "GillSans-Bold", "GillSans-Italic", "GillSans-BoldItalic"},
    "Gill Sans Condensed": {"GillSans-CondensedBold"},
    "Futura Md BT": {"FuturaBT-Medium", "FuturaBT-MediumItalic"},
    "Futura-Bold": {"Futura-Bold"},
    "Frutiger LT Std": {"FrutigerLTStd-Black"},
    "Futura Hv BT": {"FuturaBT-Heavy"},
    "Futura Bk BT": {"FuturaBT-BookItalic"},
}
FOOTER_ENERGY_SIZE = 38
ENERGY_GAP = 5
# The authored Pokémon panel divider. Registered scans put the printed divider
# at template x=108-110 on all nine measured Pokémon, so the PSD is not moved.
PSD_PANEL_SEAM = PANEL_SEAM
TYPE_PROFILES = json.loads(
    (Path(__file__).resolve().parents[1] / "data/type-profiles.json").read_text(encoding="utf-8")
)
STAGES = {"Basic": "BASIC", "Stage 1": "STAGE 1", "Stage 2": "STAGE 2"}
ENERGIES = ("Colorless", "Darkness", "Fighting", "Fire", "Grass", "Lightning", "Metal", "Psychic", "Water")
FRAME_VARIANTS = {"ex": "ex Border", "Star": "Shining"}
# Use the Hidden Legends frame for earlier EX Pokémon too, without e-Reader strips.
TEMPLATE_SETS = {f"ex{i}" for i in range(1, 17)}
# EX Ruby & Sapphire to Team Magma vs Team Aqua Trainers share the Hidden
# Legends Trainer frame (scan overlays of ex1-83, ex3-87, ex4-69 on ex5-92).
# Not drawn: the e-Reader logo (ex1-ex3) and the Aqua/Magma marks (ex4).
TRAINER_SETS = {f"ex{i}" for i in range(1, 17)}
# Pokémon Star printings use dark green ink for the name, HP, star mark and
# rule banner. Scanned, it reads (40, 55, 42) against (45-53, 39-51, 36-44)
# for the black of regular printings.
SHINING_INK = "#354e40"
DARK_ABILITY_INK = "#ec2429"
# Poké-Body names on Dark Pokémon stay green, a lighter green than on other
# cards: median of the most saturated 15% of the name's pixels on ex7-2, -16,
# -20, -36, -42 is (41, 137, 71).
DARK_BODY_INK = "#298947"
WHITE_INK = "#f7f7f2"
BLACK_INK = "#141919"
# The Dark frame's texture: the PSD's original Darkness texture, kept as a
# hidden copy. `Textures/Darkness` itself is lightened under the text panel
# for regular Darkness types (research/print-oddities.md).
DARK_TEXTURE = ("Textures", "Dark Pokemon")
# Two-line evolution text beside the dual-type box, measured on 32 two-type
# scans (research/print-oddities.md, "Evolves from on two-type cards"). Per
# set: the label's center x and baseline, then the name's alignment, x and
# baseline. A right-aligned name's x is its ink edge (`place_ink_anchors`).
# "Evolves from" spans x 247-334. The name is right-aligned under it on TRR
# and left-aligned with it on DS and HP, the default. The one CG scan (ex14-2)
# sets both lines left-aligned, about 5 px further right.
DUAL_EVOLUTION = {
    "ex7": (299, 522.5, "right", 327.5, 537.7),  # bounds end 1.7 px past the ink at 325.8
    "ex14": (306, 522.8, "left", 252, 539),
}
DUAL_EVOLUTION_DEFAULT = (299, 523.3, "left", 248, 540)
# "Evolves from" on the regular and ex frames, in the same bold italic as the
# two-type label (size 17, 85% horizontal scale); research/print-oddities.md,
# "Evolves from on one-type cards". Its ink starts at x 247 on every set:
# 244.8-247.5 on 9 clean regular scans, 246.0-248.0 on 40 ex scans. A left x of
# 246.2 puts the "E" there. Regular frame: one line, baseline 523.0-523.8.
EVOLUTION_LINE = (246.2, 523.3)
# ex frame: "Evolves from" above the name, both size 17; baselines 522.2-523.2
# and 538.5-540.2.
EX_EVOLUTION = (246.2, 522.7, 539.2)
# Team Rocket's "R": the printed R's silhouette (red fill plus dark rim, without the light
# halo) as a box in template px (x0, y0, x1, y1). The traced asset's `body_box_px` maps onto it.
# Pokémon: 15 registered Rocket's Pokémon scans averaged, x 622.9-674.9, y 866.6-929.2
# (52 x 62.6). Earlier strict-threshold reads of the red core (629-670, 870-923) were about
# 5 px smaller per side; the centres agree. Trainer: the same 52 x 62.6 R (Pokémon and Trainer
# shapes match within 1%), centred on the median of eight TRR Rocket's Trainer scans
# (ex7-84, -86, -87, -88, -89, -90, -91, -93), centre about (116, 925).
# The body layout keeps text clear of these boxes.
ROCKET_R_POKEMON = (623, 867, 675, 929)
ROCKET_R_TRAINER = (90, 894, 142, 956)
NAME_HP_GAP = 20
SUFFIX_ROOM = 60
TRAINER_KINDS = {"Item", "Supporter", "Stadium", "Pokémon Tool", "Technical Machine", "Rocket's Secret Machine"}
INLINE_SYMBOL = re.compile(r"(\{(?:" + "|".join((*ENERGIES, "Star")) + r")\})")
# A type word is one of the nine Energy types. "Dark" is not one: it only occurs in names.
TYPE_WORD = re.compile(r"\b(" + "|".join(ENERGIES) + r")\b")
# "Latios's Psychic Force": a type word that starts a name after a possessive.
POSSESSIVE_NAME = re.compile(r"['\u2019]s (?:" + "|".join(ENERGIES) + r") (?!(?:Energy|Pokémon|Basic|Evolved|Resistance|Weakness)\b)[A-Z]\w+")
CATALOGUE = Path(__file__).resolve().parents[1] / "data/rs-pk"
STANDARD_RULES = {
    "ex Border": ["When Pokémon-ex has been Knocked Out, your opponent takes 2 Prize cards."],
    "Shining": ["You can't have more than 1 Pokémon Star in your deck."],
    "regular": [],
}


DUAL_RULE = "This Pokémon is both {} {} type."
DUAL_GROUPS = ("Type Symbols", "Dual Type Description", "This Pokemon is both __ __ type.",
               "DTDesc. First Type", "DTDesc. Second Type")


def lettered_cards(set_file):
    """How many cards of a set have a letter or mark for a number (ex10: Unown A-Z, ! and ?)."""
    cards = json.loads((CATALOGUE / set_file).read_text(encoding="utf-8"))["cards"]
    return sum(1 for card in cards if not card["number"].isdigit())


def printed_total(card, entry):
    """The total after the collector number. A lettered card counts only the lettered
    cards of its set: Unown E of Unseen Forces prints "E/28" (pokemontcg.io scan)."""
    if card["number"].isdigit():
        return entry["printedTotal"]
    return lettered_cards(entry["file"])


def dark_pokemon(card):
    """Team Rocket Returns' Dark Pokémon use a dark frame; plain Darkness types do not."""
    return card["name"].startswith("Dark ")


def delta_species(card):
    """A δ Pokémon prints the master's Delta Species groups: the "δ DELTA SPECIES"
    label, the δ-pattern illustration border, and its own ex border."""
    return "δ" in card["name"]


def template_variant(card, entry):
    subtypes = card.get("subtypes", [])
    stage = next((stage for stage in STAGES if stage in subtypes), None)
    special = [variant for flag, variant in FRAME_VARIANTS.items() if flag in subtypes]
    frame = special[0] if special else "regular"
    types = card.get("types", [])
    rules = card.get("rules", [])
    if holon_rule(card):
        # A Holon's Pokémon prints its Energy rule in its own box (proxy_holon).
        rules = []
    second = None
    if len(types) == 2 and DUAL_RULE.format(*types) in rules:
        # A two-type Pokémon prints the Dual Type Template's "This Pokémon is
        # both" box instead of the rule line. A TRR Dark Pokémon also takes the
        # template's header orb; later sets print the first type's plain orb
        # (scans of ex5-8, ex11-6, ex11-12).
        rules = [rule for rule in rules if rule != DUAL_RULE.format(*types)]
        types, second = types[:1], types[1]
    modifiers = card.get("weaknesses", []) + card.get("resistances", [])
    costs = {element for move in card.get("attacks", []) for element in move["cost"]}
    costs.update(item["type"] for item in modifiers)
    # The two POP Series 5 Stars share the EX Shining layout.
    pop_star = (entry["id"] == "pop5" and card["id"] in {"pop5-16", "pop5-17"}
                and frame == "Shining")
    if (card["category"] != "Pokemon" or (entry["id"] not in TEMPLATE_SETS and not pop_star)
            or len(types) != 1 or types[0] not in ENERGIES
            or set(subtypes) - {*STAGES, *FRAME_VARIANTS} or len(special) > 1
            or (card["name"].startswith("Dark ") and frame != "regular")
            or not stage or not card.get("hp") or (frame == "Shining" and stage != "Basic")
            or (dark_pokemon(card) and stage == "Basic")
            or costs - set(ENERGIES)
            or any(ability["type"] not in {"Poké-Power", "Poké-Body"} for ability in card.get("abilities", []))
            or (second and second not in ENERGIES)
            or rules != STANDARD_RULES[frame]):
        raise ValueError(f'No compatible HLPK PSD layout for {card["name"]} [{card["id"]}].')
    return stage, frame, types[0], second


def trainer_kind(card, entry, details):
    subtypes = card.get("subtypes", [])
    attacks = card.get("attacks", [])
    if (era_set(entry["id"]) not in TRAINER_SETS or len(subtypes) != 1 or subtypes[0] not in TRAINER_KINDS
            or not card.get("rules") or len(attacks) > 1
            or any(cost not in ENERGIES for move in attacks for cost in move["cost"])):
        raise ValueError(f'No compatible Trainer PSD layout for {card["name"]} [{card["id"]}].')
    if subtypes[0] == "Item" and card["rules"][0].startswith(f'Play {card["name"]} as if'):
        if not details.get("fossilHP"):
            raise ValueError(f'Fossil HP has not been verified for {card["id"]}.')
        return "Fossil"
    return subtypes[0]


@functools.lru_cache(maxsize=1)
def named_cards():
    """Card names that contain a type word as part of the name, such as "Dark Metal Energy".

    "<Type> Energy" is left out: the printed cards show a reference to such an Energy card as
    the type icon (Dusclops ex14-17 prints "except for [D] and [M] Energy cards").
    """
    names = set()
    for entry in json.loads((CATALOGUE / "index.json").read_text(encoding="utf-8"))["sets"]:
        for card in json.loads((CATALOGUE / entry["file"]).read_text(encoding="utf-8"))["cards"]:
            if TYPE_WORD.search(card["name"]) and not re.fullmatch(TYPE_WORD.pattern + " Energy", card["name"]):
                names.add(card["name"])
    return tuple(sorted(names, key=len, reverse=True))


def display_text(text, card=None):
    """Turn catalogue text into display text: a type word becomes its Energy icon token.

    The catalogue writes "Darkness Pokémon" where the card prints the Darkness symbol.
    Scans checked: ex7-103, ex10-96, ex7-94, ex10-3, ex10-11, ex11-59, ex13-53, ex3-81.
    A type word stays a word inside a name. The `card` is the card whose text this is; without
    it only the catalogue-wide names are protected.
    """
    protected = []
    names = list(named_cards())
    if card:
        # The card's own name and move names ("Darkness Energy", "Metal Gravity").
        names += [card["name"], *(move["name"] for move in (*card.get("abilities", []), *card.get("attacks", [])))]
    for name in names:
        if not TYPE_WORD.search(name):
            continue
        for found in re.finditer(re.escape(name), text):
            # "Darkness Energy provides Darkness Energy": after "provides" the words are the type.
            if not text[:found.start()].endswith("provides "):
                protected.append(found.span())
    # A name after a possessive, such as "Latios's Psychic Force" (ex11-9, ex11-13).
    protected += [found.span() for found in POSSESSIVE_NAME.finditer(text)]

    def replace(found):
        if any(begin <= found.start() and found.end() <= end for begin, end in protected):
            return found.group()
        return "{" + found.group() + "}"
    return TYPE_WORD.sub(replace, text)


def trainer_effect(text, card=None):
    return display_text(text, card)


def pokemon_effect(card, frame):
    """Return the function that turns a move's catalogue text into display text."""
    def effect(text):
        text = display_text(text, card)
        if frame == "Shining":
            base = card["name"].removesuffix(" δ").removesuffix(" ★")  # "Mew ★ δ" -> "Mew"
            text = text.replace(f"{base} Star", f"{base}\u00a0{{Star}}")
        return text
    return effect


def trainer_rules(card, kind):
    return [display_text(text, card) for text in card["rules"]]


class PhotoCraft:
    def __init__(self, cli, resources, work):
        self.work = work
        self.args = [
            cli, "serve", "--automation-read-root", str(resources),
            "--automation-read-root", str(work), "--automation-write-root", str(work),
        ]

    def __enter__(self):
        self.process = subprocess.Popen(
            self.args, env=font_environment(self.work, settings().get("font_dir")),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding="utf-8",
        )
        return self

    def __exit__(self, *_):
        self.process.stdin.close()
        self.process.stdout.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()

    def call(self, method, **params):
        request = json.dumps({"id": 1, "method": method, "params": params})
        self.process.stdin.write(request + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        if not line:
            raise RuntimeError(f"PhotoCraft exited while running {method}.")
        response = json.loads(line)
        if not response.get("ok"):
            raise RuntimeError(f'PhotoCraft {method}: {response.get("error")}')
        return response["result"]

    def apply(self, steps):
        result = self.call("batch", steps=steps)
        if result["failed"]:
            index = result["completed"]
            step = steps[index]
            raise RuntimeError(f'PhotoCraft {step.get("command") or step["method"]}: {result["results"][index]["error"]}')


def command(command_id, **params):
    return {"command": command_id, "params": params}


def ensure_guide_fonts(app):
    for family, required in GUIDE_FONT_FACES.items():
        result = app.call("engine.execute", **command("type.fonts", family=family))
        names = {face["postscriptName"] for face in result["faces"]}
        if required - names:
            missing = ", ".join(sorted(required - names))
            raise ValueError(f"PhotoCraft cannot find the configured {family} faces: {missing}.")


def layer_paths(document):
    layers = {}

    def index(entries, path=()):
        for layer in entries:
            layer_path = (*path, layer["name"])
            layers[layer_path] = layer
            index(layer.get("children") or [], layer_path)

    index(document["layers"])
    return layers


def border_mark_steps(layers):
    return [
        command("layer.hideLayers", layer=layer["id"])
        for path, layer in layers.items()
        if path[-1].casefold().startswith("metagross101") and layer["visible"]
    ]


def frame_steps(document, stage, frame, element, portrait, dark, second, *, delta, owner, rocket, holon):
    layers = layer_paths(document)
    # A δ card swaps each frame group for its Delta Species twin; the twins
    # use the same child names (`BASIC/ex Bar copy`, `Shining/...`).
    bars = "Delta Species Stage Bars" if delta else "Stage Bars"
    ex_border, unused_ex = ("Delta Species ex Border", "ex Border") if delta else ("ex Border", "Delta Species ex Border")

    def visible(path, show):
        if path not in layers:
            raise ValueError(f'Layer missing in Pokemon.psd: {" / ".join(path)}')
        layer = layers[path]
        if layer["visible"] != show:
            steps.append(command("layer.showLayers" if show else "layer.hideLayers", layer=layer["id"]))

    steps = border_mark_steps(layers)
    stage_group = "Shining" if frame == "Shining" else STAGES[stage]
    if dark:
        bars = "Dark Stage Bars"
    for group in ("Stage Bars", "Delta Species Stage Bars", "Dark Stage Bars"):
        visible((group,), group == bars)
    for name in (("STAGE 1", "STAGE 2") if dark else (*STAGES.values(), "Shining")):
        visible((bars, name), name == stage_group)
    visible(("Middle Section",), not dark)
    visible(("Dark Middle Section",), dark)
    for name in ("Holon rule box", "Holon capsule", "Holon capsule well"):
        visible((name,), holon)
    visible(("Team Rocket R",), rocket)
    visible(("Name",), not owner)
    visible(("Trainer’s Name",), owner)
    visible(("80 HP",), True)
    if frame != "Shining":
        bar = "ex Bar copy" if stage == "Basic" else "ex Bar"
        visible((bars, stage_group, bar), frame == "ex Border")
    visible(("Evolution Circle",), bool(portrait))
    visible((ex_border,), frame == "ex Border")
    visible((unused_ex,), False)
    visible(("Yellow Border",), frame != "ex Border")
    visible(("Illustration Box",), frame != "Shining")
    visible(("Shining Illustration Box",), frame == "Shining")
    visible(("Shining Illustration Box", "Texture"), False)
    if not dark:
        visible((bars, "Shining", "Shining Text + Stroke/Drop Shadow"), False)
    # The masked texture groups in Pokemon.psd contain their own saturation
    # adjustment. The base is always charcoal on Dark cards, even Dark Steelix
    # whose catalogue order is Darkness first, Metal second.
    base = DARK_TEXTURE[-1] if dark else (second or element)
    colored = second if dark and element == "Darkness" else element
    for name in ENERGIES:
        visible(("TypeIcons", name), name == element and not (second and dark))
        visible(("Textures", name), name == base)
    visible(DARK_TEXTURE, dark)
    visible(("Textures", "Dark frame neutral"), dark)
    for group, enabled in (("Dual Dark", dark), ("Dual Metal", not dark)):
        visible(("Textures", group), bool(second and enabled))
        if second and enabled:
            visible(("Textures", group, colored), True)
            for name in ENERGIES:
                path = ("Textures", group, name)
                if name != colored and path in layers:
                    visible(path, False)

    for group in DUAL_GROUPS:
        visible((group,), bool(second and (dark or group != "Type Symbols")))
    if second:
        variants = {"DTDesc. First Type": element, "DTDesc. Second Type": second,
                    "Type Symbols (First Type)": colored, "Type Orbs (Second Type)": "Darkness"}
        for path in layers:
            if len(path) >= 2 and path[-2] in variants and path[-1] in ENERGIES:
                visible(path, path[-1] == variants[path[-2]])
    for label in ("weakness", "resistance", "retreat cost"):
        visible(("W / R / RC", label), False)
    steps.append(command("layer.delete.hiddenLayers"))
    steps.append(command("layer.select", layer=layers[("White Name Border",)]["id"]))
    # Place the rule text and symbol above the capsule, never behind its fill.
    top = "Holon capsule well" if holon else "White Name Border"
    return steps, layers[("Textures",)]["id"], layers[(top,)]["id"]


def type_profile(key, set_id):
    """Return a family type profile with any per-set override merged in."""
    base = {k: v for k, v in TYPE_PROFILES[key].items() if k != "sets"}
    return {**base, **TYPE_PROFILES[key].get("sets", {}).get(set_id, {})}


def type_bounds(app, layer):
    return app.call("engine.execute", **command("type.info", layer=layer))["bounds"]


def fit_native_type(app, layer, profile, *, target=None):
    """Apply a family type profile to an embedded guide layer and place its ink.

    The authored font, kerning, runs and alignment stay. Size and horizontal
    scale are multiplied for every run, so HP keeps its narrower space. With a
    measured template box, horizontal scale and baseline follow that box; the
    anchored edge and the font size still come from the profile.
    """
    info = app.call("engine.execute", **command("type.info", layer=layer))
    native = info["bounds"]
    base = profile["baseline"]
    factor = profile["size"]
    for run in info["runs"]:
        style = run["style"]
        app.call("engine.execute", **command(
            "type.setStyle", layer=layer, range=[run["start"], run["end"]],
            size=style["size_pt"] * factor,
            horizontalScale=style["horizontal_scale"] * 100 * profile["horizontalScale"],
        ))
    if profile.get("wordSpace"):
        # Printed word spaces are wider than the bundled faces' spaces.
        # Tracking is in 1/1000 em of each space's own size.
        for i, char in enumerate(info["text"]):
            if char != " ":
                continue
            run = next(run for run in info["runs"] if run["start"] <= i < run["end"])
            em = run["style"]["size_pt"] * factor * info["pxPerPt"]
            app.call("engine.execute", **command(
                "type.setStyle", layer=layer, range=[i, i + 1],
                tracking=run["style"]["tracking"] + profile["wordSpace"] / em * 1000,
            ))
    left_anchor = profile["anchor"] == "left"
    dx, dy = profile["offset"]
    edge = profile.get("edge", (native[0] if left_anchor else native[2]) + dx)
    top = base - factor * (base - native[1]) + dy
    if target is not None:
        edge = target[0] if left_anchor else target[2]
        for _ in range(3):
            bounds = type_bounds(app, layer)
            width = bounds[2] - bounds[0]
            if not width or abs(width - (target[2] - target[0])) <= 1:
                break
            change = (target[2] - target[0]) / width
            for run in app.call("engine.execute", **command("type.info", layer=layer))["runs"]:
                app.call("engine.execute", **command(
                    "type.setStyle", layer=layer, range=[run["start"], run["end"]],
                    horizontalScale=run["style"]["horizontal_scale"] * 100 * change,
                ))
    bounds = type_bounds(app, layer)
    if target is not None:
        # Same glyphs on both sides, so the ink boxes share a vertical centre.
        top = bounds[1] + (target[1] + target[3] - bounds[1] - bounds[3]) / 2
    move = [edge - (bounds[0] if left_anchor else bounds[2]), top - bounds[1]]
    return app.call("engine.execute", **command("type.edit", layer=layer, move=move))["bounds"]


def owner_prefix(title):
    return next((p for p in TYPE_PROFILES["ownerPrefix"]["prefixes"] if title.startswith(p + " ")), None)


def native_header(app, card, frame, title, prefix, face, measurements, element):
    """Fit the selected native header layers from Pokemon.psd."""
    owner = TYPE_PROFILES["ownerPrefix"]
    layers = layer_paths(app.call("doc.inspect"))
    name_id = layers[("Trainer’s Name" if prefix else "Name",)]["id"]
    hp_id = layers[("80 HP",)]["id"]
    name_pt = app.call("engine.execute", **command("type.info", layer=name_id))["runs"][-1]["style"]["size_pt"]
    app.call("engine.execute", **command("type.edit", layer=name_id, text=title, name="Name"))
    if prefix:
        # The prefix keeps the catalogue text; capitals are a style. The space
        # after it belongs to the prefix run, as in the guide layer.
        app.call("engine.execute", **command("type.setStyle", layer=name_id, size=name_pt))
        app.call("engine.execute", **command(
            "type.setStyle", layer=name_id, range=[0, len(prefix) + 1],
            size=name_pt * owner["size"], caps=owner["caps"],
        ))
        if owner.get("space"):
            info = app.call("engine.execute", **command("type.info", layer=name_id))
            em = name_pt * owner["size"] * info["pxPerPt"]
            app.call("engine.execute", **command(
                "type.setStyle", layer=name_id, range=[len(prefix), len(prefix) + 1],
                tracking=owner["space"] / em * 1000,
            ))
    app.call("engine.execute", **command("type.edit", layer=hp_id, text=f'{card["hp"]} HP', name="HP"))
    # Darkness frames print HP in white on the dark right of the header; Dark
    # Pokémon print the name in white too. Other frames keep the guide's black.
    white = "#f7f7f2"
    # Resolve only the copied guide layers to the bundled equivalents. Never
    # globally replace the master's missing fonts: its stage/footer tabs reflow.
    ink = SHINING_INK if frame == "Shining" else None
    for layer_id, key, color in (
        (name_id, "pokemonName", white if face.dark else ink),
        (hp_id, "pokemonHP", white if face.dark or element == "Darkness" else ink),
    ):
        family, style = TYPE_PROFILES[key]["font"]
        params = {"layer": layer_id, "font": family, "fontStyle": style}
        if color:
            params["color"] = color
        app.call("engine.execute", **command("type.setStyle", **params))
    set_id = card["id"].split("-")[0]
    def header_target(key):
        if measurements and measurements.get("registeredHeader"):
            return scan_box_to_template(measurements, measurements[key])
        return None

    name = fit_native_type(app, name_id, type_profile("pokemonName", set_id), target=header_target("titleInk"))
    hp = fit_native_type(app, hp_id, type_profile("pokemonHP", set_id), target=header_target("hpInk"))
    limit = hp[0] - NAME_HP_GAP - (SUFFIX_ROOM if frame in FRAME_VARIANTS.values() else 0)
    if name[2] > limit:
        # Condense horizontally about the left edge, as the printed cards do.
        change = (limit - name[0]) / (name[2] - name[0])
        for run in app.call("engine.execute", **command("type.info", layer=name_id))["runs"]:
            app.call("engine.execute", **command(
                "type.setStyle", layer=name_id, range=[run["start"], run["end"]],
                horizontalScale=run["style"]["horizontal_scale"] * 100 * change,
            ))
        bounds = type_bounds(app, name_id)
        name = app.call("engine.execute", **command(
            "type.edit", layer=name_id, move=[name[0] - bounds[0], 0],
        ))["bounds"]
    if measurements:
        # Verify the final ink against the scan for both family and registered headers.
        for label, bounds, key in (("Name", name, "titleInk"), ("HP", hp, "hpInk")):
            target = scan_box_to_template(measurements, measurements[key])
            miss = max(abs(edge - goal) for edge, goal in zip(bounds, target))
            if miss > 6:
                raise ValueError(f"Native {label} misses its measured box by {miss:.1f} template px: "
                                 f"{bounds} vs {[round(v, 1) for v in target]}.")
    # Some printings use a smaller native orb than the authored composition.
    # Only a reviewed outer-rim box may scale the PSD layer, uniformly.
    if measurements and "typeBounds" in measurements:
        layers = layer_paths(app.call("doc.inspect"))
        emblem = layers[("TypeIcons", element)]
        x, y, w, h = emblem["bounds"]
        left, top, right, bottom = scan_box_to_template(measurements, measurements["typeBounds"])
        scale = math.sqrt((right - left) * (bottom - top) / (w * h))
        cx, cy = (left + right) / 2, (top + bottom) / 2
        ox, oy = x + w / 2, y + h / 2
        correction = [scale, 0, 0, scale, cx - ox * scale, cy - oy * scale]
        app.call("engine.execute", **command("edit.transform", layer=emblem["id"], matrix=correction))
    return name[2]


def native_trainer_name(app, text, set_id, measurements, hp=None):
    """Edit the right-aligned Name layer in Trainer.psd.

    A Fossil prints "HP 40" after its name in Futura Heavy, not in the name's
    Gill Sans. The master holds that line as the hidden `HP 40`
    layer. The HP takes the name's right edge, and the name ends one measured
    gap to its left.
    """
    layers = layer_paths(app.call("doc.inspect"))
    name_id = layers[("Name",)]["id"]
    profile = type_profile("trainerName", set_id)
    if hp:
        hp_id = layers[("HP 40",)]["id"]
        hp_profile = type_profile("fossilHP", set_id)
        family, style = hp_profile["font"]
        app.call("engine.execute", **command("type.edit", layer=hp_id, text=f"HP {hp}", name="Fossil HP"))
        app.call("engine.execute", **command("type.setStyle", layer=hp_id, font=family, fontStyle=style))
        hp_target = scan_box_to_template(measurements, measurements["hpInk"]) if measurements else None
        hp_bounds = fit_native_type(app, hp_id, hp_profile, target=hp_target)
        profile = {**profile, "edge": hp_bounds[0] - hp_profile["gap"]}
    family, style = profile["font"]
    app.call("engine.execute", **command("type.edit", layer=name_id, text=text, name="Trainer name"))
    app.call("engine.execute", **command("type.setStyle", layer=name_id, font=family, fontStyle=style))
    target = scan_box_to_template(measurements, measurements["titleInk"]) if measurements else None
    return fit_native_type(app, name_id, profile, target=target)


class CardFace:
    def __init__(self, resources, scale, dpi, dark, darkness=False):
        self.scale = scale
        self.dpi = dpi
        self.dark = dark
        # A two-type card's description box takes the right of the stage line.
        self.dual = False
        self.text_color = WHITE_INK if dark else BLACK_INK
        # A regular Darkness-type card prints its footer white on the dark
        # texture (scans of ex7-102, ex7-103, ex10-112). None means "use text_color".
        self.footer_color = WHITE_INK if darkness and not dark else None
        self.steps = []
        # Type layers placed by their ink after the steps run (`place_ink_anchors`):
        # (layer name, template x of the ink's right edge).
        self.ink_anchors = []
        self.overlay = Image.new("RGBA", self.pixels(TEMPLATE_SIZE))
        with Image.open(resources / "Symbol Sheet.png") as source:
            sheet = source.convert("RGBA")
        self.icons = {
            element: sheet.crop((x, 723, x + 38, 763))
            for element, x in zip(ENERGIES, (239, 295, 351, 407, 467, 526, 590, 652, 711))
        }
        self.badges = {
            "Poké-Power": sheet.crop((50, 724, 218, 766)),
            "Poké-Body": sheet.crop((50, 781, 218, 824)),
        }
        self.star = sheet.crop((349, 1288, 407, 1328))
        with Image.open(resources / "ex-mark.png") as source:
            self.ex_mark = source.convert("RGBA")

    def pixels(self, pair):
        return tuple(round(value * factor) for value, factor in zip(pair, self.scale))

    def text_command(self, label, content, x, y, size, *, style="regular", align="left", color=None,
                     width=None, height=100, font="Gill Sans"):
        if width is None:
            width = 90 if style in {"bold", "boldItalic"} else 100
        face = {"regular": "Regular", "bold": "Bold", "italic": "Italic", "boldItalic": "Bold Italic"}[style]
        weight = 700 if style in {"bold", "boldItalic"} else 400
        if font == "Futura Md BT":
            face = "Medium Italic" if style == "italic" else "Medium"
            # Bitstream Medium Italic credits run about 2% narrower than the guide fit.
            if style == "italic":
                width *= 1.02
        elif font == HOLON_FONT:
            weight = 500
        return command(
            "type.create", name=label, text=content, x=x * self.scale[0], y=y * self.scale[1],
            font=font, fontStyle=face, size=size * self.scale[1] * 72 / self.dpi, weight=weight,
            italic=style in {"italic", "boldItalic"},
            align=align, color=color or self.text_color, horizontalScale=width, verticalScale=height,
        )

    def text(self, *args, **kwargs):
        self.steps.append(self.text_command(*args, **kwargs))

    def rarity_mark(self, rarity, x, y, size, color):
        # The pack’s Gill Sans has no filled circle, diamond or star glyphs.
        side = 120
        mark = Image.new("RGBA", (side, side))
        draw = ImageDraw.Draw(mark)
        ink = color or self.text_color
        if rarity == "Common":
            draw.ellipse((0, 0, side - 1, side - 1), fill=ink)
        elif rarity == "Uncommon":
            draw.polygon([(60, 0), (119, 60), (60, 119), (0, 60)], fill=ink)
        else:
            points = []
            for i in range(10):
                angle = math.pi * i / 5
                radius = 25 if i % 2 else 60
                points.append((60 + radius * math.sin(angle), 60 - radius * math.cos(angle)))
            draw.polygon(points, fill=ink)
        self.graphic(mark, x, y, size, size)

    def inked(self, image, color):
        ink = Image.new("RGBA", image.size, color)
        ink.putalpha(image.getchannel("A"))
        return ink

    def ink_star(self, x, y, size, color):
        self.graphic(self.inked(self.star, color), x, y, size, size * 0.8)

    def graphic(self, image, x, y, width, height, *, trim=True):
        image = image.convert("RGBA")
        if trim:
            image = image.crop(image.getbbox(alpha_only=True))
        fitted = ImageOps.contain(image, self.pixels((width, height)), Image.Resampling.LANCZOS)
        left, top = self.pixels((x - width / 2, y - height / 2))
        w, h = self.pixels((width, height))
        self.overlay.alpha_composite(fitted, (left + (w - fitted.width) // 2, top + (h - fitted.height) // 2))

    def energy_row(self, elements, x, y, size, *, center=False, pitch=None):
        gap = size + ENERGY_GAP if pitch is None else pitch
        if center:
            x -= (len(elements) - 1) * gap / 2
        for i, element in enumerate(elements):
            self.graphic(self.icons[element], x + i * gap, y, size, size)

    @staticmethod
    def title_text(card, frame):
        name = card["name"]
        name = name.removesuffix(" δ")  # the δ prints in the "δ DELTA SPECIES" label
        if frame == "Shining":
            return name.removesuffix(" ★")
        if frame == "ex Border":
            return name.removesuffix(" ex")
        return name

    def header(self, card, stage, frame, portrait, title_right, calibration):
        suffix = self.inked(self.star, SHINING_INK) if frame == "Shining" else self.ex_mark
        if frame in FRAME_VARIANTS.values() and calibration and "suffixInk" in calibration.profile:
            left, top, right, bottom = calibration.profile["suffixInk"]
            calibration.graphics(suffix, (left + right) / 2, (top + bottom) / 2, right - left, bottom - top)
        elif frame in ("Shining", "ex Border"):
            mark = type_profile("starMark" if frame == "Shining" else "exMark", card["id"].split("-")[0])
            w, h = mark["size"]
            self.graphic(suffix, title_right + mark["gap"] + w / 2, mark["centerY"], w, h)
        if frame == "Shining":
            ink = SHINING_INK
            self.text("Star rule, line 1", "You can’t have", 409, 523, 16,
                      style="bold", width=85, color=ink)
            self.text("Star rule, line 2", "more than 1 Pokémon", 390, 537, 16,
                      style="bold", width=85, color=ink)
            # Measured on the scans of ex8-107, ex14-99 and ex16-101: the star
            # follows "Pokémon" after 2 px, "in" follows the star's sparkle,
            # and "in your deck." is 82-83 px wide, so the line ends at x 648,
            # inside the banner's slanted end.
            self.ink_star(556, 530, 21, ink)
            self.text("Star rule, line 2 continued", "in your deck.", 566, 537, 16,
                      style="bold", width=80, color=ink)
        if portrait:
            diameter = self.pixels((78, 78))
            with Image.open(portrait) as source:
                source = source.convert("RGBA")
                subject = ImageOps.contain(source.crop(source.getbbox(alpha_only=True)), diameter,
                                           Image.Resampling.LANCZOS)
            disk = Image.new("RGBA", diameter)
            disk.alpha_composite(subject, ((disk.width - subject.width) // 2,
                                           (disk.height - subject.height) // 2))
            mask = Image.new("L", diameter)
            ImageDraw.Draw(mask).ellipse((0, 0, disk.width - 1, disk.height - 1), fill=255)
            clipped = Image.new("RGBA", diameter)
            clipped.paste(disk, mask=mask)
            self.graphic(clipped, 86, 506, 78, 78, trim=False)
        if stage != "Basic" and card.get("evolvesFrom"):
            before = card["evolvesFrom"]
            if frame == "ex Border":
                x, label_y, name_y = EX_EVOLUTION
                self.text("Evolution label", "Evolves from", x, label_y, 17, style="boldItalic", width=85)
                self.text("Evolution name", before, x, name_y, 17, style="boldItalic", width=85)
            elif self.dual:
                # The dual-type box leaves room for two bold italic lines.
                x, top, align, name_x, name_y = DUAL_EVOLUTION.get(card["id"].split("-")[0],
                                                                   DUAL_EVOLUTION_DEFAULT)
                self.text("Evolution label", "Evolves from", x, top, 17, style="boldItalic", width=85,
                          align="center")
                self.text("Evolution name", before, name_x, name_y, 17, style="boldItalic", width=85)
                if align == "right":
                    self.ink_anchors.append(("Evolution name", name_x))
            else:
                self.text("Evolution", "Evolves from " + before, *EVOLUTION_LINE, 17, style="boldItalic",
                          width=85)
        if card.get("artist"):
            self.text("Illustrator", "Illus. " + card["artist"], 674, 499, 17, style="italic",
                      align="right", color="#192022", font="Futura Md BT")

    def ability_color(self, ability):
        if ability is None:
            return None
        if self.dark:
            # Poké-Power: measured on the Dark Dragonite (241, 35, 38) and
            # Dark Dragonair (230, 37, 44) scans, a saturated red. Poké-Body:
            # green (DARK_BODY_INK).
            return DARK_BODY_INK if ability == "Poké-Body" else DARK_ABILITY_INK
        return "#236330" if ability == "Poké-Body" else "#9f2922"

    def body(self, card, frame, calibration):
        moves = [*card.get("abilities", []), *card.get("attacks", [])]
        calibration.moves(moves, pokemon_effect(card, frame), self.ability_color)

    def footer(self, card, entry, symbol):
        weakness = card.get("weaknesses", [])
        resistance = card.get("resistances", [])
        retreat = ["Colorless"] * card.get("retreatCost", 0)
        for label, x, modifiers in (("weakness", 150, weakness), ("resistance", 354, resistance)):
            values = "/".join(dict.fromkeys(item["value"] for item in modifiers))
            heading = f"{label} {values}" if values and values != "×2" else label
            self.text(label, heading, x, 937, 17, style="bold", align="center", color=self.footer_color)
            self.energy_row([item["type"] for item in modifiers], x, 960, FOOTER_ENERGY_SIZE, center=True)
        self.text("Retreat cost", "retreat cost", 559, 937, 17, style="bold", align="center",
                  color=self.footer_color)
        self.energy_row(retreat, 559, 960, FOOTER_ENERGY_SIZE, center=True)
        self.print_footer(card, entry, symbol)

    def print_footer(self, card, entry, symbol):
        ink = self.footer_color
        self.text("Copyright", f'©{entry["releaseDate"][:4]} Pokémon/Nintendo', 373, 999, 16,
                  align="center", font="Futura Md BT", color=ink)
        self.text("Collector number", f'{card["number"]}/{printed_total(card, entry)}', 655, 999, 17,
                  style="italic", align="right", font="Futura Md BT", color=ink)
        rarity = card.get("rarity")
        gold = "#be921b" if "Star" in card.get("subtypes", []) else ink
        self.rarity_mark(rarity, 666, 993, 11, gold)
        with Image.open(symbol) as image:
            self.graphic(image, 693, 987, 30, 30)

    def trainer(self, card, entry, kind, symbol, details, calibration):
        name = card["name"]
        if card.get("artist"):
            self.text("Illustrator", "Illus. " + card["artist"], 674, 543, 17, style="italic",
                      align="right", font="Futura Md BT")

        calibration.rules(trainer_rules(card, kind))
        calibration.moves(card.get("attacks", []), lambda text: display_text(text, card), self.ability_color)
        self.print_footer(card, entry, symbol)


def has_trainer_rocket_r(card, entry, kind):
    return entry["id"] == "ex7" and (kind == "Rocket's Secret Machine" or card["name"].startswith("Rocket's "))


def place(path, center):
    return {"method": "doc.place", "params": {"path": str(path), "fit": False, "scale": 100, "center": center}}


def resize(size, dpi):
    return command("image.imageSize", width=size[0], height=size[1], resolution=dpi, resample="lanczos")


def save_png(app, work, size, dpi):
    png = work / "proxy.png"
    app.call("doc.save", path=str(png))
    with Image.open(png) as exported:
        density = exported.info.get("dpi", (0, 0))
        if exported.size != size or any(abs(ppi - dpi) > 0.05 for ppi in density):
            raise RuntimeError(f"PhotoCraft PNG has unexpected print dimensions: {exported.size}, {density} DPI.")
    return png


def save_layered(app, work, suffix):
    """Save the live document with its layers; .psd and .pcraft keep the stack."""
    if suffix not in {".psd", ".pcraft"}:
        raise ValueError("The layered output must end in .psd or .pcraft.")
    layered = work / f"proxy{suffix}"
    app.call("doc.save", path=str(layered))
    if not layered.is_file() or layered.stat().st_size < 1024:
        raise RuntimeError(f"PhotoCraft layered output {suffix} is missing or empty.")
    magic = layered.read_bytes()[:4]
    expected = b"8BPS" if suffix == ".psd" else b"PK\x03\x04"
    if magic != expected:
        raise RuntimeError(f"PhotoCraft layered output {suffix} has an unexpected header.")
    return layered


def place_content(app, face, calibration, path, size):
    if calibration:
        calibration.render(app)
    face.overlay.save(path)
    app.apply([place(path, (size[0] / 2, size[1] / 2)), *face.steps])
    place_ink_anchors(app, face)


def place_ink_anchors(app, face):
    """Move Type layers so their right edge lands on a template x.

    PhotoCraft aligns right-aligned point text before it applies the
    horizontal scale, so a scaled line ends short by a share of its own
    width (Dark Electrode's 85% "Voltorb" ended 10 px short, "Dark Pupitar"
    16 px). A line whose text varies is set left-aligned and moved here by
    its actual bounds.
    """
    if not face.ink_anchors:
        return
    layers = {path[-1]: layer["id"] for path, layer in layer_paths(app.call("doc.inspect")).items()}
    for name, x in face.ink_anchors:
        right = type_bounds(app, layers[name])[2]
        app.call("engine.execute", **command("type.edit", layer=layers[name], move=[x * face.scale[0] - right, 0]))


def render_trainer(cli, resources, work, card, entry, kind, art, symbol, details, dpi, *,
                   layered=None, measurements=None):
    size = tuple(round(mm * dpi / 25.4) for mm in CARD_MM)
    scale = tuple(target / original for target, original in zip(size, TEMPLATE_SIZE))
    face = CardFace(resources, scale, dpi, False)
    # An unmeasured printing gets a virtual measurement from the guide's rules.
    profile = measurements or trainer_profile(card, kind, trainer_rules(card, kind),
                                         lambda text: display_text(text, card),
                                         clear=ROCKET_R_TRAINER if has_trainer_rocket_r(card, entry, kind) else None)
    calibration = BodyCalibration(face, profile, INLINE_SYMBOL)
    face.trainer(card, entry, kind, symbol, details, calibration)
    art_layer, overlay = work / "art.png", work / "symbols.png"
    with Image.open(art) as illustration:
        ImageOps.fit(illustration.convert("RGBA"), face.pixels((574, 349)),
                     method=Image.Resampling.LANCZOS).save(art_layer)
    with PhotoCraft(cli, resources, work) as app:
        app.call("doc.open", path="Trainer.psd")
        document = app.call("doc.inspect")
        if (document["width"], document["height"]) != TEMPLATE_SIZE:
            raise ValueError("Unexpected canvas size in Trainer.psd.")
        layers = layer_paths(document)
        # The PSD's black art placeholder sits below the bevel; the header
        # highlight is a root-level anchor for generated text and symbols.
        art_anchor, text_anchor = layers[("Layer 83",)]["id"], layers[("Layer 91",)]["id"]
        # The master's hidden "Supporter" Type layer is the authored subtype line.
        subtype = layers[("Supporter",)]["id"] if kind not in {"Item", "Fossil"} else None
        app.apply([
            *border_mark_steps(layers),
            command("layer.setProps", layer=layers[("Team Rocket R",)]["id"],
                    visible=has_trainer_rocket_r(card, entry, kind)),
            command("layer.setProps", layer=layers[("Name",)]["id"], visible=True),
            command("layer.setProps", layer=layers[("HP 40",)]["id"], visible=kind == "Fossil"),
            *([command("layer.showLayers", layer=subtype)] if subtype else []),
            # The master's hidden Holon symbol shows on Holon Trainers of ex11 to ex15.
            *([command("layer.showLayers", layer=layers[("Holon's Symbol",)]["id"])]
              if has_holon_symbol(card) else []),
            command("layer.delete.hiddenLayers"),
        ])
        ensure_guide_fonts(app)
        if subtype:
            app.call("engine.execute", **command(
                "type.edit", layer=subtype, text=kind.replace("'", "\u2019"), name="Trainer subtype",
            ))
            # Map only this layer from the unavailable FuturaLT-Oblique to the
            # bundled Book Italic: the print has Book weight, not Medium.
            profile = type_profile("trainerSubtype", era_set(entry["id"]))
            family, style = profile["font"]
            app.call("engine.execute", **command("type.setStyle", layer=subtype, font=family, fontStyle=style))
            fit_native_type(app, subtype, profile)
        native_trainer_name(app, card["name"], era_set(entry["id"]), measurements,
                            hp=details["fossilHP"] if kind == "Fossil" else None)
        app.apply([
            resize(size, dpi),
            command("layer.select", layer=art_anchor),
            place(art_layer, face.pixels((375, 333))),
            command("layer.select", layer=text_anchor),
        ])
        place_content(app, face, calibration, overlay, size)
        layered_file = save_layered(app, work, layered.suffix) if layered else None
        return save_png(app, work, size, dpi), layered_file


def render_proxy(cli, resources, work, card, entry, variant, art, portrait, symbol, dpi, *,
                 registered_star=False, layered=None, measurements=None, energy_symbol=None):
    stage, frame, element, second = variant
    holon = holon_rule(card)
    if holon and not energy_symbol:
        raise ValueError(f'{card["name"]} [{card["id"]}] is a Holon\'s Pokémon: it needs --energy-symbol '
                         "(the Energy symbol(s) from its capsule).")
    size = tuple(round(mm * dpi / 25.4) for mm in CARD_MM)
    scale = tuple(target / original for target, original in zip(size, TEMPLATE_SIZE))
    face = CardFace(resources, scale, dpi, dark_pokemon(card), darkness=element == "Darkness")
    face.dual = second is not None
    # An unmeasured printing gets a virtual measurement from the guide's rules.
    profile = measurements or pokemon_profile(
        card, frame, stage, pokemon_effect(card, frame), boxed=second is not None,
        clear=ROCKET_R_POKEMON if card["name"].startswith("Rocket's ") else None,
        bottom=HOLON_REGION_BOTTOM if holon else None)
    if holon and "rules" not in profile:
        profile = {**profile, "rules": [holon_lines(display_text(holon, card))[0]]}
    calibration = BodyCalibration(face, profile, INLINE_SYMBOL)
    face.body(card, frame, calibration)
    if holon:
        calibration.rules([display_text(holon, card)], label="Holon rule", style=HOLON_STYLE, font=HOLON_FONT)
        place_holon_symbol(face, energy_symbol)
    face.footer(card, entry, symbol)
    overlay = work / "symbols.png"
    art_layer = work / "art.png"
    if registered_star:
        from proxy_stars import artwork
        illustration, foreground, dx, dy = artwork(card["id"])
        art_size = (609, 376)
        sx, sy = art_size[0] / illustration.width, art_size[1] / illustration.height
        illustration.convert("RGBA").resize(face.pixels(art_size), Image.Resampling.LANCZOS).save(art_layer)
        w, h = foreground.width * sx, foreground.height * sy
        spill_layer = work / "art-overhang.png"
        foreground.resize(face.pixels((w, h)), Image.Resampling.LANCZOS).save(spill_layer)
        spill_center = (69 + dx * sx + w / 2, 107 + dy * sy + h / 2)
    else:
        with Image.open(art) as source:
            ImageOps.fit(source.convert("RGBA"), face.pixels((631, 396)),
                         method=Image.Resampling.LANCZOS).save(art_layer)

    with PhotoCraft(cli, resources, work) as app:
        app.call("doc.open", path="Pokemon.psd")
        document = app.call("doc.inspect")
        if (document["width"], document["height"]) != TEMPLATE_SIZE:
            raise ValueError("Unexpected canvas size in Pokemon.psd.")
        title = face.title_text(card, frame)
        prefix = owner_prefix(title)
        steps, texture, top = frame_steps(
            document, stage, frame, element, portrait, face.dark, second, delta=delta_species(card),
            owner=bool(prefix), rocket=card["name"].startswith("Rocket's "), holon=bool(holon),
        )
        app.apply(steps)
        ensure_guide_fonts(app)
        right = native_header(app, card, frame, title, prefix, face, measurements, element)
        steps = [
            resize(size, dpi),
            command("layer.select", layer=texture),
            place(art_layer, face.pixels((373.5, 295 if registered_star else 294))),
            command("layer.select", layer=top),
        ]
        if registered_star:
            steps.append(place(spill_layer, face.pixels(spill_center)))
        app.apply(steps)
        face.header(card, stage, frame, portrait, right, calibration)
        place_content(app, face, calibration, overlay, size)
        layered_file = save_layered(app, work, layered.suffix) if layered else None
        return save_png(app, work, size, dpi), layered_file
