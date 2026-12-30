"""Turns and corners of the boxes of a model, in Blockbench's convention."""

import math
from itertools import product

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.model import CubeSpec, PartSpec, Vec3

type Floats = NDArray[np.float64]

DECIMALS = 5
"""Decimal places kept in positions and angles that were calculated."""


def euler_matrix(degrees: Vec3) -> Floats:
    """The turn of Blockbench's (x, y, z) angles: around x first, then y, then z."""
    rx, ry, rz = (math.radians(a) for a in degrees)
    cx, sx, cy, sy = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry)
    cz, sz = math.cos(rz), math.sin(rz)
    around_x = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    around_y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    around_z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return np.asarray(around_z @ around_y @ around_x, dtype=np.float64)


def matrix_euler(turn: Floats) -> Vec3:
    """The (x, y, z) angles of a turn, the inverse of :func:`euler_matrix`."""
    sine = float(np.clip(-turn[2, 0], -1.0, 1.0))
    y = math.asin(sine)
    if abs(sine) > 1 - 1e-9:  # looking along z: x and z turn around the same axis
        x, z = math.atan2(-turn[1, 2], turn[1, 1]), 0.0
    else:
        x = math.atan2(turn[2, 1], turn[2, 2])
        z = math.atan2(turn[1, 0], turn[0, 0])
    return tidy(np.degrees([x, y, z]))


def tidy(values: Floats) -> Vec3:
    """Three numbers without the noise of the calculation."""
    x, y, z = (float(value) + 0.0 for value in np.round(values, DECIMALS))  # no -0.0
    return x, y, z


def cube_corners(cube: CubeSpec) -> Floats:
    """The 8 corners of a box, grown by its ``inflate``."""
    low = np.array(cube.origin) - cube.inflate
    high = np.array(cube.origin) + np.array(cube.size) + cube.inflate
    return np.array(list(product(*zip(low, high, strict=True))))


def part_corners(part: PartSpec) -> Floats:
    """The corners of every box of a part, turned as it stands."""
    corners = np.concatenate([cube_corners(cube) for cube in part.cubes])
    pivot = np.array(part.pivot)
    return np.asarray((corners - pivot) @ euler_matrix(part.rotation).T + pivot)
