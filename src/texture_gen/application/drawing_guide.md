# Drawing guide

You are the artist: the texture is what you write in the grid, one character per pixel. The tool
only paints it, checks it and shows it. Never describe a drawing and hope: draw, look, correct.

## 1. Before drawing

Write down for yourself, from the user's words and images:

| Decide | How |
|---|---|
| **What makes it recognizable** | 2 or 3 features that must be readable in 16 pixels (a curved blade, a gold guard, a glowing crack). Everything else is optional. |
| **Palette** | 2 to 4 tones per material, 6 to 12 colors in total. Colors the user names are used exactly. |
| **View** | Items: flat, tools on the diagonal from the bottom left (handle) to the top right (head). Blocks: straight on. |
| **Neighbors** | Which game texture sits next to it? Look at 1 or 2 with `get_vanilla_texture` for density, contrast and size. Take the style, never copy the drawing. |

The description decides *what* it is; an image decides *how it looks*. With an image, call
`analyze_reference` for its colors and use them in the legend (`ref:N`).
Ask the user only about what changes the drawing and cannot be guessed.

## 2. Drawing, in this order

1. **Silhouette.** Fill the outline with one color. If the shape alone does not say what it is,
   details will not save it. An item fills about 12 to 16 pixels of its longer side.
2. **Volume.** Light comes from the **top left**: lighter tones on the top and left of every form,
   darker on the bottom and right. Shade the form, not the border: bands parallel to the outline
   look flat.
3. **Details.** The features from step 1, a highlight of 1 to 3 pixels, a crack, a rivet.
4. **Edges.** Items: a 1 px outline drawn by you, in a very dark tone of the material next to it
   (never pure black). Blocks: no outline around the canvas.

## 3. Rules that make it look like Minecraft

- **Ramps shift hue**: shadows a little toward blue or purple, lights toward yellow. Do not only
  darken.
- **Contrast between tones is clear.** Two tones you can hardly tell apart are one tone.
- **Clusters, not noise.** Pixels of a tone form groups of 2 to 6. Single pixels only for a
  sparkle or an eye. A checkerboard is always wrong.
- **Clean diagonals**: steps of the same length (1-1-1, 2-2-2), not 1-3-1.
- **Blocks tile.** Column 15 touches column 0 and row 15 touches row 0. Forms cut by one border
  continue on the opposite one. Spread the details: one strong mark repeats as an ugly pattern.
- **Irregular nature, regular craft**: ores, dirt and leaves vary in size and place; bricks,
  planks and machines line up.
- 32 and 64 px allow more detail, with the same rules: bigger clusters, not more noise.

## 4. Writing the grid

- Every row has the same number of characters (16 for a full face). Count them. A wrong width or
  an unknown character is an error that says where.
- `.` paints nothing: transparent in items, the layer below in blocks and mobs.
- Pick letters you can remember: `k` outline, `w` highlight, one letter per tone.
- The drawing comes out exactly as written. Outline, seam blending and orphan removal are off
  unless you ask for them in `post`.
- A legend character can name a material, to use the drawing of a game texture inside the grid.
- Symmetric things: draw the left half and set `"mirror": "x"` on the layer.
- Small change: `patch_texture` (it stays in the saved spec). Larger change: edit the rows and
  generate again; a new spec without `edits` drops the patches.

## 5. Looking at the preview (every time)

- At the real size (SLOT, TILE 3×3, CUBE or the 3D views), is it obvious what it is?
- Is every feature the user asked for there, in the color they asked for?
- Is the light on the top left everywhere?
- Block: does the 3×3 show lines at the seams, or one mark repeating?
- Report issues are advice for a drawing: `ORPHANS` is fine for a sparkle, `NOT_SEAMLESS` for a
  framed block. Fix them when they are mistakes.

Correct and generate again while you see something wrong. Then show the user the preview and say
what you decided (palette, features), so the next request can keep the same style.

## 6. Examples

### Item: obsidian sword with a gold hilt

```json
{
  "name": "obsidian_sword", "kind": "item", "mode": "compose",
  "compose": {
    "legend": {
      "k": "#150f22", "m": "#33254d", "l": "#5a4480", "w": "#a58fd0",
      "n": "#7a4a12", "o": "#c9871f", "y": "#f2c440", "s": "#5b3a1e", "t": "#8a5c30"
    },
    "layers": [{"shape": {"type": "grid", "rows": [
      ".............kkk",
      "............klwk",
      "...........klwmk",
      "..........klwmk.",
      ".........klwmk..",
      "........klwmk...",
      "..nn...klmmk....",
      "..nyn.klwmk.....",
      "...nynlwmk......",
      "...noywmk.......",
      "....noyn........",
      "...stnoyn.......",
      "..stn.noyn......",
      ".nysn..nnn......",
      "noyn............",
      ".nn............."
    ]}}]
  }
}
```

### Block: ruby ore over the game's stone

The stone comes from the game (a material); the gems are drawn, with a dark `o` shadow that sets
them into the rock. Without the game installed, draw the stone too, with 3 or 4 grays.

```json
{
  "name": "ruby_ore", "kind": "block", "mode": "compose",
  "compose": {
    "materials": {
      "stone": {"color": "#7d7d7d", "hue_shift": 0.0, "pattern": "vanilla:block/stone"}
    },
    "legend": {
      "o": "#4f4a4c", "d": "#7a1226", "r": "#b3283a", "l": "#e0586a", "w": "#ffc4c4"
    },
    "layers": [
      {"material": "stone"},
      {"shape": {"type": "grid", "rows": [
        "................",
        "...llr..........",
        "..lwlrd....ll...",
        "..lrrrdo..lwrd..",
        "..rrddoo..lrrdo.",
        "...ddoo...rddoo.",
        "....oo.....oo...",
        ".....ll.........",
        "....lwrd....lr..",
        "....lrrdo..lwrd.",
        "....rddoo..rddo.",
        ".....ooo....oo..",
        ".lr.....lll.....",
        "lwrd...lwrrd....",
        "rrddo..rrrddo...",
        ".ooo....oooo...."
      ]}}
    ]
  }
}
```

A block whose faces differ (grass, a log, a furnace) uses `"faces": {"top": [...], "side": [...],
"bottom": [...]}` in place of `layers`, with the same legend. Draw the edge where two faces meet
so that it continues: the grass of `top` hangs over the first rows of `side`.

### Mob: a face drawn on the creeper model

Cover every part with a material first, then draw each face in its own coordinates (sizes in
`list_models`). `glow` is an exact color that also goes to the layer that shines in the dark.

```json
{
  "name": "moss_creeper", "kind": "entity", "mode": "compose",
  "compose": {
    "model": "creeper",
    "materials": {
      "moss": {"color": "#5f7f3a", "hue_shift": 0.03, "pattern": "noise"},
      "glow": {"color": "#ffe27a", "shades": 1, "emissive": true}
    },
    "legend": {"k": "#1c2614", "d": "#3c5226", "g": "glow"},
    "layers": [
      {"part": "head", "material": "moss"},
      {"part": "body", "material": "moss"},
      {"part": "right_hind_leg", "material": "moss"},
      {"part": "left_hind_leg", "material": "moss"},
      {"part": "right_front_leg", "material": "moss"},
      {"part": "left_front_leg", "material": "moss"},
      {"part": "head", "face": "front", "shape": {"type": "grid", "rows": [
        "........",
        ".dd..dd.",
        ".kk..kk.",
        ".kg..gk.",
        "...kk...",
        "..kkkk..",
        "..kkkk..",
        "..k..k.."
      ]}}
    ]
  }
}
```
