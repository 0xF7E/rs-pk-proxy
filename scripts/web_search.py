"""Static facts for browser filters. Match printed names, not arbitrary substrings."""
import re

from web_catalogue import records


def printed_name(name):
    # Rules text spells out Star and omits the Delta Species frame mark.
    return name.replace(" ★", " Star").removesuffix(" δ").replace("’", "'")


def search_index():
    cards = [c for _, c, _ in records()]
    names = {printed_name(c["name"]) for c in cards}
    # Longest first so "Dark Dragonite" doesn't also name "Dragonite".
    # Keep case to avoid matching common words. Switch is a game action.
    names.discard("Switch")
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(
        re.escape(name) for name in sorted(names, key=lambda n: (-len(n), n))
    ) + r")(?!\w)")
    index = {}
    for card in cards:
        moves = card.get("attacks", []) + card.get("abilities", [])
        effects = [m["text"] for m in moves if m.get("text")] + card.get("rules", [])
        refs = {name for text in effects for name in pattern.findall(text.replace("’", "'"))}
        refs.discard(printed_name(card["name"]))
        facts = {
            "category": card["category"],
            "subtypes": card["subtypes"],
            "types": card.get("types"),
            "hp": card.get("hp"),
            "retreat": card.get("retreatCost"),
            "weak": [w["type"] for w in card.get("weaknesses", [])],
            "resist": [w["type"] for w in card.get("resistances", [])],
            "has": [a["type"] for a in card.get("abilities", [])],
            "evolves": card.get("evolvesFrom"),
            "artist": card.get("artist"),
            "rarity": card.get("rarity"),
            "ref": sorted(refs),
            "text": "\n".join(effects),
            "move": [m["name"] for m in moves],
        }
        index[card["id"]] = {k: v for k, v in facts.items() if v or v == 0}
    return index
