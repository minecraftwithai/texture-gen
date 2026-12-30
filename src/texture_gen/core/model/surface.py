"""Where every texel of a box is on the model, with everything straight (SPEC-034)."""

from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from texture_gen.core.model.geometry import Floats
from texture_gen.core.model.uv import face_rects
from texture_gen.domain.model import CubeFace, CubeSpec, FaceUV, PartFace

type Ints = NDArray[np.int64]

NORMAL_AXIS: dict[CubeFace, int] = {
    CubeFace.RIGHT: 0,
    CubeFace.LEFT: 0,
    CubeFace.TOP: 1,
    CubeFace.BOTTOM: 1,
    CubeFace.FRONT: 2,
    CubeFace.BACK: 2,
}
"""The axis (x, y, z) each face looks along."""
_SIDES = (CubeFace.FRONT, CubeFace.BACK, CubeFace.LEFT, CubeFace.RIGHT)
_SWAPPED = {CubeFace.LEFT: CubeFace.RIGHT, CubeFace.RIGHT: CubeFace.LEFT}


def face_points(cube: CubeSpec, face: CubeFace, s: Floats, t: Floats) -> Floats:
    """3D points of face-local texture coordinates ``(s, t)`` (texel units, ``t`` down)."""
    w, h, d = cube.size
    grow = cube.inflate
    x0, y0, z0 = (c - grow for c in cube.origin)
    x1, y1, z1 = cube.origin[0] + w + grow, cube.origin[1] + h + grow, cube.origin[2] + d + grow
    sx = (x1 - x0) / (w or 1)
    sy = (y1 - y0) / (h or 1)
    sz = (z1 - z0) / (d or 1)
    match face:
        case CubeFace.FRONT:
            pts = (x1 - s * sx, y1 - t * sy, np.full_like(s, z0))
        case CubeFace.BACK:
            pts = (x0 + s * sx, y1 - t * sy, np.full_like(s, z1))
        case CubeFace.RIGHT:
            pts = (np.full_like(s, x1), y1 - t * sy, z1 - s * sz)
        case CubeFace.LEFT:
            pts = (np.full_like(s, x0), y1 - t * sy, z0 + s * sz)
        case CubeFace.TOP:
            pts = (x1 - s * sx, np.full_like(s, y1), z1 - t * sz)
        case CubeFace.BOTTOM:
            pts = (x1 - s * sx, np.full_like(s, y0), z1 - t * sz)
    x, y, z = pts
    if cube.mirror:
        x = x0 + x1 - x
    return np.stack([x, y, z], axis=-1)


@dataclass(frozen=True, eq=False)
class Surface:
    """The texels of some boxes.

    Attributes:
        rows: Row of each one on the atlas.
        cols: Column of each one on the atlas.
        points: Where its center is on the model, ``(N, 3)``.
        axis: The axis its face looks along (0, 1 or 2).
        low: Lowest corner of its box.
        high: Highest corner of its box.
    """

    rows: Ints
    cols: Ints
    points: Floats
    axis: Ints
    low: Floats
    high: Floats

    def __len__(self) -> int:
        """How many texels there are."""
        return len(self.rows)


def _own_piece(cube: CubeSpec, face: CubeFace, piece: FaceUV, u: Floats, v: Floats) -> Floats:
    """3D points of texels ``(u, v)`` of a face with its own piece of the atlas (SPEC-030)."""
    u0, v0, u1, v1 = piece.uv
    a = np.clip((u - u0) / ((u1 - u0) or 1.0), 0.0, 1.0)
    b = np.clip((v - v0) / ((v1 - v0) or 1.0), 0.0, 1.0)
    for _ in range(piece.rotation // 90):
        a, b = 1.0 - b, a
    if face in (CubeFace.TOP, CubeFace.BOTTOM):
        a = 1.0 - a
    if face is CubeFace.TOP:
        b = 1.0 - b
    w, h, d = cube.size
    across = d if NORMAL_AXIS[face] == 0 else w
    down = d if NORMAL_AXIS[face] == 1 else h
    return face_points(cube.model_copy(update={"mirror": False}), face, a * across, b * down)


def _wanted(target: PartFace) -> frozenset[CubeFace]:
    if target is PartFace.ALL:
        return frozenset(CubeFace)
    return frozenset(_SIDES) if target is PartFace.SIDES else frozenset({CubeFace(target.value)})


def _faces(cube: CubeSpec, target: PartFace) -> Iterable[tuple[CubeFace, Ints, Ints, Floats]]:
    """``(face, rows, columns, points)`` of every visible face of ``cube`` in ``target``."""
    plain = cube.model_copy(update={"mirror": False})
    wanted = _wanted(target)
    for drawn, (u, v, w, h) in face_rects(plain).items():
        # A mirrored box shows on its left what is drawn as its right.
        face = _SWAPPED.get(drawn, drawn) if cube.mirror and cube.faces is None else drawn
        if w <= 0 or h <= 0 or face not in wanted:
            continue
        rows, cols = (side.ravel() for side in np.mgrid[v : v + h, u : u + w])
        if cube.faces is not None:
            points = _own_piece(cube, face, cube.faces[face], cols + 0.5, rows + 0.5)
        else:
            sw, sh, sd = cube.size
            across, down = (
                sd if NORMAL_AXIS[face] == 0 else sw,
                sd if NORMAL_AXIS[face] == 1 else sh,
            )
            s, t = (cols - u + 0.5) / w * across, (rows - v + 0.5) / h * down
            points = face_points(cube, drawn, s, t)
        yield face, rows, cols, points


def surface(cubes: Iterable[CubeSpec], target: PartFace, height: int, width: int) -> Surface | None:
    """The texels of the faces ``target`` of some placed boxes (``None``: there are none).

    What falls outside the ``height x width`` atlas is left out.
    """
    found = []
    for cube in cubes:
        low = np.array(cube.origin, dtype=np.float64) - cube.inflate
        high = np.array(cube.origin) + np.array(cube.size) + cube.inflate
        for face, rows, cols, points in _faces(cube, target):
            inside = (rows >= 0) & (rows < height) & (cols >= 0) & (cols < width)
            count = int(inside.sum())
            found.append(
                (
                    rows[inside],
                    cols[inside],
                    points[inside],
                    np.full(count, NORMAL_AXIS[face]),
                    np.tile(low, (count, 1)),
                    np.tile(high, (count, 1)),
                )
            )
    if not found:
        return None
    return Surface(*(np.concatenate(column) for column in zip(*found, strict=True)))
