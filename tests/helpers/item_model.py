"""A small reader of the game's item models, written apart from the code that makes them (SPEC-031).

It says where every texel of every face ends up, following how the game reads the format.
"""

import math
from typing import Any

import numpy as np
from numpy.typing import NDArray

type Floats = NDArray[np.float64]

# How a face is seen from outside: (fixed axis, its side, axis and way of u, axis and way of v).
_FACES: dict[str, tuple[int, int, int, int, int, int]] = {
    "north": (2, 0, 0, -1, 1, -1),
    "south": (2, 1, 0, 1, 1, -1),
    "west": (0, 0, 2, 1, 1, -1),
    "east": (0, 1, 2, -1, 1, -1),
    "up": (1, 1, 0, 1, 2, 1),
    "down": (1, 0, 0, 1, 2, -1),
}


def turn(axis: int, degrees: float) -> Floats:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    out = np.eye(3)
    out[i, i], out[i, j], out[j, i], out[j, j] = c, -s, s, c
    return out


def _element_turn(rotation: dict[str, Any]) -> Floats:
    if "axis" in rotation:
        return turn("xyz".index(rotation["axis"]), rotation["angle"])
    return turn(2, rotation["z"]) @ turn(1, rotation["y"]) @ turn(0, rotation["x"])


def texels(model: dict[str, Any], atlas: tuple[int, int]) -> tuple[Floats, Floats]:
    """Center of every texel shown by the model, in item coordinates, and its (column, row)."""
    points, places = [], []
    for element in model["elements"]:
        low, high = np.array(element["from"]), np.array(element["to"])
        for name, face in element["faces"].items():
            axis, side, ua, us, va, vs = _FACES[name]
            u0, v0, u1, v1 = np.array(face["uv"]) / 16 * [atlas[1], atlas[0], atlas[1], atlas[0]]
            columns, rows = round(abs(u1 - u0)), round(abs(v1 - v0))
            a, b = np.meshgrid((np.arange(columns) + 0.5) / columns, (np.arange(rows) + 0.5) / rows)
            tu, tv = a.ravel(), b.ravel()
            # rotation 90 shows the texture turned clockwise
            right, down = tu, tv
            for _ in range(face.get("rotation", 0) // 90):
                right, down = 1 - down, right
            own = np.zeros((len(tu), 3))
            own[:, axis] = high[axis] if side else low[axis]
            for ax, way, part in ((ua, us, right), (va, vs, down)):
                span = high[ax] - low[ax]
                own[:, ax] = low[ax] + part * span if way > 0 else high[ax] - part * span
            if "rotation" in element:
                origin = np.array(element["rotation"]["origin"])
                own = (own - origin) @ _element_turn(element["rotation"]).T + origin
            points.append(own)
            places.append(np.stack([u0 + tu * (u1 - u0), v0 + tv * (v1 - v0)], axis=-1))
    return np.concatenate(points), np.floor(np.concatenate(places))


def displayed(points: Floats, display: dict[str, Any], *, left: bool = False) -> Floats:
    """The points as the game places them; the pose of the left hand is mirrored."""
    (x, y, z), shift = display["rotation"], np.array(display["translation"])
    if left:
        y, z, shift = -y, -z, shift * [-1, 1, 1]
    spin = turn(0, x) @ turn(1, y) @ turn(2, z)
    return np.asarray((points - 8) * display["scale"] @ spin.T + shift)
