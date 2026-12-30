"""Shapes to boolean masks: pixel-center rule, no antialiasing, clipped to the canvas."""

from itertools import pairwise

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.compose.taper import taper_cells
from texture_gen.core.compose.web import web_cells
from texture_gen.core.reference import Clusters, fit_labels
from texture_gen.domain.compose import (
    Band,
    Coat,
    Drawing,
    Ellipse,
    Fill,
    Grid,
    Line,
    Pixels,
    Polygon,
    Rect,
    Region,
    Shape,
    Taper,
    Web,
)
from texture_gen.domain.sprite import EMPTY_CELL, SpriteShape
from texture_gen.errors import SpecError

type Mask = NDArray[np.bool_]
type Floats = NDArray[np.float64]
type Cells = NDArray[np.str_]
"""One character per pixel (``'.'``: nothing)."""

_EPS = 1e-9


def _centers(height: int, width: int) -> tuple[Floats, Floats]:
    """Pixel-center coordinates ``(x, y)`` of every pixel, as ``(H, W)`` arrays."""
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float64)
    return xs + 0.5, ys + 0.5


def _polygon(points: tuple[tuple[float, float], ...], xs: Floats, ys: Floats) -> Mask:
    """Even-odd test of every pixel center against the closed polygon."""
    inside = np.zeros(xs.shape, dtype=bool)
    count = len(points)
    for i in range(count):
        x1, y1 = points[i]
        x2, y2 = points[(i + 1) % count]
        if y1 == y2:
            continue
        crosses = (ys >= min(y1, y2)) & (ys < max(y1, y2))
        x_cross = x1 + (ys - y1) * (x2 - x1) / (y2 - y1)
        inside ^= crosses & (xs < x_cross)
    return inside


def _segment_distance(
    xs: Floats, ys: Floats, start: tuple[float, float], end: tuple[float, float]
) -> Floats:
    (x1, y1), (x2, y2) = start, end
    dx, dy = x2 - x1, y2 - y1
    length2 = dx * dx + dy * dy
    t = np.zeros_like(xs) if length2 == 0 else ((xs - x1) * dx + (ys - y1) * dy) / length2
    t = np.clip(t, 0.0, 1.0)
    return np.asarray(np.hypot(xs - (x1 + t * dx), ys - (y1 + t * dy)))


def _line(shape: Line, xs: Floats, ys: Floats) -> Mask:
    """Pixels whose center is within ``width / 2`` of the polyline through pixel centers."""
    centers = [(x + 0.5, y + 0.5) for x, y in shape.points]
    mask = np.zeros(xs.shape, dtype=bool)
    for start, end in pairwise(centers):
        mask |= _segment_distance(xs, ys, start, end) <= shape.width / 2 + _EPS
    return mask


def _region(shape: Region, height: int, width: int, reference: Clusters | None) -> Mask:
    """Pixels where the reference, stretched over the box, is one of ``shape.colors``."""
    if reference is None:
        msg = "a 'region' shape needs compose.reference (the image to follow)"
        raise SpecError(msg)
    groups = len(reference.colors)
    unknown = [c for c in shape.colors if c >= groups]
    if unknown:
        msg = (
            f"region colors {unknown} do not exist: the reference has {groups} groups "
            f"(0..{groups - 1}), see analyze_reference"
        )
        raise SpecError(msg)
    x, y, w, h = shape.box or (0, 0, width, height)
    fitted = np.isin(fit_labels(reference.labels, h, w, groups), shape.colors)
    mask = np.zeros((height, width), dtype=bool)
    top, left = max(y, 0), max(x, 0)
    bottom, right = min(y + h, height), min(x + w, width)
    if bottom > top and right > left:
        mask[top:bottom, left:right] = fitted[top - y : bottom - y, left - x : right - x]
    return mask


def _band_cells(band: Band, height: int, width: int) -> Cells:
    """The characters of ``band`` on the canvas.

    Both coordinates are measured in pixels of the image, not in distance: ``along`` is the
    advance on the longer side of the axis, and ``across`` the offset in a column (or in a row,
    for axes closer to vertical). A 45° band then reads its whole section in every column.
    """
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float64)
    (x0, y0), (x1, y1) = band.start, band.end
    dx, dy = float(x1 - x0), float(y1 - y0)
    length, longest = float(np.hypot(dx, dy)), max(abs(dx), abs(dy))
    along = ((xs - x0) * dx + (ys - y0) * dy) / length**2 * longest
    offset = ((ys - y0) * dx - (xs - x0) * dy) / longest
    across = offset * (np.sign(dx) if abs(dx) >= abs(dy) else -np.sign(dy))

    count = len(band.sections[0])
    half = np.full(across.shape, count / 2)
    if band.tip > 0:
        left = (longest - along) / band.tip
        half = np.minimum(half, 0.5 + np.clip(left, 0.0, 1.0) * (count - 1) / 2)
    from_first, from_last = across + half, half - across
    inside = (along >= -_EPS) & (along <= longest + _EPS)
    inside &= (from_first >= -_EPS) & (from_last > _EPS)
    index = np.where(
        from_first <= from_last,
        np.floor(from_first + _EPS),
        count - np.ceil(from_last - _EPS),
    )
    index = np.clip(index, 0, count - 1).astype(np.intp)
    turn = np.floor(along + _EPS).astype(np.intp) % len(band.sections)
    sections = np.array([list(section) for section in band.sections], dtype="<U1")
    return np.where(inside, sections[turn, index], EMPTY_CELL)


def _grid_cells(grid: Grid, height: int, width: int) -> Cells:
    """The characters of ``grid`` at their place on the canvas."""
    cells = np.full((height, width), EMPTY_CELL, dtype="<U1")
    drawing = np.array([list(row) for row in grid.rows], dtype="<U1")
    top, left = max(grid.y, 0), max(grid.x, 0)
    bottom, right = min(grid.y + grid.height, height), min(grid.x + grid.width, width)
    if bottom > top and right > left:
        cells[top:bottom, left:right] = drawing[
            top - grid.y : bottom - grid.y, left - grid.x : right - grid.x
        ]
    return cells


def drawing_cells(shape: Drawing, height: int, width: int, mirror: str = "none") -> Cells:
    """The characters of a drawing on a ``height × width`` canvas (clipped to it).

    Args:
        shape: The drawing: a grid, a band, a taper or a web.
        height: Canvas height.
        width: Canvas width.
        mirror: Also place the mirror image: ``'x'`` left-right, ``'y'`` top-bottom. Where both
            meet, the original wins.

    Returns:
        ``(height, width)`` characters, ``'.'`` where there is no paint.
    """
    match shape:
        case Grid():
            cells = _grid_cells(shape, height, width)
        case Band():
            cells = _band_cells(shape, height, width)
        case Taper():
            cells = taper_cells(shape, height, width)
        case Web():
            cells = web_cells(shape, height, width)
        case Coat():
            msg = "a 'coat' goes around the boxes of a model: set 'part'"
            raise SpecError(msg)
    if mirror == "none":
        return cells
    flipped = cells[:, ::-1] if mirror == "x" else cells[::-1, :]
    return np.where(cells == EMPTY_CELL, flipped, cells)


def rasterize(shape: Shape, height: int, width: int, reference: Clusters | None = None) -> Mask:
    """The pixels of a ``height × width`` canvas covered by ``shape``.

    Area shapes (rect, ellipse, polygon) take the pixels whose center is inside; ``line`` and
    ``pixels`` use pixel indices; ``region`` follows the reference image (SPEC-019). Anything
    outside the canvas is dropped.

    Args:
        shape: The shape, in texture pixels.
        height: Canvas height.
        width: Canvas width.
        reference: Color groups of the reference image (``region`` shapes).

    Returns:
        A boolean ``(height, width)`` mask (possibly empty).

    Raises:
        SpecError: A ``region`` without a reference, or with a group it does not have.
    """
    if isinstance(shape, Region):
        return _region(shape, height, width, reference)
    if isinstance(shape, Drawing):
        return np.asarray(drawing_cells(shape, height, width) != EMPTY_CELL)
    return _geometry(shape, height, width)


def _geometry(shape: Shape, height: int, width: int) -> Mask:
    """Mask of a shape that needs nothing but the canvas size."""
    xs, ys = _centers(height, width)
    match shape:
        case Fill():
            return np.ones((height, width), dtype=bool)
        case Rect(x=x, y=y, width=w, height=h):
            return (xs >= x) & (xs < x + w) & (ys >= y) & (ys < y + h)
        case Ellipse(cx=cx, cy=cy, rx=rx, ry=ry):
            return ((xs - cx) / rx) ** 2 + ((ys - cy) / ry) ** 2 <= 1.0 + _EPS
        case Polygon(points=points):
            return _polygon(points, xs, ys)
        case Line():
            return _line(shape, xs, ys)
        case Pixels(points=points):
            mask = np.zeros((height, width), dtype=bool)
            for x, y in points:
                if 0 <= x < width and 0 <= y < height:
                    mask[y, x] = True
            return mask
        case Region() | Grid() | Band() | Taper() | Web() | Coat() | SpriteShape():
            msg = f"a {shape.type!r} shape is not drawn from geometry"
            raise SpecError(msg)
