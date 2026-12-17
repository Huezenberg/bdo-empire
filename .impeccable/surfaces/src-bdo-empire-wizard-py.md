---
version: 1
slug: "src-bdo-empire-wizard-py"
primary_target: "src/bdo_empire/wizard.py"
related_targets: []
---

# Surface: goals wizard (all five stages + welcome)

Scope: whole wizard window (shell, Blight panel, five stages, toasts, save celebration).
Mode: Operate. Audience: BR Black Desert players planning worker empires.
Constraints: customtkinter on Windows, portable exe, behaviour and file formats unchanged.

## Direction contract

- **THESIS:** The wizard is a gilded Art Deco salon programme in which Blight is the maître d';
  it refuses the stock grey customtkinter dashboard with emoji chips and rounded green pills.
- **OWN-WORLD:** Warm lacquer black grounds (#0c0b09, panels #15130f), aged gold lines and fills
  (#b8964f, highlight #dcc07e, oxidised #6e5a30), ivory text (#ece3cf) and warm taupe secondary
  (#a2967e); verdigris for gain, garnet for loss. Sharp or stepped corners, hairline gold frames
  with corner brackets, diamond markers, sunburst fans, Roman numerals; inscriptional small-caps
  display face (Marcellus SC) over a geometric 1920s sans (Jost); line icons drawn in one gold stroke.
- **STORY:** The player reads where they are (I to V), picks items, sets how much of the map they
  want, adds crates, optionally prices a crafting batch, saves the scroll and opens the optimizer.
- **FIRST VIEWPORT:** Black window; top band with the title in gold small caps left, the five
  stages as a menu of Roman numerals right, the current one lit in gold between diamonds. Below, a
  dialogue plate: Blight in a stepped arch medallion with a sunburst behind him, name plate,
  his line in ivory. Welcome body: "A Jornada" as a stage menu I-V and one gold primary button.
- **FORM:** seed: none (pinned) "estilo art deco, dourado envelhecido e preto bem elegante, UI baseada na UI do jogo clair obscur expedition 33"
- **FINISH:** "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"
