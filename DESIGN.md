# Design: Assistente do Blight

Art Deco salon programme, aged gold on lacquer black, with menus inspired by Clair Obscur:
Expedition 33 (inspiration only, no game assets). Source of truth for values: `src/bdo_empire/deco.py`.

## Colour

| Token | Hex | Use |
|---|---|---|
| INK | `#0c0b09` | window ground, inputs |
| PANEL | `#15130f` | plates (framed panels) |
| RAISED | `#1d1a15` | cards, rows, secondary buttons |
| RAISED_HOVER | `#27231b` | hover on raised surfaces |
| LINE | `#3a3226` | quiet hairlines, unselected card borders |
| GOLD | `#b8964f` | aged gold: frames, icons, primary button fill, selected borders |
| GOLD_HI | `#dcc07e` | lit gold: titles, current step, key totals |
| GOLD_LO | `#6e5a30` | oxidised gold: plate frames, inactive numerals, selected segment |
| GOLD_DEEP | `#4a3c20` | sunburst rays, option-menu buttons |
| IVORY | `#ece3cf` | primary text |
| TAUPE | `#a2967e` | secondary text (warm, never grey) |
| DIM | `#6f6656` | disabled, upcoming steps, placeholders |
| GAIN | `#8fb39a` | verdigris: profit, "nas metas", easy crates |
| AMBER | `#d2a54a` | medium crates |
| LOSS | `#c8644e` | garnet: loss, "fora das metas", laborious crates |

Item grade borders keep their game meaning, toned for black: `#7d7566 #8fb36e #6f9fd8 #d9b24c #d98a4a #c8564a`.

The same tokens are CSS variables in `src/bdo_empire/web/app.css`. There, text on dark that means
loss uses `#e08a74`, a lighter garnet, to keep contrast at small sizes.

## Type

- Display: **Marcellus SC** (inscriptional small caps, OFL) for titles, stage menu, nameplate,
  table heads, primary buttons, achievement toasts. Sizes 13 to 34.
- Body: **Jost** (geometric 1920s sans, OFL; static Regular 400 and Bold slot 600 instanced from
  the variable font) for all running text and numbers. Body 13 to 16, money 19 bold.
- Fonts ship in `src/bdo_empire/assets/fonts` and load privately at start (no install).

## Shape and ornament

- Corners are square everywhere (`corner_radius=0`).
- Plates: PANEL with a 1px GOLD_LO frame and four stepped gold corner brackets.
- Ornaments, all drawn with Pillow: diamond markers, a hairline divider with a centre diamond,
  a sunburst fan that fades at its edges, the stepped-arch medallion around Blight.
- Icons: one gold stroke on a 24-unit grid (`deco.icon`); no emoji in the interface.
- Roman numerals I-V number the five stages (the sequence is real information).

## Components

- Primary button: GOLD fill, INK Marcellus caps, GOLD_HI border; disabled drops to RAISED/DIM.
- Secondary button: transparent with GOLD_LO border, IVORY Jost text, gold icon.
- Stepper: numeral + name in caps; current lit GOLD_HI between diamonds, done TAUPE with a
  verdigris check, upcoming DIM. Fixed-size slots so it never reflows.
- Dialogue plate: medallion portrait (132x152), "BLIGHT" nameplate with divider, line in IVORY 16.
- Cards: RAISED with a constant 2px border whose colour switches (LINE to GOLD) on selection, so
  toggling never changes layout.
- Toasts: RAISED with gold frame; achievements in Marcellus GOLD_HI with a medal icon.
- Celebration: black canvas, gold sunburst, double-framed title, falling coins with a lit diamond.

## Blight

`blight_art.py`: a dapper raccoon bust in a black tailcoat with satin lapels, white cuffs, gold
bow tie, cufflinks and diamond pin; amber eyes, layered fur (rim shading, top-left light,
directional strokes). Moods: normal, judge, happy, wow, wink, blink.
