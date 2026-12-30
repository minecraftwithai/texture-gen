"""Shapes that thicken and thin along an axis: clubs, horns, bottles, flames (SPEC-028).

Everything is measured across the axis: a pixel belongs to the shape when its center is closer to
the axis than half the width at that point. Both sides use the same rule, so they always match.
"""

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from scipy.interpolate import PchipInterpolator

from texture_gen.domain.compose import Taper
from texture_gen.domain.sprite import EMPTY_CELL

type Floats = NDArray[np.float64]
type Cells = NDArray[np.str_]
type Mask = NDArray[np.bool_]

CURVE_STEPS = 16
"""Straight pieces each stretch of a curved axis is drawn with."""
CORE_REACH = 1.5
"""How far along the axis an outline pixel may be from the inside it goes around."""
_DECIMALS = 6
_LIGHT = np.array([-1.0, -1.0])
_UP = np.array([0.0, -1.0])


@dataclass(frozen=True, eq=False)
class _Position:
    """Where every pixel is relative to the axis, in pixels.

    Attributes:
        along: Distance from the start to the closest point of the axis, along it.
        across: Offset from the axis, negative on the side of the light.
        distance: Distance to the closest point of the axis.
        past: How far beyond the straight cut of either end (0 between them).
        length: Length of the axis.
    """

    along: Floats
    across: Floats
    distance: Floats
    past: Floats
    length: float


def _curve(points: Floats) -> Floats:
    """A smooth line through every point (centripetal Catmull-Rom, which never loops)."""
    before, after = 2 * points[0] - points[1], 2 * points[-1] - points[-2]
    path = np.concatenate([before[None], points, after[None]])
    out = [points[:1]]
    for i in range(1, len(path) - 2):
        p0, p1, p2, p3 = path[i - 1 : i + 3]
        t1 = np.sqrt(np.linalg.norm(p1 - p0))
        t2 = t1 + np.sqrt(np.linalg.norm(p2 - p1))
        t3 = t2 + np.sqrt(np.linalg.norm(p3 - p2))
        t = np.linspace(t1, t2, CURVE_STEPS + 1)[1:, None]
        a1 = ((t1 - t) * p0 + t * p1) / t1
        a2 = ((t2 - t) * p1 + (t - t1) * p2) / (t2 - t1)
        a3 = ((t3 - t) * p2 + (t - t2) * p3) / (t3 - t2)
        b1 = ((t2 - t) * a1 + t * a2) / t2
        b2 = ((t3 - t) * a2 + (t - t1) * a3) / (t3 - t1)
        out.append(((t2 - t) * b1 + (t - t1) * b2) / (t2 - t1))
    return np.concatenate(out)


def _axis(taper: Taper) -> Floats:
    points = np.array(taper.points, dtype=np.float64)
    keep = np.concatenate([[True], np.any(np.diff(points, axis=0) != 0, axis=1)])
    points = points[keep]
    return _curve(points) if taper.smooth and len(points) > 2 else points  # noqa: PLR2004


def _light_side(axis: Floats) -> float:
    """-1 when the left of the axis faces the light (top left), 1 when its right does."""
    step = np.diff(axis, axis=0)
    left = np.stack([step[:, 1], -step[:, 0]], axis=1).sum(axis=0)
    facing = left @ _LIGHT
    if abs(facing) < 10**-_DECIMALS * max(1.0, float(np.abs(left).sum())):
        facing = left @ _UP
    return -1.0 if facing > 0 else 1.0


def _position(axis: Floats, height: int, width: int) -> _Position:
    ys, xs = np.mgrid[0:height, 0:width].astype(np.float64)
    pixels = np.stack([xs, ys], axis=-1)
    along, across = np.zeros(xs.shape), np.zeros(xs.shape)
    distance, past = np.full(xs.shape, np.inf), np.zeros(xs.shape)
    side = _light_side(axis)
    done, last = 0.0, len(axis) - 2
    for index in range(len(axis) - 1):
        start, step = axis[index], axis[index + 1] - axis[index]
        length = float(np.linalg.norm(step))
        unit = step / length
        offset = pixels - start
        forward = offset @ unit
        held = np.clip(forward, 0.0, length)
        far = np.round(np.linalg.norm(offset - held[..., None] * unit, axis=-1), _DECIMALS)
        closer = far < distance
        distance = np.where(closer, far, distance)
        along = np.where(closer, done + held, along)
        sideways = side * (offset @ np.array([unit[1], -unit[0]]))
        across = np.where(closer, np.round(sideways, _DECIMALS), across)
        beyond = np.zeros(xs.shape)
        if index == 0:
            beyond = np.maximum(beyond, -forward)
        if index == last:
            beyond = np.maximum(beyond, forward - length)
        past = np.where(closer, np.round(beyond, _DECIMALS), past)
        done += length
    return _Position(along, across, distance, past, done)


def _half_width(taper: Taper, share: Floats) -> Floats:
    """Half the width at a share (0..1) of the axis; it never goes past the widths written."""
    at, widths = np.array(taper.widths, dtype=np.float64).T
    share = np.clip(share, at[0], at[-1])
    if taper.smooth and len(at) > 2:  # noqa: PLR2004
        return np.asarray(PchipInterpolator(at, widths)(share)) / 2
    return np.asarray(np.interp(share, at, widths)) / 2


def _neighbors(mask: Mask) -> tuple[Mask, Mask, Mask, Mask]:
    """The pixels whose upper, left, lower and right neighbors are in ``mask``."""
    padded = np.pad(mask, 1)
    return padded[:-2, 1:-1], padded[1:-1, :-2], padded[2:, 1:-1], padded[1:-1, 2:]


def _has_inside(at: _Position, border: Mask, inner: Mask) -> Mask:
    """Border pixels that go around something; a line 1 or 2 pixels wide is all border."""
    core = np.sort(at.along[inner])
    out = np.zeros_like(border)
    if core.size:
        place = at.along[border]
        after = np.clip(np.searchsorted(core, place), 0, core.size - 1)
        gap = np.minimum(
            np.abs(core[after] - place), np.abs(core[np.maximum(after - 1, 0)] - place)
        )
        out[border] = gap <= CORE_REACH
    return out


def taper_cells(taper: Taper, height: int, width: int) -> Cells:
    """The characters of ``taper`` on a ``height × width`` canvas (``'.'``: no paint)."""
    # one more pixel around: the outline goes around the shape, not along the cut of the canvas
    shifted = _axis(taper) + 1.0
    at = _position(shifted, height + 2, width + 2)
    half = _half_width(taper, at.along / at.length)
    shape = at.distance < half - 10**-_DECIMALS
    if taper.cap == "flat":
        shape &= at.past <= 0.5  # noqa: PLR2004
    up, left, down, right = _neighbors(shape)
    border = shape & ~(up & left & down & right)
    edge = np.zeros_like(shape)
    if taper.outline is not None:
        edge = _has_inside(at, border, shape & ~border)
    room = np.maximum(half - (0.0 if taper.outline is None else 1.0), 0.5)
    count = len(taper.section)
    index = np.floor((np.clip(at.across / room, -1.0, 1.0) + 1) / 2 * count).astype(np.intp)
    tones = np.array(list(taper.section), dtype="<U1")
    cells = np.where(shape, tones[np.clip(index, 0, count - 1)], EMPTY_CELL)
    if taper.outline is not None:
        lit, dark = ~(up & left), ~(down & right)
        bright = np.where(lit == dark, at.across < 0, lit)
        cells[edge & bright], cells[edge & ~bright] = taper.outline[0], taper.outline[-1]
    return np.asarray(cells[1:-1, 1:-1])
