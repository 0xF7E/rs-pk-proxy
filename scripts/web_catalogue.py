"""One exact-printing eligibility check for static builds and source acquisition."""

from proxy import CACHE, ROOT, read_json
from proxy_energy import energy_kind
from proxy_photocraft import template_variant, trainer_kind

DETAILS = read_json(ROOT / "data/print-details.json")
MEASURED = read_json(ROOT / "data/print-measurements.json")


def records():
    for entry in read_json(CACHE / "index.json")["sets"]:
        for card in read_json(CACHE / entry["file"])["cards"]:
            cid = card["id"]
            row = {
                "id": cid,
                "name": card["name"],
                "number": card["number"],
                "code": entry.get("code") or entry["id"],
                "set": entry["name"],
            }
            try:
                if card["category"] == "Pokemon":
                    template_variant(card, entry)
                elif card["category"] == "Trainer":
                    trainer_kind(card, entry, DETAILS.get(cid, {}))
                elif card["category"] == "Energy":
                    kind = energy_kind(card, entry)
                    if kind == "Basic" and card.get("rarity") == "Rare Holo":
                        raise ValueError("No exact holo Basic Energy layout")
                else:
                    raise ValueError("No layout")
            except ValueError:
                row["unsupported"] = True
            yield row, card, entry
