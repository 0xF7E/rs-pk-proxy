"""Stage the installed guide fonts for the static browser build."""

import shutil

from fontTools.ttLib import TTFont
from proxy import ASSETS, ROOT

OUT = ROOT / "web/public/fonts"


def stage():
    OUT.mkdir(exist_ok=True, parents=True)
    for name in (
        "FuturaBT-BookItalic.ttf",
        "GillSans-CondensedBold.ttf",
        "FuturaBT-Heavy.ttf",
        "GillSans.ttf",
        "GillSans-Italic.ttf",
        "GillSans-Bold.ttf",
        "GillSans-BoldItalic.ttf",
        "FuturaBT-Medium.ttf",
        "FuturaBT-MediumItalic.ttf",
        "FrutigerLTStd-Black.otf",
    ):
        bundled = ASSETS / "fonts" / name
        shutil.copyfile(
            bundled if bundled.exists() else ROOT / "fonts" / name, OUT / name
        )
    # This legacy face marks its Windows cmap as language 1. Browser font
    # sanitizers require zero on non-Macintosh subtables. Preserve outlines.
    with TTFont(ROOT / "fonts/Futura-Bold.ttf", recalcTimestamp=False) as font:
        for table in font["cmap"].tables:
            if table.platformID != 1:
                table.language = 0
        font.save(OUT / "Futura-Bold.ttf")


if __name__ == "__main__":
    stage()
