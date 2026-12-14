"""Cache missing set symbols once, using the CLI's source."""

from proxy import CACHE, ROOT, read_json, set_symbol
from web_catalogue import records

OUT = ROOT / "images/web-sources"


def symbols():
    wanted = {
        r["id"].split("-")[0] for r, _, _ in records() if not r.get("unsupported")
    }
    for entry in read_json(CACHE / "index.json")["sets"]:
        if entry["id"] not in wanted:
            continue
        folder = OUT / entry["id"]
        folder.mkdir(exist_ok=True, parents=True)
        if not (folder / "set-symbol.png").exists():
            try:
                print(entry["id"], set_symbol(entry, folder), flush=True)
            except ValueError as error:
                print(error, flush=True)


if __name__ == "__main__":
    symbols()
