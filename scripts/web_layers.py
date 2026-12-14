"""Compile reusable PSD components for the static browser renderer."""

import json
import tempfile
from pathlib import Path

from PIL import Image
from proxy import ASSETS, ROOT
from proxy_photocraft import (
    ENERGIES,
    SHINING_INK,
    CardFace,
    PhotoCraft,
    command,
    layer_paths,
    resize,
)
from proxy_runtime import photocraft_path

OUT = ROOT / "web/public/layers"


def pokemon(tree):
    panel = [("Middle Section",), ("W / R / RC", "Layer 72")]
    wash = [p for p in tree if len(p) == 3 and p[:2] == ("Stage Bars", "BASIC")
            and p[-1].startswith("Layer 79")]
    for element in ENERGIES:
        # These pass-through gradients depend on the texture beneath them.
        # Keep a reusable header strip per element instead of flattening
        # the blend modes against transparent black.
        yield "wash-" + element, [("Textures", element), *wash]
        yield "texture-" + element, [("Textures", element), *panel]
        yield "type-" + element, [("TypeIcons", element)]
        # Match frame_steps: the Dual Metal mask also blends the first
        # type into a Darkness base on Team Magma and Team Aqua cards.
        for base in ("Metal", "Darkness"):
            if element in ("Metal", "Colorless") or (base == "Darkness" and element == base):
                continue
            key = base.lower() + "-" + element
            texture = [
                ("Textures", base),
                ("Textures", "Dual Metal", element),
                ("Textures", "Dual Metal", "Cloud saturation"),
            ]
            yield key, [*texture, *panel]
            if base == "Darkness":
                yield "wash-" + key, [*texture, *wash]
    yield "yellow", [("Yellow Border",)]
    yield "artbox", [("Illustration Box",)]
    yield (
        "shining-artbox",
        [
            p
            for p, l in tree.items()
            if len(p) == 2
            and p[0] == "Shining Illustration Box"
            and p[1] != "Texture"
            and l["visible"]
        ],
    )
    yield (
        "holon",
        [(n,) for n in ("Holon capsule well", "Holon capsule", "Holon rule box")],
    )
    yield "rocket", [("Team Rocket R",)]
    yield "circle", [("Evolution Circle",)]
    yield "name-trim", [("White Name Border",)]
    for prefix, root in (("", "Stage Bars"), ("delta-", "Delta Species Stage Bars")):
        yield prefix + "ex", [("Delta Species ex Border" if prefix else "ex Border",)]
        for index, stage in enumerate(("BASIC", "STAGE 1", "STAGE 2", "Shining")):
            children = [
                p
                for p, l in tree.items()
                if len(p) == 3
                and p[:2] == (root, stage)
                and l["visible"]
                and "Gradient Orbs" not in p[-1]
                and not p[-1].startswith(("Layer 83", "ex Bar"))
                and not (index == 0 and p[-1].startswith("Layer 79"))
                and p[-1] != "Shining Text + Stroke/Drop Shadow"
            ]
            yield prefix + f"stage{index}", children
            if index != 3:
                yield (
                    prefix + f"bar{index}",
                    [(root, stage, "ex Bar" if index else "ex Bar copy")],
                )


def trainer(tree):
    roots = [
        p
        for p, l in tree.items()
        if len(p) == 1 and l["visible"] and not p[0].startswith("metagross101")
    ]
    split = roots.index(("Layer 83",))
    dots = ("Top Row Gradient Orbs",)
    yield "trainer-base", [dots, *roots[split:]]
    yield "trainer-frame", [p for p in roots[:split] if p != dots]
    yield "trainer-rocket", [("Team Rocket R",)]
    yield "trainer-holon", [("Holon's Symbol",)]


def energy(tree):
    yield "energy-base", [("Texture v2",)]
    yield (
        "energy-frame",
        [
            (k,)
            for k in ("Yellow Border", "Capsule", "Plate seam", "Plate lip", "Plate")
        ],
    )
    yield "energy-panel", [("Panel",)]
    yield "energy-rules", [(k,) for k in ("Header rule", "Footer", "Panel top edge")]


def extract(master, components, app, work):
    app.call("doc.open", path=master + ".psd")
    doc = app.call("doc.inspect")
    if (doc["width"], doc["height"]) != (747, 1038):
        raise ValueError(f"Unexpected {master} template size")
    tree = layer_paths(doc)
    groups = dict(components(tree))
    paths = [p for group in groups.values() for p in group]
    branches = {p[:i] for p in paths for i in range(len(p))}
    for p in paths:
        if p not in tree:
            raise ValueError(f"Missing PSD path {p}")

    def activate(selection):
        wanted = {p[: i + 1] for p in selection for i in range(len(p))}
        steps = []
        for p, layer in tree.items():
            if p[:-1] not in branches and not p[-1].casefold().startswith(
                "metagross101"
            ):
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
    app.apply([command("layer.delete.hiddenLayers"), resize((1488, 2079), 600)])
    tree = layer_paths(app.call("doc.inspect"))
    bounds = {}
    for key, group in groups.items():
        activate(group)
        path = work / "layer.png"
        app.call("doc.save", path=str(path))
        with Image.open(path) as source:
            image = source.convert("RGBA")
        if key.startswith("wash-"):
            image = image.crop((0, 0, image.width, 226))
        box = image.getbbox()
        if not box:
            raise ValueError(f"Empty {key}")
        print(key, box, flush=True)
        bounds[key] = box[:2]
        image.crop(box).save(OUT / f"{key}.webp", lossless=True, method=2)
    return bounds


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True, parents=True)
    face = CardFace(ASSETS / "templates", (1, 1), 72, False)
    star = face.inked(face.star, SHINING_INK)
    star.crop(star.getbbox()).save(OUT / "star.webp", lossless=True)
    offsets = {}
    for name, components in [
        ("Trainer", trainer),
        ("Energy", energy),
        ("Pokemon", pokemon),
    ]:
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory).resolve()
            with PhotoCraft(photocraft_path(), ASSETS / "templates", work) as app:
                offsets.update(extract(name, components, app, work))
    (OUT / "index.json").write_text(json.dumps(offsets, indent=2) + "\n")
