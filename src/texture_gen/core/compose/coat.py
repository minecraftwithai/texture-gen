"""One drawing over every face of a part: gradient, scales, plates, spots (SPEC-034).

Every pixel is painted by where it is on the model, with everything straight. Two faces that meet
at an edge, or two links of a chain, therefore show the same drawing going on.
"""

import zlib
from collections.abc import Sequence
from dataclasses import replace
from itertools import product

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.model.surface import Surface, surface
from texture_gen.domain.compose import Coat, LayerSpec
from texture_gen.domain.model import PartSpec
from texture_gen.domain.sprite import EMPTY_CELL

type Floats = NDArray[np.float64]
type Ints = NDArray[np.int64]
type Mask = NDArray[np.bool_]
type Cells = NDArray[np.str_]

_AXES = {
    "right": (0, 1.0),
    "left": (0, -1.0),
    "up": (1, 1.0),
    "down": (1, -1.0),
    "back": (2, 1.0),
    "front": (2, -1.0),
}
_TABLE = 64
"""Random numbers repeat after this many cells: more than a part ever shows."""
_TOOTH = 2.0
"""Width in pixels of the teeth of a jagged edge."""
_SEAM = 0.6
"""Pixels closer than this to the border of two plates are the seam."""
_PLATE_MIDDLE = 0.35
"""How far from its seam the middle of a plate is, compared with its size."""
_SCALE_ROW = 0.75
"""Height of a row of scales compared with their width."""
_FLATTEST = 0.01
_EPS = 1e-6


def _rng(seed: int, coat: Coat, part: str) -> np.random.Generator:
    """The same for the same drawing on the same part, whatever the other layers are."""
    key = f"coat/{part}/{coat.pattern}/{coat.toward}/{coat.size}"
    return np.random.default_rng([seed, zlib.crc32(key.encode("utf-8"))])


def _pick(share: Floats, tones: str) -> Ints:
    """Which tone goes at each share from 0 (the first) to 1 (the last)."""
    index = np.floor(share * len(tones) + _EPS).astype(np.int64)
    return np.clip(index, 0, len(tones) - 1)


def _inside(points: Floats, bounds: Floats, *, skip: int | None = None) -> Mask:
    """Whether each point is in the area, whose corners are ``bounds``."""
    ok = (points >= bounds[0] - _EPS) & (points <= bounds[1] + _EPS)
    if skip is not None:
        ok[:, skip] = True
    return np.asarray(ok.all(axis=1))


def _gradient(
    coat: Coat, skin: Surface, bounds: Floats, full: Floats, rng: np.random.Generator
) -> tuple[Ints, Mask]:
    """Tones in bands from one side of the area to the other."""
    points = skin.points
    axis, sign = _AXES[coat.toward]
    ends = bounds[:, axis] if sign > 0 else bounds[::-1, axis]
    outer = full[:, axis] if sign > 0 else full[::-1, axis]
    length = abs(float(ends[1] - ends[0]))
    along = (points[:, axis] - ends[0]) * sign
    band = max(length, _EPS) / len(coat.tones)
    shift = np.zeros(len(points))
    others = [other for other in range(3) if other != axis]
    side = skin.axis != axis  # a face across the gradient has one height: no teeth on it
    if coat.edge == "jagged":
        table = rng.random((_TABLE, _TABLE)) - 0.5
        a, b = (np.floor(points[:, o] / _TOOTH + _EPS).astype(np.int64) % _TABLE for o in others)
        reach = coat.size if len(coat.tones) == 1 else min(coat.size, band)
        shift = np.where(side, table[a, b] * reach, 0.0)
    elif coat.edge == "dither":
        odd = np.floor(points + _EPS).astype(np.int64).sum(axis=1) % 2
        shift = np.where(side, (odd - 0.5) * band / 2, 0.0)
    moved = along + shift
    ok = _inside(points, bounds, skip=axis)
    # The end of the part is no edge of the drawing: the first and last tones go up to it.
    if abs(ends[0] - outer[0]) > _EPS:
        ok &= moved >= -_EPS
    if abs(ends[1] - outer[1]) > _EPS:
        ok &= moved <= length + _EPS
    return _pick(np.clip(moved / max(length, _EPS), 0.0, 1.0), coat.tones), ok


def _around(skin: Surface, axis: int, *, mirror: bool) -> tuple[Floats, Floats]:
    """``(across, along)`` of every pixel on the skin of its box, unrolled around ``axis``."""
    p, q = (other for other in range(3) if other != axis)
    points = skin.points
    size = skin.high - skin.low
    if mirror and axis != 0:
        # From the middle of the back (or the front) down both sides.
        half = size[:, 0] / 2
        other = q if p == 0 else p
        across = np.where(
            skin.axis == 0, half + skin.high[:, other] - points[:, other], points[:, 0]
        )
    else:
        up_p = points[:, p] > (skin.low + skin.high)[:, p] / 2
        up_q = points[:, q] > (skin.low + skin.high)[:, q] / 2
        from_p, from_q = points[:, p] - skin.low[:, p], points[:, q] - skin.low[:, q]
        wide, tall = size[:, p], size[:, q]
        across = np.where(
            skin.axis == p,
            np.where(up_p, from_q, tall + wide + (tall - from_q)),
            np.where(up_q, tall + (wide - from_p), 2 * tall + wide + from_p),
        )
    along = points[:, axis]
    cap = skin.axis == axis
    return np.where(cap, points[:, p], across), np.where(cap, points[:, q], along)


def _scales(coat: Coat, skin: Surface, *, mirror: bool) -> Ints:
    """Rows of round scales, each row lying over the start of the next one."""
    axis, sign = _AXES[coat.toward]
    across, along = _around(skin, axis, mirror=mirror)
    width = max(coat.size, 2.0)
    row_height = max(round(width * _SCALE_ROW), 2)
    along = along * np.where(skin.axis == axis, 1.0, sign)
    row = np.floor(along / row_height + _EPS)
    into = along - row * row_height

    def from_middle(rows: Floats) -> Floats:
        start = across + (rows % 2) * width / 2
        return np.asarray(np.abs(start - (np.floor(start / width) + 0.5) * width))

    middle = from_middle(row - 1)

    def reach(into: Floats) -> Floats:
        """Half the width of a tip, ``into`` pixels after it starts."""
        return np.asarray(np.sqrt(np.clip(1 - (into / row_height) ** 2, 0.0, 1.0)) * width / 2)

    # The tip of the row before lies over the start of this one. Its rim is one pixel wide: where
    # the next pixel, toward the tip or toward its own side, is already off it.
    on_tip = middle < reach(into) - _EPS
    beside = (middle + 1 < width / 2) & (middle + 1 >= reach(into) - _EPS)
    rim = on_tip & ((middle >= reach(into + 1) - _EPS) | beside)
    depth = np.where(on_tip, into + row_height, into) / (2 * row_height)
    if len(coat.tones) == 1:
        return np.zeros(len(skin), dtype=np.int64)
    return np.where(rim, 0, 1 + _pick(depth, coat.tones[1:]))


def plate_centers(
    points: Floats, size: float, rng: np.random.Generator
) -> tuple[list[Floats], Floats]:
    """The scattered points around every pixel, and the closest one: the plate it belongs to."""
    table = rng.random((_TABLE // 4, _TABLE // 4, _TABLE // 4, 3))
    cell = np.floor(points / size).astype(np.int64)
    near = np.full(len(points), np.inf)
    centers = np.zeros_like(points)
    seeds = []
    for step in product((-1, 0, 1), repeat=3):
        at = cell + np.array(step)
        a, b, c = (at % (_TABLE // 4)).T
        seed = (at + 0.1 + 0.8 * table[a, b, c]) * size
        seeds.append(seed)
        distance = np.linalg.norm(points - seed, axis=1)
        closer = distance < near
        near[closer], centers[closer] = distance[closer], seed[closer]
    return seeds, centers


def _plates(
    coat: Coat, skin: Surface, bounds: Floats, rng: np.random.Generator
) -> tuple[Ints, Mask]:
    """Uneven pieces (the cells closest to scattered points), whole ones only."""
    points, axis = skin.points, skin.axis
    size = max(coat.size, 2.0)
    seeds, centers = plate_centers(points, size, rng)
    near = np.linalg.norm(points - centers, axis=1)
    border = np.full(len(points), np.inf)
    for seed in seeds:
        apart = np.linalg.norm(seed - centers, axis=1)
        # Measured along the face: a border that crosses it at a slant is no wider for that.
        lean = (seed - centers)[np.arange(len(points)), axis] / np.maximum(apart, _EPS)
        flat = np.sqrt(np.clip(1 - lean**2, _FLATTEST, 1))
        far = (np.linalg.norm(points - seed, axis=1) ** 2 - near**2) / np.maximum(
            2 * apart * flat, _EPS
        )
        border = np.where(apart > _EPS, np.minimum(border, far), border)
    ok = _inside(np.clip(centers, points.min(axis=0), points.max(axis=0)), bounds)
    if len(coat.tones) == 1:
        return np.zeros(len(points), dtype=np.int64), ok
    inner = 1 + _pick(np.clip((border - _SEAM) / (size * _PLATE_MIDDLE), 0, 1), coat.tones[1:])
    return np.where(border < _SEAM, 0, inner), ok


def _spot_centers(coat: Coat, points: Floats, rng: np.random.Generator) -> Floats:
    """Pixels drawn by lot among ``points``, never closer than ``spacing``."""
    spacing = coat.spacing or 3 * coat.size
    places = np.unique(np.round(points, 3), axis=0)
    rng.shuffle(places)
    centers = []
    while len(places):
        centers.append(places[0])
        places = places[np.linalg.norm(places - places[0], axis=1) >= spacing]
    return np.array(centers).reshape(-1, 3)


def _spots(coat: Coat, points: Floats, centers: Floats) -> tuple[Ints, Mask]:
    near = np.full(len(points), np.inf)
    for center in centers:
        near = np.minimum(near, np.linalg.norm(points - center, axis=1))
    radius = max(coat.size / 2, 0.5)
    return _pick(np.clip(1 - near / radius, 0, 1), coat.tones), near < radius - _EPS


def _folded(skin: Surface, full: Floats) -> tuple[Surface, Floats]:
    """Everything as if it were on the mob's right half: both sides then look the same."""
    middle = full[:, 0].mean()
    points = skin.points.copy()
    points[:, 0] = middle + np.abs(points[:, 0] - middle)
    half = full.copy()
    half[0, 0] = middle
    return replace(skin, points=points), half


def _bounds(coat: Coat, full: Floats, *, mirror: bool) -> Floats:
    """Lowest and highest corner of the area of the coat."""
    x = coat.area.x
    if mirror:  # the same share of either half
        low, high = min(abs(2 * side - 1) for side in x), max(abs(2 * side - 1) for side in x)
        x = (0.0 if x[0] < 0.5 < x[1] else low, high)  # noqa: PLR2004
    shares = np.array([x, coat.area.y, coat.area.z]).T
    return np.asarray(full[0] + shares * (full[1] - full[0]))


def _box(parts: Sequence[PartSpec], cube: int | None) -> Floats:
    """Lowest and highest corner of the boxes a layer paints."""
    cubes = [c for part in parts for c in (part.cubes if cube is None else (part.cubes[cube],))]
    low = np.min([np.array(c.origin) - c.inflate for c in cubes], axis=0)
    high = np.max([np.array(c.origin) + np.array(c.size) + c.inflate for c in cubes], axis=0)
    return np.stack([low, high])


def coat_cells(
    coat: Coat, layer: LayerSpec, parts: Sequence[PartSpec], canvas: tuple[int, int], seed: int
) -> Cells:
    """The characters a ``coat`` layer paints on the atlas (``'.'``: nothing).

    Args:
        coat: The drawing.
        layer: Its layer: ``face``, ``cube`` and ``mirror`` count.
        parts: The part it names, or all its copies, placed on the atlas.
        canvas: Atlas ``(height, width)``.
        seed: The spec seed.
    """
    cells = np.full(canvas, EMPTY_CELL, dtype="<U1")
    names = {part.name for part in parts}
    own = [part for part in parts if part.texture_from not in names]
    whole = _box(own, layer.cube)
    mirror = layer.mirror == "x"
    skins: list[tuple[Surface, Floats, Floats]] = []
    for part in own:
        cubes = part.cubes if layer.cube is None else (part.cubes[layer.cube],)
        skin = surface(cubes, layer.face, *canvas)
        if skin is None:
            continue
        full = whole if coat.span == "group" else _box([part], layer.cube)
        if mirror:
            skin, full = _folded(skin, full)
        skins.append((skin, full, _bounds(coat, full, mirror=mirror)))
    key = layer.part or ""
    centers = np.zeros((0, 3))
    if coat.pattern == "spots" and skins:
        places = [skin.points[_inside(skin.points, bounds)] for skin, _, bounds in skins]
        centers = _spot_centers(coat, np.concatenate(places), _rng(seed, coat, key))
    tones = np.array(list(coat.tones), dtype="<U1")
    for skin, full, bounds in skins:
        match coat.pattern:
            case "gradient":
                tone, ok = _gradient(coat, skin, bounds, full, _rng(seed, coat, key))
            case "scales":
                tone, ok = _scales(coat, skin, mirror=mirror), _inside(skin.points, bounds)
            case "plates":
                tone, ok = _plates(coat, skin, bounds, _rng(seed, coat, key))
            case "spots":
                tone, ok = _spots(coat, skin.points, centers)
        cells[skin.rows[ok], skin.cols[ok]] = tones[tone[ok]]
    return cells
