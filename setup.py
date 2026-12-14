#!/usr/bin/env python3
"""Configure this checkout for headless PhotoCraft."""

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
import proxy_runtime as runtime


PACK_URL = "https://pokemonaaah.net/fonts/Complete%20Pok%e9mon%20TCG%20Font%20Collection.rar"
PACK_SHA256 = "38c9c0b41813233cfb97488873d7cd68beaacdf96f8d5f01ec25c9339cfc1509"
PACK_SIZE = 74793433
# Only faces compatible with the renderer's family and PostScript names.
PACK_FACES = {
    "GillSans": "Gill Sans/Gill Sans.ttf",
    "GillSans-Italic": "Gill Sans/Gill Sans Italic.ttf",
    "GillSans-Bold": "Gill Sans/Gill Sans Bold.ttf",
    "GillSans-BoldItalic": "Gill Sans/Gill Sans Bold Italic.ttf",
    "GillSans-CondensedBold": "Gill Sans/Gill Sans Condensed Bold.ttf",
    "FuturaBT-Medium": "Futura/Futura Medium.ttf",
    "FuturaBT-MediumItalic": "Futura/Futura Medium Italic.ttf",
    "Futura-Bold": "Futura/Futura Bold.ttf",
    "FrutigerLTStd-Black": "Frutiger/FrutigerLTStd-Black.otf",
    "FuturaBT-Heavy": "Futura/Futura Heavy.ttf",
    "FuturaBT-BookItalic": "Futura/Futura Book Italic.ttf",
}


def download_fonts(names):
    tar = shutil.which("bsdtar") or shutil.which("tar")
    if not tar or "bsdtar" not in subprocess.check_output([tar, "--version"], text=True).lower():
        raise ValueError("RAR extraction requires bsdtar (libarchive-tools on Linux).")
    folder = runtime.ROOT / "fonts"
    folder.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        archive = Path(work) / "fonts.rar"
        digest = hashlib.sha256()
        print("Downloading Pokémon Aaah! font pack (71.3 MiB)…")
        request = Request(PACK_URL, headers={"User-Agent": "PokemonProxy-Setup/1.0"})
        with urlopen(request, timeout=30) as source, archive.open("wb") as target:
            while chunk := source.read(1024 * 1024):
                if target.tell() + len(chunk) > PACK_SIZE:
                    raise ValueError("Unexpected font archive size.")
                digest.update(chunk)
                target.write(chunk)
        if digest.hexdigest() != PACK_SHA256:
            raise ValueError("Font archive checksum mismatch. No fonts extracted.")
        for name in names:
            # Stream one known member to a fixed filename, ignoring archive paths.
            data = subprocess.run([tar, "-xOf", str(archive), "*/" + PACK_FACES[name]],
                                  capture_output=True)
            if data.returncode or not data.stdout:
                raise ValueError(f"Cannot extract {name}. Check bsdtar RAR support.")
            filename = name + Path(PACK_FACES[name]).suffix
            try:
                with (folder / filename).open("xb") as out:
                    out.write(data.stdout)
            except FileExistsError:
                print(f"Keeping existing fonts/{filename}")


def choose_cli(value):
    if value:
        return runtime.resolve_cli(value)
    try:
        default = runtime.photocraft_path()
    except ValueError as error:
        print(error, file=sys.stderr)
        default = None
    if sys.stdin.isatty():
        hint = f" [{default}]" if default else ""
        value = input(f"PhotoCraft executable or install folder{hint}: ").strip()
        if value:
            return runtime.resolve_cli(value)
    if not default:
        raise ValueError('Pass --photocraft "path to executable or installation folder".')
    return default


def probe(cli, families, extra=None):
    """Use the renderer's JSON protocol, without granting access to project files."""
    requests = [{"id": 0, "method": "methods", "params": {}}]
    for i, family in enumerate(families, 1):
        requests.append({"id": i, "method": "engine.execute", "params": {
            "command": "type.fonts", "params": {"family": family}}})
    try:
        with tempfile.TemporaryDirectory() as work:
            result = subprocess.run([cli, "serve"], timeout=30, encoding="utf-8", capture_output=True,
                                    env=runtime.font_environment(work, extra),
                                    input="".join(json.dumps(r) + "\n" for r in requests))
        replies = [json.loads(line) for line in result.stdout.splitlines()]
    except subprocess.TimeoutExpired as error:
        raise ValueError("PhotoCraft did not respond within 30 seconds.") from error
    except ValueError as error:
        raise ValueError("Invalid response. Select the PhotoCraft command-line executable.") from error
    if (result.returncode or len(replies) != len(requests)
            or any(not isinstance(r, dict) or r.get("id") != i or not r.get("ok")
                   for i, r in enumerate(replies))):
        raise ValueError("PhotoCraft headless check failed. " + result.stderr.strip()[:300])
    methods = replies[0].get("result")
    if not isinstance(methods, list) or not {"engine.execute", "doc.open", "batch", "doc.save"}.issubset(methods):
        raise ValueError("This executable does not support the required PhotoCraft commands.")
    missing = []
    for family, reply in zip(families, replies[1:]):
        data = reply.get("result")
        if not isinstance(data, dict) or not isinstance(data.get("faces"), list):
            raise ValueError("PhotoCraft could not list font faces.")
        names = {face.get("postscriptName") for face in data["faces"] if isinstance(face, dict)}
        missing.extend(sorted(families[family] - names))
    return missing


def configure(cli, font_dir, download=False):
    try:
        import numpy  # noqa: F401
        from proxy_photocraft import GUIDE_FONT_FACES
    except ImportError as error:
        raise ValueError(f"{error}. Run python -m pip install -r requirements.txt and retry.") from error
    config = {"photocraft": cli}
    if font_dir:
        folder = Path(font_dir).expanduser().resolve()
        if not folder.is_dir():
            raise ValueError(f"Font folder does not exist: {folder}")
        config["font_dir"] = str(folder)
    missing = probe(cli, GUIDE_FONT_FACES, config.get("font_dir"))
    available = [name for name in missing if name in PACK_FACES]
    if available:
        if download is None and sys.stdin.isatty():
            print("Available from Pokémon Aaah!: " + ", ".join(available))
            answer = input("Download the 71.3 MiB pack for fonts you are licensed to use? [Y/n] ")
            download = answer.strip().lower() in ("", "y", "yes")
        if download:
            download_fonts(available)
            missing = probe(cli, GUIDE_FONT_FACES, config.get("font_dir"))
    if missing:
        raise ValueError("Add licensed copies to fonts/ or install these faces, then retry: " + ", ".join(missing))
    fonts = runtime.find_fonts(runtime.font_dirs(config.get("font_dir")))
    absent = [" ".join(pair) for key, pair in runtime.METRICS.items() if key not in fonts]
    if absent:
        raise ValueError("Cannot locate font files for " + ", ".join(absent) + ". Pass --font-dir PATH.")
    with tempfile.TemporaryDirectory(dir=runtime.CONFIG.parent) as tmp:
        pending = Path(tmp) / "settings.json"
        pending.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        pending.replace(runtime.CONFIG)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--photocraft", help="CLI, Windows desktop executable, or installation folder")
    parser.add_argument("--font-dir", help="additional directory of local font files")
    parser.add_argument("--download-fonts", action=argparse.BooleanOptionalAction, default=None,
                        help="fetch missing compatible faces from Pokémon Aaah! (default: ask interactively)")
    args = parser.parse_args()
    try:
        cli = choose_cli(args.photocraft)
        configure(cli, args.font_dir, args.download_fonts)
    except (OSError, ValueError, EOFError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Setup failed: {error}\n")
    print(f"PhotoCraft verified: {cli}\nSaved {runtime.CONFIG}")


if __name__ == "__main__":
    main()
