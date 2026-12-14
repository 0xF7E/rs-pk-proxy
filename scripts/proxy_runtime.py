"""Local machine settings shared by setup, the renderer and proof tools."""

import functools
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / ".pokemonproxy.json"
FONT_EXTENSIONS = {".ttf", ".otf", ".ttc", ".otc"}


def settings():
    try:
        data = json.loads(CONFIG.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise ValueError(f"Cannot read {CONFIG}. Run setup.py again.") from error
    if not isinstance(data, dict) or not all(isinstance(data.get(k, ""), str) for k in ("photocraft", "font_dir")):
        raise ValueError(f"Invalid {CONFIG}. Run setup.py again.")
    return data


def resolve_cli(value):
    """Accept an installation folder, the Windows desktop executable, or the CLI."""
    raw = os.path.expandvars(str(value).strip().strip('"').strip("'"))
    if not raw:
        raise ValueError("Choose a PhotoCraft installation or CLI executable.")
    path = Path(raw).expanduser()
    if path.name.lower() in ("photocraft.exe", "photocraft") and not path.is_dir():
        path = path.with_name("photocraft-cli.exe" if path.suffix else "photocraft-cli")
    if path.is_dir():
        if path.suffix.lower() == ".app":
            raise ValueError("On macOS, download the separate PhotoCraft CLI and select its executable.")
        names = ("photocraft-cli.exe", "photocraft-cli")
        for name in (names if os.name == "nt" else reversed(names)):
            if (path / name).is_file():
                path = path / name
                break
    if not path.is_file() and len(path.parts) == 1:
        found = shutil.which(str(path))
        if found:
            path = Path(found)
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError(f"PhotoCraft CLI missing or not executable at {path}. Run setup.py again.")
    return str(path.resolve())


def installations():
    found = shutil.which("photocraft-cli")
    if found:
        yield Path(found)
    if sys.platform == "win32":
        for key in ("LOCALAPPDATA", "ProgramFiles", "ProgramFiles(x86)"):
            if os.environ.get(key):
                base = Path(os.environ[key])
                if key == "LOCALAPPDATA":
                    base /= "Programs"
                yield base / "ArtCraft/PhotoCraft/photocraft-cli.exe"
    elif sys.platform == "darwin":
        yield Path.home() / "Desktop/photocraft-cli-0.23.1-macos-universal/photocraft-cli"
    else:
        yield Path("/usr/bin/photocraft-cli")
        yield Path("/usr/local/bin/photocraft-cli")


def photocraft_path(explicit=None):
    selected = explicit or os.environ.get("PHOTOCRAFT_CLI") or settings().get("photocraft")
    if selected:
        return resolve_cli(selected)
    for path in installations():
        if path.is_file() and os.access(path, os.X_OK):
            return str(path.resolve())
    raise ValueError("PhotoCraft CLI not found. Run python setup.py or set PHOTOCRAFT_CLI.")


def local_fonts(extra):
    if extra:
        yield Path(extra)
    yield ROOT / "fonts"
    yield ROOT / "assets/fonts"


def font_dirs(extra=None):
    yield from local_fonts(extra)
    if sys.platform == "win32":
        yield Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
        if os.environ.get("LOCALAPPDATA"):
            yield Path(os.environ["LOCALAPPDATA"]) / "Microsoft/Windows/Fonts"
    elif sys.platform == "darwin":
        yield Path("/System/Library/Fonts/Supplemental")
        yield Path.home() / "Library/Fonts"
        yield Path("/Library/Fonts")
    else:
        yield Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share")) / "fonts"
        yield Path.home() / ".fonts"
        yield Path("/usr/local/share/fonts")
        yield Path("/usr/share/fonts")


# A collection's face order varies between distributions. Resolve by name,
# including standalone TTF/OTF files and collections with unfamiliar names.
METRICS = {"regular": ("Gill Sans", "Regular"), "italic": ("Gill Sans", "Italic"),
           "holon": ("Futura-Bold", "Regular")}


def font_files(folder):
    if folder.is_dir():
        yield from (p for p in folder.rglob("*") if p.suffix.lower() in FONT_EXTENSIONS and p.is_file())


def font_environment(work, extra):
    """Expose private faces through PhotoCraft 0.23.1's per-user font scan.

    Only the child sees the temporary home. Include the real per-user font
    location it replaces. Machine-wide font directories remain visible.
    """
    home = Path(work).resolve() / "font-home"
    if sys.platform == "win32":
        key, relative = "LOCALAPPDATA", "Microsoft/Windows/Fonts"
    elif sys.platform == "darwin":
        key, relative = "HOME", "Library/Fonts"
    else:
        key, relative = "XDG_DATA_HOME", "fonts"
    target = home / relative
    target.mkdir(parents=True, exist_ok=True)
    sources = list(local_fonts(extra))
    if os.environ.get(key):
        sources.append(Path(os.environ[key]) / relative)
    seen = set()
    for folder in sources:
        for path in sorted(font_files(folder)):
            path = path.resolve()
            if path in seen or home in path.parents or path.suffix.lower() not in FONT_EXTENSIONS:
                continue
            seen.add(path)
            dest = target / f"{len(seen)}{path.suffix}"
            try:
                dest.symlink_to(path)
            except OSError:
                # Windows commonly requires developer mode for symlinks.
                try:
                    os.link(path, dest)
                except OSError:
                    shutil.copyfile(path, dest)
    return {**os.environ, key: str(home)}


def find_fonts(directories):
    from PIL import ImageFont

    wanted = {pair: key for key, pair in METRICS.items()}
    found = {}
    for folder in directories:
        paths = font_files(folder)
        for path in sorted(paths, key=lambda p: (not p.name.lower().startswith(("gill", "futur")), str(p))):
            index = 0
            while True:
                try:
                    face = ImageFont.truetype(str(path), 16, index=index)
                except OSError:
                    break
                key = wanted.get(face.getname())
                if key:
                    found.setdefault(key, (str(path), index))
                if len(found) == len(wanted):
                    return found
                if path.suffix.lower() not in (".ttc", ".otc"):
                    break
                index += 1
    return found


@functools.lru_cache(maxsize=1)
def layout_fonts():
    return find_fonts(font_dirs(settings().get("font_dir")))


def font_source(key):
    source = layout_fonts().get(key)
    if source is None:
        raise ValueError(f"Missing {' '.join(METRICS[key])}. Run setup.py --font-dir PATH.")
    return source
