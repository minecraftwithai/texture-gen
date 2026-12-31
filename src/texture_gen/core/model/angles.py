"""Fit the turns of a model to the ones old versions of the game can show (SPEC-036).

Before Minecraft 1.21.11 a box of an item or block model turns around one axis only, by one of
five angles. Quarter turns are free: the box is written again standing that way, with each face
of its texture turned. What is left of the turn goes to the nearest angle.
"""

import math
from dataclasses import dataclass
from functools import cache
from itertools import permutations, product

import numpy as np

from texture_gen.core.model.geometry import Floats, euler_matrix, matrix_euler, tidy
from texture_gen.core.model.uv import face_uv
from texture_gen.domain.model import CubeFace, CubeSpec, FaceUV, ModelSpec, PartSpec, Vec3

ANGLES = (0.0, 22.5, -22.5, 45.0, -45.0)
"""The turns the game accepts, the ones that need less first."""
CLOSE = 0.01
"""A difference in degrees nobody asked about: noise of the calculation."""
FAR = 11.25
"""Half the way between two angles: more than this, the turn was around several axes."""

type _Axes = tuple[Vec3, Vec3]
_SEEN: dict[CubeFace, _Axes] = {
    CubeFace.FRONT: ((-1, 0, 0), (0, -1, 0)),
    CubeFace.BACK: ((1, 0, 0), (0, -1, 0)),
    CubeFace.LEFT: ((0, 0, 1), (0, -1, 0)),
    CubeFace.RIGHT: ((0, 0, -1), (0, -1, 0)),
    CubeFace.TOP: ((1, 0, 0), (0, 0, 1)),
    CubeFace.BOTTOM: ((1, 0, 0), (0, 0, -1)),
}
"""Where the right and the bottom of each face are, seen from outside."""


@dataclass(frozen=True)
class Fitted:
    """A part whose turn had to change.

    Attributes:
        part: Its name.
        asked: Its whole turn, in degrees, as (x, y, z).
        got: The turn it has now.
        off: How far one is from the other, in degrees.
    """

    part: str
    asked: Vec3
    got: Vec3
    off: float


@dataclass(frozen=True, eq=False)
class _Turn:
    quarter: Floats
    rotation: Vec3
    matrix: Floats


@cache
def _turns() -> tuple[_Turn, ...]:
    """Every turn the game can show, the simplest first."""
    quarters = []
    for order in permutations(range(3)):
        for signs in product((1.0, -1.0), repeat=3):
            matrix = np.zeros((3, 3))
            for row, (column, sign) in enumerate(zip(order, signs, strict=True)):
                matrix[row, column] = sign
            if np.linalg.det(matrix) > 0:
                quarters.append(matrix)
    quarters.sort(key=lambda q: -float(np.trace(q)))
    rotations = [(0.0, 0.0, 0.0)] + [
        turn
        for angle in ANGLES[1:]
        for turn in ((angle, 0.0, 0.0), (0.0, angle, 0.0), (0.0, 0.0, angle))
    ]
    return tuple(_Turn(q, r, euler_matrix(r) @ q) for q in quarters for r in rotations)


def _angle_between(a: Floats, b: Floats) -> float:
    cosine = (float(np.sum(a * b)) - 1) / 2
    return math.degrees(math.acos(min(1.0, max(-1.0, cosine))))


def _nearest(turn: Floats) -> tuple[_Turn, float]:
    best, off = _turns()[0], math.inf
    for known in _turns():
        away = _angle_between(known.matrix, turn)
        if away < off - CLOSE:
            best, off = known, away
    return best, off


def _side(vector: Floats) -> CubeFace:
    """The face that looks along ``vector``."""
    normals = {face: np.cross(down, right) for face, (right, down) in _SEEN.items()}
    return max(normals, key=lambda face: float(normals[face] @ vector))


def _turned_faces(cube: CubeSpec, quarter: Floats) -> dict[CubeFace, FaceUV]:
    out = {}
    for face, own in face_uv(cube).items():
        right, down = (np.array(axis, dtype=np.float64) for axis in _SEEN[face])
        now = _side(quarter @ np.cross(down, right))
        new_right, new_down = (np.array(axis, dtype=np.float64) for axis in _SEEN[now])
        pointing = quarter @ right
        cosine, sine = round(float(pointing @ new_right)), round(float(pointing @ new_down))
        clockwise = {(1, 0): 0, (0, 1): 90, (-1, 0): 180, (0, -1): 270}[cosine, sine]
        turned = (own.rotation + clockwise) % 360
        out[now] = FaceUV.model_validate({"uv": own.uv, "rotation": turned})
    return out


def _stood(cube: CubeSpec, quarter: Floats, pivot: Floats, joint: Floats) -> CubeSpec:
    """A box after a quarter turn around ``pivot``, which moves to ``joint``."""
    corners = np.array([cube.origin, np.array(cube.origin) + np.array(cube.size)]) - pivot
    if np.array_equal(quarter, np.eye(3)):
        return cube.model_copy(update={"origin": tidy(corners[0] + joint)})
    placed = corners @ quarter.T
    return CubeSpec(
        origin=tidy(placed.min(axis=0) + joint),
        size=tidy(np.abs(placed[1] - placed[0])),
        faces=_turned_faces(cube, quarter),
        inflate=cube.inflate,
    )


def fit_angles(model: ModelSpec) -> tuple[ModelSpec, tuple[Fitted, ...]]:
    """The model with only turns that every version of the game shows.

    Parts stay joined: each one is moved with the turn its parent really got.

    Args:
        model: A placed model (see :func:`~texture_gen.core.model.pack.resolve_model`).

    Returns:
        The model, without links between its parts, and the parts whose turn changed.
    """
    written = {part.name: part for part in model.parts}
    done: dict[str, tuple[Floats, Floats, Floats, _Turn, float]] = {}

    def frame(name: str) -> tuple[Floats, Floats, Floats, _Turn, float]:
        """The turn asked for, the pivot, where it ends up, the turn it gets and the error."""
        if name not in done:
            part = written[name]
            asked = euler_matrix(part.rotation)
            pivot = np.array(part.pivot, dtype=np.float64)
            joint = pivot
            if part.parent is not None:
                above, above_pivot, above_joint, got, _ = frame(part.parent)
                asked = above @ asked
                joint = above_joint + got.matrix @ (pivot - above_pivot)
            nearest, off = _nearest(asked)
            done[name] = asked, pivot, joint, nearest, off
        return done[name]

    parts: list[PartSpec] = []
    changed = []
    for part in model.parts:
        asked, pivot, joint, got, off = frame(part.name)
        update = {
            "parent": None,
            "pivot": tidy(joint),
            "rotation": got.rotation,
            "cubes": tuple(_stood(cube, got.quarter, pivot, joint) for cube in part.cubes),
        }
        parts.append(part.model_copy(update=update))
        if off > CLOSE:
            changed.append(
                Fitted(part.name, _degrees(part, asked), _rounded(got.matrix), round(off, 1))
            )
    return model.model_copy(update={"parts": tuple(parts)}), tuple(changed)


def _degrees(part: PartSpec, turn: Floats) -> Vec3:
    """The whole turn of a part: as it was written, when nothing holds it."""
    return part.rotation if part.parent is None else _rounded(turn)


def _rounded(turn: Floats) -> Vec3:
    return tidy(np.round(matrix_euler(turn), 1))
