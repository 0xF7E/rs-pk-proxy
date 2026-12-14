import { readFile } from "node:fs/promises";
import assert from "node:assert/strict";

// Exercise the external request and CORS boundary with the original provider
// responses. Run the separate live check for a real CDN and browser cache.
export async function replayScans(page) {
  const cards = JSON.parse(await readFile("dist/library/index.json", "utf8"));
  const files = new Map();
  for (const card of cards) {
    if (card.unsupported || card.id === "ex10-?") continue;
    const url = new URL(card.scan);
    const fallback = url.hostname === "images.pokemontcg.io";
    assert(fallback || url.hostname === "assets.tcgdex.net");
    assert.equal(url.protocol, "https:");
    const ext = fallback ? "png" : "webp";
    const [set, number] = card.id.split("-");
    const series = set.startsWith("pop") ? "pop" : "ex";
    assert.equal(
      card.scan,
      fallback
        ? `https://images.pokemontcg.io/${set}/${number}_hires.png`
        : `https://assets.tcgdex.net/en/${series}/${set}/${number}/high.webp`,
    );
    files.set(card.scan, "../images/scans/" + card.id + "." + ext);
  }
  await page.route("https://**", async (route) => {
    const path = files.get(route.request().url());
    if (!path) return route.abort();
    await route.fulfill({
      path,
      headers: { "Access-Control-Allow-Origin": "*" },
    });
  });
  return files;
}
