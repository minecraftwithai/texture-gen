"""Preview sheets: enlarged texture, pixel grid, tiling, isometric cube, slot and used palette.

Pure (NumPy only). Every function takes and returns ``RGBAImage``; outputs are opaque.
Main entry points: :func:`item_sheet` and :func:`block_sheet`.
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
from texture_gen.core.preview.grid import pixel_grid_overlay
from texture_gen.core.preview.sheet import (
    MAX_SHEET_SIDE,
    Panel,
    block_panels,
    block_sheet,
    comparison_row,
    compose_sheet,
    item_panels,
    item_sheet,
)
from texture_gen.core.preview.slot import inventory_slot
from texture_gen.core.preview.swatches import palette_swatches, used_colors
from texture_gen.core.preview.upscale import tile_grid, upscale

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
    "block_panels",
    "block_sheet",
    "comparison_row",
    "compose_sheet",
    "inventory_slot",
    "iso_cube",
    "item_panels",
    "item_sheet",
    "palette_swatches",
    "pixel_grid_overlay",
    "render_text",
    "tile_grid",
    "upscale",
    "used_colors",
]
