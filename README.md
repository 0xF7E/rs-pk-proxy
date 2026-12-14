# Pokémon Proxy

Render EX-era Pokémon decklists with Python using PhotoCraft, a bespoke .psd template (my own tweaks on top of [Metagross101](https://www.deviantart.com/metagross101)'s), and scan artwork.

Most scans of this era look ugly especially when printed, this script lets you make ready to print proxies with a good looking template and 1:1 fonts, increasing playability by a good margin.

Here's some comparisons:

<img src="examples/comparisons/dark-electrode.png" width="640" alt="Dark Electrode, Team Rocket Returns 4. Original scan on the left, rendered proxy on the right.">

[Arcanine ex](examples/comparisons/arcanine-ex.png) · [Rocket’s Poké Ball](examples/comparisons/rockets-poke-ball.png) · [Grass Energy](examples/comparisons/grass-energy.png)

<details>
<summary>Close-ups</summary>

Scan vs proxy.

![Dark Electrode name, HP and Lightning symbol](examples/comparisons/dark-electrode-header.png)
![Arcanine ex lettering and foil border](examples/comparisons/arcanine-ex-header.png)

Earlier design studies · [Type orb](examples/comparisons/dark-electrode-orb.jpg) · [Panel rim](examples/comparisons/dark-electrode-rim.jpg) · [Dual-type fade](examples/comparisons/dark-electrode-fade.jpg) · [Team Rocket R](examples/comparisons/rocket-r.png)

</details>

## Setup

You need Python 3.9+ and [PhotoCraft](https://github.com/storytold/photocraft/releases) (tested with 0.23.1), which is a Photoshop alternative that ships with a great CLI that allows us to work programmatically on .PSD files.

On macOS, download and unzip the [PhotoCraft CLI for macOS](https://github.com/storytold/photocraft/releases/download/v0.23.1/photocraft-cli-0.23.1-macos-universal.zip). On Windows select the install folder or `photocraft.exe` and setup will find the adjacent `photocraft-cli.exe`. On Linux you're on your own, I guess there's a `photocraft-cli` for you too.

```sh
python -m pip install -r requirements.txt
python setup.py
```

Setup saves the PhotoCraft path in `.pokemonproxy.json` and lets you download missing [fonts](fonts/README.md) from [Pokémon Aaah!](https://pokemonaaah.net/art/fonts/)

Everything you need is in there.

If it complains about some "can't find python" use `python3` in the terminal instead.

## Render

Save a Limitless or PTCG Live export as a text file. Try the [sample deck](examples/decklists/Templates.txt) or a single card.

```sh
python scripts/deck.py examples/decklists/Templates.txt
python scripts/proxy.py "Arcanine ex"
```

The deck command downloads scans. Once you have all the PNGs, you can use them in Proxxied (it will create the bleed automatically, just keep that setting on Auto), or create a PDF with the right proporting however you like.

For custom art, save a replacement in `images/upscaled/` with the same filename and framing as the crop in `images/raw/`.

## Proxy Studio

Open [Proxy Studio](http://127.0.0.1:4173/) after starting the local preview. Enter a name, set and number, catalogue ID or deck line. Try `Dark Ampharos`, `TRR 53`, `ex7-20` or `1 Dratini TRR 53`. Click a printing or highlight it with the arrow keys and press Enter. Search leaves the preview unchanged until you choose a result. **Download PNG** exports the selected card at 1488 × 2079 px and 600 DPI.

The browser supports 1,683 exact printings out of 1,847. Search marks the other 164 as unsupported, including holo Basic Energy printings that the desktop importer substitutes. The browser never substitutes a different card.

All 349 Pokémon from Ruby & Sapphire through Team Magma vs Team Aqua use the shared Hidden Legends layout. Try `Lapras ex RS 99`. The proxies retain the original card data and illustration but use the later frame, without e-Reader strips, team emblems or patterned team borders. Text wrapping, the dual-type header and foil textures can differ from the original scans.

Try `Latias Gold Star DX 105` or `DX 105`. All 27 Gold Stars draw parts of the illustration over the frame. **Replace art** hides the original cutout because its outline belongs to the original drawing. **Restore art** brings it back.

Start empty and use **Add to deck** from a preview. **Import decklist** accepts pasted text or a text file like [Templates.txt](examples/decklists/Templates.txt). Each import adds to the current deck and combines quantities for matching printings. The deck stays in this browser until you use **Clear deck** or remove the cards. **Download ZIP** includes one PNG per unique printing. Replacement illustrations are center-cropped locally and last until reload. Search uses small local thumbnails. Selecting a card downloads its English scan on demand, crops the illustration in the browser and renders the print. ZIP export loads any remaining scans. Cached responses can be reused. Private desktop overrides in `images/upscaled/` stay out of the site.

Of 1,683 supported printings, 1,654 use TCGdex. The 27 lettered and exclamation-mark Unown from EX Unseen Forces and `ex14-97` use PokémonTCG.io because the TCGdex scans were missing. Unown ? uses its bundled illustration. If a provider is unavailable, retry the preview or ZIP when it recovers. No decklist is sent to a service. The provider receives individual image requests.

Live scans can differ from hand-prepared desktop artwork, particularly the colours of Arcanine ex LM 83 and Dark Dragonite TRR 15. Use **Replace art** for a preferred illustration.

### Advanced search

Open **Advanced** to combine filters with the main search. Closing the panel suspends its filters until you reopen it. **Edit as query** moves the filters into the search bar. Typed queries work with the panel open or closed. Scroll for more results. A card is only selected when you click it or use the arrow keys and press Enter.

| Query | Matches |
|---|---|
| `type:water stage:basic hp>=100 retreat<=3 is:ex` | Basic Water Pokémon ex with at least 100 HP and at most three retreat cost |
| `(stage:1 OR stage:2) -is:ex legal:render` | Renderable Stage 1 and Stage 2 Pokémon excluding ex |
| `category:trainer is:supporter` | Supporter cards |
| `ref:lunatone` | Printings mentioning Lunatone in effect text |
| `evolves:eevee` | Printings that evolve directly from Eevee |
| `text:"draw a card" has:power` | Cards with a Poké-Power and that phrase in their effects |

Other fields include `name`, `set`, `rarity`, `artist`, `weak`, `resist` and `move` (attack or ability name). Use `is:star` for Gold Stars. Numeric comparisons accept `:`, `=`, `<`, `<=`, `>` and `>=`. Use quotes for multiword values.

The static index covers all 1,847 printings. References are inferred from explicit card names in attack, ability and rules text, excluding self-mentions and the ambiguous action “Switch”. Generic descriptions and alternate wording may be missed. Use `text:` for literal phrases.

### Frame audit

A review of the 1,847 catalogue scans identified 27 Gold Stars with artwork crossing the frame, including Espeon and Umbreon from POP Series 5. Try `pop5-16` and `pop5-17`. The review used contact sheets and closer inspection of candidate edges. It found no clear additional crossings in the Pokémon ex or other Delta Species printings. Small details may be missed at thumbnail scale.

The browser and PhotoCraft share the Star outlines. The desktop importer still prioritizes personal artwork in `images/upscaled/`. A replacement image or explicit `--art` uses a rectangular crop.

### Build and host

Use the fonts from Setup and Node 22.12+.

```sh
python3 -m pip install -r requirements.txt -r web/requirements.txt
npm ci --prefix web
npm --prefix web run studio
```

The first build downloads missing source images and compiles the library. Later builds reuse it. Run `python3 scripts/web_assets.py` after changing artwork, card facts or layout code. Add `--templates` after editing a PSD to regenerate shared layers with PhotoCraft. See [asset notes](assets/README.md).

### GitHub Pages

The committed `docs/` directory is the publishing root for Pages on `main`. It includes `index.html` and `.nojekyll`. Paths are relative so the same files work under a project path or a custom domain. Check font and artwork redistribution permissions before public hosting.

To refresh the site, run `npm --prefix web run build -- --outDir ../docs --emptyOutDir` and commit the updated `docs/` directory. This command replaces everything in `docs/`, so keep only generated site files there. The ordinary build still writes to `web/dist/`. Neither command deploys the site.

The site uses only static files and client-side Canvas. No API key, Python runtime or server function is needed on Pages. `scripts/web_site.py` stages templates, print plans, small previews, fonts, portraits, symbols and transparent masks. `data/web-crops.json` holds the registered rectangles. Regenerate those only when scan geometry changes with `python3 scripts/web_crops.py` using the cached source scans.

Run `cd web && node live.test.mjs --pages` to test the generated `docs/` site under a local project path with live scan downloads.

### Rendering checks

Regenerate the desktop references with `python3 scripts/proof.py` and `python3 scripts/web_proof.py`. The latter passes the matching scan crops to PhotoCraft for printings with different bundled artwork. With the built preview on port 4173 and Playwright Chromium installed, run the following from the repository root.

```sh
cd web
node test.mjs
node search.test.mjs
node advanced.test.mjs
node star.test.mjs
node catalogue.test.mjs --all
python3 compare.py
node live.test.mjs
```

`live.test.mjs` serves the build locally under a project path and exercises the real scan providers, PNG download and mixed-deck ZIP. The remaining browser tests replay cached scans from `images/scans/` to avoid bulk network requests. They cover desktop and phone layouts, response ordering, retry, list persistence, artwork replacement, live type, downloads and selection of every supported ID. Use `--early` for the 396 supported printings from the first four sets. Omit both flags for the 31 reference printings only. The comparison checks those PNGs for dimensions, density and visible pixel differences against PhotoCraft.

For automatically registered Pokémon and Trainer illustrations, resize the fractional scan window directly to the print rectangle with Lanczos. A second center crop shifts the artwork. Reviewed crops, Gold Star masks and Energy layouts retain their own placement rules. The proof compares artwork against the source scan and checks damage spacing across the compiled catalogue. Gengar ex RG 108 is a measured reference. Font weight, frame colours and foil effects still differ from the scan.

Keep the damage digits in their normal column and fit the modifier independently. The English scans show a small baseline plus on Gengar ex RG 108, a small cross on Claydol HL 2, and a short raised dash on Machop HL 64. Use the separate ink checks in `web/compare.py` when changing the type renderer. A whole-card comparison can miss a distorted glyph.

Canvas and PhotoCraft differ in kerning, word spacing, HP widths, antialiasing and some highlights. Dark Hypno shows noticeable text spacing differences. The Star panel texture and hand-traced edges can differ. The browser test checks Latias’s wing and nose, Espeon’s ear and Umbreon’s head and paw, and exports all 27 Stars to `web/dist-test/stars/`. Energy Bomb sits lower than on the scan, as in the desktop proof. Review text at full size before printing. Catalogue coverage only verifies that each printing renders.
