"""Preview of an import: each drawing in the image next to the pixels read from it."""

from collections.abc import Sequence

from texture_gen.core.preview.grid import pixel_grid_overlay
from texture_gen.core.preview.sheet import Panel, compose_sheet
from texture_gen.core.preview.upscale import upscale
from texture_gen.core.reference import fit_display
from texture_gen.core.sprite.read import ReadDrawing
from texture_gen.domain.types import RGBAImage

MAX_SHOWN = 4
"""Drawings shown in the sheet (all of them are returned as text)."""
_SIDES = {1: 448, 2: 416, 3: 256, 4: 192}
"""Side of the panels by number of drawings, to stay under the largest sheet."""


def import_sheet(drawings: Sequence[ReadDrawing]) -> RGBAImage:
    """``IMAGE | PIXELS`` per drawing; the second has a grid with the coordinates."""
    shown = drawings[:MAX_SHOWN]
    side = _SIDES[len(shown)]
    rows = []
    for number, drawing in enumerate(shown, start=1):
        factor = max(1, side // max(drawing.pixels.shape[:2]))
        rows.append(
            [
                Panel(f"IMAGE {number}", upscale(fit_display(drawing.source, side), 1)),
                Panel(f"PIXELS {number}", pixel_grid_overlay(drawing.pixels, factor)),
            ]
        )
    return compose_sheet(rows)
