import { filters } from "./filters";
import { hasSyntax, query } from "./query";
import type { Card } from "./render";

const normalize = (value: string) =>
  value
    .toLowerCase()
    .replace(/gold[ -]*star/g, "star")
    .replace(/[★☆]/g, "star")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9!?]/g, "");

export function search(cards: Card[], choose: (card: Card) => void) {
  const box = document.querySelector<HTMLInputElement>("#search")!;
  const results = document.getElementById("results")!;
  const index = cards.map((card) => {
    const code = normalize(card.code + card.number);
    const name = normalize(card.name);
    return {
      card,
      name,
      code,
      id: normalize(card.id),
      full: name + code,
      set: normalize(card.set + card.number),
    };
  });
  const advanced = filters(cards, update, byName);
  let active = -1;
  let matches: Card[] = [];
  function close() {
    results.hidden = true;
    box.setAttribute("aria-expanded", "false");
    box.removeAttribute("aria-activedescendant");
    active = -1;
  }
  function pick(card: Card) {
    close();
    if (!advanced.open() && !hasSyntax(box.value)) box.value = "";
    box.blur();
    choose(card);
  }
  function byName() {
    const q = normalize(
      box.value.replace(/^\s*\d+x?\s+(?=.+\s+\w+\s+\w+$)/i, ""),
    );
    if (!q) return [];
    // Keep the separator in catalogue IDs. ex1-23 and ex12-3 are distinct.
    const raw = box.value.trim().toLowerCase();
    const direct = index.filter((row) => row.card.id.toLowerCase() === raw);
    const exact = direct.length
      ? direct
      : index.filter((row) =>
          [row.full, row.code, row.id, row.set, row.name + row.id].includes(q),
        );
    const named = index.filter((row) => row.name === q);
    const sorted = exact.length
      ? exact
      : [
          ...named,
          ...index.filter(
            (row) =>
              row.name !== q &&
              (row.name.startsWith(q) ||
                row.code.startsWith(q) ||
                row.id.startsWith(q)),
          ),
          ...index.filter(
            (row) =>
              !row.name.startsWith(q) &&
              !row.code.startsWith(q) &&
              !row.id.startsWith(q) &&
              (row.name.includes(q) ||
                row.full.includes(q) ||
                row.set.includes(q)),
          ),
        ];
    return sorted.map((r) => r.card);
  }

  function update() {
    close();
    const raw = box.value.trim();
    const extra = advanced.terms();
    let message = "No matching printing";
    try {
      matches = !raw
        ? cards
        : hasSyntax(raw)
          ? cards.filter(query(raw))
          : byName();
      if (extra) matches = matches.filter(query(extra));
    } catch (error) {
      matches = [];
      message = (error as Error).message;
    }
    advanced.count(matches.length);
    if (!raw && !extra && !advanced.open()) return;
    results.replaceChildren();
    results.scrollTop = 0;
    if (!matches.length) {
      const empty = document.createElement("span");
      empty.id = "none";
      empty.textContent = message;
      results.append(empty);
    } else appendBatch();
    results.hidden = false;
    box.setAttribute("aria-expanded", "true");
  }
  function appendBatch() {
    const start = results.childElementCount;
    for (let i = start; i < Math.min(start + 60, matches.length); i++) {
      const card = matches[i];
      const row = document.createElement("div");
      row.id = "match-" + i;
      row.setAttribute("role", "option");
      row.setAttribute("aria-disabled", String(!!card.unsupported));
      const name = document.createElement("span");
      name.textContent = card.name;
      const set = document.createElement("small");
      set.textContent = card.set;
      name.append(set);
      const code = document.createElement("span");
      code.textContent = card.code + " " + card.number;
      const kind = document.createElement("small");
      if (card.unsupported) {
        kind.textContent = "Unsupported";
        code.append(kind);
      } else {
        const img = new Image();
        img.alt = "";
        img.loading = "lazy";
        img.src = "library/" + card.thumb + ".webp";
        row.append(img);
      }
      row.append(name, code);
      if (!card.unsupported) row.onclick = () => pick(card);
      results.append(row);
    }
  }
  results.onscroll = () => {
    if (results.scrollTop + results.clientHeight >= results.scrollHeight - 150)
      appendBatch();
  };
  box.disabled = false;
  box.oninput = update;
  box.onfocus = update;
  box.onkeydown = (e) => {
    if (e.key === "Escape") {
      close();
      return;
    }
    if (results.hidden) return;
    if (e.key === "Enter") {
      e.preventDefault();
      if (active < 0) return;
      const card = matches[active];
      if (card && !card.unsupported) pick(card);
    }
    if (["ArrowUp", "ArrowDown"].includes(e.key) && matches.length) {
      e.preventDefault();
      if (active >= 0)
        results.children[active].removeAttribute("aria-selected");
      active =
        e.key === "ArrowDown"
          ? (active + 1) % matches.length
          : active <= 0
            ? matches.length - 1
            : active - 1;
      while (active >= results.childElementCount) appendBatch();
      const row = results.children[active];
      row.setAttribute("aria-selected", "true");
      box.setAttribute("aria-activedescendant", row.id);
      row.scrollIntoView({ block: "nearest" });
    }
  };
  document.addEventListener("pointerdown", (e) => {
    if (
      !(e.target as Element).closest(
        ".finder, #filters, #advanced-results, #advanced",
      )
    )
      close();
  });
  box.onblur = () => {
    window.setTimeout(() => {
      if (!advanced.open() && document.activeElement !== box) close();
    }, 180);
  };
}
