"""Preview sheets: labeled panels laid out in rows, one PNG per texture."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

import numpy as np

from texture_gen.core.preview.canvas import SHEET_BG, canvas, check_rgba, paste
from texture_gen.core.preview.cube import iso_cube
from texture_gen.core.preview.font import render_text, text_size
from texture_gen.core.preview.grid import atlas_grid_overlay, pixel_grid_overlay
from texture_gen.core.preview.slot import inventory_slot
from texture_gen.core.preview.swatches import palette_swatches, top_color_swatches
from texture_gen.core.preview.upscale import tile_grid, upscale, zoom_to
from texture_gen.domain.color import Palette
from texture_gen.domain.types import Face, RGBAImage
from texture_gen.errors import GenerationError

MAX_SHEET_SIDE = 1568
"""Largest side of a sheet, in pixels (Claude reads images up to this size without reducing)."""
PAD = 12
"""Outer margin of the sheet."""
GAP = 12
"""Space between panels and between rows."""
LABEL_SCALE = 2
LABEL_HEIGHT = text_size("A", LABEL_SCALE)[0] + 4
"""Height reserved above each panel for its label (text + 4 px)."""

GRID_TARGET = 256
SLOT_TARGET = 128
INVENTORY_TARGET = 64
"""About the size of an item in the game's inventory."""
TILE_TARGET = 240
CUBE_TARGET = 256
ATLAS_TARGET = 512
"""Longest side of the enlarged atlas in an entity sheet (SPEC-017)."""
ATLAS_STEP = 8
"""Texture pixels between the grid lines (and coordinate labels) of an entity atlas."""
ATLAS_REDUCED_STEP = 32
"""The same for an atlas shown at its real size or reduced, where closer labels would touch."""
FACES_PER_ROW = 3
FACE_ORDER = (Face.ALL, Face.TOP, Face.BOTTOM, Face.SIDE, Face.FRONT, Face.BACK)


@dataclass(frozen=True)
class Panel:
    """One labeled image of a sheet.

    Attributes:
        label: Text drawn above the image (embedded font characters only).
        image: Opaque RGBA image.
    """

    label: str
    image: RGBAImage


def compose_sheet(rows: Sequence[Sequence[Panel]]) -> RGBAImage:
    """Lay out panels in rows, each under its label, on the sheet background.

    Args:
        rows: Panels per row, left to right; every row needs at least one panel.

    Returns:
        An opaque image.

    Raises:
        GenerationError: If there are no panels, a row is empty, or the sheet would exceed
            :data:`MAX_SHEET_SIDE` (choose smaller panel factors).
    """
    if not rows or any(len(row) == 0 for row in rows):
        msg = "a preview sheet needs at least one panel in every row"
        raise GenerationError(msg)
    labels = [[render_text(p.label, LABEL_SCALE) for p in row] for row in rows]
    for row in rows:
        for panel in row:
            check_rgba(panel.image, f"panel {panel.label!r}")
    widths = [
        [max(p.image.shape[1], t.shape[1]) for p, t in zip(row, row_labels, strict=True)]
        for row, row_labels in zip(rows, labels, strict=True)
    ]
    heights = [LABEL_HEIGHT + max(p.image.shape[0] for p in row) for row in rows]
    width = 2 * PAD + max(sum(w) + GAP * (len(w) - 1) for w in widths)
    height = 2 * PAD + sum(heights) + GAP * (len(rows) - 1)
    if max(width, height) > MAX_SHEET_SIDE:
        msg = (
            f"preview sheet would be {width}x{height} px, over the {MAX_SHEET_SIDE} px limit: "
            "use smaller panel factors or fewer panels per row"
        )
        raise GenerationError(msg)

    out = canvas(height, width, SHEET_BG)
    y = PAD
    for row, row_labels, row_widths, row_height in zip(rows, labels, widths, heights, strict=True):
        x = PAD
        for panel, label, cell_width in zip(row, row_labels, row_widths, strict=True):
            paste(out, label, y, x)
            paste(out, panel.image, y + LABEL_HEIGHT, x)
            x += cell_width + GAP
        y += row_height + GAP
    return out


def _slot(img: RGBAImage, target: int) -> RGBAImage:
    zoom = zoom_to(img, target)
    return inventory_slot(zoom.image, zoom.factor)


def _pixels(img: RGBAImage) -> tuple[str, RGBAImage]:
    """The zoom label and the texture with its pixel grid and coordinates."""
    zoom = zoom_to(img, GRID_TARGET)
    return zoom.label, pixel_grid_overlay(zoom.image, zoom.factor, zoom.every)


def item_panels(img: RGBAImage, palette: Palette | None = None) -> list[list[Panel]]:
    """Panels of an item sheet: ``[enlarged + grid] [inventory slot] [used palette]``.

    Args:
        img: The item texture, RGBA ``(N, N, 4)``.
        palette: Optional palette that orders the used-palette panel.

    Returns:
        One row of panels.
    """
    check_rgba(img, "item texture")
    label, pixels = _pixels(img)
    return [
        [
            Panel(f"PIXELS {label}", pixels),
            Panel(f"SLOT {zoom_to(img, SLOT_TARGET).label}", _slot(img, SLOT_TARGET)),
            Panel("PALETTE", palette_swatches(img, palette)),
        ]
    ]


def item_sheet(img: RGBAImage, palette: Palette | None = None) -> RGBAImage:
    """The preview sheet of an item (see :func:`item_panels`)."""
    return compose_sheet(item_panels(img, palette))


def _pick(faces: Mapping[Face, RGBAImage], *keys: Face) -> RGBAImage:
    """The first face present among ``keys``, else the first face in :data:`FACE_ORDER`."""
    for key in (*keys, *FACE_ORDER):
        if key in faces:
            return faces[key]
    msg = "no face to pick"  # pragma: no cover - faces is never empty here
    raise GenerationError(msg)  # pragma: no cover


def block_panels(
    faces: Mapping[Face, RGBAImage], palette: Palette | None = None
) -> list[list[Panel]]:
    """Panels of a block sheet.

    Faces (order ``all, top, bottom, side, front, back``, up to 3 per row) enlarged with a grid,
    then the row ``[tiling 3×3] [isometric cube] [used palette]``. The tiling uses ``side`` (or
    ``all``, else the first face); the cube uses ``top``/``all`` on top, ``side``/``all`` on the
    sides and ``front`` on the left when present. The palette joins the colors of every face.

    Args:
        faces: Face textures, all square and of the same size.
        palette: Optional palette that orders the used-palette panel.

    Returns:
        Rows of panels.

    Raises:
        GenerationError: If there is no face or the faces differ in size.
    """
    if not faces:
        msg = "a block preview needs at least one face texture"
        raise GenerationError(msg)
    ordered = [face for face in FACE_ORDER if face in faces]
    for face in ordered:
        check_rgba(faces[face], f"face {face.value!r}")
    shapes = sorted({faces[face].shape for face in ordered})
    if len(shapes) > 1:
        msg = f"all block faces must have the same size, got {[s[:2] for s in shapes]}"
        raise GenerationError(msg)

    face_panels = []
    for face in ordered:
        label, pixels = _pixels(faces[face])
        face_panels.append(Panel(f"{face.value.upper()} {label}", pixels))
    rows = [face_panels[i : i + FACES_PER_ROW] for i in range(0, len(face_panels), FACES_PER_ROW)]
    tiled = zoom_to(_pick(faces, Face.SIDE, Face.ALL), TILE_TARGET, 3)
    tile = tile_grid(tiled.image, 3, tiled.factor)
    top, side = (
        zoom_to(_pick(faces, face, Face.ALL), CUBE_TARGET, 4) for face in (Face.TOP, Face.SIDE)
    )
    front = None if Face.FRONT not in faces else zoom_to(faces[Face.FRONT], CUBE_TARGET, 4).image
    cube = iso_cube(top.image, side.image, front, scale=top.factor)
    every_face = np.concatenate([faces[face] for face in ordered], axis=1)
    rows.append(
        [
            Panel("TILE 3×3", tile),
            Panel("CUBE", cube),
            Panel("PALETTE", palette_swatches(every_face, palette)),
        ]
    )
    return rows


def block_sheet(faces: Mapping[Face, RGBAImage], palette: Palette | None = None) -> RGBAImage:
    """The preview sheet of a block (see :func:`block_panels`)."""
    return compose_sheet(block_panels(faces, palette))


def entity_panels(img: RGBAImage) -> list[list[Panel]]:
    """Panels of an entity (mob) sheet: ``[atlas + 8 px coordinate grid] [most used colors]``.

    The atlas is enlarged by the largest integer factor that keeps its longest side within
    :data:`ATLAS_TARGET` (64 px → ×8, 128 → ×4, 256 → ×2); a larger one is reduced. Grid lines
    and labels every :data:`ATLAS_STEP` pixels (more in a large atlas) give the coordinates of
    recolor ``area`` and ``patch_texture``.

    Args:
        img: The entity texture, RGBA ``(H, W, 4)`` (not necessarily square).

    Returns:
        One row of panels.
    """
    check_rgba(img, "entity texture")
    zoom = zoom_to(img, ATLAS_TARGET)
    step = ATLAS_STEP if zoom.factor > 1 else ATLAS_REDUCED_STEP
    atlas = atlas_grid_overlay(zoom.image, zoom.factor, step, zoom.every)
    return [
        [
            Panel(f"ATLAS {zoom.label}", atlas),
            Panel("PALETTE", top_color_swatches(img)),
        ]
    ]


def entity_sheet(img: RGBAImage) -> RGBAImage:
    """The preview sheet of an entity texture (see :func:`entity_panels`)."""
    return compose_sheet(entity_panels(img))


def _slots(images: Sequence[tuple[str, RGBAImage]], target: int) -> list[Panel]:
    """Each image in a slot, all about ``target`` pixels wide whatever their size."""
    return [Panel(label, _slot(img, target)) for label, img in images]


def game_row(result: RGBAImage, game: RGBAImage, *, tiled: bool = False) -> list[Panel]:
    """Panels ``[NEW] [GAME]``, large and then at inventory size (SPEC-023).

    Args:
        result: The new texture.
        game: The game texture to judge it against (any size).
        tiled: Repeat both 2×2 (blocks).

    Returns:
        One row of panels, to append to a sheet's rows.
    """
    check_rgba(result, "new texture")
    check_rgba(game, "game texture")
    if tiled:
        result, game = np.tile(result, (2, 2, 1)), np.tile(game, (2, 2, 1))
    images = (("NEW", result), ("GAME", game))
    return [*_slots(images, SLOT_TARGET), *_slots(images, INVENTORY_TARGET)]


def comparison_row(before: RGBAImage, after: RGBAImage) -> list[Panel]:
    """Panels ``[VANILLA] [NEW]``: the original texture and the result, enlarged side by side.

    Args:
        before: The texture as it was (e.g. the vanilla one).
        after: The texture as it is now, same size.

    Returns:
        One row of panels, to append to a sheet's rows.

    Raises:
        GenerationError: If the two images differ in size.
    """
    check_rgba(before, "original texture")
    check_rgba(after, "new texture")
    if before.shape != after.shape:
        msg = f"cannot compare a {before.shape[:2]} texture with a {after.shape[:2]} one"
        raise GenerationError(msg)
    old, new = zoom_to(before, SLOT_TARGET), zoom_to(after, SLOT_TARGET)
    return [
        Panel(f"VANILLA {old.label}", upscale(old.image, old.factor)),
        Panel(f"NEW {new.label}", upscale(new.image, new.factor)),
    ]
