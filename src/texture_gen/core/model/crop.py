"""Take some parts of a model, with a smaller atlas that holds only their texture (SPEC-030)."""

import math
from collections.abc import Iterable

import numpy as np

from texture_gen.core.model.pack import ATLAS_SIZES, footprint, shelves
from texture_gen.core.model.uv import Rect, face_rects
from texture_gen.domain.model import CubeSpec, ModelSpec
from texture_gen.domain.types import RGBAImage
from texture_gen.errors import SpecError

CROP_SIZES = ((16, 16), (32, 16), (32, 32), *ATLAS_SIZES)
"""``(width, height)`` tried in order."""


def _pieces(cube: CubeSpec) -> list[Rect]:
    """What a box needs from the atlas: its whole layout, or each of its faces."""
    if cube.faces is None:
        return [(*cube.layout, *footprint(cube))]
    return list(face_rects(cube).values())


def _moved(cube: CubeSpec, places: dict[Rect, tuple[int, int]]) -> CubeSpec:
    if cube.faces is None:
        return cube.model_copy(update={"uv": places[_pieces(cube)[0]]})
    rects = face_rects(cube)
    faces = {}
    for face, own in cube.faces.items():
        (left, top, _, _), (x, y) = rects[face], places[rects[face]]
        u0, v0, u1, v1 = own.uv
        uv = (u0 - left + x, v0 - top + y, u1 - left + x, v1 - top + y)
        faces[face] = own.model_copy(update={"uv": uv})
    return cube.model_copy(update={"faces": faces})


def crop_parts(
    model: ModelSpec, atlas: RGBAImage | None, names: Iterable[str]
) -> tuple[ModelSpec, RGBAImage | None]:
    """Only the parts called ``names``, looking the same, on the smallest atlas that holds them.

    Args:
        model: The whole model.
        atlas: Its texture, or ``None``.
        names: Parts to keep; they stay in the model's order.

    Returns:
        The smaller model and its texture.

    Raises:
        SpecError: An unknown part, or pieces that do not fit in the largest atlas.
    """
    wanted = list(dict.fromkeys(names))
    known = [part.name for part in model.parts]
    unknown = [repr(name) for name in wanted if name not in known]
    if unknown:
        msg = f"the model has no part {', '.join(unknown)}: it has {', '.join(known)}"
        raise SpecError(msg)
    parts = [part for part in model.parts if part.name in wanted]
    rects = dict.fromkeys(rect for part in parts for cube in part.cubes for rect in _pieces(cube))
    sizes = {rect: (rect[2], rect[3]) for rect in rects}
    area = sum(w * h for w, h in sizes.values())
    for width, height in CROP_SIZES:
        if width * height < area:
            continue
        places = shelves(sizes, np.zeros((height, width), dtype=bool))
        if places is not None:
            break
    else:
        side = math.isqrt(area)
        msg = f"the parts need about {side}x{side} pixels of texture: take fewer of them"
        raise SpecError(msg)
    image = None
    if atlas is not None:
        image = np.zeros((height, width, 4), dtype=np.uint8)
        for (u, v, w, h), (x, y) in places.items():
            piece = atlas[v : v + h, u : u + w]
            image[y : y + piece.shape[0], x : x + piece.shape[1]] = piece
    small = model.model_copy(
        update={
            "texture_width": width,
            "texture_height": height,
            "parts": tuple(
                part.model_copy(
                    update={"cubes": tuple(_moved(cube, places) for cube in part.cubes)}
                )
                for part in parts
            ),
        }
    )
    return small, image
