import { replayScans } from "./scan-fixtures.mjs";
import { chromium } from "playwright-core";
import { unzipSync } from "fflate";
import assert from "node:assert/strict";
import { readFile, writeFile, mkdir } from "node:fs/promises";

const browser = await chromium.launch();
try {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 840 },
  });
  page.setDefaultTimeout(10000);
  const errors = [];
  const requests = new Set();
  page.on("request", (r) => requests.add(new URL(r.url()).pathname));
  page.on("pageerror", (err) => errors.push(err));
  const output = "dist-test";
  await mkdir(output, { recursive: true });
  const ready = () => page.waitForSelector("#png:enabled");
  await replayScans(page);
  await page.goto("http://127.0.0.1:4173");
  await page.waitForSelector("#search:enabled");
  assert.equal(await page.innerText("#count"), "0 cards");
  assert.equal(await page.locator(".row").count(), 0);
  assert(await page.isHidden("section"));
  await page.click("#edit");
  await page.setInputFiles("#deckfile", {
    name: "deck.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(
      "1 ex7-4\n1 ex12-83\n1 ex7-89\n1 ex1-104\n1 ex7-15\n1 ex7-6\n1 ex7-10",
    ),
  });
  await page.waitForFunction(() =>
    document.querySelector("textarea").value.includes("ex7-10"),
  );
  await page.click("#apply");
  await ready();
  await page.screenshot({ path: output + "/desktop.png" });
  const [zip] = await Promise.all([
    page.waitForEvent("download"),
    page.click("#zip"),
  ]);
  const files = unzipSync(await readFile(await zip.path()));
  assert.equal(Object.keys(files).length, 7);
  for (const [name, data] of Object.entries(files))
    await writeFile(output + "/" + name, data);
  await page.route(
    "https://assets.tcgdex.net/en/ex/ex12/83/high.webp",
    async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 500));
      await route.fallback();
    },
  );
  await page.click("#next");
  await page.click("#next");
  await ready();
  await page.waitForTimeout(650);
  assert.match(await page.getAttribute("canvas", "aria-label"), /Ball/);
  await page.click("#edit");
  await page.fill("textarea", "1 Unknown ABC 1");
  await page.click("form .primary");
  assert.match(await page.innerText("#error"), /Unsupported/);
  assert.equal(await page.innerText("#count"), "7 cards · 7 unique");
  assert.equal(await page.getByText("Replace deck").count(), 0);
  await page.click("#cancel");
  await page.click("#clear");
  await page.click("#apply");
  await page.click("#edit");
  await page.fill(
    "textarea",
    await readFile("../examples/decklists/Templates.txt", "utf8"),
  );
  await page.click("#apply");
  await page.reload();
  await ready();
  assert.equal(await page.innerText("#count"), "4 cards · 3 unique");
  await page.setViewportSize({ width: 390, height: 844 });
  await page.screenshot({ path: output + "/phone.png" });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  const pixels = () =>
    page.evaluate(() =>
      Array.from(
        document
          .querySelector("canvas")
          .getContext("2d")
          .getImageData(740, 550, 6, 6).data,
      ),
    );
  const before = await pixels();
  await page.setInputFiles("#file", "public/cards/ex7-15-art.webp");
  await page.waitForSelector("#reset:visible");
  assert.notDeepEqual(await pixels(), before);
  const [custom] = await Promise.all([
    page.waitForEvent("download"),
    page.click("#png"),
  ]);
  assert.notDeepEqual(
    await readFile(await custom.path()),
    Buffer.from(files["ex7-4.png"]),
  );
  await page.click("#reset");
  await ready();
  assert.deepEqual(await pixels(), before);
  // Change only catalogue facts, never the imagery. The browser must
  // recompose the affected text while retaining the original illustration.
  const regions = () =>
    page.evaluate(() => {
      const canvas = document.querySelector("canvas");
      const ctx = canvas.getContext("2d");
      const fingerprint = (x, y, w, h) =>
        ctx
          .getImageData(x, y, w, h)
          .data.reduce((hash, n) => Math.imul(hash ^ n, 16777619), 2166136261);
      return {
        hp: fingerprint(1020, 90, 245, 90),
        attack: fingerprint(370, 1590, 700, 110),
        illustration: fingerprint(300, 300, 800, 550),
      };
    });
  const original = await regions();
  await page.route("**/library/index.json", async (route) => {
    const cards = JSON.parse(await readFile("dist/library/index.json", "utf8"));
    const electrode = cards.find((c) => c.id === "ex7-4");
    electrode.dark.hp = 90;
    electrode.dark.moves[1].name = "Test Move";
    await route.fulfill({ json: cards });
  });
  await page.reload();
  await ready();
  const changed = await regions();
  assert.notEqual(changed.hp, original.hp);
  assert.notEqual(changed.attack, original.attack);
  assert.equal(changed.illustration, original.illustration);
  for (const key of [
    "stage1",
    "stage2",
    "base",
    "panel",
    "single",
    "fade-Lightning",
    "fade-Psychic",
    "fade-Metal",
  ]) {
    assert(requests.has("/dark/" + key + ".webp"), key);
  }
  for (const n of [4, 6, 10, 15])
    assert(!requests.has("/cards/ex7-" + n + ".webp"));
  await page.click("#edit");
  await page.fill(
    "textarea",
    "Pokémon: 2\n2 Latias Gold Star DX 105\n1x Dark Electrode (TRR 4)",
  );
  await page.click("#apply");
  assert.equal(await page.innerText("#count"), "7 cards · 4 unique");
  await page.getByLabel("Decrease Latias ★").click();
  await page.getByLabel("Remove Dark Electrode TRR 4").click();
  assert.equal(await page.innerText("#count"), "4 cards · 3 unique");
  await page.click("#clear");
  await page.click("#cancel");
  assert.equal(await page.locator(".row").count(), 3);
  await page.click("#clear");
  await page.click("#apply");
  await page.reload();
  await page.waitForSelector("#search:enabled");
  assert.equal(await page.locator(".row").count(), 0);
  assert(await page.isHidden("section"));
  for (const [legacy, count] of [
    [
      "1 ex7-4\n1 ex12-83\n1 ex7-89\n1 ex1-104\n1 ex7-15\n1 ex7-6\n1 ex7-10",
      "0 cards",
    ],
    ["2 ex7-4\n1 ex7-6", "3 cards · 2 unique"],
  ]) {
    await page.evaluate((text) => {
      localStorage.removeItem("proxy-studio-deck");
      localStorage.setItem("proxy-studio-list", text);
    }, legacy);
    await page.reload();
    await page.waitForSelector("#search:enabled");
    assert.equal(await page.innerText("#count"), count);
  }
  assert.deepEqual(errors, []);
  console.log("Browser checks passed");
} finally {
  await browser.close();
}
