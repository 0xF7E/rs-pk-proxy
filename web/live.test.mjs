// Run against the built site. Only the local server and scan providers are contacted.
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname } from "node:path";
import { chromium } from "playwright-core";
import { unzipSync } from "fflate";
import assert from "node:assert/strict";

const root = "/rs-pk-proxy/";
const directory = process.argv.includes("--pages") ? "../docs/" : "dist/";
const types = {
  ".js": "text/javascript",
  ".html": "text/html",
  ".css": "text/css",
  ".json": "application/json",
  ".webp": "image/webp",
  ".ttf": "font/ttf",
  ".otf": "font/otf",
};
const misses = [];
const server = createServer(async (req, res) => {
  const name = new URL(req.url, "http://localhost").pathname;
  try {
    assert(name.startsWith(root));
    const file = decodeURIComponent(name.slice(root.length)) || "index.html";
    assert(!file.split("/").includes(".."));
    const bytes = await readFile(directory + file);
    res.writeHead(200, { "Content-Type": types[extname(file)] });
    res.end(bytes);
  } catch {
    console.error("Missing", name);
    misses.push(name);
    res.writeHead(404).end();
  }
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const browser = await chromium.launch();
try {
  const page = await browser.newPage();
  page.on("console", (msg) => {
    if (msg.type() === "error") console.error(msg.text());
  });
  const scans = new Set();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("requestfailed", (r) => console.error(r.url(), r.failure()));
  page.on("response", (r) => {
    if (r.url().startsWith("https://")) {
      console.log(r.status(), r.url());
      if (r.ok()) scans.add(r.url());
    }
  });
  await page.goto("http://127.0.0.1:" + server.address().port + root);
  await page.waitForSelector("#search:enabled");
  const search = page.locator("#search");
  await search.fill("DX 105");
  assert.equal(scans.size, 0);
  await page.getByRole("option").click();
  async function ready() {
    await page.waitForSelector("#png:enabled, #progress button");
    assert(await page.isEnabled("#png"), await page.innerText("#progress"));
  }
  await ready();
  assert(scans.has("https://assets.tcgdex.net/en/ex/ex8/105/high.webp"));
  const [png] = await Promise.all([
    page.waitForEvent("download"),
    page.click("#png"),
  ]);
  const data = await readFile(await png.path());
  assert.equal(data.readUInt32BE(16), 1488);
  assert.equal(data.readUInt32BE(20), 2079);
  await page.click("#add");
  await page.click("#edit");
  await page.fill(
    "textarea",
    "1 ex7-4\n1 ex7-89\n1 ex1-104\n1 pop5-16\n1 ex10-A\n1 ex10-?\n1 Lapras ex RS 99\n1 ex2-5\n1 ex3-10\n1 ex4-9",
  );
  await page.click("#apply");
  await ready();
  const [zip] = await Promise.all([
    Promise.race([
      page.waitForEvent("download", { timeout: 60000 }),
      page
        .waitForSelector("#status:visible", { timeout: 60000 })
        .then(async () => {
          throw Error(await page.innerText("#status"));
        }),
    ]),
    page.click("#zip"),
  ]);
  const files = unzipSync(await readFile(await zip.path()));
  assert.equal(Object.keys(files).length, 11);
  for (const id of ["ex1-99", "ex2-5", "ex3-10", "ex4-9"]) {
    const [set, number] = id.split("-");
    assert(scans.has(`https://assets.tcgdex.net/en/ex/${set}/${number}/high.webp`));
    assert(files[id + ".png"]?.length > 0);
  }
  assert.deepEqual(Buffer.from(files["ex8-105.png"]), data);
  assert(scans.has("https://assets.tcgdex.net/en/pop/pop5/16/high.webp"));
  assert(scans.has("https://images.pokemontcg.io/ex10/A_hires.png"));
  assert.equal(scans.size, 10);
  assert.deepEqual(misses, []);
  assert.deepEqual(errors, []);
  console.log("Live subpath preview, PNG and eleven-card ZIP passed");
} finally {
  await browser.close();
  server.close();
}
