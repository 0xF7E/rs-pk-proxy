import { replayScans } from "./scan-fixtures.mjs";
import { chromium } from "playwright-core";
import { readFile, mkdir, writeFile } from "node:fs/promises";
import assert from "node:assert/strict";
const cards = JSON.parse(await readFile("dist/library/index.json", "utf8"));
const proof = JSON.parse(await readFile("proof.json", "utf8"));
const all = process.argv.includes("--all");
const early = process.argv.includes("--early");
const selected = cards.filter((c) =>
  all ? !c.unsupported : early ? /^ex[1-4]-/.test(c.id) && !c.unsupported : proof.includes(c.id),
);
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  const scans = await replayScans(page);
  const errors = [];
  page.on("pageerror", (err) => errors.push(err.message));
  page.on("request", (req) => {
    if (
      req.method() !== "GET" ||
      (!req.url().startsWith("http://127.0.0.1:4173/") &&
        !req.url().startsWith("blob:") &&
        !scans.has(req.url()))
    )
      errors.push(req.url());
  });
  await mkdir("dist-test", { recursive: true });
  await page.goto("http://127.0.0.1:4173/");
  await page.waitForSelector("#search:enabled");
  const failed = [];
  for (const [i, c] of selected.entries()) {
    const result = await page.evaluate(async (c) => {
      const input = document.querySelector("#search");
      input.value = c.id;
      input.dispatchEvent(new Event("input"));
      document.querySelector("#results [role=option]").click();
      if (
        document.querySelector("#selected").textContent !==
        c.name + " " + c.code + " " + c.number
      )
        return "selection mismatch";
      const start = performance.now();
      while (document.querySelector("#png").disabled) {
        if (document.querySelector("#progress button")) return "render failed";
        if (performance.now() - start > 12000) return "timeout";
        await new Promise((resolve) => requestAnimationFrame(resolve));
      }
      const canvas = document.querySelector("canvas");
      const ctx = canvas.getContext("2d");
      if (
        canvas.width !== 1488 ||
        canvas.height !== 2079 ||
        ctx.getImageData(740, 550, 1, 1).data[3] < 250
      )
        return "empty or invalid canvas";
      return null;
    }, c);
    if (result) {
      console.error(c.id, result);
      failed.push(c.id);
      continue;
    }
    if (proof.includes(c.id)) {
      const [download] = await Promise.all([
        page.waitForEvent("download"),
        page.click("#png"),
      ]);
      await download.saveAs("dist-test/" + c.id + ".png");
    }
    if ((i + 1) % 100 === 0) console.log(i + 1, selected.length);
  }
  console.log(selected.length, "tested", failed.length, "failed");
  await writeFile(
    "dist-test/coverage.json",
    JSON.stringify({ tested: selected.map((c) => c.id), failed, errors }),
  );
  assert.deepEqual(errors, []);
  assert.deepEqual(failed, []);
  assert.equal(selected.length, all ? 1683 : early ? 396 : proof.length);
} finally {
  await browser.close();
}
