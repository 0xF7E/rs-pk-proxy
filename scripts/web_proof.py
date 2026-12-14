"""Render alternate PhotoCraft references where the desktop defaults to bundled art."""
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from proxy import ROOT
from web_crops import REVIEWED


def main():
    out = ROOT / "web/dist-test/photocraft"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        for cid, box in REVIEWED.items():
            if cid == "ex8-107":
                # Keep the independent desktop overhang reference.
                continue
            art = Path(work) / f"{cid}.png"
            with Image.open(ROOT / f"images/scans/{cid}.webp") as scan:
                scan.convert("RGB").crop(box).save(art)
            subprocess.run([
                sys.executable, str(ROOT / "scripts/proxy.py"), cid,
                "--require-measured-body", "--art", str(art),
                "-o", str(out / f"{cid}-600dpi.png"), "--force",
            ], check=True)


if __name__ == "__main__":
    main()
