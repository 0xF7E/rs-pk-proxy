#!/usr/bin/env python3
"""Import a decklist from TCGDex and render every card as a proxy PNG.

    python3 scripts/deck.py decklists/DragTrode.txt
    python3 scripts/deck.py decklists/DragTrode.txt --import-only

`Make Proxies.app` in the repository root runs this script on a decklist that is
dropped on it.

A decklist line is a count, a name, a set, and a collector number, in any of the
forms in `LINES`: `4 Rocket's Sneasel ex TRR 103` (PTCG Live / Limitless export),
`4 Rocket's Sneasel ex (TRR 103)`, or `4x Rocket's Sneasel ex (ex7) 103`. Section
headers such as `Pokémon: 20` are skipped. A line that cannot be read or found is
reported as failed; the other cards are still made. The local catalogue (`data/rs-pk/`) supplies the card text the
renderer uses. TCGDex supplies the printing's identity check and its scan. The
scan is registered to template space and only its illustration window and
evolution circle are kept as artwork. An Energy card keeps its illustration
and the provided-Energy symbol from its capsule; a Basic Energy also gets the
colours of its footer band and of its ENERGY letters, and a Metal Energy the
colour of its light panel. A Holon's Pokémon also keeps the symbol(s) of its
rule-box capsule. When TCGDex has no record of a printing, or has the record but
no scan (HTTP 404), the scan comes from pokemontcg.io instead. A TCGDex request
that fails with HTTP 5xx or a network error is tried up to 4 times. Outputs go to
`proxies/decks/<list>/`.

The set is a catalogue ID (`ex7`) or a printed set code (`TRR`). Limitless's POP
Series codes `P1` to `P5` mean `pop1` to `pop5`. When the set is neither, and no
printing has the listed name and number, the line uses the newest printing with
that name (latest set release, then highest number) and reports a correction. A
known set with a wrong number still fails. A holo Basic Energy is replaced by
the non-holo EX Ruby & Sapphire printing of the same type.

The card PNGs go to `cards/`, one file per printing, named
`<count>x <printing>.png` (for example `4x Rocket's Sneasel ex (TRR 103).png`).
Each run replaces the PNGs in `cards/`.

A line `1x path/to/card.png` adds a ready-made card image (PNG, JPEG, or WebP,
63:88 within 1%). The path is relative to the decklist. The image is resized to
the card size and saved as it is.

Every deck shares one image pool, `images/` in the repository root, keyed by
the catalogue ID of the resolved printing (scans) or the image name ID (raw, upscaled):

    images/scans/     downloads: <id>.webp, <id>.json, <id>.png
    images/raw/       crops made here: <id>.png, <id>-symbol.png, <id>-portrait.png
    images/upscaled/  hand-made versions, with the same names as raw/

A scan that is already in `images/scans/` is not downloaded again. A card with
bundled art in `assets/art/` is copied to `images/raw/<id>.png`, so it can be
upscaled too. A file in `images/upscaled/` with the name of a crop replaces that
crop at render, also bundled art. Any size works; keep the crop's framing. The
name is the image name ID: the first ID of the printing's group in
`data/shared-art.json` (reprints with the same drawing share one file), or the
printing's own ID when it is in no group. A different drawing needs its own file. The importer never writes to `images/upscaled/`. Git ignores the entire image pool.
`cards/`, `deck.json`, and `deck.log` stay in the deck's output folder.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from proxy import ASSETS, ART, CACHE, PORTRAITS, ROOT, file_id, lookup, read_json  # noqa: E402
from proxy_photocraft import CARD_MM  # noqa: E402
from proxy_stars import MASKS as STAR_MASKS, scan_path as star_scan  # noqa: E402
from proxy_energy import crop_basic_from_scan, crop_special_from_scan  # noqa: E402
from proxy_holon import crop_symbol as crop_holon_symbol, holon_rule  # noqa: E402
from scan_registration import estimate_registration  # noqa: E402

# Card lines: `4x Name (ex7) 103`, `4 Name (UF 32)`, and the PTCG Live / Limitless
# export `4 Name UF 32`. The set is a catalogue ID (ex7) or a printed set code (UF).
LINES = (
    re.compile(r"^\s*(\d+)\s*x?\s+(.+?)\s+\(([A-Za-z0-9-]+)\)\s+([A-Za-z0-9!?]+)\s*$"),
    re.compile(r"^\s*(\d+)\s*x?\s+(.+?)\s+\(([A-Za-z0-9-]+)\s+([A-Za-z0-9!?]+)\)\s*$"),
    re.compile(r"^\s*(\d+)\s*x?\s+(.+?)\s+([A-Z][A-Za-z0-9-]*)\s+([A-Za-z0-9!?]+)\s*$"),
)
# Section headers of an exported list, such as "Pokémon: 20" or "Total Cards: 60".
HEADER = re.compile(r"^\s*(pok[eé]mon|trainer|energy|total cards)\s*:\s*\d*\s*$", re.IGNORECASE)
IMAGE = re.compile(r"^\s*(\d+)\s*x?\s+(.+\.(?:png|jpe?g|webp))\s*$", re.IGNORECASE)
TCGDEX = "https://api.tcgdex.net/v2/en/cards/"
POKEMONTCG_IMAGES = "https://images.pokemontcg.io"
AGENT = {"User-Agent": "pokemonproxy-cli"}
# Template boxes (747 x 1038 px) that the renderer fills with artwork.
ART_BOX = {"Pokemon": (58, 96, 689, 492), "Trainer": (88, 158.5, 662, 507.5)}
PORTRAIT_BOX = (47, 467, 125, 545)
IMAGES = ROOT / "images"  # one pool for every deck: scans/, raw/ (made here), upscaled/ (made by hand)
# Each replaceable image: its key in the item, and its file name for a card ID in raw/ and upscaled/.
SHARED_ART = ROOT / "data" / "shared-art.json"
IMAGE_NAMES = {"art": "{}.png", "energy_symbol": "{}-symbol.png", "portrait": "{}-portrait.png"}
REGULAR_BASIC_ENERGY = {
    "Grass Energy": "ex1-104",
    "Fighting Energy": "ex1-105",
    "Water Energy": "ex1-106",
    "Psychic Energy": "ex1-107",
    "Fire Energy": "ex1-108",
    "Lightning Energy": "ex1-109",
}


def load_shared():
    """Map each printing ID in `data/shared-art.json` to the first ID of its group."""
    groups = read_json(SHARED_ART)["groups"] if SHARED_ART.is_file() else []
    return {cid: group["ids"][0] for group in groups for cid in group["ids"]}


SHARED = load_shared()


def image_id(cid):
    """The ID that names a printing's files in `images/raw/` and `images/upscaled/`."""
    return file_id(SHARED.get(cid, cid))


def fold(text):
    """Compare names without case, accents, apostrophe style, or the δ mark. ★ and ☆ read as "Star"."""
    text = text.replace("’", "'").replace("★", " Star ").replace("☆", " Star ").replace("δ", " ")
    text = unicodedata.normalize("NFKD", text)
    return " ".join("".join(c for c in text if not unicodedata.combining(c)).casefold().split())


def same_name(a, b):
    """True when two names match after `fold()` and without spaces and the marks `. ( ) ' ’ -`."""
    def strip(text):
        return re.sub(r"[\s.()'’-]+", "", fold(text))
    return strip(a) == strip(b)


def parse(path):
    lines = []
    for number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("#") or HEADER.match(raw):
            continue
        image = IMAGE.match(raw)
        if image:
            count, name = image.groups()
            file = (path.parent / name).resolve()
            lines.append({"count": int(count), "name": file.stem, "image": str(file)})
            continue
        match = next((m for m in (pattern.match(raw) for pattern in LINES) if m), None)
        if not match:
            count = re.match(r"^\s*(\d+)", raw)
            lines.append({"count": int(count.group(1)) if count else 1, "name": raw.strip(),
                          "unreadable": f"line {number}: cannot read {raw.strip()!r}"})
            continue
        count, name, set_id, collector = match.groups()
        lines.append({"count": int(count), "name": name, "set": set_id, "number": collector})
    return lines


def catalogue_set(listed):
    """The catalogue set ID for a listed set ID or printed code ("ex7", "TRR", "PR-NP", "P5")."""
    pop = re.fullmatch(r"[Pp]([1-5])", listed)
    if pop:  # Limitless writes the POP Series sets as P1 to P5
        return f"pop{pop.group(1)}"
    for entry in read_json(CACHE / "index.json")["sets"]:
        if listed.casefold() in (entry["id"].casefold(), (entry.get("code") or "").casefold()):
            return entry["id"]
    return listed.casefold()


def is_catalogue_set(listed):
    """True when `listed` is a catalogue set ID or printed set code."""
    wanted = catalogue_set(listed).casefold()
    return any(wanted in (e["id"].casefold(), (e.get("code") or "").casefold())
               for e in read_json(CACHE / "index.json")["sets"])


def number_key(number):
    """Sort key for a collector number: numeric where possible."""
    digits = re.match(r"\d+", number)
    return (1, int(digits.group())) if digits else (0, 0)


def resolve(line):
    """Return (card, entry, note). A set ID that disagrees with the name is
    corrected when exactly one printing has that name and number. A set code that
    is no catalogue set, with no such printing, gets the newest printing of the name."""
    try:
        set_id = catalogue_set(line["set"])
        try:
            card, entry = lookup(f'{set_id}-{line["number"]}')
        except ValueError:
            # Exports number a lettered subset by letter and subset size ("Unown UF E28");
            # the catalogue numbers it by the letter alone (ex10-E).
            letter = re.fullmatch(r"([A-Z!?])\d+", line["number"])
            if not letter:
                raise
            card, entry = lookup(f'{set_id}-{letter.group(1)}')
        if same_name(card["name"], line["name"]):
            return card, entry, None
        listed = f'{card["name"]} [{card["id"]}]'
    except ValueError:
        listed = "no card"
    matches = []
    for entry in read_json(CACHE / "index.json")["sets"]:
        for card in read_json(CACHE / entry["file"])["cards"]:
            if same_name(card["name"], line["name"]) and card["number"] == line["number"]:
                matches.append((card, entry))
    if not matches and not is_catalogue_set(line["set"]):
        # The set code is no catalogue set: use the newest printing with this name.
        named = [(card, entry) for entry in read_json(CACHE / "index.json")["sets"]
                 for card in read_json(CACHE / entry["file"])["cards"] if same_name(card["name"], line["name"])]
        if named:
            card, entry = max(named, key=lambda m: (m[1].get("releaseDate") or "", number_key(m[0]["number"])))
            note = (f'Listed as ({line["set"]}) {line["number"]}, which is {listed}. '
                    f'Used {card["id"]} ({entry["name"]}), the newest {card["name"]}.')
            return card, entry, note
    if len(matches) != 1:
        found = ", ".join(card["id"] for card, _ in matches) or "none"
        raise ValueError(f'{line["name"]} ({line["set"]}) {line["number"]}: {line["set"]}-{line["number"]} '
                         f'is {listed}; printings with this name and number: {found}.')
    card, entry = matches[0]
    note = (f'Listed as ({line["set"]}) {line["number"]}, which is {listed}. '
            f'Used {card["id"]} ({entry["name"]}), the only {card["name"]} numbered {line["number"]}.')
    return card, entry, note


def fetch(url, target):
    if target.is_file():
        return target
    for attempt in range(4):
        try:
            with urlopen(Request(url, headers=AGENT), timeout=30) as response:
                data = response.read()
            break
        except (OSError, URLError) as error:
            # Retry HTTP 5xx and network errors or timeouts (waits of 2, 4, 8 s); never HTTP 4xx.
            retry = not isinstance(error, HTTPError) or error.code >= 500
            if not retry or attempt == 3:
                raise ValueError(f"Could not download {url}: {error}") from error
            time.sleep(2 << attempt)
    target.write_bytes(data)
    return target


def tcgdex_record(cid):
    """The printing's TCGDex record, or None when TCGDex answers 404 (it has no such card)."""
    try:
        return read_json(fetch(TCGDEX + quote(cid), IMAGES / "scans" / f"{file_id(cid)}.json"))
    except ValueError as error:
        if isinstance(error.__cause__, HTTPError) and error.__cause__.code == 404:
            return None
        raise


def compare(card, remote):
    """List printed facts where TCGDex and the catalogue disagree."""
    issues = []

    def check(label, ours, theirs):
        if ours != theirs:
            issues.append(f"{label}: catalogue {ours!r}, TCGDex {theirs!r}")

    if not same_name(card["name"], remote.get("name") or ""):
        issues.append(f'name: catalogue {card["name"]!r}, TCGDex {remote.get("name")!r}')
    if card["category"] == "Pokemon":
        check("HP", int(card.get("hp", 0)), remote.get("hp"))
        check("types", sorted(card.get("types", [])), sorted(remote.get("types", [])))
        check("evolves from", card.get("evolvesFrom"), remote.get("evolveFrom"))
        check("retreat", card.get("retreatCost", 0), remote.get("retreat", 0))
        def damage(attack):  # "10×" and "10x" are the same damage
            return str(attack.get("damage", "")).replace("×", "x")
        check("attacks", [(a["name"], damage(a)) for a in card.get("attacks", [])],
              [(a.get("name"), damage(a)) for a in remote.get("attacks", [])])
        check("abilities", [a["name"] for a in card.get("abilities", [])],
              [a.get("name") for a in remote.get("abilities", [])])
    check("illustrator", card.get("artist"), remote.get("illustrator"))
    return issues


def crop(scan, registration, box, *, size=None):
    """Cut a template-space box at the requested size or native scan resolution."""
    sx, sy, tx, ty = registration
    left, top, right, bottom = box
    source = ((left - tx) / sx, (top - ty) / sy, (right - tx) / sx, (bottom - ty) / sy)
    size = size or (round(source[2] - source[0]), round(source[3] - source[1]))
    return scan.resize(size, Image.Resampling.LANCZOS, box=source)


def frame_registration(scan, category, cid):
    sx, sy, tx, ty = estimate_registration(scan, category)
    if category == "Pokemon" and cid.partition("-")[0] in {"ex1", "ex2", "ex3"}:
        # An e-Reader footer can pull the fit up by ~15px, cutting off
        # both the illustration and the evolution portrait. Preserve the
        # detected top edge and use the median axis ratio of these scans
        # (1.027 at 600x825) only for outliers beyond the normal range.
        aspect = (scan.width / scan.height) / (600 / 825)
        if sy > sx * aspect * 1.05:
            top = (ART_BOX[category][1] - ty) / sy
            sy = sx * aspect * 1.027
            ty = ART_BOX[category][1] - top * sy
    return sx, sy, tx, ty


def illustration_crop(scan, registration, card):
    """Map the registered window straight to the print grid, preserving both axes."""
    box = ART_BOX[card["category"]]
    size = (round((box[2] - box[0]) * 1488 / 747), round((box[3] - box[1]) * 2079 / 1038))
    return crop(scan, registration, box, size=size)


def use_supplied(item, keys):
    """Point each of `keys` at a hand-made file in `IMAGES/upscaled/`, when one exists.

    The file has the name of the raw crop. The code never writes to that folder.
    """
    name = image_id(item["id"])
    if name != item["id"]:
        item["image_id"] = name
    for key in keys:
        replacement = IMAGES / "upscaled" / IMAGE_NAMES[key].format(name)
        if replacement.is_file():
            item[key] = str(replacement)
            item.setdefault("supplied", []).append(key)
    return item


def prepare_or_fail(line, out):
    """`prepare`, or a failed item that keeps the rest of the deck going."""
    try:
        if "unreadable" in line:
            raise ValueError(line["unreadable"])
        return prepare(line, out)
    except Exception as error:  # one bad card must not stop the deck
        label = line["name"] if "set" not in line else f'{line["name"]} ({line["set"]} {line["number"]})'
        return {**line, "id": "failed: " + label, "printing": label, "category": "Failed", "correction": None,
                "differences": [], "status": "failed", "error": str(error) or type(error).__name__}


def prepare(line, out):
    if "image" in line:
        if not Path(line["image"]).is_file():
            raise ValueError(f'no image at {line["image"]}')
        slug = re.sub(r"[^a-z0-9]+", "-", fold(line["name"])).strip("-")
        return {**line, "id": slug, "printing": f'{line["name"]} (image)', "category": "Image",
                "correction": None, "differences": []}
    card, entry, note = resolve(line)
    if (card["category"] == "Energy" and "Basic" in card.get("subtypes", [])
            and card.get("rarity") == "Rare Holo" and card["name"] in REGULAR_BASIC_ENERGY):
        holo_id = card["id"]
        card, entry = lookup(REGULAR_BASIC_ENERGY[card["name"]])
        note = " ".join(filter(None, [note, f'Used non-holo {card["id"]} in place of {holo_id}.']))
    cid = card["id"]
    iid = image_id(cid)  # names the raw and upscaled files; scans stay per printing
    remote = tcgdex_record(cid)

    def pokemontcg_scan():
        return fetch(f'{POKEMONTCG_IMAGES}/{entry["id"]}/{quote(card["number"])}_hires.png',
                     IMAGES / "scans" / f"{file_id(cid)}.png")

    if remote is None:
        # TCGDex has no record of some printings (the lettered Unown of ex10). The scan then
        # comes from pokemontcg.io, the source of the catalogue itself, so no second source
        # checks the printed facts.
        scan_path = pokemontcg_scan()
        note = "; ".join(filter(None, [note, f"TCGDex has no {cid}: scan from pokemontcg.io, "
                                             "printed facts not cross-checked"]))
        differences = []
    else:
        if not same_name(remote.get("name") or "", card["name"]):
            raise ValueError(f'TCGDex {cid} is {remote.get("name")!r}, not {card["name"]!r}.')
        try:
            scan_path = fetch(remote["image"] + "/high.webp", IMAGES / "scans" / f"{file_id(cid)}.webp")
        except ValueError as error:
            if not (isinstance(error.__cause__, HTTPError) and error.__cause__.code == 404):
                raise
            # The record exists but its scan does not: use pokemontcg.io, keep the fact comparison.
            scan_path = pokemontcg_scan()
            note = "; ".join(filter(None, [note, f"TCGDex has no scan of {cid}: scan from pokemontcg.io"]))
        differences = compare(card, remote)
    item = {**line, "id": cid, "printing": f'{card["name"]} ({entry.get("code", entry["id"])} {card["number"]})',
            "category": card["category"], "correction": note, "differences": differences,
            "scan": str(scan_path)}
    if card["category"] == "Energy":
        # Energy registers from its own yellow border (no reviewed family exists).
        raw = IMAGES / "raw"
        art, symbol = raw / IMAGE_NAMES["art"].format(iid), raw / IMAGE_NAMES["energy_symbol"].format(iid)
        if "Basic" in card.get("subtypes", []):
            # Basic Energy: art down to the footer band, plus the band and ENERGY colours.
            registration, colors = crop_basic_from_scan(scan_path, art, symbol)
            item.update(energy_band=colors["band"], energy_ink=colors["ink"])
        else:
            # Special Energy: a light (Metal Energy) panel is measured; a dark one is drawn as authored.
            registration, colors = crop_special_from_scan(scan_path, art, symbol)
            if colors.get("panel"):
                item["energy_panel"] = colors["panel"]
        item.update(registration=[round(v, 4) for v in registration], art=str(art), energy_symbol=str(symbol))
        return use_supplied(item, ("art", "energy_symbol"))
    if card["category"] not in ART_BOX:
        return item
    with Image.open(scan_path) as source:
        scan = source.convert("RGB")
    registration = frame_registration(scan, card["category"], cid)
    item["registration"] = [round(v, 4) for v in registration]
    raw = IMAGES / "raw"
    bundled = ASSETS / "art" / ART.get(cid, f"{cid}.png")
    art = raw / IMAGE_NAMES["art"].format(iid)
    if bundled.is_file():
        shutil.copyfile(bundled, art)  # so the bundled art can be upscaled too
    else:
        illustration_crop(scan, registration, card).save(art)
        # For a registered Star the renderer needs the full source window,
        # including the parts outside the frame. use_supplied still wins.
        if cid not in STAR_MASKS or not star_scan(cid).is_file():
            item["art"] = str(art)
    if holon_rule(card):
        # A Holon's Pokémon prints its provided Energy in a capsule on its rule box.
        symbol = raw / IMAGE_NAMES["energy_symbol"].format(iid)
        crop_holon_symbol(scan, registration).save(symbol)
        item["energy_symbol"] = str(symbol)
    evolution = card.get("evolvesFrom")
    if evolution and evolution not in PORTRAITS:
        portrait = raw / IMAGE_NAMES["portrait"].format(iid)
        crop(scan, registration, PORTRAIT_BOX).save(portrait)
        item["portrait"] = str(portrait)
    keys = ["art"] + (["portrait"] if evolution else []) + (["energy_symbol"] if "energy_symbol" in item else [])
    return use_supplied(item, keys)


def card_file(item):
    """`<count>x <printing>.png`, so the upload list shows each card and its copies."""
    label = item["name"] if item["category"] == "Image" else item["printing"]
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", f'{item["count"]}x {label}') + ".png"


def place_image(item, target, dpi):
    """A ready-made card image, resized to the exact card size at `dpi`."""
    size = tuple(round(mm * dpi / 25.4) for mm in CARD_MM)
    with Image.open(item["image"]) as source:
        card = source.convert("RGBA")
    if abs(card.width * size[1] / (card.height * size[0]) - 1) > 0.01:
        return {**item, "status": "unsupported", "error": f"image is {card.width}x{card.height} px, not 63:88"}
    card.resize(size, Image.Resampling.LANCZOS).save(target, dpi=(dpi, dpi))
    return {**item, "status": "rendered", "png": str(target)}


def render(item, out, dpi):
    if item.get("status") == "failed":
        return item
    target = out / "cards" / card_file(item)
    if item["category"] == "Image":
        return place_image(item, target, dpi)
    command = [sys.executable, str(ROOT / "scripts/proxy.py"), item["id"], "-o", str(target),
               "--dpi", str(dpi), "--force"]
    for option in ("art", "portrait", "energy_symbol", "energy_band", "energy_ink", "energy_panel"):
        if item.get(option):
            command += [f'--{option.replace("_", "-")}', item[option]]
    result = subprocess.run(command, capture_output=True, encoding="utf-8", cwd=ROOT)
    if result.returncode:
        message = (result.stderr or result.stdout).strip().splitlines()
        return {**item, "status": "unsupported", "error": message[-1] if message else "render failed"}
    return {**item, "status": "rendered", "png": str(target)}


def merge(items):
    """One item per printing, with the combined count and the notes from every line."""
    merged = {}
    notes = {}
    for item in items:
        cid = item["id"]
        if cid in merged:
            merged[cid]["count"] += item["count"]
        else:
            merged[cid] = item
        if item.get("correction"):
            notes.setdefault(cid, []).append(item["correction"])
    for cid, corrections in notes.items():
        merged[cid]["correction"] = " ".join(dict.fromkeys(corrections))
    return list(merged.values())


def main():
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("decklist", type=Path)
    parser.add_argument("--out", type=Path, help="output folder (default: proxies/decks/<list name>)")
    parser.add_argument("--dpi", type=int, default=600)
    parser.add_argument("--jobs", type=int, default=3, help="cards rendered at the same time")
    parser.add_argument("--import-only", action="store_true", help="resolve and download, do not render")
    args = parser.parse_args()
    try:
        out = (args.out or ROOT / "proxies/decks" / args.decklist.stem).resolve()
        (out / "cards").mkdir(parents=True, exist_ok=True)
        for folder in ("scans", "raw"):
            (IMAGES / folder).mkdir(parents=True, exist_ok=True)
        lines = parse(args.decklist)
        items = merge([prepare_or_fail(line, out) for line in lines])
        if not args.import_only:
            for old in (out / "cards").glob("*.png"):
                old.unlink()
            with ThreadPoolExecutor(max(1, args.jobs)) as pool:
                items = list(pool.map(lambda item: render(item, out, args.dpi), items))
        total = sum(item["count"] for item in items)
        report = {"decklist": str(args.decklist), "cards": total, "items": items}
        (out / "deck.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        for item in items:
            supplied = item.get("supplied") and "supplied: " + ", ".join(item["supplied"])
            if item.get("image_id"):
                supplied = f'{supplied} ({item["image_id"]})' if supplied else f'image: {item["image_id"]}'
            flags = "; ".join(filter(None, [item.get("correction"), *item["differences"],
                                            supplied, item.get("error")]))
            print(f'{item["count"]}x {item["printing"]:42s} {item.get("status", "imported"):11s} {flags}')
        if not args.import_only:
            rendered = [item for item in items if item.get("status") == "rendered"]
            copies = sum(item["count"] for item in rendered)
            print(f"\n{len(rendered)} of {len(items)} printings rendered ({copies} of {total} cards) "
                  f"-> {out / 'cards'}")
            for item in items:
                if item.get("status") != "rendered":
                    print(f'Not rendered: {item["count"]}x {item["printing"]}: {item.get("error")}')
    except ValueError as error:
        parser.exit(1, f"deck: {error}\n")


if __name__ == "__main__":
    main()
