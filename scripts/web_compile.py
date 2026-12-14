"""Compile print geometry and independent illustration/symbol assets, never full card pixels."""

import argparse
import hashlib
import json
import tempfile
from dataclasses import asdict
from pathlib import Path

import proxy_energy as energy
import proxy_photocraft as ps
import proxy_stars
from deck import IMAGES, image_id
from PIL import Image, ImageOps
from proxy import ART, ASSETS, PORTRAITS, ROOT
from proxy_calibration import BodyCalibration, scan_box_to_template
from web_catalogue import DETAILS, MEASURED, records
from web_pokemon import CARDS as DARK_CARDS

PUBLIC = ROOT / "web/public"
OUT = PUBLIC / "library"
SCALE = (1488 / 747, 2079 / 1038)


def asset(image):
    """Content address the graphics shared across sets and printings."""
    key = hashlib.sha256(str(image.size).encode() + image.tobytes()).hexdigest()[:24]
    path = OUT / (key + ".webp")
    if not path.exists():
        image.save(path, lossless=True, method=1)
    return key


class BrowserFace(ps.CardFace):
    def __init__(self, darkness=False):
        super().__init__(ASSETS / "templates", (1, 1), 72, False, darkness)
        self.graphics = []

    def pixels(self, pair):
        # Keep text and graphic coordinates in template units, but size
        # the CLI's masked evolution portraits at print resolution.
        if pair == (78, 78):
            return tuple(round(n * scale) for n, scale in zip(pair, SCALE))
        return super().pixels(pair)

    def graphic(self, image, x, y, width, height, *, trim=True):
        image = image.convert("RGBA")
        if trim:
            image = image.crop(image.getbbox())
        self.graphics.append([asset(image), x, y, width, height])


def symbol_path(entry):
    source = ASSETS / "set-symbols" / (entry["id"] + "-set-symbol.png")
    return (
        source
        if source.exists()
        else IMAGES / "web-sources" / entry["id"] / "set-symbol.png"
    )


def profile(key, entry):
    source = ps.type_profile(key, ps.era_set(entry["id"]))
    return {
        k: v
        for k, v in source.items()
        if k
        in ("size", "horizontalScale", "offset", "wordSpace", "edge", "gap", "centerY")
    }


def finish(plan, face, calibration):
    plan["graphics"] = face.graphics
    plan["labels"] = [step["params"] for step in face.steps]
    for label in plan["labels"]:
        if label["name"] in dict(face.ink_anchors):
            label["align"] = "right"
    plan["lines"] = (
        [asdict(target) for target in calibration.targets] if calibration else []
    )
    plan["ink"] = face.text_color
    return plan


def pokemon(card, entry, portrait, symbol):
    stage, frame, element, second = ps.template_variant(card, entry)
    cid = card["id"]
    ex, star = frame == "ex Border", frame == "Shining"
    rocket = card["name"].startswith("Rocket's ")
    holon = ps.holon_rule(card)
    prefix = "delta-" if ps.delta_species(card) else ""
    stage_idx = 3 if star else list(ps.STAGES).index(stage)
    plan = {
        "kind": "pokemon",
        "background": (second.lower() + "-" if second else "texture-") + element,
        "layers": ["shining-artbox" if star else "artbox"],
        "rect": [116, 193, 1257, 793],
        "name": ps.CardFace.title_text(card, frame),
        "hp": card["hp"],
        "hpWhite": element == "Darkness",
        "star": star,
        "titleStyle": profile("pokemonName", entry),
        "hpStyle": profile("pokemonHP", entry),
    }
    layers = plan["layers"]
    if not ex:
        layers.append("yellow")
    layers.extend(["type-" + element, prefix + f"stage{stage_idx}"])
    plan["dots"] = 2 if stage_idx == 2 else 1
    if ex:
        layers.extend([prefix + f"bar{stage_idx}", prefix + "ex"])
    if portrait:
        layers.append("circle")
    layers.append("name-trim")
    if rocket:
        layers.append("rocket")
    if holon:
        layers.append("holon")
    if second:
        layers.extend(["dark/dual", "dark/Second-" + second, "dark/First-" + element])
    face = BrowserFace(element == "Darkness")
    face.dual = bool(second)
    body = MEASURED.get(cid) or ps.pokemon_profile(
        card,
        frame,
        stage,
        ps.pokemon_effect(card, frame),
        boxed=bool(second),
        clear=ps.ROCKET_R_POKEMON if rocket else None,
        bottom=ps.HOLON_REGION_BOTTOM if holon else None,
    )
    if holon and "rules" not in body:
        body = {**body, "rules": [ps.holon_lines(ps.display_text(holon, card))[0]]}
    calibration = BodyCalibration(face, body, ps.INLINE_SYMBOL)
    face.body(card, frame, calibration)
    if holon:
        calibration.rules(
            [ps.display_text(holon, card)],
            label="Holon rule",
            style=ps.HOLON_STYLE,
            font=ps.HOLON_FONT,
        )
        ps.place_holon_symbol(face, symbol)
    face.footer(card, entry, symbol_path(entry))
    if body.get("registeredHeader"):
        plan["titleInk"] = scan_box_to_template(body, body["titleInk"])
        plan["hpInk"] = scan_box_to_template(body, body["hpInk"])
        plan["titleStyle"]["edge"] = plan["titleInk"][0]
        plan["hpStyle"]["edge"] = plan["hpInk"][2]
    if "typeBounds" in body:
        plan["orb"] = scan_box_to_template(body, body["typeBounds"])
    before = len(face.graphics)
    face.header(card, stage, frame, portrait, 0, calibration)
    if (star or ex) and "suffixInk" not in body:
        # The browser offsets the guide's mark by the rendered name's actual ink edge.
        plan["suffix"] = before
    return finish(plan, face, calibration)


def trainer(card, entry):
    cid = card["id"]
    details = DETAILS.get(cid, {})
    kind = ps.trainer_kind(card, entry, details)
    rocket = ps.has_trainer_rocket_r(card, entry, kind)
    body = MEASURED.get(cid) or ps.trainer_profile(
        card,
        kind,
        ps.trainer_rules(card, kind),
        lambda text: ps.display_text(text, card),
        clear=ps.ROCKET_R_TRAINER if rocket else None,
    )
    face = BrowserFace()
    calibration = BodyCalibration(face, body, ps.INLINE_SYMBOL)
    face.trainer(card, entry, kind, symbol_path(entry), details, calibration)
    plan = {
        "kind": "trainer",
        "background": "trainer-base",
        "layers": ["trainer-frame"],
        "rect": [176, 318, 1143, 699],
        "name": card["name"],
        "titleStyle": profile("trainerName", entry),
    }
    if rocket:
        plan["layers"].append("trainer-rocket")
    if ps.has_holon_symbol(card):
        plan["layers"].append("trainer-holon")
    if kind == "Fossil":
        plan.update(hp=details["fossilHP"], hpStyle=profile("fossilHP", entry))
    elif kind != "Item":
        plan.update(
            subtype=kind.replace("'", "’"), subStyle=profile("trainerSubtype", entry)
        )
    for key in ("titleInk", "hpInk"):
        if key in body:
            plan[key] = scan_box_to_template(body, body[key])
    return finish(plan, face, calibration)


def energy_plan(card, entry, art, symbol, colors):
    basic = energy.energy_kind(card, entry) == "Basic"
    details = DETAILS.get(card["id"], {})
    face = BrowserFace()
    panel, band = colors.get("panel"), colors.get("band")
    face.text_color = energy.PANEL_DARK_INK if panel else "#f6f5ef"
    footer = energy.FOOTER_INK
    calibration = None
    if basic:
        if energy.luminance(band) > 70:
            footer = energy.FOOTER_DARK_INK
    else:
        rules = details.get("rules") or card["rules"]
        body, _ = energy.body_profile(ps.trainer_effect(rules[0], card), len(rules[0]))
        calibration = energy.EnergyCalibration(face, body, ps.INLINE_SYMBOL)
        calibration.rules([ps.trainer_effect(rule, card) for rule in rules])
        if panel:
            footer = energy.PANEL_DARK_INK
        face.text(
            "Name",
            card["name"],
            energy.TEXT_LEFT,
            energy.NAME_BASELINE,
            energy.NAME_SIZE,
            style="bold",
            width=100,
        )
        face.text(
            "Special Energy Card",
            "Special Energy Card",
            energy.TEXT_RIGHT,
            energy.NAME_BASELINE,
            energy.SUBTITLE_SIZE,
            align="right",
        )
        if card.get("artist"):
            face.text(
                "Illustrator",
                "Illus. " + card["artist"],
                energy.CREDIT_RIGHT,
                energy.CREDIT_BASELINE,
                energy.CREDIT_SIZE,
                style="italic",
                align="right",
                font="Futura Md BT",
                color=footer,
            )
    energy.footer_steps(face, card, entry, details, symbol_path(entry), ink=footer)
    energy.place_symbol(face, symbol)
    tint = colors.get("ink") or energy.wordmark_color(art)
    plan = {
        "kind": "energy",
        "background": "energy-base",
        "layers": ["energy-frame"],
        "rect": [66, 214, 1357, 1807],
        "band": band,
        "panel": panel,
        "tint": tint,
        "stroke": energy.darker(tint, 0.55) if basic else tint,
        "visible": energy.BASIC_ART_BOTTOM if basic else energy.PANEL_TOP,
    }
    if panel:
        plan["gradient"] = [
            energy.lighter(panel, 1.12),
            panel,
            energy.darker(panel, 0.94),
        ]
    if not basic:
        plan["layers"].insert(0, "energy-rules")
        if not panel:
            plan["layers"].insert(0, "energy-panel")
    return finish(plan, face, calibration)


def compile_one(card, entry, work):
    cid = card["id"]
    iid = image_id(cid)
    raw = IMAGES / "raw"
    art = ASSETS / "art" / ART.get(cid, cid + ".png")
    if cid == "ex10-?":
        art = ASSETS / "art/ex10-question.png"
    if not art.exists():
        art = raw / (iid + ".png")
    symbol = raw / (iid + "-symbol.png")
    portrait = None
    if card.get("evolvesFrom"):
        before = card["evolvesFrom"]
        portrait = (
            ASSETS / "portraits" / PORTRAITS[before]
            if before in PORTRAITS
            else raw / (iid + "-portrait.png")
        )
    if card["category"] == "Energy":
        basic = energy.energy_kind(card, entry) == "Basic"
        scan = ASSETS / "reference" / (cid + ".webp")
        if not scan.exists():
            scan = next(
                (
                    p
                    for ext in (".webp", ".png")
                    if (p := IMAGES / "scans" / (cid + ext)).exists()
                ),
                scan,
            )
        cut = energy.crop_basic_from_scan if basic else energy.crop_special_from_scan
        art, symbol = work / "art.png", work / "symbol.png"
        _, colors = cut(scan, art, symbol)
        art, visible = energy.prepare_art(
            art,
            work,
            SCALE,
            bottom=energy.BASIC_ART_BOTTOM if basic else energy.PANEL_TOP,
        )
        plan = energy_plan(card, entry, visible, symbol, colors)
    elif card["category"] == "Trainer":
        plan = trainer(card, entry)
    else:
        plan = pokemon(card, entry, portrait, symbol)
    if plan.get("star"):
        original, foreground, dx, dy = proxy_stars.artwork(cid)
        # Match the Shining illustration opening. Both layers share the
        # exact same pixel transform, including rounding at 600 DPI.
        x, y, w, h = plan["rect"] = [138, 215, 1213, 753]
        sx, sy = w / original.width / SCALE[0], h / original.height / SCALE[1]
        plan["spill"] = [
            asset(foreground),
            x / SCALE[0] + dx * sx,
            y / SCALE[1] + dy * sy,
            foreground.width * sx,
            foreground.height * sy,
        ]
    else:
        with Image.open(art) as source:
            original = source.convert("RGB")
    plan["art"] = asset(original)
    thumb = ImageOps.fit(original, (144, 108), Image.Resampling.LANCZOS)
    plan["thumb"] = asset(thumb)
    return plan


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--resume",
        action="store_true",
        help="Refresh measured plans and Gold Star masks, reusing other plans",
    )
    args = parser.parse_args()
    compile_catalogue(args.resume)


def compile_catalogue(resume=False):
    OUT.mkdir(exist_ok=True, parents=True)
    dark = {
        c["id"]: c
        for c in json.loads((PUBLIC / "cards/index.json").read_text())
        if c.get("dark")
    }
    index, failures = [], {}
    with tempfile.TemporaryDirectory() as directory:
        for row, card, entry in records():
            cid = row["id"]
            if cid in DARK_CARDS:
                index.append(dark[cid])
                continue
            index.append(row)
            if row.get("unsupported"):
                continue
            slug = cid.replace("?", "question")
            target = OUT / (slug + ".json")
            try:
                if (
                    resume
                    and target.exists()
                    and cid not in MEASURED
                    and "Star" not in card.get("subtypes", [])
                ):
                    plan = json.loads(target.read_text())
                else:
                    plan = compile_one(card, entry, Path(directory))
                    target.write_text(json.dumps(plan, separators=(",", ":")))
                row.update(plan=slug, thumb=plan["thumb"])
            except (ValueError, FileNotFoundError, OSError) as exc:
                failures[cid] = str(exc)
                row["unsupported"] = True
    print(
        len(index),
        "records,",
        sum(not c.get("unsupported") for c in index),
        "ready,",
        len(failures),
        "failed",
    )
    if failures:
        for cid, error in failures.items():
            print(cid, error)
        raise SystemExit(1)
    (OUT / "index.json").write_text(json.dumps(index, separators=(",", ":")))


if __name__ == "__main__":
    main()
