"""Edits of a sprite that keep its pixels: box, colors, straighten, flip and rotate (SPEC-025)."""

import math

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.sprite import EMPTY_CELL, Sprite, SpriteShape
from texture_gen.errors import SpecError

type Cells = NDArray[np.str_]

MIN_ELONGATION = 1.4
"""Length over width from which a drawing has a clear axis."""
SLANTED = (20.0, 70.0)
"""Angles (degrees from the horizontal) that count as slanted."""
_DIAGONAL = 45.0


def sprite_cells(sprite: Sprite) -> Cells:
    """The rows as a 2D array of characters."""
    return np.array([list(row) for row in sprite.rows], dtype="<U1")


def _axis(ys: NDArray[np.float64], xs: NDArray[np.float64]) -> tuple[float, float]:
    """Angle of the main axis from the horizontal (0-90), and length over width of the points."""
    spread = np.cov(np.stack([xs, -ys]))
    values, vectors = np.linalg.eigh(spread)
    dx, dy = vectors[:, 1]
    angle = math.degrees(math.atan2(abs(dy), abs(dx)))
    return angle, math.sqrt(values[1] / max(values[0], 1e-9))


def straighten(cells: Cells) -> Cells:
    """Bring the main axis of a slanted drawing to 45 degrees by sliding whole columns or rows.

    Steep drawings slide their columns and flat ones their rows, so the longest side never grows.

    Raises:
        SpecError: The drawing has no slanted axis.
    """
    ys, xs = (v.astype(np.float64) for v in np.nonzero(cells != EMPTY_CELL))
    if len(ys) < 3:  # noqa: PLR2004
        msg = "'straighten' needs a drawing with a long, slanted shape"
        raise SpecError(msg)
    angle, elongation = _axis(ys, xs)
    if elongation < MIN_ELONGATION or not SLANTED[0] <= angle <= SLANTED[1]:
        msg = (
            "'straighten' needs a long, slanted shape (a weapon, a tool): this one is at "
            f"{angle:.0f} degrees and {elongation:.1f} times longer than wide"
        )
        raise SpecError(msg)
    if angle < _DIAGONAL:
        return straighten(cells.T).T

    middle = (cells.shape[1] - 1) / 2

    def slide(slope: float) -> NDArray[np.intp]:
        return np.asarray(np.rint(slope * (np.arange(cells.shape[1]) - middle)), dtype=np.intp)

    def miss(slope: float) -> tuple[float, float]:
        moved = ys + slide(slope)[xs.astype(np.intp)]
        return round(abs(_axis(moved, xs)[0] - _DIAGONAL), 6), abs(slope)

    # a slope of tan(angle) lays the axis flat; past it, the drawing would lean the other way
    steepest = round(100 * math.tan(math.radians(angle)))
    shift = slide(min(np.arange(-steepest, steepest + 1) / 100, key=miss))
    shift = shift - shift.min()
    out = np.full((cells.shape[0] + shift.max(), cells.shape[1]), EMPTY_CELL, dtype="<U1")
    for x, down in enumerate(shift):
        out[down : down + cells.shape[0], x] = cells[:, x]
    filled = np.flatnonzero((out != EMPTY_CELL).any(axis=1))
    return np.asarray(out[filled[0] : filled[-1] + 1])


def edited_cells(sprite: Sprite, shape: SpriteShape) -> Cells:
    """The drawing after the box, straighten, flip and rotate of ``shape``, in that order.

    Raises:
        SpecError: The box is outside the drawing or empty, or it cannot be straightened.
    """
    cells = sprite_cells(sprite)
    if shape.box is not None:
        x, y, width, height = shape.box
        if x + width > sprite.width or y + height > sprite.height:
            msg = (
                f"box {list(shape.box)} goes outside sprite {sprite.name!r}, which is "
                f"{sprite.width}x{sprite.height}"
            )
            raise SpecError(msg)
        cells = cells[y : y + height, x : x + width]
    if not (cells != EMPTY_CELL).any():
        msg = f"box {shape.box} of sprite {sprite.name!r} is empty"
        raise SpecError(msg)
    if shape.straighten:
        cells = straighten(cells)
    if shape.flip != "none":
        cells = cells[:, ::-1] if shape.flip == "x" else cells[::-1]
    return np.asarray(np.rot90(cells, -(shape.rotate // 90)))
