import { parse, lines, label } from "./deck";
import { search } from "./search";
import { zipSync } from "fflate";
import { render, png, type Card } from "./render";

const el = (id: string) => document.getElementById(id)!;
const button = (id: string) => el(id) as HTMLButtonElement;
const preview = document.querySelector("canvas")!;
const dialog = document.querySelector("dialog")!;
const input = document.querySelector("textarea")!;
const file = el("file") as HTMLInputElement;
const section = document.querySelector("section")!;
let catalog: Card[] = [];
let deck = new Map<Card, number>();
let current: Card;
let revision = 0;
const uploads = new Map<Card, File>();
const storageKey = "proxy-studio-deck";
let timeout: number;
function notice(text: string) {
  clearTimeout(timeout);
  el("status").textContent = text;
  el("status").hidden = false;
  timeout = window.setTimeout(() => (el("status").hidden = true), 4000);
}

function summary() {
  const n = [...deck.values()].reduce((a, b) => a + b, 0);
  el("count").textContent =
    n +
    " card" +
    (n === 1 ? "" : "s") +
    (n ? " · " + deck.size + " unique" : "");
  el("clear").hidden = !n;
  el("empty").hidden = !!n;
  button("zip").hidden = !n;
  button("zip").disabled = exporting || !n;
  try {
    localStorage.setItem(storageKey, lines(deck));
  } catch {
    /* Storage is optional. */
  }
}

function list(preferred?: Card) {
  el("list").replaceChildren();
  for (const [card, n] of deck) {
    const row = document.createElement("div");
    row.className = "row";
    row.innerHTML = `<button class="pick"><img src="library/${card.thumb}.webp" alt=""><span>${card.name}<small>${card.code} · ${card.number}</small></span></button>
      <div class="step"><button aria-label="Decrease ${card.name}">−</button><span>${n}</span><button aria-label="Increase ${card.name}">+</button></div>`;
    const [pick, minus, plus] = row.querySelectorAll("button");
    pick.onclick = () => {
      void select(card);
      if (innerWidth <= 800) window.scrollTo(0, 0);
    };
    function update(value: number) {
      deck.set(card, value);
      minus.disabled = value === 1;
      plus.disabled = value === 99;
      row.querySelector(".step span")!.textContent = String(value);
      if (row.isConnected) summary();
    }
    minus.onclick = () => update(deck.get(card)! - 1);
    const remove = document.createElement("button");

    remove.setAttribute("aria-label", "Remove " + label(card));
    remove.textContent = "Remove";
    remove.onclick = () => {
      const index = [...deck.keys()].indexOf(card);
      deck.delete(card);
      list(
        current === card
          ? [...deck.keys()][Math.min(index, deck.size - 1)]
          : current,
      );
    };
    row.append(remove);
    plus.onclick = () => update(deck.get(card)! + 1);
    update(n);
    el("list").append(row);
  }
  summary();
  if (!deck.size) {
    section.hidden = true;
    ++revision;
    button("png").disabled = true;
    if (section.classList.contains("enlarged")) button("zoom").click();
    return;
  }
  void select(preferred ?? (deck.has(current) ? current : [...deck.keys()][0]));
}

async function select(card: Card, replacement?: File | null) {
  section.hidden = false;
  current = card;
  const token = ++revision;
  const index = [...deck.keys()].indexOf(card);
  el("selected").textContent = label(card);
  el("position").parentElement!.style.visibility =
    deck.size > 1 || (index < 0 && deck.size) ? "visible" : "hidden";
  el("position").textContent =
    index < 0 ? "Deck" : index + 1 + " / " + deck.size;
  button("prev").disabled = button("next").disabled =
    !deck.size || (index >= 0 && deck.size === 1);

  el("add").hidden = true;
  el("progress").hidden = false;
  el("progress").textContent = "Rendering…";
  el("progress").onclick = null;
  document.querySelectorAll(".row").forEach((row, i) => {
    row.classList.toggle("active", i === index);
    row
      .querySelector("button")!
      .setAttribute("aria-pressed", String(i === index));
  });
  button("png").disabled = button("art").disabled = true;

  el("reset").hidden = true;
  preview.style.visibility = "hidden";
  try {
    const canvas = await render(
      card,
      replacement === undefined
        ? uploads.get(card)
        : (replacement ?? undefined),
    );
    if (token !== revision) return;
    if (replacement) uploads.set(card, replacement);
    if (replacement === null) uploads.delete(card);
    const ctx = preview.getContext("2d")!;
    ctx.clearRect(0, 0, preview.width, preview.height);
    ctx.drawImage(canvas, 0, 0);
    preview.setAttribute("aria-label", label(card));
    preview.style.visibility = "visible";
    el("progress").hidden = true;
    el("add").hidden = index >= 0;
    button("png").disabled = button("art").disabled = false;

    el("reset").hidden = !uploads.has(card);
  } catch {
    if (token !== revision) return;
    if (replacement) {
      notice("Cannot read this image. Try PNG, JPEG or WebP.");
      void select(card);
    } else {
      el("progress").textContent = "Could not render " + label(card) + ". ";
      const retry = document.createElement("button");
      retry.textContent = "Retry";
      retry.onclick = () => select(card);
      el("progress").append(retry);
    }
  }
}
button("add").onclick = () => {
  deck.set(current, 1);
  list(current);
  if (innerWidth > 800) el("list").scrollTop = el("list").scrollHeight;
};
function step(delta: number) {
  if (!deck.size) return;
  const cards = [...deck.keys()];
  const i = cards.indexOf(current);
  select(
    cards[
      i < 0
        ? delta === 1
          ? 0
          : cards.length - 1
        : (i + delta + cards.length) % cards.length
    ],
  );
}
button("prev").onclick = () => step(-1);
button("next").onclick = () => step(1);
button("zoom").onclick = () => {
  const enlarged = document
    .querySelector("section")!
    .classList.toggle("enlarged");
  el("zoom").setAttribute("aria-pressed", String(enlarged));
  el("zoom").setAttribute(
    "aria-label",
    enlarged ? "Fit preview" : "Enlarge preview",
  );
  el("zoom").textContent = enlarged ? "Fit" : "Enlarge";
};
button("art").onclick = () => file.click();
file.onchange = () => {
  const image = file.files?.[0];
  file.value = "";
  if (image) select(current, image);
};
button("reset").onclick = () => select(current, null);

let clearing = false;
let fileRevision = 0;
function showDialog(clear: boolean) {
  clearing = clear;
  el("dialogTitle").textContent = clear
    ? "Clear this deck?"
    : "Import decklist";
  el("fields").hidden = clear;
  el("apply").textContent = clear
    ? "Clear deck"
    : deck.size
      ? "Add to deck"
      : "Import deck";
  el("error").textContent = "";
  input.value = "";
  dialog.showModal();
  if (clear) button("cancel").focus();
  else input.focus();
}
button("edit").onclick = () => showDialog(false);
button("clear").onclick = () => showDialog(true);
button("cancel").onclick = button("close").onclick = () => dialog.close();
const deckfile = el("deckfile") as HTMLInputElement;
button("open").onclick = () => deckfile.click();
dialog.onclose = () => {
  ++fileRevision;
};
input.oninput = () => {
  ++fileRevision;
  el("error").textContent = "";
};
deckfile.onchange = async () => {
  const source = deckfile.files?.[0];
  deckfile.value = "";
  if (!source) return;
  const token = ++fileRevision;
  try {
    const text = await source.text();
    if (token !== fileRevision) return;
    input.value = text;
    el("error").textContent = "";
    input.focus();
  } catch {
    if (token === fileRevision)
      el("error").textContent =
        "Could not read this file. Paste the list instead.";
  }
};
dialog.querySelector("form")!.onsubmit = (e) => {
  e.preventDefault();
  try {
    deck = clearing ? new Map() : parse(input.value, catalog, deck);
  } catch (err) {
    el("error").textContent = (err as Error).message;
    return;
  }
  dialog.close();
  if (clearing) uploads.clear();
  window.scrollTo(0, 0);
  list();
};
document.addEventListener("keydown", (event) => {
  if (dialog.open) return;
  if (event.key === "Escape" && document.querySelector("section.enlarged"))
    button("zoom").click();
  if (
    event.key === "/" &&
    !event.metaKey &&
    !event.ctrlKey &&
    !document.activeElement?.matches("input, textarea, select")
  ) {
    event.preventDefault();
    el("search").focus();
  }
});
function save(data: Uint8Array<ArrayBuffer>, name: string, type: string) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([data], { type }));
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 60000);
}
const filename = (card: Card) => (card.plan ?? card.id) + ".png";
button("png").onclick = async () => {
  const name = filename(current);
  try {
    save(await png(preview), name, "image/png");
  } catch {
    notice("PNG export failed. Please retry.");
  }
};
let exporting = false;
button("zip").onclick = async () => {
  exporting = true;
  const zip = button("zip");
  const original = zip.innerHTML;
  zip.disabled = true;
  let rendering: Card | undefined;
  const snapshot = new Map([...deck.keys()].map((c) => [c, uploads.get(c)]));
  try {
    const files: Record<string, Uint8Array> = {};
    let i = 0;
    for (const [card, image] of snapshot) {
      rendering = card;
      zip.textContent = "Rendering " + ++i + " / " + snapshot.size;
      files[filename(card)] = await png(await render(card, image));
    }
    rendering = undefined;
    save(
      zipSync(files, { level: 0 }).slice(),
      "proxies.zip",
      "application/zip",
    );
  } catch (error) {
    console.error(error);
    notice(
      rendering
        ? "Could not render " + label(rendering) + ". Retry the ZIP download."
        : "ZIP export failed. Please retry.",
    );
  } finally {
    exporting = false;
    zip.innerHTML = original;
    zip.disabled = !deck.size;
  }
};

async function init() {
  catalog = await (await fetch("library/index.json")).json();
  search(catalog, (c) => {
    void select(c);
    if (el("filters").hidden) window.scrollTo(0, 0);
    else section.scrollIntoView({ block: "nearest" });
  });
  button("edit").disabled = false;
  try {
    let saved = localStorage.getItem(storageKey);
    if (saved === null) {
      // The former demo wrote itself to local storage on first load.
      const legacy = localStorage.getItem("proxy-studio-list");
      const demo = "ex7-4 ex12-83 ex7-89 ex1-104 ex7-15 ex7-6 ex7-10".split(
        " ",
      );
      if (legacy) {
        const prior = parse(legacy, catalog);
        if (
          [...prior].map(([c, n]) => (n === 1 ? c.id : "")).join(" ") !==
          demo.join(" ")
        )
          saved = legacy;
      }
    }
    if (saved) deck = parse(saved, catalog);
  } catch {
    notice("Could not restore the last deck.");
  }
  list();
}
init().catch(() => {
  el("count").textContent = "Could not load cards. Reload to retry.";
});
