# EX-era printing notes

The [editable masters](../assets/templates/) store reusable frame elements. All positions below use the 747 × 1038 template coordinate system.

## Pokémon

- The original Darkness text panel measured about 105 grey. Scans of ex10-112, ex7-102 and ex7-103 measured 152–170. A 36% white fill inside the panel brings it to about 154. The original texture remains available for Dark Pokémon.
- The Dark dual-type frame fades from the coloured type at the sides to charcoal at the centre. The header uses the other type’s symbol on the Darkness orb, even when Darkness is listed first. Preserve the printed order in the description box.
- The rule strip ends at y 547. Start the moves at y 568 on boxed layouts to keep Dark Electrode’s ability clear of the strip. Two-type evolution labels use separate bold italic lines for the label and the name.
- The divider sits at x 108. The cost marks on regular attack-only cards follow the panel circles, spaced 41.65 pixels apart. The layout fitter tries a taller region for crowded attacks. Emerald uses its own region.
- Holon’s Pokémon reserve space below y 742. The cream rule box spans y 783–911. Its slanted right edge runs from x 690 to 659. Place symbols and rules above the capsule well. The reference scans were ex11-21, ex11-22, ex11-70, ex11-71 and ex13-44.

## Type and Trainers

Measured bodies use the line boxes and breaks in `data/print-measurements.json`. Preserve the distinction between baseline and ink bounds so descenders do not compress the rest of the line. The header uses per-family profiles in `data/type-profiles.json`. Font guide filenames there describe the original sources. The runtime reads the embedded layers.

Trainer columns vary by set. Fossil HP shares the right edge with the name, while Holon Trainers need space for the emblem. Rocket cards reserve the lower left of the Trainer panel and the lower right of the Pokémon panel for the R.

## Energy and remaining differences

Basic Energy uses the scan’s band and wordmark colours. Metal Energy uses the light rules panel when dark text is detected. The capsule, footer and wordmark can differ slightly from the original ink. The renderer omits print codes, e-Reader marks and some foil treatments. Dark header circles can look brighter than the scan. Generated body layouts may differ in line breaks and size.
