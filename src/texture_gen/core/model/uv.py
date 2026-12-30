"""Minecraft's box UV layout: where each face of a box falls on the atlas (SPEC-020).

For a box of size ``(w, h, d)`` laid out at ``(u, v)``::

    u      u+d    u+d+w  u+2d+w  u+2d+2w
    .      top    bottom .           v
    right  front  left   back        v+d .. v+d+h

``mirror`` swaps the right and left rectangles (and the texture is shown mirrored).

Imported models may give each face its own piece of the atlas instead (SPEC-030).
"""

import math

import numpy as np
from numpy.typing import NDArray

from texture_gen.domain.model import (
    CubeFace,
    CubeSpec,
    FaceUV,
    ModelSpec,
    PartFace,
    PartSpec,
)

type Rect = tuple[int, int, int, int]
"""``(u, v, width, height)`` on the atlas."""
type Mask = NDArray[np.bool_]


_SIDES = (CubeFace.RIGHT, CubeFace.FRONT, CubeFace.LEFT, CubeFace.BACK)


def _bounds(face: FaceUV) -> Rect:
    """The whole pixels a face touches, whatever way it is turned."""
    u0, v0, u1, v1 = face.uv
    left, top = math.floor(min(u0, u1) + 1e-6), math.floor(min(v0, v1) + 1e-6)
    right, bottom = math.ceil(max(u0, u1) - 1e-6), math.ceil(max(v0, v1) - 1e-6)
    return left, top, max(right - left, 1), max(bottom - top, 1)


def face_uv(cube: CubeSpec) -> dict[CubeFace, FaceUV]:
    """What every visible face shows, in the orientation of Blockbench and of the game's models.

    Seen from outside, ``u`` grows to the right and ``v`` down on the sides; on the top and the
    bottom ``u`` grows with x, and ``v`` with z on the top and against it on the bottom.
    """
    if cube.faces is not None:
        return dict(cube.faces)
    w, h, d = cube.uv_size
    u, v = cube.layout
    corners = {
        CubeFace.RIGHT: (0, d, d, d + h),
        CubeFace.FRONT: (d, d, d + w, d + h),
        CubeFace.LEFT: (d + w, d, 2 * d + w, d + h),
        CubeFace.BACK: (2 * d + w, d, 2 * d + 2 * w, d + h),
        CubeFace.TOP: (d + w, d, d, 0),
        CubeFace.BOTTOM: (d + 2 * w, 0, d + w, d),
    }
    if cube.mirror:
        corners = {face: (u1, v0, u0, v1) for face, (u0, v0, u1, v1) in corners.items()}
        right, left = CubeFace.RIGHT, CubeFace.LEFT
        corners[right], corners[left] = corners[left], corners[right]
    return {
        face: FaceUV(uv=(u + u0, v + v0, u + u1, v + v1))
        for face, (u0, v0, u1, v1) in corners.items()
        if u0 != u1 and v0 != v1
    }


def turned_faces(cube: CubeSpec) -> dict[CubeFace, str]:
    """Faces that do not show their rectangle upright, and how they show it."""
    if cube.faces is None:
        return {}
    out = {}
    for face, own in cube.faces.items():
        u0, v0, u1, v1 = own.uv
        flat = (CubeFace.TOP, CubeFace.BOTTOM)  # the box layout shows these two with u to the left
        how = ["flipped x"] if (u0 > u1) is not (face in flat) else []
        how += ["flipped y"] if (v0 > v1) is not (face is CubeFace.TOP) else []
        how += [f"rotated {own.rotation}"] if own.rotation else []
        if how:
            out[face] = ", ".join(how)
    return out


def face_rects(cube: CubeSpec) -> dict[CubeFace, Rect]:
    """The atlas rectangle of every face of ``cube`` (zero-sized faces of a layout included)."""
    if cube.faces is not None:
        return {face: _bounds(own) for face, own in cube.faces.items()}
    w, h, d = cube.uv_size
    u, v = cube.layout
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
    w, h, d = cube.uv_size
    u, v = cube.layout
    return (u, v + d, 2 * d + 2 * w, h)


def target_rects(cube: CubeSpec, face: PartFace) -> list[Rect]:
    """Rectangles a compose layer paints on ``cube`` for ``face`` (empty faces left out)."""
    own = face_rects(cube)
    if face is PartFace.SIDES and cube.faces is None:
        rects = [sides_rect(cube)]
    elif face is PartFace.SIDES:
        rects = [own[side] for side in _SIDES if side in own]
    elif face is PartFace.ALL:
        rects = list(own.values())
    else:
        rects = [own[side] for side in own if side == face.value]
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
    mask = np.zeros(model.atlas, dtype=bool)
    for part in model.parts:
        mask |= part_mask(part, *model.atlas)
    return mask


def outside_atlas(model: ModelSpec) -> list[str]:
    """``'part[cube].face'`` of every face that does not fit inside the atlas."""
    height, width = model.atlas
    bad = []
    for part in model.parts:
        for index, cube in enumerate(part.cubes):
            for face, (u, v, w, h) in face_rects(cube).items():
                if w and h and (min(u, v) < 0 or u + w > width or v + h > height):
                    bad.append(f"{part.name}[{index}].{face}")
    return bad


def _touch(a: Rect, b: Rect) -> bool:
    """Whether two rectangles share a pixel."""
    across = a[0] < b[0] + b[2] and b[0] < a[0] + a[2]
    return across and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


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
    rects = [target_rects(cube, PartFace.ALL) for _, cube in cubes]
    covered = np.zeros(model.atlas, dtype=np.int32)
    seen = {(cube.uv, cube.size): own for (_, cube), own in zip(cubes, rects, strict=True)}
    for own in seen.values():
        for u, v, w, h in own:
            covered[max(v, 0) : max(v + h, 0), max(u, 0) : max(u + w, 0)] += 1
    if model.parts and all(cube.faces is None for _, cube in cubes) and covered.max() < 2:  # noqa: PLR2004
        return []
    pairs = []
    for i, (name_a, cube_a) in enumerate(cubes):
        for j in range(i + 1, len(cubes)):
            name_b, cube_b = cubes[j]
            same = (cube_a.uv, cube_a.size) == (cube_b.uv, cube_b.size)
            if not same and any(_touch(a, b) for a in rects[i] for b in rects[j]):
                pairs.append((name_a, name_b))
    return pairs


def _solid_cubes(part: PartSpec) -> list[CubeSpec]:
    """Boxes that must be painted all over: no overlays, and no blades (a side of 0: SPEC-035)."""
    return [] if part.overlay else [cube for cube in part.cubes if all(cube.size)]


def solid_mask(model: ModelSpec) -> Mask:
    """Atlas pixels of the faces that must be painted (not overlays or flat blades)."""
    mask = np.zeros(model.atlas, dtype=bool)
    for part in model.parts:
        for cube in _solid_cubes(part):
            for rect in target_rects(cube, PartFace.ALL):
                _paint(mask, rect)
    return mask


def unpainted_faces(model: ModelSpec, painted: Mask) -> list[str]:
    """``'part.face'`` of every face with a transparent pixel, but for overlays and flat blades."""
    found: list[str] = []
    for part in model.parts:
        for cube in _solid_cubes(part):
            for face, (u, v, w, h) in face_rects(cube).items():
                name = f"{part.name}.{face}"
                if w and h and name not in found and not painted[v : v + h, u : u + w].all():
                    found.append(name)
    return found
