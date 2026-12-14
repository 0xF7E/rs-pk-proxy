"""Build the static catalogue once and stage licensed fonts on every local build."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import web_compile
from web_catalogue import records
import web_fonts
import web_sources
import web_symbols
from proxy_stars import MASK_FILE
from web_pokemon import PUBLIC, dark_cards


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--templates",
        action="store_true",
        help="Re-extract PSD components with PhotoCraft",
    )
    parser.add_argument(
        "--ensure", action="store_true", help="Reuse an existing complete catalogue"
    )
    args = parser.parse_args()
    web_fonts.stage()
    index = PUBLIC / "library/index.json"
    refresh_calibrated = False
    if args.ensure and not args.templates and index.exists():
        cards = json.loads(index.read_text())
        expected = [(r["id"], bool(r.get("unsupported"))) for r, _, _ in records()]
        if [(c["id"], bool(c.get("unsupported"))) for c in cards] == expected:
            measurements = PUBLIC.parents[1] / "data/print-measurements.json"
            if max(MASK_FILE.stat().st_mtime, measurements.stat().st_mtime) <= index.stat().st_mtime:
                return
            refresh_calibrated = True
    if args.templates:
        for name in ("web_layers.py", "web_pokemon.py"):
            subprocess.run([sys.executable, Path(__file__).with_name(name)], check=True)
    web_sources.main()
    web_symbols.symbols()
    if args.templates or not (PUBLIC / "cards/index.json").exists():
        (PUBLIC / "cards").mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory() as folder:
            cards = dark_cards(Path(folder))
            (PUBLIC / "cards/index.json").write_text(
                json.dumps(cards, separators=(",", ":"))
            )
    web_compile.compile_catalogue(resume=refresh_calibrated)


if __name__ == "__main__":
    main()
