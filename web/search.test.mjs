import { replayScans } from "./scan-fixtures.mjs";
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
const browser = await chromium.launch();
try {
  const page = await browser.newPage({
    viewport: { width: 1280, height: 840 },
  });
  const errors = [];
  page.on("pageerror", (err) => errors.push(err));
  await replayScans(page);
  await page.goto("http://127.0.0.1:4173/");
  const search = page.locator("#search");
  async function pick(query, id) {
    await search.fill(query);
    await search.press("ArrowDown");
    await search.press("Enter");
    await page.waitForSelector("#png:enabled", { timeout: 90000 });
    assert.equal(await page.innerText("#selected"), id);
  }
  await mkdir("dist-test", { recursive: true });
  await page.waitForSelector("#search:enabled");
  const deck = await page.innerText("#count");
  let scanRequests = 0;
  page.on("request", (r) => {
    if (r.url().startsWith("https://")) scanRequests++;
  });
  await search.fill("Gengar");
  await page.waitForTimeout(700);
  assert.equal(await search.inputValue(), "Gengar");
  assert.equal(await page.locator("#results [role=option]").count(), 2);
  assert.equal(await search.getAttribute("aria-activedescendant"), null);
  await search.press("Enter");
  assert(await page.isVisible("#results"));
  assert(await page.isHidden("section"));
  assert.equal(scanRequests, 0);
  await search.fill("Geng");
  await search.press("Enter");
  assert(await page.isVisible("#results"));
  await search.press("ArrowDown");
  await search.press("ArrowDown");
  await search.press("Enter");
  await page.waitForSelector("#png:enabled");
  assert.equal(await page.innerText("#selected"), "Gengar LM 5");
  assert.equal(await page.innerText("#count"), deck);
  for (const query of ["dark ampharos", "TRR 2", "ex7-2"]) {
    await search.fill(query);
    await page.waitForTimeout(700);
    assert.equal(await search.inputValue(), query);
    assert.equal(await search.getAttribute("aria-activedescendant"), null);
    await search.press("Enter");
    assert(await page.isVisible("#results"));
    assert.equal(await page.innerText("#selected"), "Gengar LM 5");
    assert.equal(await page.innerText("#count"), deck);
  }
  await page.locator("#results [role=option]").click();
  await page.waitForSelector("#png:enabled");
  assert.equal(await page.innerText("#selected"), "Dark Ampharos TRR 2");
  await search.fill("Dark Tyranitar");
  await search.press("Enter");
  assert.equal(await page.locator("#results [role=option]").count(), 2);
  await page.screenshot({ path: "dist-test/search.png" });
  await page.locator("#results [role=option]").last().click();
  await page.waitForSelector("#png:enabled");
  assert.equal(await page.innerText("#selected"), "Dark Tyranitar TRR 20");
  await page.screenshot({ path: "dist-test/tyranitar.png" });
  await pick("Lapras ex", "Lapras ex RS 99");
  const start = Date.now();
  await pick("TRR 53", "Dratini TRR 53");
  console.log("Dratini elapsed ms", Date.now() - start);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.click("#png"),
  ]);
  await download.saveAs("dist-test/dratini.png");
  assert.equal(await page.innerText("#count"), deck);
  const again = Date.now();
  await pick("1 Dratini TRR 53", "Dratini TRR 53");
  console.log("Cached ms", Date.now() - again);
  const region = (y) =>
    page.evaluate((y) => {
      const ctx = document.querySelector("canvas").getContext("2d");
      return ctx
        .getImageData(1010, y, 240, 92)
        .data.reduce((hash, n) => Math.imul(hash ^ n, 16777619), 2166136261);
    }, y);
  const hp = await region(88),
    illustration = await region(500);
  await page.route(
    "**/library/ex7-53.json",
    async (route) => {
      const plan = JSON.parse(
        await readFile("dist/library/ex7-53.json", "utf8"),
      );
      plan.hp = 100;
      await route.fulfill({ json: plan });
    },
    { times: 1 },
  );
  await pick("ex7-53", "Dratini TRR 53");
  assert.notEqual(await region(88), hp);
  assert.equal(await region(500), illustration);
  await page.setInputFiles("#file", "public/cards/ex7-15-art.webp");
  await page.waitForSelector("#reset:visible");
  assert.notEqual(await region(500), illustration);
  await page.click("#reset");
  await page.waitForSelector("#png:enabled");
  assert.equal(await region(500), illustration);
  assert.equal(await region(88), hp);
  const cards = JSON.parse(await readFile("dist/library/index.json", "utf8"));
  await search.fill(cards.find((card) => card.unsupported).id);
  await search.press("ArrowDown");
  await search.press("Enter");
  assert.equal(await page.locator("#results [aria-disabled=true]").count(), 1);
  assert.equal(await page.innerText("#selected"), "Dratini TRR 53");
  await page.route("**/library/ex7-53.json", async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 450));
    await route.fulfill({ status: 422, body: "Unavailable" });
  });
  await search.fill("ex7-53");
  await search.press("ArrowDown");
  await search.press("Enter");
  await page.waitForSelector("#progress button");
  await page.click("#progress button");
  await pick("Dark Electrode (TRR 4)", "Dark Electrode TRR 4");
  await page.waitForTimeout(600);
  assert.equal(await page.innerText("#selected"), "Dark Electrode TRR 4");
  assert(await page.isEnabled("#png"));
  assert(await page.isHidden("#progress"));
  await page.setViewportSize({ width: 390, height: 844 });
  // A failed CDN request must not replace the current deck or poison retry.
  await page.route(
    "https://assets.tcgdex.net/en/ex/ex8/105/high.webp",
    (route) =>
      route.fulfill({
        status: 503,
        headers: { "Access-Control-Allow-Origin": "*" },
      }),
    { times: 1 },
  );
  await search.fill("DX 105");
  await page.getByRole("option").click();
  await page.waitForSelector("#progress button");
  assert(await page.isDisabled("#png"));
  assert.equal(await page.innerText("#count"), deck);
  await page.click("#progress button");
  await page.waitForSelector("#png:enabled");
  assert.equal(await page.innerText("#selected"), "Latias ★ DX 105");
  await search.fill("dark dragonair");
  await page.screenshot({ path: "dist-test/search-phone.png" });
  await search.press("ArrowDown");
  await search.press("ArrowDown");
  await search.press("Enter");
  await page.waitForSelector("#png:enabled");
  assert.equal(await page.innerText("#selected"), "Dark Dragonair TRR 32");
  await page.click("#add");
  await page.reload();
  await page.waitForSelector("#png:enabled");
  assert.match(await page.innerText("#list"), /Dark Dragonair/);
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
