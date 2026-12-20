"""Shapes to boolean masks: pixel-center rule, no antialiasing, clipped to the canvas."""

from itertools import pairwise

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.compose import Ellipse, Fill, Line, Pixels, Polygon, Rect, Shape

type Mask = NDArray[np.bool_]
type Floats = NDArray[np.float64]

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


def rasterize(shape: Shape, height: int, width: int) -> Mask:
    """The pixels of a ``height × width`` canvas covered by ``shape``.

    Area shapes (rect, ellipse, polygon) take the pixels whose center is inside; ``line`` and
    ``pixels`` use pixel indices. Anything outside the canvas is dropped.

    Args:
        shape: The shape, in texture pixels.
        height: Canvas height.
        width: Canvas width.

    Returns:
        A boolean ``(height, width)`` mask (possibly empty).
    """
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
