"""Export reusable Dark Pokémon layers from the read-only HLPK master."""

import json
import tempfile
from pathlib import Path

from deck import IMAGES, image_id, prepare
from PIL import Image, ImageOps
from proof import frame_inputs
from proxy import ART, ASSETS, PORTRAITS, ROOT, lookup
from proxy_photocraft import (
    CardFace,
    PhotoCraft,
    command,
    layer_paths,
    pokemon_effect,
    resize,
    template_variant,
)
from proxy_runtime import photocraft_path

PUBLIC = ROOT / "web/public"
OUT = PUBLIC / "dark"
PROOFS = ("ex7-4", "ex7-15", "ex7-6", "ex7-10")
TRR = json.loads((ROOT / "data/rs-pk/sets/ex7.json").read_text())["cards"]
CARDS = (
    *PROOFS,
    *(
        c["id"]
        for c in TRR
        if c["id"] not in PROOFS
        and c["category"] == "Pokemon"
        and c["name"].startswith("Dark ")
    ),
)
COLORS = ("Lightning", "Psychic", "Metal", "Fire", "Grass", "Water", "Fighting")
SIZE = (1488, 2079)


def components():
    """Each export names one or more PSD paths, independent of printing."""
    yield (
        "base",
        [("Textures", name) for name in ("Dark Pokemon", "Dark frame neutral")],
    )
    yield "panelDots", [("Dark Middle Section", "GradientOrbs")]
    yield "panel", [("Dark Middle Section", "Layer 71"), ("W / R / RC", "Layer 72")]
    yield "border", [("Yellow Border",), ("Illustration Box",)]
    yield "trim", [("White Name Border",), ("Evolution Circle",)]
    for stage in (1, 2):
        root = ("Dark Stage Bars", f"STAGE {stage}")
        yield (
            f"stage{stage}",
            [
                (*root, child)
                for child in (
                    "White Stage 1 Bar",
                    "Stage 1 Gradient",
                    str(stage),
                    "STAGE",
                    "Stage 1 Bar",
                    "Shadow",
                    "Group 2",
                )
            ],
        )
        prefix = "Basic Gradient Orbs" if stage == 1 else "Stage 2 Gradient Orbs"
        for mode, suffix in zip(
            ("normal", "burn", "multiply", "soft", "add"),
            ("", " copy 4", " copy", " copy 2", " copy 3")
            if stage == 1
            else ("", " copy", " copy 2", " copy 3", " copy 4"),
        ):
            yield f"{mode}{stage}", [(*root, prefix + suffix)]
    yield "single", [("TypeIcons", "Darkness")]
    yield "dual", [("Dual Type Description",), ("This Pokemon is both __ __ type.",)]
    for color in COLORS:
        yield (
            f"fade-{color}",
            [
                ("Textures", "Dual Dark", color),
                ("Textures", "Dual Dark", "Cloud saturation"),
            ],
        )
        yield (
            f"orb-{color}",
            [
                ("Type Symbols", "Type Symbols (First Type)", color),
                ("Type Symbols", "Type Orbs (Second Type)", "Darkness"),
            ],
        )
    for color in (*COLORS, "Darkness"):
        for slot in ("First", "Second"):
            yield f"{slot}-{color}", [(f"DTDesc. {slot} Type", color)]


def layers(app, work):
    app.call("doc.open", path="Pokemon.psd")
    doc = app.call("doc.inspect")
    if (doc["width"], doc["height"]) != (747, 1038):
        raise ValueError("Unexpected Pokémon template")
    tree = layer_paths(doc)
    paths = [p for _, group in components() for p in group]
    # Keep authored visibility below each selected subtree. Toggle only
    # siblings at branches where we explicitly select one or more children.
    branches = {p[:i] for p in paths for i in range(len(p))}
    for p in paths:
        if p not in tree:
            raise ValueError(f"Missing PSD path {p}")

    def activate(selection):
        wanted = {p[: i + 1] for p in selection for i in range(len(p))}
        steps = []
        for p, layer in tree.items():
            if p[:-1] not in branches:
                continue
            show = p in wanted
            if layer["visible"] != show:
                steps.append(
                    command(
                        "layer.showLayers" if show else "layer.hideLayers",
                        layer=layer["id"],
                    )
                )
                layer["visible"] = show
        if steps:
            app.apply(steps)

    activate(paths)
    app.apply([command("layer.delete.hiddenLayers"), resize(SIZE, 600)])
    tree = layer_paths(app.call("doc.inspect"))
    bounds = {}
    for key, group in components():
        activate(group)
        path = work / "layer.png"
        app.call("doc.save", path=str(path))
        with Image.open(path) as source:
            image = source.convert("RGBA")
        box = image.getbbox()
        if not box:
            raise ValueError(f"Empty {key}")
        print(key, box, flush=True)
        bounds[key] = box[:2]
        image.crop(box).save(OUT / f"{key}.webp", lossless=True)
    (OUT / "layers.json").write_text(json.dumps(bounds, indent=2) + "\n")


def dark_cards(work):
    """Only print-specific imagery and catalogue facts, no rendered card faces."""
    face = CardFace(ASSETS / "templates", (1, 1), 600, True)
    for name, image in {**face.icons, **face.badges}.items():
        image.crop(image.getbbox()).save(OUT / f"{name}.webp", lossless=True)
    with Image.open(ASSETS / "set-symbols/ex7-set-symbol.png") as symbol:
        symbol = symbol.convert("RGBA")
        symbol.crop(symbol.getbbox()).save(OUT / "set.webp", lossless=True)
    measurements = json.loads((ROOT / "data/print-measurements.json").read_text())
    reminders = json.loads((ROOT / "data/reminder-text.json").read_text())["italic"]
    cards = []
    for cid in CARDS:
        card, entry = lookup(cid)
        stage, frame, element, second = template_variant(card, entry)
        if (
            stage not in ("Stage 1", "Stage 2")
            or frame != "regular"
            or not card["name"].startswith("Dark ")
        ):
            raise ValueError(f"Unsupported Dark template for {cid}")
        if not second and element != "Darkness":
            raise ValueError(f"Unsupported single type for {cid}")
        if second and (set(card["types"]) - set(COLORS) != {"Darkness"}):
            raise ValueError(f"Unsupported dual type for {cid}")
        if cid in ART:
            art = ASSETS / "art" / ART[cid]
            portrait = ASSETS / "portraits" / PORTRAITS[card["evolvesFrom"]]
        elif cid in PROOFS:
            args, _ = frame_inputs(card, work)
            art, portrait = Path(args[1]), Path(args[3])
        else:
            iid = image_id(cid)
            art = IMAGES / "raw" / f"{iid}.png"
            portrait = IMAGES / "raw" / f"{iid}-portrait.png"
            if not (art.is_file() and portrait.is_file()):
                prepare(
                    {
                        "name": card["name"],
                        "number": card["number"],
                        "set": "ex7",
                        "count": 1,
                    },
                    work,
                )
        with Image.open(art) as image:
            fitted = ImageOps.fit(
                image.convert("RGB"), (1257, 793), Image.Resampling.LANCZOS
            )
            fitted.save(PUBLIC / f"cards/{cid}-art.webp", lossless=True)
            ImageOps.fit(fitted, (144, 108), Image.Resampling.LANCZOS).save(
                PUBLIC / f"cards/{cid}-thumb.webp", quality=90
            )
        with Image.open(portrait) as image:
            image = image.convert("RGBA")
            image.crop(image.getbbox()).save(
                OUT / f"{cid}-portrait.webp", lossless=True
            )
        effect = pokemon_effect(card, frame)
        moves = [*card.get("abilities", []), *card["attacks"]]
        for move in moves:
            move["text"] = effect(move.get("text", ""))
        phrases = [
            r["text"] for r in reminders if any(r["text"] in m["text"] for m in moves)
        ]
        cards.append(
            {
                "id": cid,
                "name": card["name"],
                "number": card["number"],
                "code": entry["code"],
                "set": entry["name"],
                "x": 116,
                "y": 193,
                "dark": {
                    "rarity": card["rarity"],
                    "hp": card["hp"],
                    "stage": stage,
                    "types": card["types"],
                    "artist": card["artist"],
                    "evolvesFrom": card["evolvesFrom"],
                    "moves": moves,
                    "italic": phrases,
                    "weaknesses": card.get("weaknesses", []),
                    "resistances": card.get("resistances", []),
                    "retreat": card.get("retreatCost", 0),
                    "total": entry["printedTotal"],
                    "year": entry["releaseDate"][:4],
                    "measured": measurements.get(cid),
                },
            }
        )
    return cards


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory() as directory:
        work = Path(directory).resolve()
        with PhotoCraft(photocraft_path(), ASSETS / "templates", work) as app:
            layers(app, work)
