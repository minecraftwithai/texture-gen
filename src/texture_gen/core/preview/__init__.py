"""Preview sheets: enlarged texture, pixel grid, tiling, isometric cube, slot and used palette.

Pure (NumPy only). Every function takes and returns ``RGBAImage``; outputs are opaque.
Main entry points: :func:`item_sheet`, :func:`block_sheet` and :func:`entity_sheet`.
"""

from texture_gen.core.preview.canvas import (
    CHECKER_DARK,
    CHECKER_LIGHT,
    LABEL_COLOR,
    SHEET_BG,
    SLOT_BG,
    SLOT_DARK,
    SLOT_LIGHT,
)
from texture_gen.core.preview.cube import iso_cube
from texture_gen.core.preview.font import render_text
from texture_gen.core.preview.grid import atlas_grid_overlay, pixel_grid_overlay
from texture_gen.core.preview.motion import frames_row, gif_frames
from texture_gen.core.preview.sheet import (
    MAX_SHEET_SIDE,
    Panel,
    block_panels,
    block_sheet,
    comparison_row,
    compose_sheet,
    entity_panels,
    entity_sheet,
    game_row,
    item_panels,
    item_sheet,
)
from texture_gen.core.preview.slot import inventory_slot
from texture_gen.core.preview.swatches import (
    palette_swatches,
    top_color_entries,
    top_color_swatches,
    used_colors,
)
from texture_gen.core.preview.upscale import Zoom, tile_grid, upscale, zoom_to

__all__ = [
    "CHECKER_DARK",
    "CHECKER_LIGHT",
    "LABEL_COLOR",
    "MAX_SHEET_SIDE",
    "SHEET_BG",
    "SLOT_BG",
    "SLOT_DARK",
    "SLOT_LIGHT",
    "Panel",
    "Zoom",
    "atlas_grid_overlay",
    "block_panels",
    "block_sheet",
    "comparison_row",
    "compose_sheet",
    "entity_panels",
    "entity_sheet",
    "frames_row",
    "game_row",
    "gif_frames",
    "inventory_slot",
    "iso_cube",
    "item_panels",
    "item_sheet",
    "palette_swatches",
    "pixel_grid_overlay",
    "render_text",
    "tile_grid",
    "top_color_entries",
    "top_color_swatches",
    "upscale",
    "used_colors",
    "zoom_to",
]
