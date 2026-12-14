import { replayScans } from "./scan-fixtures.mjs";
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";

const cards = JSON.parse(await readFile("dist/library/index.json", "utf8"));
const stars = cards.filter((c) => c.plan && c.name.includes("★"));
assert.equal(stars.length, 27);
// Pixel probes outside the illustration window, inside the original silhouette.
const probes = {
  "ex8-105": [
    [85, 662],
    [1385, 754],
  ],
  "pop5-16": [[835, 177]],
  "pop5-17": [
    [930, 164],
    [894, 984],
  ],
};
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  await mkdir("dist-test/stars", { recursive: true });
  await replayScans(page);
  await page.goto("http://127.0.0.1:4173/");
  const ready = () => page.waitForSelector("#png:enabled");
  await page.waitForSelector("#search:enabled");
  const search = page.locator("#search");
  const pixel = (x, y) =>
    page.evaluate(
      ([x, y]) =>
        Array.from(
          document
            .querySelector("canvas")
            .getContext("2d")
            .getImageData(x, y, 1, 1).data,
        ),
      [x, y],
    );
  for (const card of stars) {
    await search.fill(
      card.id === "ex8-105" ? "latias gold star DX 105" : card.id,
    );
    await search.press("ArrowDown");
    await search.press("Enter");
    await ready();
    assert.equal(
      await page.innerText("#selected"),
      card.name + " " + card.code + " " + card.number,
    );
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page.click("#png"),
    ]);
    await download.saveAs("dist-test/stars/" + card.id + ".png");
    if (card.id in probes) {
      const edges = () =>
        Promise.all(probes[card.id].map(([x, y]) => pixel(x, y)));
      const original = await edges();
      await page.setInputFiles("#file", "public/cards/ex7-15-art.webp");
      await page.waitForSelector("#reset:visible");
      const custom = await edges();
      await page.click("#reset");
      await ready();
      assert.deepEqual(await edges(), original);
      for (const i of original.keys())
        assert.notDeepEqual(
          original[i],
          custom[i],
          card.id + " edge " + i + " must cross the frame",
        );
    }
    const plan = JSON.parse(
      await readFile("dist/library/" + card.plan + ".json", "utf8"),
    );
    assert.ok(plan.spill, card.id);
  }
  console.log(stars.length, "Star prints exported");
} finally {
  await browser.close();
}
