import { chromium } from "playwright-core";
import { replayScans } from "./scan-fixtures.mjs";
import { mkdir } from "node:fs/promises";
import assert from "node:assert/strict";

const browser = await chromium.launch();
try {
  const page = await browser.newPage({
    viewport: { width: 1200, height: 900 },
  });
  page.setDefaultTimeout(5000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await replayScans(page);
  let downloads = 0;
  page.on("request", (r) => {
    if (r.url().startsWith("https://")) downloads++;
  });
  await mkdir("dist-test", { recursive: true });
  await page.goto("http://127.0.0.1:4173/");
  await page.waitForSelector("#search:enabled");
  const box = page.locator("#search");
  const rows = page.locator("#results [role=option]");
  const control = (name) => page.locator(`#filters [name="${name}"]`);
  async function check(q, n) {
    await box.fill(q);
    assert.equal(
      await page.innerText("#show"),
      "Show " + n.toLocaleString("en-US") + (n === 1 ? " result" : " results"),
      q,
    );
    assert.equal(await box.getAttribute("aria-activedescendant"), null);
  }
  assert(await page.isHidden("#filters"));
  await box.fill("ref:lunatone");
  assert.equal(await rows.count(), 3);
  assert((await rows.allTextContents()).every((t) => t.includes("Solrock")));
  await box.press("Enter");
  assert(await page.isHidden("section"));
  await page.click("#advanced");
  await check("type:water", 257);
  await page
    .locator("#results")
    .evaluate((el) => (el.scrollTop = el.scrollHeight));
  await page.waitForSelector("#match-60");
  await check("stage:2", 173);
  await check("stage:basic", 883);
  await check("is:ex", 152);
  await check("is:star", 27);
  await check("legal:render", 1683);
  await check("-legal:render", 164);
  await check("set:RS", 109);
  await check("retreat:0", 80);
  await check("has:power", 236);
  await check("has:body", 315);
  await check("artist:arita", 159);
  await check("resist:fighting", 149);
  await check("evolves:eevee", 21);
  await check('text:"draw a card"', 34);
  await check("ref:latias name:latias -is:ex", 0);
  await check("category:Trainer", 207);
  await check('rarity:"Rare Holo"', 248);
  await check("stage:1 OR stage:2", 682);
  await check("is:star -legal:render", 0);
  await check("ref:lunatone OR (set:RS type:water is:ex)", 4);
  await check("ref:lunatone -set:SS", 2);
  await check('ref:"Claw Fossil" name:armaldo', 1);
  await check(
    'type:water stage:basic hp>=100 retreat=3 weak:lightning set:RS is:ex move:"Energy Ball"',
    1,
  );
  await check("ref:lunatone (", 0);
  assert(await page.isVisible("#none"));
  await page.click("#filters [type=reset]");
  await control("type").selectOption("Water");
  await control("stage").selectOption("Basic");
  await control("is").selectOption("ex");
  await control("hpOp").selectOption(">=");
  await control("hp").fill("100");
  await control("set").selectOption("RS");
  await control("legal").check();
  assert.equal(await rows.count(), 1);
  assert.match(await rows.innerText(), /Lapras ex/);
  await page.screenshot({ path: "dist-test/filters.png" });
  await page.click("#syntax");
  assert.match(
    await box.inputValue(),
    /type:Water stage:Basic is:ex set:RS hp>=100 legal:render/,
  );
  assert.equal(await rows.count(), 1);
  assert.equal(downloads, 0);
  await box.press("ArrowDown");
  await box.press("Enter");
  await page.waitForSelector("#png:enabled", { timeout: 20000 });
  assert.equal(await page.innerText("#selected"), "Lapras ex RS 99");
  await page.click("#add");
  await page.setViewportSize({ width: 375, height: 820 });
  await page.click("#filters [type=reset]");
  await control("ref").fill("Lunatone");
  assert.equal(await rows.count(), 3);
  await page.screenshot({ path: "dist-test/filters-mobile.png" });
  assert(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  );
  await page.click("#advanced");
  assert(await page.isHidden("#filters"));
  await page.click("#advanced");
  assert.equal(await rows.count(), 3);
  assert.match(await page.innerText("#list"), /Lapras ex/);
  await page.click("#edit");
  await page.fill("#text", "1 Solrock SS 13");
  await page.click("#apply");
  assert.match(await page.innerText("#list"), /Solrock/);
  assert.match(await page.innerText("#list"), /Lapras ex/);
  assert.deepEqual(errors, []);
  console.log("Advanced query, filters, manual selection and import passed");
} finally {
  await browser.close();
}
