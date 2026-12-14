import type { Card } from "./render";
import { hasSyntax } from "./query";

export function filters(
  cards: Card[],
  update: () => void,
  byName: () => Card[],
) {
  const panel = document.querySelector<HTMLFormElement>("#filters")!;
  const toggle = document.querySelector<HTMLButtonElement>("#advanced")!;
  const box = document.querySelector<HTMLInputElement>("#search")!;
  const fields = panel.querySelector("#fields")!;
  const show = panel.querySelector<HTMLButtonElement>("#show")!;
  const results = document.querySelector("#results")!;
  const finder = box.parentElement!;
  const placeholder = box.placeholder;
  const unique = (values: string[]) => [...new Set(values)].sort();
  const types = unique(cards.flatMap((c) => c.facts.types ?? []));
  const sets = new Map(cards.map((c) => [c.code, c.set]));
  function field(name: string, label: string, input: HTMLElement) {
    const wrap = document.createElement("div");
    const caption = document.createElement("label");
    input.id = caption.htmlFor = "filter-" + name;
    caption.textContent = label;
    wrap.append(caption);
    fields.append(wrap);
    const control = document.createElement("span");
    wrap.append(control);
    return control;
  }
  function select(name: string, label: string, options: string[]) {
    const el = document.createElement("select");
    el.name = name;
    el.add(new Option("Any", ""));
    for (const value of options) {
      const text =
        name === "set"
          ? value + " · " + sets.get(value)
          : value === "Pokemon"
            ? "Pokémon"
            : value;
      el.add(new Option(text, value));
    }
    field(name, label, el).append(el);
  }
  function input(name: string, label: string, options?: string[]) {
    const el = document.createElement("input");
    el.name = name;
    el.autocomplete = "off";
    const wrap = field(name, label, el);
    wrap.append(el);
    if (options) {
      const list = document.createElement("datalist");
      list.id = name + "-choices";
      for (const value of unique(options))
        list.append(new Option(value, value));
      el.setAttribute("list", list.id);
      wrap.append(list);
    }
  }
  function number(name: string, label: string) {
    const op = document.createElement("select");
    op.name = name + "Op";
    op.setAttribute("aria-label", label + " comparison");
    for (const sign of ["=", ">=", "<=", ">", "<"])
      op.add(new Option(sign, sign));
    const el = document.createElement("input");
    el.type = "number";
    el.min = "0";
    el.name = name;
    field(name, label, el).append(op, el);
  }

  select("category", "Category", ["Pokemon", "Trainer", "Energy"]);
  select("type", "Type", types);
  select("stage", "Stage", ["Basic", "Stage 1", "Stage 2"]);
  select("is", "Subtype", [
    "ex",
    "Star",
    ...unique(cards.flatMap((c) => c.facts.subtypes)).filter(
      (x) => !["ex", "Star", "Stage 1", "Stage 2"].includes(x),
    ),
  ]);
  select("set", "Set", [...sets.keys()]);
  select(
    "rarity",
    "Rarity",
    unique(cards.flatMap((c) => c.facts.rarity ?? [])),
  );
  select("has", "Ability", ["Poké-Power", "Poké-Body"]);
  input(
    "artist",
    "Artist",
    cards.flatMap((c) => c.facts.artist ?? []),
  );
  number("hp", "HP");
  number("retreat", "Retreat");
  select("weak", "Weakness", types);
  select("resist", "Resistance", types);
  input("text", "Effect text");
  input("move", "Attack or ability");
  input(
    "ref",
    "References",
    cards.flatMap((c) => c.facts.ref ?? []),
  );
  input(
    "evolves",
    "Evolves from",
    cards.flatMap((c) => c.facts.evolves ?? []),
  );

  function terms() {
    if (panel.hidden) return "";
    const data = new FormData(panel);
    const parts: string[] = [];
    data.forEach((entry, name) => {
      const value = String(entry).trim();
      if (!value || name.endsWith("Op")) return;
      const op = data.get(name + "Op") ?? ":";
      parts.push(
        name + op + (/[\s()]/.test(value) ? '"' + value + '"' : value),
      );
    });
    return parts.join(" ");
  }
  function expand(open: boolean) {
    panel.hidden = !open;
    toggle.setAttribute("aria-expanded", String(open));
    box.placeholder = open ? "Name or query" : placeholder;
    (open ? document.querySelector("#advanced-results")! : finder).append(
      results,
    );
    update();
  }
  toggle.disabled = false;
  toggle.onclick = () => expand(panel.hidden);
  panel.oninput = update;
  panel.onreset = () => {
    box.value = "";
    queueMicrotask(update);
  };
  panel.onsubmit = (e) => {
    e.preventDefault();
    box.focus();
    update();
    results.scrollIntoView({ block: "nearest" });
  };
  panel.querySelector<HTMLButtonElement>("#syntax")!.onclick = () => {
    const base = box.value.trim();
    const extra = terms();
    let expression = base;
    if (base && extra) {
      if (hasSyntax(base)) expression = "(" + base + ")";
      else {
        const matches = byName();
        expression =
          matches.length === 1 ? matches[0].id : 'name:"' + base + '"';
      }
    }
    panel.reset();
    box.value = [expression, extra].filter(Boolean).join(" ");
    box.focus();
    update();
  };
  return {
    terms,
    open: () => !panel.hidden,
    count(n: number) {
      show.textContent =
        "Show " +
        n.toLocaleString("en-US") +
        (n === 1 ? " result" : " results");
    },
  };
}
