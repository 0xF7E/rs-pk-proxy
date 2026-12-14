#!/usr/bin/env python3
"""Build data/shared-art.json: printings that share one drawing.

    python3 scripts/shared_art.py

Candidates are cards whose catalogue entries match except `id`, `number`, `rarity`,
and `availability`. Matching text does not prove matching art. The data below holds
what was checked against the scans on 2026-12-01 (see research/reprint-art.md).
Add to it only after viewing the scans.
"""

import glob
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "shared-art.json"
IGNORED = {"id", "number", "rarity", "availability"}

# Candidate groups with a different drawing per printing. One member ID names the group.
DIFFERENT_ART = {
    "ex1-104": "Grass Energy", "ex1-108": "Fire Energy", "ex1-106": "Water Energy",
    "ex1-109": "Lightning Energy", "ex1-107": "Psychic Energy", "ex1-105": "Fighting Energy",
    "ex7-94": "Dark Metal Energy",
    "ex5-29": "Beldum", "ex14-49": "Charmander δ", "ex14-30": "Charmeleon δ",
    "ex1-27": "Combusken", "ex13-5": "Deoxys δ", "ex1-31": "Grovyle",
    "ex10-104": "Ho-Oh ex", "ex1-40": "Marshtomp", "ex5-21": "Metang",
    "ex1-60": "Mudkip", "ex12-93": "Pikachu δ", "ex1-73": "Torchic",
    "ex1-76": "Treecko", "ex14-68": "Treecko δ", "ex10-17": "Typhlosion",
}

# Candidate groups that split: each list is one shared drawing. Other members stay alone.
SPLIT = {
    "Rare Candy": [["ex2-88", "ex9-83"], ["ex13-90", "pop5-7"]],
    "Double Rainbow Energy": [["ex14-88", "pop5-4"]],
}

NOTE = ("Printings in one group share one drawing, checked against scans on 2026-12-01; "
        "see research/reprint-art.md. The first ID in a group names the image files in images/.")


def load():
    cards, order = {}, {}
    for path in sorted(glob.glob(str(ROOT / "data" / "rs-pk" / "sets" / "*.json"))):
        data = json.load(open(path, encoding="utf-8"))
        for card in data["cards"]:
            cards[card["id"]] = card
            order[card["id"]] = (data["set"]["releaseDate"], len(order))
    return cards, order


def build():
    cards, order = load()
    candidates = {}
    for cid, card in cards.items():
        key = json.dumps({k: v for k, v in card.items() if k not in IGNORED}, sort_keys=True)
        candidates.setdefault(key, []).append(cid)
    candidates = [ids for ids in candidates.values() if len(ids) > 1]
    where = {cid: ids for ids in candidates for cid in ids}
    groups = []
    for ids in candidates:
        name = cards[ids[0]]["name"]
        if any(cid in DIFFERENT_ART for cid in ids):
            continue
        if name in SPLIT:
            for part in SPLIT[name]:
                assert set(part) <= set(ids), part
                groups.append((name, part))
        else:
            groups.append((name, ids))
    for cid in DIFFERENT_ART:
        assert cid in where, f"{cid} is in no candidate group"
    out = []
    for name, ids in groups:
        ids = sorted(ids, key=order.get)
        out.append({"name": name, "ids": ids})
    out.sort(key=lambda g: order[g["ids"][0]])
    return {"note": NOTE, "groups": out}, len(candidates)


def main():
    data, candidates = build()
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{candidates} candidate groups -> {len(data['groups'])} shared-art groups in {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
