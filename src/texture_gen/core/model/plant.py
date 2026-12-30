"""The blades of a plant, as a model: what the game shows for each shape (SPEC-038)."""

import math

from texture_gen.domain.block import PlantShape
from texture_gen.domain.model import CubeFace, CubeSpec, FaceUV, ModelSpec, PartSpec, Vec3

BLOCK = 16.0
CROP_DROP = 1.0
"""How far into the ground the game sinks a crop."""
_CROSS_WIDTH = 14.4 * math.sqrt(2)
"""The two blades of a cross reach the corners of the block, almost."""
_CROP_AT = (4.0, 12.0)
_FLAT_HEIGHT = 0.25
_WALL_DEPTH = 15.2
_FRONT_BACK = (CubeFace.FRONT, CubeFace.BACK)
_RIGHT_LEFT = (CubeFace.RIGHT, CubeFace.LEFT)


def _blade(
    origin: Vec3, size: Vec3, faces: tuple[CubeFace, ...], sheet: tuple[int, int]
) -> CubeSpec:
    height, width = sheet
    whole = FaceUV(uv=(0, 0, width, height))
    return CubeSpec(origin=origin, size=size, faces=dict.fromkeys(faces, whole))


def _part(name: str, *cubes: CubeSpec, turn: float = 0.0) -> PartSpec:
    middle = (BLOCK / 2, 0.0, BLOCK / 2)
    return PartSpec(name=name, pivot=middle, rotation=(0.0, turn, 0.0), cubes=cubes)


def plant_model(shape: PlantShape, sheet: tuple[int, int]) -> ModelSpec:
    """The blades of a plant in its block, each showing the whole drawing on both sides.

    Args:
        shape: How the blades stand.
        sheet: ``(height, width)`` of the drawing.
    """
    height, width = sheet
    parts: tuple[PartSpec, ...]
    if shape == "cross":
        side = _CROSS_WIDTH
        blade = _blade(((BLOCK - side) / 2, 0.0, 8.0), (side, BLOCK, 0.0), _FRONT_BACK, sheet)
        parts = (_part("one", blade, turn=45.0), _part("two", blade, turn=-45.0))
    elif shape == "crop":
        low = -CROP_DROP
        across = (_blade((0.0, low, z), (BLOCK, BLOCK, 0.0), _FRONT_BACK, sheet) for z in _CROP_AT)
        along = (_blade((x, low, 0.0), (0.0, BLOCK, BLOCK), _RIGHT_LEFT, sheet) for x in _CROP_AT)
        parts = (_part("across", *across), _part("along", *along))
    elif shape == "flat":
        both = (CubeFace.TOP, CubeFace.BOTTOM)
        lying = _blade((0.0, _FLAT_HEIGHT, 0.0), (BLOCK, 0.0, BLOCK), both, sheet)
        parts = (_part("lying", lying),)
    else:
        hanging = _blade((0.0, 0.0, _WALL_DEPTH), (BLOCK, BLOCK, 0.0), _FRONT_BACK, sheet)
        parts = (_part("hanging", hanging),)
    return ModelSpec(texture_width=width, texture_height=height, parts=parts)
