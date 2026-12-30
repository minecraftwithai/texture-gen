"""A model as a Minecraft block, in the game's JSON format (SPEC-037).

A block goes from 0 to 16 on every axis, stands on ``y = 0`` and looks to the north (``-z``): the
same space the model is written in, so no box is moved.
"""

from typing import Any

import numpy as np

from texture_gen.core.model.bbmodel import BB_FACES
from texture_gen.core.model.geometry import Floats, cube_corners, part_corners, tidy
from texture_gen.core.model.item_json import HeldShape, display_matrix, model_elements
from texture_gen.core.model.link import posed
from texture_gen.core.model.surface import NORMAL_AXIS
from texture_gen.core.model.uv import face_rects, face_uv, uv_mask
from texture_gen.domain.model import CubeFace, CubeSpec, ModelSpec, Vec3
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

BLOCK = 16.0
_LOW, _HIGH = -16.0, 32.0
"""The game refuses a box outside this."""
_CLOSE = 1e-4
_PARTICLE_SIDE = 16
_HIGH_FACES = (CubeFace.RIGHT, CubeFace.TOP, CubeFace.BACK)
_IN_PLACE = HeldShape(grip=(8.0, 8.0, 8.0), zoom=1.0, displays={}, ups={})
_POSES: dict[str, tuple[Vec3, Vec3, float]] = {
    "gui": ((30, 225, 0), (0, 0, 0), 0.625),
    "ground": ((0, 0, 0), (0, 3, 0), 0.25),
    "fixed": ((0, 0, 0), (0, 0, 0), 0.5),
    "thirdperson_righthand": ((75, 45, 0), (0, 2.5, 0), 0.375),
    "firstperson_righthand": ((0, 45, 0), (0, 0, 0), 0.4),
    "firstperson_lefthand": ((0, 225, 0), (0, 0, 0), 0.4),
}
"""How the game holds a whole block: ``(rotation, translation, scale)``."""


def block_corners(model: ModelSpec) -> Floats:
    """Every corner of the model, turned as it stands."""
    return np.concatenate([part_corners(part) for part in posed(model).parts])


def check_block(model: ModelSpec) -> None:
    """Check that the game can read every box of a block.

    Raises:
        SpecError: A box starts before -16 or ends after 32; the message names the part.
    """
    for part in posed(model).parts:
        corners = np.concatenate([cube_corners(cube) for cube in part.cubes])
        low, high = corners.min(axis=0), corners.max(axis=0)
        if (low < _LOW - _CLOSE).any() or (high > _HIGH + _CLOSE).any():
            msg = (
                f"part {part.name!r} goes from {list(tidy(low))} to {list(tidy(high))}: a block "
                "model stays between -16 and 32 (the block itself is 0 to 16 on every axis, with "
                "y=0 on the ground)"
            )
            raise SpecError(msg)


def overhang(model: ModelSpec) -> tuple[Vec3, Vec3] | None:
    """Lowest and highest corner of a model that leaves its block; ``None`` when it does not."""
    corners = block_corners(model)
    low, high = corners.min(axis=0), corners.max(axis=0)
    if (low >= -_CLOSE).all() and (high <= BLOCK + _CLOSE).all():
        return None
    return tidy(np.round(low, 1)), tidy(np.round(high, 1))


def _on_the_border(cube: CubeSpec, face: CubeFace) -> bool:
    """Whether a face lies on the side of the block, where a solid neighbor hides all of it."""
    corners = cube_corners(cube)
    low, high = corners.min(axis=0), corners.max(axis=0)
    axis = NORMAL_AXIS[face]
    outward = face in _HIGH_FACES
    if abs(high[axis] - BLOCK if outward else low[axis]) > _CLOSE:
        return False
    across = [other for other in range(3) if other != axis]
    return bool((low[across] >= -_CLOSE).all() and (high[across] <= BLOCK + _CLOSE).all())


def _display(model: ModelSpec) -> dict[str, Any]:
    """Poses for a block that is larger than one: smaller, and centered."""
    around = overhang(model)
    if around is None:
        return {}
    low, high = (np.array(corner) for corner in around)
    fit = min(1.0, BLOCK / float((high - low).max()))
    middle = (low + high) / 2 - BLOCK / 2
    out = {}
    for name, (turn, shift, size) in _POSES.items():
        scale = size * fit
        moved = np.array(shift) - display_matrix(turn) @ middle * scale
        out[name] = {
            "rotation": list(turn),
            "translation": list(tidy(np.clip(np.round(moved, 3), -80, 80))),
            "scale": [round(scale, 4)] * 3,
        }
    return {"display": out}


def block_model(model: ModelSpec, texture: str, particle: str, *, blades: bool = False) -> Any:
    """The block model of the game (``models/block/<name>.json``).

    Args:
        model: The placed model.
        texture: Its texture for the game, e.g. ``"mymod:block/altar"``.
        particle: The texture of the pieces that fly when it breaks.
        blades: It is a plant: no shadow falls on it.
    """
    elements = []
    boxes = [(part, cube) for part in posed(model).parts for cube in part.cubes if face_uv(cube)]
    for (part, cube), element in zip(boxes, model_elements(model, _IN_PLACE), strict=True):
        for face in face_uv(cube):
            if not any(part.rotation) and _on_the_border(cube, face):
                element["faces"][BB_FACES[face]]["cullface"] = BB_FACES[face]
        elements.append({**element, "shade": False} if blades else element)
    head: dict[str, Any] = {"ambientocclusion": False} if blades else {}
    return {
        "parent": "minecraft:block/block",
        **head,
        "textures": {"texture": texture, "particle": particle},
        **_display(model),
        "elements": elements,
    }


def seen_alpha(atlas: RGBAImage, model: ModelSpec) -> Any:
    """The alpha of the pixels some face shows."""
    return atlas[..., 3][uv_mask(model)]


def particle_texture(atlas: RGBAImage, model: ModelSpec) -> RGBAImage:
    """A small texture for the pieces that fly: the largest face, repeated."""
    rects = [rect for part in model.parts for cube in part.cubes for rect in _painted(cube, atlas)]
    if not rects:
        return np.zeros((_PARTICLE_SIDE, _PARTICLE_SIDE, 4), dtype=np.uint8)
    u, v, w, h = max(rects, key=lambda rect: rect[2] * rect[3])
    piece = atlas[v : v + h, u : u + w]
    repeats = (-(-_PARTICLE_SIDE // h), -(-_PARTICLE_SIDE // w), 1)
    return np.tile(piece, repeats)[:_PARTICLE_SIDE, :_PARTICLE_SIDE]


def _painted(cube: CubeSpec, atlas: RGBAImage) -> list[tuple[int, int, int, int]]:
    return [
        (u, v, w, h)
        for u, v, w, h in face_rects(cube).values()
        if w > 0 and h > 0 and atlas[v : v + h, u : u + w, 3].all()
    ]
