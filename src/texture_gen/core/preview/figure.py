"""A plain player-sized figure to hold items and wear armor in the preview (SPEC-024, SPEC-039)."""

from functools import cache

import numpy as np

from texture_gen.core.model import resolve_model
from texture_gen.core.model.uv import face_rects
from texture_gen.domain.model import CubeFace, ModelSpec, PartSpec
from texture_gen.domain.types import RGBAImage

BODY_COLORS: dict[str, tuple[int, int, int]] = {
    "head": (205, 176, 148),
    "body": (112, 128, 146),
    "right_arm": (190, 160, 132),
    "right_leg": (78, 84, 104),
}
_EYES = (54, 58, 74)
_SLIM_DROP = 0.5


def _slim(part: PartSpec) -> PartSpec:
    """An arm 3 pixels wide, as in the game: thinner on the outside and half a pixel lower."""
    (cube,) = part.cubes
    x, y, z = cube.origin
    _, h, d = cube.size
    x += 0.0 if part.name == "right_arm" else 1.0
    slim = cube.model_copy(update={"origin": (x, y - _SLIM_DROP, z), "size": (3, h, d)})
    px, py, pz = part.pivot
    return part.model_copy(update={"cubes": (slim,), "pivot": (px, py - _SLIM_DROP, pz)})


@cache
def mannequin(*, arm: float = 0.0, slim: bool = False) -> tuple[RGBAImage, ModelSpec]:
    """The figure and its texture: flat colors, two eyes and nothing of the game.

    Args:
        arm: Turn of the right arm around x, in degrees.
        slim: With arms 3 pixels wide.
    """
    model = resolve_model("zombie")
    atlas = np.zeros((*model.atlas, 4), dtype=np.uint8)
    parts = []
    for part in model.parts:
        if part.overlay:
            continue
        for u, v, w, h in face_rects(part.cubes[0]).values():
            if part.name in BODY_COLORS:
                atlas[v : v + h, u : u + w] = (*BODY_COLORS[part.name], 255)
        if part.name == "head":
            u, v, _, _ = face_rects(part.cubes[0])[CubeFace.FRONT]
            atlas[v + 4, [u + 1, u + 2, u + 5, u + 6]] = (*_EYES, 255)
        own = _slim(part) if slim and part.name.endswith("_arm") else part
        if part.name == "right_arm" and arm:
            own = own.model_copy(update={"rotation": (arm, 0.0, 0.0)})
        parts.append(own)
    return atlas, model.model_copy(update={"parts": tuple(parts)})
