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
| **Size** | 16 is the game's size: prefer it. Use 32 when the features do not fit (a wide engraved blade, an ornate guard): a blurred 16 is worse than a clear 32. |
| **Neighbors** | Which game texture sits next to it? Look at 1 or 2 with `get_vanilla_texture` for density, contrast and size. Take the style and the colors of the material (obsidian, blaze rod), never copy the drawing. |

The description decides *what* it is; an image decides *how it looks*. With an image, call
`analyze_reference` for its colors and use them in the legend (`ref:N`), and **measure it**: how much
of the length is blade, guard and handle, how wide is each one compared to the length. Turn those
shares into pixels before drawing. From the corner (0, 31) to (31, 0) there are 32 steps: a handle
of 30% takes 10 of them.
An image pasted in the chat reaches the tools with `get_chat_image`: call it as soon as you see one.
**If the image is already pixel art** (you can see its square pixels), do not redraw it: see "Start
from a drawing" below.
Ask the user only about what changes the drawing and cannot be guessed.

## 2. Drawing, in this order

1. **Silhouette.** Fill the outline with one color. If the shape alone does not say what it is,
   details will not save it. An item fills about 12 to 16 pixels of its longer side.
2. **Volume.** Light comes from the **top left**: lighter tones on the top and left of every form,
   darker on the bottom and right. Shade the form, not the border: bands parallel to the outline
   look flat.
3. **Details.** The features from step 1, a highlight of 1 to 3 pixels, a crack, a rivet.
4. **Edges.** Items have an edge 1 px wide in tones of the material next to it, and it is **not the
   same all around**: a middle or light tone on the top left, the darkest one on the bottom right.
   A uniform dark outline looks like a sticker. Blocks: no outline around the canvas.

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

### Long and slanted things: `band`

A blade, handle, rod or beam is one cross-section carried along an axis. Counting it by hand on a
diagonal goes wrong; a `band` layer does the counting and you still choose every color:

- `sections`: what one **column** reads from top to bottom, light side first. `"plwlkdddkpmdk"` is
  edge, bevel, groove, recessed panel, groove, bevel, dark edge. For a nearly vertical axis it is
  one row, left to right.
- Several sections are used in turn, one per pixel of advance from `start`: bands of a handle,
  engravings, glints on the edge. Keep a change for 2 or 3 sections, or it becomes noise.
- `tip`: length of the point at `end`. The edges follow it, like a real bevel.

Put a `grid` on top for what is not regular: guard, gem, chips, pommel.

### Large areas: materials and shapes

A material is a color with its own tones: good for backgrounds, stone, planks and mobs.

- `"materials": {"stone": {"color": "#7a7a7a", "pattern": "vanilla:block/cobblestone"}}` borrows the
  light and dark drawing of a game texture (wood: `block/oak_planks`, metal: `block/iron_block`).
  `"noise"` is a soft variation, `"shades": 1` the exact color, `"emissive": true` glows (mobs).
- Paint it with `{"material": "stone", "shape": {...}, "shading": "dome"}`. Shapes: `fill` (default),
  `rect` {x, y, width, height}, `ellipse` {cx, cy, rx, ry}, `polygon` {points}, `line` {points,
  width}, `pixels` {points}. `bevel` and `dome` light the top left.
- Layers paint in order. `"mirror": "x"` repeats one mirrored, `"erase": true` cuts a hole.
- See-through things (glass, ice, slime, ghosts): colors with alpha in the legend, `"#8040c080"`.
  Keep the frame or the outline solid, and 2 or 3 brighter, more solid pixels as a reflection.
- A block whose faces differ: `compose.faces` with `top`, `side`, `bottom`, `front`, `back` or `all`,
  instead of `layers`. A log is `top` and `side`; a furnace adds `front`.

### From a photo or a painting

`analyze_reference` numbers its color groups (`ref:0` is the largest). With `compose.reference`
{path, colors}, `ref:N` works as a color, `{"type": "region", "colors": [0, 2]}` paints that part of
the image, fitted to the canvas or to a box, and the preview compares both. A region is only a rough
base: draw over it with a grid.

### Things that thicken and thin: `taper`

A club, horn, tooth, bottle or flame is an axis plus its width at a few points. Do not count it by
hand and do not stack ellipses: a `taper` layer works out the outline, equal on both sides.

- `points`: the axis, from start to end. Two make it straight, three or more a curve.
  `[7.5, 3]` is between columns 7 and 8: use it for an even width (a bottle).
- `widths`: `[[0, 2], [0.4, 2.4], [0.75, 6.4], [1, 5]]` is a thin handle, a head that swells and a
  slightly narrower end. Measure them on the image: width of each part / length.
- `section`: tones from the light side to the dark one, stretched to the width (`"lmmd"`).
- `outline`: `"ok"` is a 1 px edge, `o` on the light side and `k` on the dark one. Where the shape
  is one or two pixels wide only the edge or the tone fits: about 2.4 gives edge, tone, edge.
- `cap`: `"round"` for clubs and bones, `"flat"` for bottles and cut wood.

Put a `grid` on top for teeth, bands, a cork or the grain of the wood. Groups of 2 or 3 pixels
that touch the outline read as spikes; loose pixels read as dirt.

### Start from a drawing: `sprite`

Editing a good drawing beats inventing one. Two sources:

- `import_pixel_art` reads the user's pixel art image, pixel by pixel, and saves each drawing in it.
  Look at the sheet: same silhouette, same features? If not, call it again with `pixels`.
- Any block or item of the game, by its name (`item/mace`). Turn it into the user's item: a copy
  with nothing changed is not a new item.

A layer: `{"shape": {"type": "sprite", "name": "ogre_club", "straighten": true}}`

- It brings its own colors. `colors` replaces some of them, by the characters of its legend.
- `box` takes a part: two layers with different boxes, the second with another `x`, make a handle
  longer or move a head. Without `x`/`y` the drawing is centered.
- "Make it straight" means `straighten` (slides columns until the axis is at 45 degrees), **not** a
  new drawing. Do what was asked and keep the rest as it was.
- Small corrections: a `grid` on top, or `patch_texture`. Cut with `"erase": true`.
- More than 16 pixels: `size` 32. Never squeeze it into 16; that is a different drawing.

### Mobs: `kind: "entity"`

- `compose.model` is a game model (`list_models` gives the rectangle of every face) or a new one:
  `{"parts": [{"name": "head", "pivot": [0, 12, 0], "cubes": [{"origin": [-4, 12, -4], "size":
  [8, 8, 8]}]}]}`. One unit is one pixel, y goes up, the feet are at y 0, the mob looks to -z and +x
  is its right. A zombie is 32 tall and its head 8x8x8. Leave `uv` out: the boxes are placed for you.
- A layer takes `part`, `face` (`front`, `back`, `left`, `right`, `top`, `bottom`, the strip `sides`
  or `all`) and `cube` (which box). Its grid starts at the corner of that face.
- First a material on every part, so there are no holes; then faces and details with grids.
- To recolor a game mob: `mode: "vanilla"`, one rule per part, with `area` [x, y, width, height] read
  on the 8 px grid of the preview.
- The result has a `.bbmodel` with the texture on it, to animate or edit in Blockbench.

### Mobs with tails, wings, many legs: linked parts

Write one link, one wing or one leg; the tool writes the others and works out where they end up.

- `parent`: the part follows the turns of another. `at` puts its joint, measured from the joint of the
  parent; its boxes are then measured from its own joint (`[0, 0, 0]` is the joint).
- `repeat`: `{"count": 7, "step": [0, 0, 7], "rotation": [6, 0, 0], "end_scale": 0.3}` is a chain that
  bends and gets thin. Boxes 1 or 2 px longer than the step leave no gap when it bends. With
  `"linked": false` the copies stand side by side: a row of spikes (`step`), a ring of legs (`rotation`).
- What has a repeated part as `parent` goes on the tip of the chain, or on every copy of a row.
- `mirror_as: "left_wing"` makes the other side, with the same texture.
- A layer with `part: "tail"` paints every link; `tail_3` only that one. The `.bbmodel` keeps the links.

### Skin all around: `coat`

One layer over every face of a part, going on around the corners and from link to link. Use it for the
skin, fur, armor, bark or stone; then eyes, mouth, marks and highlights with grids, by hand.

- `gradient`: `tones` from start to end, `toward` down by default. Dark back to light flank: `"kdml"`.
- A light belly is a gradient with an `area`: `{"y": [0, 0.3]}` (y 0 is the lowest, z 0 the front).
- `scales`, `plates`, `spots`: `tones` from the edge to the middle. `.` leaves what is below:
  `"k.."` draws only the rims of the scales. `size` 5 to 8 reads well; `mirror: "x"` for animals.
- `span: "group"` runs a gradient along a whole tail. Glowing dots: a character whose material is
  `emissive`.
- Two or three coats per part are enough. Leave calm areas: a pattern everywhere hides the face.

### Wings, fins, leaves: `web` on a flat box

A box with a side of 0 is a blade. Say where the ribs are, from root to tip, each beside the next one;
the skin is stretched between them. `dip` bends the edge in, `"edge": "ragged"` tears it. With
`"through": true` the other face gets the same drawing. On `top` of a wing to the mob's right, column 0
is the tip side and row 0 the back; on `left`, column 0 is the front; on `right`, the back.

```json
{"name": "reef_wyrm", "kind": "entity", "mode": "compose", "compose": {
 "model": {"parts": [
  {"name": "body", "pivot": [0, 14, 0], "cubes": [{"origin": [-6, 8, -8], "size": [12, 12, 16]}]},
  {"name": "head", "parent": "body", "at": [0, 1, -8], "rotation": [-8, 0, 0],
   "cubes": [{"origin": [-7, -6, -14], "size": [14, 12, 14]}]},
  {"name": "horn", "parent": "head", "at": [5, 5, -3], "rotation": [50, 0, 0], "mirror_as": "left_horn",
   "cubes": [{"origin": [-1.5, -1, -1.5], "size": [3, 6, 3]}], "repeat": {"count": 3,
   "step": [0, 5, 0], "rotation": [14, 0, 0], "end_scale": 0.4}},
  {"name": "tail", "parent": "body", "at": [0, 0, 7], "cubes": [{"origin": [-5, -5, 0],
   "size": [10, 10, 9]}], "repeat": {"count": 7, "step": [0, 0, 7], "rotation": [5, 0, 0],
   "end_scale": 0.3}},
  {"name": "wing", "parent": "body", "at": [5, 5, -6], "rotation": [0, 0, 20],
   "mirror_as": "left_wing", "cubes": [{"origin": [0, 0, 0], "size": [30, 0, 22]}]}]},
 "legend": {"k": "#14202b", "d": "#22394a", "m": "#345a6b", "l": "#4f8590", "w": "#cfd6b4",
  "v": "#a9b394", "b": "#d8cfa6", "t": "#fff6cf", "r": "#3a1420", "e": "glow"},
 "materials": {"glow": {"color": "#7ff5e0", "shades": 1, "emissive": true}},
 "layers": [
  {"part": "body", "shape": {"type": "coat", "pattern": "gradient", "tones": "kdml"}},
  {"part": "body", "mirror": "x", "shape": {"type": "coat", "pattern": "scales", "tones": "k..",
   "toward": "back", "size": 6}},
  {"part": "body", "shape": {"type": "coat", "pattern": "gradient", "tones": "vw",
   "area": {"y": [0, 0.3]}}},
  {"part": "tail", "shape": {"type": "coat", "pattern": "gradient", "tones": "kdml"}},
  {"part": "tail", "shape": {"type": "coat", "pattern": "gradient", "tones": "vw",
   "area": {"y": [0, 0.3]}}},
  {"part": "tail", "mirror": "x", "shape": {"type": "coat", "pattern": "spots", "tones": "e",
   "size": 1.5, "spacing": 6, "area": {"y": [0.45, 0.6]}}},
  {"part": "head", "shape": {"type": "coat", "pattern": "gradient", "tones": "kdml"}},
  {"part": "head", "shape": {"type": "coat", "pattern": "gradient", "tones": "vw",
   "area": {"y": [0, 0.25]}}},
  {"part": "horn", "shape": {"type": "coat", "pattern": "gradient", "tones": "vbt", "toward": "up",
   "span": "group", "edge": "straight"}},
  {"part": "head", "face": "front", "mirror": "x", "shape": {"type": "grid", "x": 1, "y": 2, "rows": [
   "kk....", "kekk..", ".keek.", "..kk..", "......", "rrrrrr", "rtrrtr", "vtvvtv"]}},
  {"part": "head", "face": "left", "through": true, "shape": {"type": "grid", "x": 0, "y": 3, "rows": [
   "kkkk....", "keek....", ".kk.....", "........", "rrrrrrr.", "trrtrr..", "tvvtv..."]}},
  {"part": "wing", "face": "top", "through": true, "shape": {"type": "web", "tones": "dmm",
   "rib": "bbt", "dip": 0.3, "ribs": [[[29, 19], [15, 21], [1, 18]], [[29, 19], [5, 8]],
   [[29, 19], [17, 1]], [[29, 19], [27, 7]]]}}]}}
```

### Worn armor: `armor`

What goes around the body is one texture apart from the four icons. `kind: "entity"`, `"model":
"armor_outer"` (helmet, chestplate, sleeves, boots) or `"armor_leggings"` (belt and legs), and
`"armor": {"material": "salamander", "layer": "outer"}` (or `"leggings"`), with the same material.

- Parts: `helmet`, `chestplate`, `right_sleeve`, `right_boot`; `belt`, `right_legging`. The left side is
  the right one mirrored: paint only the right.
- A `coat` per part, then badges and edges with grids. Empty pixels show the body: cut the face out of
  the helmet with `"erase": true`, end the sleeve above the elbow with `"area": {"y": [0.5, 1]}`, and the
  boot below the knee with `{"y": [0, 0.5]}`.
- Horns, shoulder pads, a crest: `"layer": "full"`, all pieces in one texture, and `compose.model`
  {"parts": [...]} with only the new parts, whose `parent` is a piece. It becomes a `.bbmodel` for
  GeckoLib (anima3d); the game's own armor cannot show boxes.
- Icons and armor share the legend: same metal, same trim.

### A ready-made 3D model: `import_model`

The user has a `.bbmodel` (theirs, or one you made before)? Open it with `import_model`; never
describe its boxes again. Then `"kind": "entity"` with `"model": "<name>"`, and as the first layer
`{"shape": {"type": "sprite", "name": "<name>"}}`, which is its texture as it is. Paint on top with
`part` and `face` layers (`list_models` with that name gives the rectangles). The `.bbmodel` that
comes out keeps the groups and animations. `parts: ["club"]` takes only what the mob holds.

### 3D in the hand: an item with a model

The game shows some items flat in the inventory and as a 3D model in the hand (spyglass, trident).
Do it when the user wants a 3D weapon, or the one a mob carries. Make two textures: the flat icon as
always, and an item with `compose.model`: new boxes, or a part taken from a mob with `import_model`.

```json
{"name": "iron_mallet_in_hand", "kind": "item", "mode": "compose", "compose": {
 "model": {"parts": [
  {"name": "handle", "cubes": [{"origin": [-1, 0, -1], "size": [2, 16, 2]}]},
  {"name": "head", "cubes": [{"origin": [-5, 16, -3], "size": [10, 6, 6]}]}]},
 "materials": {"wood": {"color": "#6b4423", "pattern": "noise"},
  "iron": {"color": "#a9b2ba", "pattern": "noise"}},
 "layers": [{"part": "handle", "material": "wood"},
  {"part": "head", "material": "iron", "shading": "bevel"}]},
 "in_hand": {"grip": [0, 3, 0], "tip": "up", "icon": "iron_mallet"}}
```

`grip` is the point of the model inside the fist and `tip` where the far end points in the model (a
mob's club usually points `"north"`). Leave `icon` out to show the model in the inventory too. The
result has `<name>.item.json`, the model for the game; `export_texture` puts it in the mod.

### Blocks with their own shape: `compose.model`

An altar, lantern, bell, nest or open book is boxes, like a mob: `kind: "block"` with `compose.model`.
The block goes from 0 to 16 on each axis, y 0 is the ground and the front looks to -z. Think of what
holds what: foot, body, top. Boxes 1 px thinner or wider than their neighbor already give an edge.

- `"block": {"placement": "facing"}` turns it to the player. `states` are other looks, by property:
  `{"lit=true": {"layers": [...]}}` paints over the main drawing, and a state with its own `model`
  has other boxes. A cube works too: `{"lit=true": {"faces": {"front": [...]}}}`.
- Look at ON THE GROUND: beside a whole block, is it the size it should be?

```json
{"name": "brazier", "kind": "block", "mode": "compose", "compose": {
 "model": {"parts": [
  {"name": "foot", "cubes": [{"origin": [4, 0, 4], "size": [8, 2, 8]}]},
  {"name": "stem", "cubes": [{"origin": [6, 2, 6], "size": [4, 6, 4]}]},
  {"name": "bowl", "cubes": [{"origin": [2, 8, 2], "size": [12, 5, 12]}]}]},
 "materials": {"iron": {"color": "#4a4d57", "pattern": "noise"},
  "coal": {"color": "#2b2523", "pattern": "noise"}, "ember": {"color": "#f08a24", "shades": 3}},
 "layers": [{"material": "iron"}, {"part": "bowl", "material": "iron", "shading": "bevel"},
  {"part": "bowl", "face": "top", "material": "coal", "shape": {"type": "rect", "x": 1, "y": 1,
   "width": 10, "height": 10}}]},
 "block": {"states": {"lit=true": {"layers": [{"part": "bowl", "face": "top", "material": "ember",
  "shape": {"type": "ellipse", "cx": 5.5, "cy": 5.5, "rx": 4, "ry": 3.5}}]}}}}
```

### Plants: `block.shape`

A plant is one drawing with empty pixels around it, shown on blades: `cross` (flower, mushroom,
sapling), `crop` (a field, four blades), `flat` (on the ground or water), `wall` (ivy).

- It is seen from the side and from far: a clear silhouette first, 3 to 5 tones, holes between the
  leaves. A full square of green reads as a box.
- A `cross` stands on its last row: the stem reaches it, 1 to 3 px wide.
- Two blocks high: `compose.layers` is the lower half and `block.upper` the upper one. The stem leaves
  row 0 of the lower one and goes on in row 15 of the upper one, in the same columns.
- It grows: `block.stages`, each with its `layers` (and `upper`); `compose` keeps the legend. Same
  plant every time, taller and with more color at the end. `ages: [0, 2, 4, 7]` is 4 drawings for 8 ages.
- `potted: true` adds the one in the flower pot. `icon: "name"` is another texture for the item (seeds).

### Particles: `particle`

Sparks, smoke, dust, magic. `"kind": "particle"`, 8×8 unless you say (16 or 32 for smoke and large
leaves). You draw the frames and describe the movement; the tool plays it, by day and at night, beside
a whole block.

```json
{"name": "spark", "kind": "particle", "mode": "compose",
 "compose": {"legend": {"w": "#f4fff0", "l": "#a8f59a", "g": "#4fd06a"}},
 "particle": {"frames": [
   [{"shape": {"type": "grid", "x": 2, "y": 2, "rows": [".ll.", "lwwl", "lwwl", ".ll."]}}],
   [{"shape": {"type": "grid", "x": 2, "y": 2, "rows": ["....", ".wl.", ".lg.", "...."]}}]],
  "motion": {"emitter": {"shape": "ring", "size": [1.5, 0, 1.5], "count": 3, "every": 3},
   "direction": "up", "speed": [0.04, 0.07], "swirl": 8, "glow": true}}}
```

- At 8 pixels only a simple shape reads: a dot, a star, a drop, a curl. No outline.
- A particle that ends loses pixels from frame to frame; only fading looks cheap.
- Movement starts fast and settles: more `speed` with a lower `drag` (0.85) beats a slow even drift.
- Distances are blocks, times are ticks (20 = 1 second). `gravity` 1 falls, -0.1 rises like smoke.
- `scale` 1 has the pixels of a block; most of the game's particles are 0.3 to 0.7.
- One drawing in several colors: draw it in white and light gray and use `tint`.
- LOOK at both rows: light colors vanish by day, dark ones at night. `additive` only adds light.
- The game takes the images and their list. How they move is code: the mod gets your numbers in
  `particle_motion/<name>.json`. Say so to the user.

### Pieces of a screen: `gui`

Panels, buttons, slots, bars, tree nodes. `"kind": "gui"`: several pieces in one spec, on one sheet, with
one legend, so that they match. Each has its size, its states and its borders.

```json
{"name": "stone_gui", "kind": "gui", "mode": "compose",
 "compose": {"legend": {"k": "#1e1b22", "l": "#8d8796", "m": "#5a5563", "d": "#3a3642", "g": "#e8c25a",
  "s": "#24212a", "b": "#3f7fe0", "w": "#a8d0ff"}},
 "gui": {"pieces": [
  {"name": "button", "size": [8, 8], "stretch": {"type": "nine_slice", "border": 2}, "show_at": [[60, 20]],
   "layers": [{"shape": {"type": "grid", "rows": [".kkkkkk.", "kllllldk", "klmmmmdk", "klmmmmdk",
    "klmmmmdk", "klmmmmdk", "kldddddk", ".kkkkkk."]}}],
   "states": {"hover": [{"shape": {"type": "grid", "rows": [".gggggg.", "g......g", "g......g", "g......g",
    "g......g", "g......g", "g......g", ".gggggg."]}}]}},
  {"name": "mana_bar", "size": [12, 5], "fill": "right",
   "layers": [{"shape": {"type": "grid", "rows": [".kkkkkkkkkk.", "kssssssssssk", "kssssssssssk",
    "kssssssssssk", ".kkkkkkkkkk."]}}],
   "states": {"full": [{"shape": {"type": "grid", "x": 1, "y": 1, "rows": ["wwwwwwwwww", "bbbbbbbbbb",
    "bbbbbbbbbb"]}}]}}]}}
```

- Light from the top left: light edge on the top and left, dark on the bottom and right, 1 pixel each. A
  slot is the opposite: it is sunk.
- Low contrast inside a panel, so that text reads. Decoration goes to the corners: with `nine_slice` they
  never change, while edges and middle repeat.
- Usual sizes: slot 18×18, icon 16×16, button 20 tall, bar 5 tall, text 8 tall.
- `states` go over the normal look; `replace` draws one from nothing. Change shape or light, not only the
  hue.
- `show_at` with the real sizes shows how it will look. `fill` makes a bar: normal is empty, `full` is full.
- New pieces go at the end. `<name>.gui.json` has the place of each one.
- A piece of the game as the start: `{"type": "sprite", "name": "gui/widgets", "box": [0, 66, 200, 20]}`
  (1.20.1); from 1.20.2 on each piece is a texture, `gui/sprites/widget/button`.

### Whole screens: `preview_screen`

A skill tree, a bar over the game, a book, a chest. First the pieces (`gui`) and the icons (items), then
`preview_screen` with the place of each element. It draws with the game's own font.

`{"name": "skill_tree", "elements": [{"id": "panel", "type": "piece", "piece": "stone_gui/button", "size": [200, 140],
"anchor": "center", "children": [{"id": "title", "type": "text", "text": "Magic", "anchor": "top", "at": [0, 8]}, …]}]}`

- `at` goes from the `anchor` point of the parent to the same point of the element. What belongs together
  goes in `children`: an icon in its node, a text on its panel.
- A tree: nodes are pieces with states (locked, open, bought), `line` with `"link": ["root", "fire"]`. Give
  the path already bought another color, and write its lines last: they cover the others. Leave at least
  half a node between nodes.
- Larger than the window: `canvas` and `scroll`; titles and points left are `"fixed": true`.
- Over the game (mana, powers): `"background": "world"`, anchored to an edge; the hotbar takes 182×22 at the
  bottom center, hearts and food the 17 pixels above it.
- See other moments with `name` and `overrides`: an empty bar, a longer text, every node bought.
- The mod gets the places in `gui_screens/<name>.json`; opening the screen is code. Say so to the user.

### Things that move: `animation`

Items and blocks only (a mob moves with its model). The still drawing must be good first: animate
it in a second step.

- A game texture that already moves (lava, fire, water, prismarine, magma): `mode: "vanilla"` with
  `"animation": "vanilla"` recolors every frame and keeps the game's timing. Best for "blue lava".
- Calculated `effects`, over your drawing: `pulse` (`colors`: only the glowing characters),
  `shine` (a glint across metal or a gem; `rest: 40` makes it wait 2 seconds between glints),
  `scroll` (`y: 1` flows down; the drawing must tile), `flicker` (flames; `area` keeps the stick
  still). `"animation": {"effects": [{"type": "pulse", "colors": ["g", "h"], "amount": 0.2}],
  "count": 8, "frametime": 3, "interpolate": true}`.
- Drawn `frames`: each one paints its `layers` over the base (`"replace": true`: without the base).
  2 to 4 frames are enough for an eye that blinks or a lever; `pingpong` plays them back.
- Calm things are slow (`frametime` 4 to 10), fire and sparks fast (2 or 3). Subtle beats strong:
  the player sees it all day. Look at the row of frames, and send the user the GIF.

## 5. Looking at the preview (every time)

- Set `"compare_with": "item/netherite_sword"` (or the closest game texture, `block/...` for a
  block): the preview shows both side by side, large and at inventory size. Does yours belong in the
  same game? Compare contrast, how dark the edges are, how busy it is.

- Tool, weapon or staff: set `"in_hand": "handheld"` (other items: `"generated"`). The preview adds
  the player's own view and what other players see. The game holds the item by the bottom left of
  the texture: is there enough handle below the hand's position, and does the shape read from the
  side? The same texture is used there; `export_texture` writes the pose in the item's model.
- A staff or spear looks short in the default pose, which is made for swords. Do not redraw it: give
  `in_hand` an object with `thirdperson` and `firstperson` (`rotation`, `translation`, `scale`).
  A larger `scale` shows more handle behind the hand; `translation` y slides the item along the
  hand, forward when it grows; `rotation` z leans it. A good start, held by the middle:
  thirdperson [0, -90, 35], [0, 3.5, 1], 1.6; firstperson [0, -90, 25], [0, 4, -4], 1.
- A longer handle, with everything else the same size, does not fit in a texture that already goes
  from corner to corner. Do as the game's spears: a second texture for the hand,
  `<name>_in_hand` with `size` 32, the same pixels plus the extra handle, and twice the `scale`.
  The inventory keeps the 16×16 one; `items/<name>.json` picks the texture by `display_context`.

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

### Item: spiked club, with a taper

The club is one `taper`; the grid only adds the bone spikes, in groups that touch its edge.

```json
{
  "name": "spiked_club", "kind": "item", "mode": "compose",
  "compose": {
    "legend": {
      "o": "#4a2b1a", "k": "#241210", "l": "#a8693a", "m": "#7d4a29", "d": "#5c3520",
      "w": "#f0e2cf"
    },
    "layers": [
      {"shape": {"type": "taper", "points": [[2, 13], [13, 2]],
        "widths": [[0, 2], [0.4, 2.4], [0.75, 6.4], [1, 5]],
        "section": "lmmd", "outline": "ok", "cap": "round"}},
      {"shape": {"type": "grid", "x": 6, "y": 1, "rows": [
        "..ww....",
        "..w.....",
        "........",
        "........",
        "w.......",
        "w.....ww",
        ".......w",
        "........",
        "..ww....",
        "...w...."
      ]}}
    ]
  }
}
```

A horn: `"points": [[3, 10], [8, 12], [12, 8], [13, 1]], "widths": [[0, 6], [0.5, 4.5], [1, 1.6]]`.
A bottle: `"points": [[7.5, 3], [7.5, 14]], "widths": [[0, 4], [0.3, 4], [0.55, 10], [0.85, 10],
[1, 8]]`, with a second, smaller taper for the liquid.

### Item in 32×32: greatsword from a photo, with bands and a grid

Measured on the photo: about 60% blade, a short wide guard, a thin handle. The colors come from the
game's obsidian and blaze rod, plus three lighter tones for the edge. With the game installed, add
`"compare_with": "item/netherite_sword"`.

```json
{
  "name": "obsidian_greatsword", "kind": "item", "size": 32, "mode": "compose",
  "compose": {
    "legend": {
      "k": "#06030b", "d": "#100c1c", "m": "#271e3d", "p": "#3b2754",
      "l": "#5a4478", "w": "#8a76a8", "h": "#c4b6d8",
      "1": "#953300", "2": "#bf5a00", "3": "#b36b19", "4": "#d8ae26",
      "5": "#ffc100", "6": "#fff32d", "7": "#fff87e"
    },
    "layers": [
      {"shape": {"type": "band", "start": [0, 31], "end": [9, 22],
        "sections": ["34421", "36621", "37722", "35521"]}},
      {"shape": {"type": "band", "start": [0, 31], "end": [1, 30], "sections": ["lwpmmkk"]}},
      {"shape": {"type": "band", "start": [11, 20], "end": [30, 1], "tip": 6, "sections": [
        "plwlkdddkpmdk", "plhlkmpdklpdk", "plhlkmmdklpdk", "plwlkddmkpmdk",
        "plwlkdmmkpmdk", "pllpkdddkpmdk", "pllpkmddkpmdk"
      ]}},
      {"shape": {"type": "grid", "x": 6, "y": 13, "rows": [
        "..........hw.",
        ".........hkkl",
        "lllll....wkkl",
        "lwdpplll..llk",
        "lwwdppppl....",
        ".lwwdpppmm...",
        ".lmwldpmmk...",
        ".lpmlldmmk...",
        ".lppmlldmmm..",
        "..lpmdlpdmk..",
        "...mmmdppdk..",
        "....mkkkppk..",
        "........mkk.."
      ]}}
    ]
  }
}
```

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
