"""Minecraft's box UV layout: where each face of a box falls on the atlas (SPEC-020).

For a box of size ``(w, h, d)`` laid out at ``(u, v)``::

    u      u+d    u+d+w  u+2d+w  u+2d+2w
    .      top    bottom .           v
    right  front  left   back        v+d .. v+d+h

``mirror`` swaps the right and left rectangles (and the texture is shown mirrored).
"""

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.model import CubeFace, CubeSpec, ModelSpec, PartFace, PartSpec

type Rect = tuple[int, int, int, int]
"""``(u, v, width, height)`` on the atlas."""
type Mask = NDArray[np.bool_]


def face_rects(cube: CubeSpec) -> dict[CubeFace, Rect]:
    """The atlas rectangle of every face of ``cube`` (zero-sized faces included)."""
    w, h, d = cube.size
    u, v = cube.uv
    right: Rect = (u, v + d, d, h)
    left: Rect = (u + d + w, v + d, d, h)
    if cube.mirror:
        right, left = left, right
    return {
        CubeFace.TOP: (u + d, v, w, d),
        CubeFace.BOTTOM: (u + d + w, v, w, d),
        CubeFace.RIGHT: right,
        CubeFace.FRONT: (u + d, v + d, w, h),
        CubeFace.LEFT: left,
        CubeFace.BACK: (u + 2 * d + w, v + d, w, h),
    }


def sides_rect(cube: CubeSpec) -> Rect:
    """The four sides as one strip (right, front, left, back), as laid out on the atlas."""
    w, h, d = cube.size
    u, v = cube.uv
    return (u, v + d, 2 * d + 2 * w, h)


def target_rects(cube: CubeSpec, face: PartFace) -> list[Rect]:
    """Rectangles a compose layer paints on ``cube`` for ``face`` (empty faces left out)."""
    if face is PartFace.SIDES:
        rects = [sides_rect(cube)]
    elif face is PartFace.ALL:
        rects = list(face_rects(cube).values())
    else:
        rects = [face_rects(cube)[CubeFace(face.value)]]
    return [rect for rect in rects if rect[2] > 0 and rect[3] > 0]


def _paint(mask: Mask, rect: Rect) -> None:
    u, v, w, h = rect
    mask[max(v, 0) : max(v + h, 0), max(u, 0) : max(u + w, 0)] = True


def part_mask(part: PartSpec, height: int, width: int) -> Mask:
    """Atlas pixels covered by the faces of one part."""
    mask = np.zeros((height, width), dtype=bool)
    for cube in part.cubes:
        for rect in target_rects(cube, PartFace.ALL):
            _paint(mask, rect)
    return mask


def uv_mask(model: ModelSpec) -> Mask:
    """Atlas pixels covered by some face of the model."""
    mask = np.zeros((model.texture_height, model.texture_width), dtype=bool)
    for part in model.parts:
        mask |= part_mask(part, model.texture_height, model.texture_width)
    return mask


def outside_atlas(model: ModelSpec) -> list[str]:
    """``'part[cube].face'`` of every face that does not fit inside the atlas."""
    bad = []
    for part in model.parts:
        for index, cube in enumerate(part.cubes):
            for face, (u, v, w, h) in face_rects(cube).items():
                if w and h and (u + w > model.texture_width or v + h > model.texture_height):
                    bad.append(f"{part.name}[{index}].{face}")
    return bad


def overlapping_faces(model: ModelSpec) -> list[tuple[str, str]]:
    """Pairs of non-overlay cubes whose faces share atlas pixels.

    Cubes with the same ``uv`` and ``size`` (one texture used twice, like the creeper's legs)
    do not count.
    """
    cubes = [
        (f"{part.name}[{index}]", cube)
        for part in model.parts
        if not part.overlay
        for index, cube in enumerate(part.cubes)
    ]
    masks = [
        part_mask(PartSpec(name="x", cubes=(cube,)), model.texture_height, model.texture_width)
        for _, cube in cubes
    ]
    pairs = []
    for i, (name_a, cube_a) in enumerate(cubes):
        for j in range(i + 1, len(cubes)):
            name_b, cube_b = cubes[j]
            same = (cube_a.uv, cube_a.size) == (cube_b.uv, cube_b.size)
            if not same and (masks[i] & masks[j]).any():
                pairs.append((name_a, name_b))
    return pairs


def solid_mask(model: ModelSpec) -> Mask:
    """Atlas pixels of the faces that must be painted (parts that are not overlays)."""
    mask = np.zeros((model.texture_height, model.texture_width), dtype=bool)
    for part in model.parts:
        if not part.overlay:
            mask |= part_mask(part, model.texture_height, model.texture_width)
    return mask


def unpainted_faces(model: ModelSpec, painted: Mask) -> list[str]:
    """``'part.face'`` of every face of a non-overlay part with a transparent pixel."""
    found: list[str] = []
    for part in model.parts:
        if part.overlay:
            continue
        for cube in part.cubes:
            for face, (u, v, w, h) in face_rects(cube).items():
                name = f"{part.name}.{face}"
                if w and h and name not in found and not painted[v : v + h, u : u + w].all():
                    found.append(name)
    return found
