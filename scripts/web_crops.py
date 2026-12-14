"""Measure source rectangles once for the browser. No scans are shipped."""
import json
from concurrent.futures import ProcessPoolExecutor

from PIL import Image

import proxy_energy as energy
from deck import ART_BOX, IMAGES, frame_registration
from proxy import ROOT
from proxy_stars import MASKS

OUTPUT = ROOT / "data/web-crops.json"


# Windows checked against the hand-cropped originals, in the coordinates
# of the English TCGdex scans. The normal registration fits the frame but
# these illustrations have their own spacing inside the frame.
REVIEWED = {
    "ex8-107": (43, 78, 557, 389),
    "ex12-83": (46, 77, 550, 384),
    "ex7-15": (52, 76, 548, 383),
    **{f"ex12-{n}": (60, 79, 540, 375) for n in (48, 49, 52, 53, 59, 65)},
    **{cid: (61, 125, 540, 398) for cid in (
        "ex5-84", "ex7-84", "ex7-87", "ex7-89", "ex8-92", "ex9-84", "ex12-79",
    )},
}


def save(result):
    for cid, box in REVIEWED.items():
        if result[cid][:2] != [600, 825]:
            raise ValueError(f"{cid} needs a new crop for this scan resolution")
        result[cid] = [600, 825, *box]
    rows = (f'  "{key}": {json.dumps(value)}' for key, value in result.items())
    OUTPUT.write_text("{\n" + ",\n".join(rows) + "\n}\n")


def measure(item):
    cid, kind = item
    path = IMAGES / "scans" / (cid + ".webp")
    if not path.exists():
        path = path.with_suffix(".png")
    with Image.open(path) as source:
        scan = source.convert("RGB")
    if cid in MASKS:
        box = MASKS[cid][0]
    elif cid in REVIEWED:
        box = REVIEWED[cid]
    else:
        if kind in ("Basic", "Special"):
            sx, sy, tx, ty = energy.register_scan(scan)
            rect = energy.BASIC_ART_BOX if kind == "Basic" else energy.ENERGY_ART_BOX
        else:
            sx, sy, tx, ty = frame_registration(scan, kind, cid)
            rect = ART_BOX[kind]
        l, t, r, b = rect
        box = ((l-tx)/sx, (t-ty)/sy, (r-tx)/sx, (b-ty)/sy)
    return cid, [*scan.size, *(round(v, 3) for v in box)]


def main():
    from web_catalogue import records
    jobs = []
    for row, card, entry in records():
        if row.get("unsupported") or card["id"] == "ex10-?":
            continue
        kind = card["category"]
        if kind == "Energy":
            kind = energy.energy_kind(card, entry)
        jobs.append((card["id"], kind))
    with ProcessPoolExecutor(max_workers=8) as pool:
        result = {}
        for cid, crop in pool.map(measure, jobs):
            result[cid] = crop
            if len(result) % 50 == 0:
                print(len(result), cid, flush=True)
        save(result)


if __name__ == "__main__":
    main()
