#!/usr/bin/env python3
"""Resolve an English EX-era printing and produce a print-size PNG."""

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
import unicodedata
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from proxy_runtime import ROOT, photocraft_path

CACHE = ROOT / "data/rs-pk"
ASSETS = ROOT / "assets"
ART = {
    "ex7-15": "dark-dragonite-art.png",
    "ex8-107": "rayquaza-star-art.png",
    "ex12-83": "arcanine-ex-art.png",
}
PORTRAITS = {"Dark Dragonair": "148.png", "Growlithe": "58.png"}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def key(text):
    normalized = unicodedata.normalize("NFKC", text).replace("’", "'")
    return " ".join(normalized.casefold().split())


def lookup(query):
    name = key(query)
    qualified = re.fullmatch(r"(.+?)\s*\((.+?)\s+(\S+)\)", name)
    if qualified:
        name, set_key, number = qualified.groups()
    matches = []
    for entry in read_json(CACHE / "index.json")["sets"]:
        if qualified and set_key not in {key(entry[field]) for field in ("id", "name", "code") if entry.get(field)}:
            continue
        for card in read_json(CACHE / entry["file"])["cards"]:
            card_name = key(card["name"])
            names = {card_name, card_name.removesuffix(" ★")}
            if not qualified:
                names.add(key(card["id"]))
            if name in names and (not qualified or key(card["number"]) == number):
                matches.append((card, entry))
    if not matches:
        raise ValueError(f"No RS–PK printing found for {query!r}. Use a card name, 'Name (SET number)', or a card ID.")
    if len(matches) > 1:
        choices = ", ".join(
            f'{card["name"]} ({entry.get("code", entry["id"])} {card["number"]}) [{card["id"]}]'
            for card, entry in matches
        )
        raise ValueError(f"Multiple printings match {query!r}: {choices}")
    return matches[0]


def file_id(cid):
    # Unown ? is a valid printing but a question mark is illegal on Windows.
    return cid.replace("?", "question") if sys.platform == "win32" else cid


def set_symbol(entry, work):
    symbol = ASSETS / "set-symbols" / f'{entry["id"]}-set-symbol.png'
    if symbol.is_file():
        return symbol
    symbol = work / "set-symbol.png"
    try:
        # The host answers HTTP 403 to Python's default User-Agent.
        url = f'https://images.pokemontcg.io/{entry["id"]}/symbol.png'
        with urlopen(Request(url, headers={"User-Agent": "pokemonproxy-cli"}), timeout=15) as response:
            symbol.write_bytes(response.read())
    except (OSError, URLError) as error:
        raise ValueError(f'Could not retrieve the set symbol for {entry["name"]}: {error}') from error
    return symbol


def deliver(source, target, force):
    """Move a finished file out of the temp work dir without clobbering by accident."""
    if not force:
        try:
            os.link(source, target)
            return
        except OSError:
            pass
    try:
        os.replace(source, target)
    except OSError:
        shutil.copy2(source, target)
        source.unlink()


def main():
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("card", help='card name, "Name (SET number)", or card ID')
    parser.add_argument("-o", "--output", type=Path, help="PNG path (default: proxies/<id>-<dpi>dpi.png)")
    parser.add_argument("--dpi", type=int, default=600, metavar="300–1200", help="print resolution (default: 600)")
    parser.add_argument("--layered", type=Path, help="also save the layered document (.psd or .pcraft)")
    parser.add_argument("--lookup", action="store_true", help="print the resolved record as JSON")
    parser.add_argument("--require-measured-body", action="store_true",
                        help="refuse a printing without scan measurements for its attack or rule panel")
    parser.add_argument("--art", type=Path, help="illustration-only image (required for other compatible cards)")
    parser.add_argument("--portrait", type=Path, help="transparent pre-evolution portrait for evolved cards")
    parser.add_argument("--energy-symbol", type=Path,
                        help="provided-Energy symbol PNG with transparency (Energy cards and Holon's Pokémon)")
    parser.add_argument("--energy-band", metavar="#RRGGBB",
                        help="Basic Energy: footer band colour measured on the scan")
    parser.add_argument("--energy-panel", metavar="#RRGGBB",
                        help="Special Energy: light panel colour measured on the scan (Metal Energy)")
    parser.add_argument("--energy-ink", metavar="#RRGGBB",
                        help="Basic Energy: colour of the ENERGY letters measured on the scan")
    parser.add_argument("--photocraft", help="path to the PhotoCraft CLI executable")
    parser.add_argument("--force", action="store_true", help="replace an existing output PNG")
    args = parser.parse_args()
    if not 300 <= args.dpi <= 1200:
        parser.error("--dpi must be between 300 and 1200.")
    try:
        card, entry = lookup(args.card)
        if args.lookup:
            print(json.dumps({"set": entry, "card": card}, ensure_ascii=False, indent=2))
            return

        from proxy_holon import holon_rule
        from proxy_photocraft import render_proxy, render_trainer, template_variant, trainer_kind

        details = read_json(ROOT / "data/print-details.json").get(card["id"], {})
        measurements = read_json(ROOT / "data/print-measurements.json").get(card["id"])
        if args.require_measured_body and not measurements:
            raise ValueError(f'No measured body layout for {card["id"]}.')
        is_trainer = card["category"] == "Trainer"
        is_energy = card["category"] == "Energy"
        if is_energy:
            from proxy_energy import energy_kind
            energy_kind(card, entry)  # unchecked sets stop here with a clear error
            if args.energy_symbol is None or args.art is None:
                raise ValueError(
                    f'{card["name"]} [{card["id"]}] needs --art and --energy-symbol. Cut both from a scan with '
                    "`python3 scripts/proxy_energy.py SCAN.webp art.png symbol.png`.")
            variant = None
        elif args.energy_symbol is not None and not holon_rule(card):
            raise ValueError("--energy-symbol is only for Energy cards and Holon's Pokémon.")
        else:
            variant = trainer_kind(card, entry, details) if is_trainer else template_variant(card, entry)
        art = args.art
        registered_star = art is None and not is_trainer and not is_energy and variant[1] == "Shining"
        star_sources = []
        if registered_star:
            from proxy_stars import sources as star_files
            star_sources = star_files(card["id"])
            if not all(path.is_file() for path in star_sources):
                raise ValueError(f'No registered illustration for {card["id"]}. Import the deck or pass --art.')
        elif art is None:
            bundled = ASSETS / "art" / ART.get(card["id"], f'{card["id"]}.png')
            if not bundled.is_file():
                raise ValueError(f'No bundled illustration for {card["id"]}. Pass an illustration image with --art.')
            art = bundled
        portrait = args.portrait
        evolution = card.get("evolvesFrom")
        if portrait and not evolution:
            raise ValueError("--portrait is only for a card with a pre-evolution.")
        if evolution and portrait is None:
            if evolution not in PORTRAITS:
                raise ValueError(f"No bundled portrait for {evolution}. Pass its image with --portrait.")
            portrait = ASSETS / "portraits" / PORTRAITS[evolution]

        output = args.output or Path("proxies") / f'{file_id(card["id"])}-{args.dpi}dpi.png'
        if output.suffix.lower() != ".png":
            raise ValueError("Output filename must end in .png.")
        if output.exists() and not args.force:
            raise ValueError(f"{output} already exists; use --force to replace it.")
        layered = args.layered
        if layered is not None:
            if layered.suffix.lower() not in {".psd", ".pcraft"}:
                raise ValueError("--layered must end in .psd or .pcraft.")
            if layered.resolve() == output.resolve():
                raise ValueError("--layered must differ from the PNG output.")
            if layered.exists() and not args.force:
                raise ValueError(f"{layered} already exists; use --force to replace it.")
        cli = photocraft_path(args.photocraft)
        output.parent.mkdir(parents=True, exist_ok=True)
        if layered is not None:
            layered.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".proxy-", dir=output.parent) as directory:
            work = Path(directory).resolve()
            symbol = set_symbol(entry, work)
            resources = ASSETS / "templates"
            sources = [path.resolve() for path in (art, portrait, symbol, *star_sources, args.energy_symbol)
                       if path is not None]
            sources.extend(path.resolve() for path in resources.iterdir() if path.is_file())
            for target in (output, layered):
                if target is not None and target.resolve() in sources:
                    raise ValueError("Output cannot overwrite a source image.")
            if is_energy:
                from proxy_energy import render_energy
                colors = {key: value for key, value in (("band", args.energy_band), ("ink", args.energy_ink),
                                                              ("panel", args.energy_panel))
                          if value}
                png, layered_file = render_energy(cli, resources, work, card, entry, art, args.energy_symbol,
                                                  symbol, details, args.dpi, layered=layered, colors=colors)
            elif is_trainer:
                png, layered_file = render_trainer(cli, resources, work, card, entry, variant, art, symbol,
                                                    details, args.dpi, layered=layered, measurements=measurements)
            else:
                png, layered_file = render_proxy(cli, resources, work, card, entry, variant, art, portrait,
                                                 symbol, args.dpi, registered_star=registered_star,
                                                  layered=layered, measurements=measurements,
                                                  energy_symbol=args.energy_symbol)
            deliver(png, output, args.force)
            if layered is not None and layered_file is not None:
                deliver(layered_file, layered, args.force)
        print(f'{card["name"]} ({entry.get("code", entry["id"])} {card["number"]}) → {output} ({args.dpi} DPI)')
        if layered is not None:
            print(f'Layered document → {layered}')
    except ModuleNotFoundError as error:
        if error.name != "PIL":
            raise
        parser.exit(1, "proxy: rendering requires Pillow (python3 -m pip install Pillow).\n")
    except (OSError, ValueError, RuntimeError) as error:
        parser.exit(1, f"proxy: {error}\n")


if __name__ == "__main__":
    main()
