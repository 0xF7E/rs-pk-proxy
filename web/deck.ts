import type { Card } from "./render";
export const label = (c: Card) => c.name + " " + c.code + " " + c.number;
export type Deck = Map<Card, number>;
export const lines = (deck: Deck) =>
  Array.from(deck, ([c, n]) => n + " " + label(c)).join("\n");

function normalize(s: string) {
  return s
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/gold[ -]*star/g, "star")
    .replace(/[★☆]/g, "star")
    .replace(/’/g, "'")
    .replace(/[()]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function parse(
  text: string,
  catalog: Card[],
  existing: Deck = new Map(),
): Deck {
  const deck = new Map(existing);
  let imported = false;
  for (const [i, raw] of text.split(/\r?\n/).entries()) {
    const line = raw.trim();
    if (
      !line ||
      /^#|^(pokémon|pokemon|trainers?|energy|total cards):?\s*\d*$/i.test(line)
    )
      continue;
    const match = line.match(/^(\d+)\s*x?\s+(.+)$/i);
    const name = normalize(match?.[2] ?? line);
    const card = catalog.find((c) => {
      const set = c.code.replace(/^pop([1-5])$/i, "P$1");
      return [
        c.id,
        label(c),
        c.name + " " + set + " " + c.number,
        c.name + " " + c.id.replace("-", " "),
      ].some((s) => normalize(s) === name);
    });
    if (!card || card.unsupported)
      throw Error("Unsupported card on line " + (i + 1) + " — " + line);
    const qty = match ? Number(match[1]) : 1;
    const total = (deck.get(card) ?? 0) + qty;
    if (!qty || total > 99)
      throw Error("Use 1–99 copies of " + label(card) + ".");
    imported = true;
    deck.set(card, total);
  }
  if (!imported) throw Error("Enter at least one card.");
  return deck;
}
