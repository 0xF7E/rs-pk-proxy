"""Populate missing raw illustration crops for the browser build (once per shared image)."""

from concurrent.futures import ThreadPoolExecutor

from deck import IMAGES, image_id, prepare
from proxy import ASSETS, PORTRAITS, ROOT
from proxy_photocraft import holon_rule
from proxy_stars import MASKS, scan_path
from web_catalogue import records

SOURCES = ROOT / "images/web-sources"


def fetch_item(row):
    cid = row["id"]
    try:
        item = prepare(
            {
                "name": row["name"],
                "number": row["number"],
                "set": cid.split("-")[0],
                "count": 1,
            },
            SOURCES,
        )
        if item["id"] != cid:
            raise ValueError(f"expected {cid}, got {item['id']}")
    except (OSError, ValueError) as error:
        return cid, str(error)


def main():
    SOURCES.mkdir(exist_ok=True, parents=True)
    for folder in ("raw", "scans"):
        (IMAGES / folder).mkdir(exist_ok=True, parents=True)
    missing = {}
    for row, card, _ in records():
        cid = row["id"]
        if row.get("unsupported") or cid == "ex10-?":
            continue
        key = image_id(cid)
        if cid in MASKS:
            if not scan_path(cid).exists():
                missing.setdefault(key, [row])
            continue
        if card["category"] == "Energy":
            # Shared art can still have different sampled panel and band colours.
            if not (ASSETS / "reference" / (cid + ".webp")).exists() and not any(
                (IMAGES / "scans" / (cid + ext)).exists() for ext in (".webp", ".png")
            ):
                missing.setdefault(key, []).append(row)
            continue
        files = [key + ".png"]
        if card.get("evolvesFrom") and card["evolvesFrom"] not in PORTRAITS:
            files.append(key + "-portrait.png")
        if holon_rule(card):
            files.append(key + "-symbol.png")
        if any(not (IMAGES / "raw" / name).exists() for name in files):
            missing.setdefault(key, [row])

    # Never let two workers write the same shared crop concurrently.
    def fetch_group(rows):
        for row in rows:
            error = fetch_item(row)
            if error:
                print(*error, flush=True)

    print("Missing crop groups:", len(missing), flush=True)
    with ThreadPoolExecutor(max_workers=6) as pool:
        for i, _ in enumerate(pool.map(fetch_group, missing.values()), 1):
            if i % 25 == 0:
                print(i, "of", len(missing), flush=True)


if __name__ == "__main__":
    main()
