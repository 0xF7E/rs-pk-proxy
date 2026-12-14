# Browser rendering assets

The master templates are based on [Metagross101's work](https://www.deviantart.com/metagross101). The exporters open them read-only and exclude the template mark from exported borders.

## Shared Dark Pokémon template

`scripts/web_pokemon.py` opens `Pokemon.psd` once through PhotoCraft. It isolates the Dark Pokémon texture, masked Dual Dark fades, stage groups, panel, borders, evolution circle, dual description and type symbols. It crops transparent margins and records pixel offsets at 1488 × 2079 in `web/public/dark/layers.json`. The stage gradients and panel dots use separate blend layers. The header's small Layer 83 corrections are omitted. Stage labels and the fixed dual-type caption retain the PSD lettering.

`scripts/web_assets.py` packages all 29 Team Rocket Returns Dark Pokémon records and separate artwork and portraits. Dark Electrode TRR 4, Dark Hypno TRR 6 and Dark Steelix TRR 10 use registered art and portrait crops from the matching local reference scans via `proof.frame_inputs`. Dark Dragonite TRR 15 uses the bundled illustration and portrait 148. The other 25 printings use the deck importer’s registered illustration and portrait crops in `images/raw/` from the exact English TCGDex scans, with pokemontcg.io as the importer fallback. Missing crops are fetched by the importer when rebuilding. The renderer clips portraits to the evolution circle. Costs, inline icons and badges use the existing Symbol Sheet crops. The set mark comes from `set-symbols/ex7-set-symbol.png`. The browser uses the guide fonts from `fonts/` and `assets/fonts/`, staged by `scripts/web_fonts.py`.

## Pokémon, Trainer and Energy

`scripts/web_layers.py` exports reusable groups from the Pokémon, Trainer and Energy PSDs as lossless WebP with pixel offsets. The Basic header wash is composited over each matching texture during extraction. The compiler records illustration placement, text bounds and symbol locations using the desktop layout and measurement code. The browser draws each card from these components. The staged Futura Bold copy normalizes the legacy Windows cmap language field for browser font validation. Source fonts stay unchanged.

`scripts/web_sources.py` uses the deck importer's registered English TCGDex and pokemontcg.io scan crops and shared-art mapping. Bundled art, evolution portraits, set marks and Symbol Sheet graphics take precedence where supplied. Energy art and orbs use the Energy module's separate crops and sampled colours. These sources provide the build-time graphics and 144 × 108 search thumbnails. Full scans stay out of the static build.

The browser downloads the English high-resolution WebP from `assets.tcgdex.net` on demand using the printing’s recorded series, set and number. The missing `ex10-A` through `ex10-Z`, `ex10-!` and `ex14-97` scans use `images.pokemontcg.io` high-resolution PNGs. The browser uses only the registered illustration in each output. `data/web-crops.json` stores scan width, height, left, top, right and bottom. `scripts/web_crops.py` applies the desktop registration, separate Energy boxes, reviewed Gold Star windows and individual apertures for the hand-cropped proof cards. Browser and desktop artwork can differ in exposure and holofoil pattern.

For `ex10-?`, both importer URLs lacked the scan. `art/ex10-question.png` is the isolated illustration from [PokéNomad's English Unown ?](https://pokenomad.com/card/en/UF/%3F-28/) ([scan](https://images.pokenomad.com/cards/en/UF/%3F-detail.webp)), registered and cropped with the deck importer's Pokémon art box.

## Gold Star artwork

`data/star-art.json` records the inner illustration rectangle (left, top, right, bottom) followed by one or more polygons of alternating x and y values for each of 26 English TCGDex 600 × 825 scans. Coordinates are in the original scan, with the origin at top left. The deck importer caches them as `images/scans/<id>.webp`. Latias DX 105, [Espeon ★](https://assets.tcgdex.net/en/pop/pop5/16/high.webp) and [Umbreon ★](https://assets.tcgdex.net/en/pop/pop5/17/high.webp) also have local copies under `reference/` for the desktop comparisons. The [POP Series 5 set mark](https://images.pokemontcg.io/pop5/symbol.png) is stored separately in `set-symbols/pop5-set-symbol.png`. Rayquaza DX 107 retains the original separate bundled crop and mask.

`scripts/proxy_stars.py` extracts the illustration and the overlapping artwork with antialiased transparency. Both the web compiler and PhotoCraft map both to the same Shining frame window. The static site packages an alpha-only silhouette and a small thumbnail. The browser colours the silhouette from the downloaded scan, including Rayquaza DX 107 whose matching scan window runs from (43, 78) to (557, 389). Latias uses the scan because the personal upscale ends at the frame. Uploaded replacements hide the original foreground.

## Attack damage reference

[English Gengar ex RG 108](https://assets.tcgdex.net/en/ex/ex6/108/high.webp) is stored as `reference/ex6-108.webp` for the desktop proof. The reference supplies isolated illustration and portrait crops. The separate [FireRed & LeafGreen set symbol](https://images.pokemontcg.io/ex6/symbol.png) is stored as `set-symbols/ex6-set-symbol.png`. The two damage rows provide a check on the plus size, digit width and baseline.

The Gengar ex illustration uses the registered scan window at fractional pixel coordinates, resized directly to the print frame. The same mapping applies to automatically registered Pokémon and Trainer crops.

## Early EX Pokémon

The shared Hidden Legends frame covers Ruby & Sapphire through Team Magma vs Team Aqua. The desktop proofs use the English TCGdex scans of [Lapras ex](https://assets.tcgdex.net/en/ex/ex1/99/high.webp), [Flareon](https://assets.tcgdex.net/en/ex/ex2/5/high.webp), [Salamence](https://assets.tcgdex.net/en/ex/ex3/10/high.webp) and [Team Magma’s Groudon](https://assets.tcgdex.net/en/ex/ex4/9/high.webp) in `reference/<id>.webp`. The renderer isolates the registered illustration and evolution portrait where applicable. Set symbols for [Sandstorm](https://images.pokemontcg.io/ex2/symbol.png), [Dragon](https://images.pokemontcg.io/ex3/symbol.png) and [Team Magma vs Team Aqua](https://images.pokemontcg.io/ex4/symbol.png) are cached in `set-symbols/`.

For dual-type Aqua and Magma Pokémon, the browser uses the same masked primary texture over the Darkness base as PhotoCraft. The header uses the existing owner text style. Neither exporter adds e-Reader strips or team emblems.
