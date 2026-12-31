"""Blocks and plants on the ground, next to a whole block, for the preview (SPEC-037, 038)."""

from collections.abc import Sequence
from functools import cache

import numpy as np

from texture_gen.core.preview.model3d import (
    FACE_LIGHT,
    Points,
    draw_points,
    model_samples,
    sample_density,
)
from texture_gen.core.preview.sheet import Panel
from texture_gen.domain.model import CubeFace, CubeSpec, FaceUV, ModelSpec, PartSpec, Vec3
from texture_gen.domain.types import RGBAImage

type Samples = tuple[Points, np.ndarray]
type Standing = tuple[RGBAImage, ModelSpec]
"""A texture and the model it paints."""

GROUND_SCALE = 7
"""Screen pixels per pixel of a block."""
STATE_SCALE = 5
PER_ROW = 6
"""Most views side by side."""
_PITCH = 25.0
_YAW = {False: 35.0, True: 15.0}
"""A plant is seen more from the front: at 35 degrees one of its blades is almost a line."""
_LIGHT = {False: FACE_LIGHT, True: dict.fromkeys(CubeFace, 1.0)}
"""The game puts no shade on the blades of a plant."""
_SOIL = ((112, 84, 60, 255), (122, 93, 67, 255))
_STONE = ((150, 150, 154, 255), (142, 142, 146, 255))
_BLOCK = 16.0
_BESIDE = -22.0
"""How far the block to compare with is."""
_FLOOR = 3.0


def _box(
    origin: Vec3, size: tuple[float, float, float], tones: Sequence[tuple[int, ...]]
) -> Standing:
    """A plain box, its faces checkered in two close tones every 4 pixels."""
    side = 32
    yy, xx = np.indices((side, side)) // 4
    atlas = np.array(tones, dtype=np.uint8)[(yy + xx) % 2]
    w, h, d = size
    spans = {
        CubeFace.FRONT: (w, h),
        CubeFace.BACK: (w, h),
        CubeFace.LEFT: (d, h),
        CubeFace.RIGHT: (d, h),
        CubeFace.TOP: (w, d),
        CubeFace.BOTTOM: (w, d),
    }
    faces = {
        face: FaceUV(uv=(0, 0, min(across, side), min(down, side)))
        for face, (across, down) in spans.items()
    }
    cube = CubeSpec(origin=origin, size=size, faces=faces)
    model = ModelSpec(
        texture_width=side, texture_height=side, parts=(PartSpec(name="box", cubes=(cube,)),)
    )
    return atlas, model


def whole_block() -> Standing:
    """A plain gray block, to compare sizes with."""
    return _box((0.0, 0.0, 0.0), (_BLOCK, _BLOCK, _BLOCK), _STONE)


@cache
def _scene(density: int) -> Samples:
    """The floor and, on it, a block of 16 to compare with."""
    beside = _box((_BESIDE, 0.0, 0.0), (_BLOCK, _BLOCK, _BLOCK), _STONE)
    floor = _box((_BESIDE - 2, -_FLOOR, -2.0), (_BLOCK + 4 - _BESIDE, _FLOOR, _BLOCK + 4), _SOIL)
    drawn = [model_samples(*thing, density) for thing in (floor, beside)]
    return np.concatenate([p for p, _ in drawn]), np.concatenate([c for _, c in drawn])


def on_the_ground(
    things: Sequence[Standing], lifts: Sequence[float] = (), *, plant: bool = False
) -> RGBAImage:
    """A block on the floor, from the front and a bit above, with a whole block beside it.

    Args:
        things: What stands there: a block, or the two halves of a tall plant.
        lifts: How high each one is, in pixels.
        plant: They are blades.
    """
    density = sample_density(GROUND_SCALE)
    samples = [_scene(density)]
    for index, thing in enumerate(things):
        points, colors = model_samples(*thing, density, _LIGHT[plant])
        lift = lifts[index] if lifts else 0.0
        kept = points[:, 1] + lift >= 0  # what is in the ground is not seen
        samples.append((points[kept] + np.array([0.0, lift, 0.0]), colors[kept]))
    points = np.concatenate([p for p, _ in samples])
    colors = np.concatenate([c for _, c in samples])
    return draw_points(points, colors, _YAW[plant], _PITCH, GROUND_SCALE)


def standing(
    things: Sequence[Standing], lifts: Sequence[float] = (), *, plant: bool = False
) -> RGBAImage:
    """The same block alone, smaller."""
    density = sample_density(STATE_SCALE)
    drawn = [model_samples(*thing, density, _LIGHT[plant]) for thing in things]
    heights = lifts or [0.0] * len(things)
    points = [p + np.array([0.0, y, 0.0]) for (p, _), y in zip(drawn, heights, strict=True)]
    return draw_points(
        np.concatenate(points),
        np.concatenate([c for _, c in drawn]),
        _YAW[plant],
        _PITCH,
        STATE_SCALE,
    )


def in_rows(panels: Sequence[Panel], per_row: int = PER_ROW) -> list[list[Panel]]:
    """Panels in rows short enough for the sheet."""
    return [list(panels[i : i + per_row]) for i in range(0, len(panels), per_row)]
