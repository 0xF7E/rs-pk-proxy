# Reprints that share one drawing

Date checked: 2026-12-01.

Reprints with the same drawing can share one illustration. The answer lives in `data/shared-art.json`. The script `scripts/shared_art.py` builds it.

## Method

1. Group cards in `data/rs-pk/sets/*.json` whose entries match except `id`, `number`, `rarity`, and `availability`. This gives 71 groups with 186 cards.
2. Compare the art crops of all 174 pairs inside the groups. Resize, blur, convert to grayscale, then take the Pearson correlation.
3. View every pair that scored below 0.975.
4. Record the result as data in `scripts/shared_art.py`.

Matching text does not prove matching art. A promo often repeats the text of a main-set card and changes the drawing.

## Calibration

- Holon Mentor `ex11-93` against `ex15-75` scores 0.986. They are the same drawing.
- Unrelated cards score 0.14 to 0.40.

## Why no threshold works

- Some same drawings score as low as 0.29 to 0.40. Warp Point `ex14-84` against `ex4-85` or `ex10-93` is one case. One scan is darker.
- Some different drawings score up to 0.85. Basic Energy foil backgrounds are the case.
- No pair at 0.975 or above is a different drawing. Every pair below 0.975 needs eyes on the scans.

## Result

The file has 50 groups.

Excluded groups (different drawing per printing):

- All 6 Basic Energy groups: Grass, Fire, Water, Lightning, Psychic, Fighting. The foil background changes per set.
- Dark Metal Energy `ex7-94` and `ex13-97`. The background is red in one and lightning foil in the other.
- 15 promo Pokémon groups. Each pairs a main-set card with a promo that has new art or a new sparkle background: Beldum `ex5-29`/`np-22`, Charmander δ `ex14-49`/`pop5-10`, Charmeleon δ `ex14-30`/`pop5-5`, Combusken `ex1-27`/`np-9`, Deoxys δ `ex13-5`/`pop4-2`, Grovyle `ex1-31`/`np-4`, Ho-Oh ex `ex10-104`/`pop3-17`, Marshtomp `ex1-40`/`np-11`, Metang `ex5-21`/`np-23`, Mudkip `ex1-60`/`np-5`, Pikachu δ `ex12-93`/`np-35`, Torchic `ex1-73`/`np-6`, Treecko `ex1-76`/`np-7`, Treecko δ `ex14-68`/`pop4-15`, Typhlosion `ex10-17`/`np-34`.

Split groups:

- Rare Candy. `ex2-88` and `ex9-83` share one drawing (yellow burst). `ex13-90` and `pop5-7` share another (dark space). The two pairs differ.
- Double Rainbow Energy. `ex14-88` and `pop5-4` share one drawing. `ex9-87` differs and stays alone.

Every other group is one drawing. Low scorers were checked by eye. They include Warp Point, Bill's Maintenance, Super Scoop Up, Kirlia, TV Reporter, Mr. Briney's Compassion, and Holon Mentor.

The set of 71 groups minus 6, 1, and 15 gives 49 whole groups. Remove Rare Candy and Double Rainbow Energy for 47. Add the 3 sub-groups for 50.

## Add a group later

1. Find the printings. Do not trust matching text alone.
2. View the art of each printing in `images/scans/` at full size.
3. Add the group to `scripts/shared_art.py` only if the drawing is the same. Use `SPLIT` for a group that has two drawings. Use `DIFFERENT_ART` for a group that has none in common.
4. Run `python3 scripts/shared_art.py`.
5. Rename the files in `images/upscaled/` to the first ID of the group.
